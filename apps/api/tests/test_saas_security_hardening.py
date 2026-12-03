"""Integration and security tests for SaaS hardening: invites, lockouts, MFA, maker-checker, FY reopen, hash chain, quotas, retention, and isolation."""

import uuid
from datetime import timedelta

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.modules.auth.models import UserSession


def _bootstrap_org_with_ledgers(
    client: TestClient,
    *,
    email: str,
    org_name: str,
    full_name: str = "Owner User",
) -> tuple[str, dict, dict, dict[str, dict]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": "StrongPassword!123",
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201, reg.text
    csrf = client.cookies.get("lf_csrf")
    assert csrf

    company = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": f"{org_name} Primary Co",
            "code": "COMP01",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
        },
    ).json()

    fy = client.post(
        f"/api/v1/companies/{company['id']}/financial-years",
        headers={"X-CSRF-Token": csrf},
        json={
            "label": "FY 2026-27",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_default": True,
        },
    ).json()

    groups = {
        g["code"]: g
        for g in client.get(f"/api/v1/companies/{company['id']}/account-groups").json()
    }
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype in (
        ("CASH01", "Cash In Hand", "CASH", "CASH"),
        ("RENT01", "Office Rent", "IND_EXP", "EXPENSE"),
    ):
        r = client.post(
            f"/api/v1/companies/{company['id']}/ledgers",
            headers={"X-CSRF-Token": csrf},
            json={
                "account_group_id": groups[grp_code]["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "opening_balance": {"amount": "0.00", "direction": "DEBIT"},
            },
        )
        assert r.status_code == 201, r.text
        ledgers[code] = r.json()

    return csrf, company, fy, ledgers


def test_invitations_quotas_lockout_and_activity_history(
    client: TestClient,
) -> None:
    csrf_owner, company, fy, _ = _bootstrap_org_with_ledgers(
        client,
        email="owner.sec@example.com",
        org_name="Atlas Advisory LLP",
    )

    # 1. Configure tight org quotas (max_companies=1, max_users=2)
    quota_update = client.put(
        "/api/v1/organizations/current/settings",
        headers={"X-CSRF-Token": csrf_owner},
        json={"max_companies": 1, "max_users": 2},
    )
    assert quota_update.status_code == 200, quota_update.text

    second_comp = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf_owner},
        json={
            "name": "Overflow Co",
            "code": "COMP02",
            "books_beginning_from": "2026-04-01",
        },
    )
    assert second_comp.status_code == 409
    assert second_comp.json()["error"]["code"] == "COMPANY_QUOTA_EXCEEDED"

    # 2. Issue invitation, revoke it, verify revoked token fails with 410
    inv1 = client.post(
        "/api/v1/organizations/current/invitations",
        headers={"X-CSRF-Token": csrf_owner},
        json={"email": "checker@example.com", "role": "org_admin"},
    )
    assert inv1.status_code == 201, inv1.text
    inv1_data = inv1.json()
    revoked_token = inv1_data["invitation_token"]
    assert revoked_token

    revoke_resp = client.delete(
        f"/api/v1/organizations/current/invitations/{inv1_data['id']}",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == "REVOKED"

    # 3. Issue valid second invitation and enforce max_users quota on a 3rd user
    inv2 = client.post(
        "/api/v1/organizations/current/invitations",
        headers={"X-CSRF-Token": csrf_owner},
        json={"email": "checker@example.com", "role": "org_admin"},
    )
    assert inv2.status_code == 201, inv2.text
    valid_token = inv2.json()["invitation_token"]

    inv3_quota = client.post(
        "/api/v1/organizations/current/invitations",
        headers={"X-CSRF-Token": csrf_owner},
        json={"email": "third.user@example.com", "role": "org_member"},
    )
    assert inv3_quota.status_code == 409
    assert inv3_quota.json()["error"]["code"] == "ORG_USER_LIMIT_REACHED"

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_owner})

    # Revoked token cannot be accepted
    bad_accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": revoked_token,
            "full_name": "Checker Admin",
            "password": "CheckerPassword!123",
        },
    )
    assert bad_accept.status_code == 410
    assert bad_accept.json()["error"]["code"] == "INVITATION_REVOKED"

    # Valid token onboards checker user cleanly
    accept_resp = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": valid_token,
            "full_name": "Checker Admin",
            "password": "CheckerPassword!123",
        },
    )
    assert accept_resp.status_code == 201, accept_resp.text
    assert accept_resp.json()["active_company"]["id"] == company["id"]
    assert accept_resp.json()["active_financial_year"]["id"] == fy["id"]
    csrf_checker = client.cookies.get("lf_csrf")
    assert csrf_checker

    # Replay of used invitation must fail
    replay_resp = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": valid_token,
            "full_name": "Replay Attempt",
            "password": "ReplayPassword!123",
        },
    )
    assert replay_resp.status_code == 409

    # Verify activity endpoint includes invitation acceptance
    activity = client.get("/api/v1/auth/activity")
    assert activity.status_code == 200
    assert any(ev["action"] == "organization.invitation.accepted" for ev in activity.json())

    # 4. Login lockout after 5 bad password attempts
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_checker})
    for attempt in range(4):
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "checker@example.com", "password": f"WrongPass!{attempt}"},
        )
        assert bad_login.status_code == 401
        assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    lockout_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "checker@example.com", "password": "WrongPass!5"},
    )
    assert lockout_resp.status_code == 429
    assert lockout_resp.json()["error"]["code"] == "ACCOUNT_TEMPORARILY_LOCKED"

    even_valid_blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "checker@example.com", "password": "CheckerPassword!123"},
    )
    assert even_valid_blocked.status_code == 429
    assert even_valid_blocked.json()["error"]["code"] == "ACCOUNT_TEMPORARILY_LOCKED"


def test_mfa_policy_maker_checker_fy_reopen_and_audit_integrity(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_owner, company, fy, ledgers = _bootstrap_org_with_ledgers(
        client,
        email="owner.gov@example.com",
        org_name="Beacon Ledger Pvt Ltd",
    )
    cid = company["id"]

    # Onboard second admin via invitation before enabling MFA policy
    inv = client.post(
        "/api/v1/organizations/current/invitations",
        headers={"X-CSRF-Token": csrf_owner},
        json={"email": "second.admin@example.com", "role": "org_admin"},
    ).json()

    # Cannot enable require_mfa_for_admins before owner enables MFA
    premature_policy = client.put(
        "/api/v1/organizations/current/settings",
        headers={"X-CSRF-Token": csrf_owner},
        json={"require_mfa_for_admins": True},
    )
    assert premature_policy.status_code == 409
    assert premature_policy.json()["error"]["code"] == "MFA_REQUIRED_FOR_POLICY"

    # Owner configures TOTP MFA and enables admin MFA + maker-checker policy
    setup_resp = client.post("/api/v1/auth/mfa/totp/setup", headers={"X-CSRF-Token": csrf_owner})
    assert setup_resp.status_code == 200
    owner_secret = setup_resp.json()["secret"]
    verify_resp = client.post(
        "/api/v1/auth/mfa/totp/verify",
        headers={"X-CSRF-Token": csrf_owner},
        json={"code": pyotp.TOTP(owner_secret).now()},
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["mfa_enabled"] is True

    policy_resp = client.put(
        "/api/v1/organizations/current/settings",
        headers={"X-CSRF-Token": csrf_owner},
        json={
            "require_mfa_for_admins": True,
            "require_maker_checker_vouchers": True,
            "maker_checker_threshold": "100.00",
        },
    )
    assert policy_resp.status_code == 200

    # Owner creates a voucher over threshold
    draft_resp = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers={"X-CSRF-Token": csrf_owner},
        json={
            "voucher_type": "JOURNAL",
            "voucher_date": "2026-05-10",
            "narration": "Audit accrual adjustment",
            "lines": [
                {"ledger_id": ledgers["RENT01"]["id"], "debit_amount": "500.00", "credit_amount": "0"},
                {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "0", "credit_amount": "500.00"},
            ],
        },
    )
    assert draft_resp.status_code == 201, draft_resp.text
    voucher_id = draft_resp.json()["id"]

    # Owner cannot post without checker approval and cannot self-approve
    unapproved_post = client.post(
        f"/api/v1/companies/{cid}/vouchers/{voucher_id}/post",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert unapproved_post.status_code == 409
    assert unapproved_post.json()["error"]["code"] == "APPROVAL_REQUIRED"

    self_approve = client.post(
        f"/api/v1/companies/{cid}/vouchers/{voucher_id}/approve",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert self_approve.status_code == 403
    assert self_approve.json()["error"]["code"] == "MAKER_CHECKER_VIOLATION"

    # Second admin logs in, is blocked from tenant routes until MFA is enrolled
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_owner})
    accept_admin = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": inv["invitation_token"],
            "full_name": "Checker Ops",
            "password": "CheckerPassword!456",
        },
    )
    assert accept_admin.status_code == 201
    csrf_admin2 = client.cookies.get("lf_csrf")

    blocked_tenant = client.get("/api/v1/audit-logs")
    assert blocked_tenant.status_code == 403
    assert blocked_tenant.json()["error"]["code"] == "MFA_ENROLLMENT_REQUIRED"

    # Admin 2 completes MFA setup
    admin2_secret = client.post(
        "/api/v1/auth/mfa/totp/setup", headers={"X-CSRF-Token": csrf_admin2}
    ).json()["secret"]
    client.post(
        "/api/v1/auth/mfa/totp/verify",
        headers={"X-CSRF-Token": csrf_admin2},
        json={"code": pyotp.TOTP(admin2_secret).now()},
    )

    # Admin 2 approves & posts the maker's voucher
    approve_ok = client.post(
        f"/api/v1/companies/{cid}/vouchers/{voucher_id}/approve",
        headers={"X-CSRF-Token": csrf_admin2},
    )
    assert approve_ok.status_code == 200
    assert approve_ok.json()["status"] == "APPROVED"

    post_ok = client.post(
        f"/api/v1/companies/{cid}/vouchers/{voucher_id}/post",
        headers={"X-CSRF-Token": csrf_admin2},
    )
    assert post_ok.status_code == 200
    assert post_ok.json()["status"] == "POSTED"

    # Voucher audit trail shows chronological events
    trail_resp = client.get(f"/api/v1/companies/{cid}/vouchers/{voucher_id}/audit-trail")
    assert trail_resp.status_code == 200
    trail_actions = [item["action"] for item in trail_resp.json()]
    assert trail_actions == ["voucher.draft_created", "voucher.approved", "voucher.posted"]

    # Financial Year Close + Reopen RBAC: org_admin cannot reopen closed FY
    close_resp = client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy['id']}/status",
        headers={"X-CSRF-Token": csrf_admin2},
        json={"status": "CLOSED"},
    )
    assert close_resp.status_code == 200

    denied_reopen = client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy['id']}/reopen",
        headers={"X-CSRF-Token": csrf_admin2},
        json={"status": "OPEN", "reason": "Attempting unauthorized reopen"},
    )
    assert denied_reopen.status_code == 403

    # Owner signs in WITH TOTP and performs controlled audited reopen
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_admin2})
    missing_totp = client.post(
        "/api/v1/auth/login",
        json={"email": "owner.gov@example.com", "password": "StrongPassword!123"},
    )
    assert missing_totp.status_code == 401
    assert missing_totp.json()["error"]["code"] == "MFA_REQUIRED"

    owner_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "owner.gov@example.com",
            "password": "StrongPassword!123",
            "totp_code": pyotp.TOTP(owner_secret).now(),
        },
    )
    assert owner_login.status_code == 200
    csrf_owner = client.cookies.get("lf_csrf")

    reopen_ok = client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy['id']}/reopen",
        headers={"X-CSRF-Token": csrf_owner},
        json={"status": "OPEN", "reason": "Statutory tax adjustment entry approved"},
    )
    assert reopen_ok.status_code == 200
    assert reopen_ok.json()["status"] == "OPEN"

    # Org Export + Retention Cleanup (purges expired sessions while keeping audit intact)
    expired_sess = UserSession(
        user_id=db_session.scalar(select(UserSession.user_id).limit(1)),
        token_hash="f" * 64,
        csrf_token="stale-csrf",
        active_organization_id=uuid.UUID(reopen_ok.json()["organization_id"]),
        expires_at=utcnow() - timedelta(days=2),
    )
    db_session.add(expired_sess)
    db_session.commit()

    retention_resp = client.post(
        "/api/v1/organizations/current/retention/cleanup",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert retention_resp.status_code == 200
    assert retention_resp.json()["expired_sessions_purged"] >= 1
    assert retention_resp.json()["accounting_and_audit_records_preserved"] is True

    export_resp = client.get("/api/v1/organizations/current/export")
    assert export_resp.status_code == 200
    assert export_resp.json()["audit_integrity"]["valid"] is True

    # Cryptographic Hash-Chain Verification & Tamper Detection
    verify_ok = client.get("/api/v1/audit-logs/verify-integrity")
    assert verify_ok.status_code == 200
    assert verify_ok.json()["valid"] is True
    assert verify_ok.json()["verified_events"] == verify_ok.json()["total_events"]

    # Member removal preserves last owner invariant and revokes removed member's session
    members = client.get("/api/v1/organizations/current/members").json()
    owner_mem = next(m for m in members if m["email"] == "owner.gov@example.com")
    admin2_mem = next(m for m in members if m["email"] == "second.admin@example.com")

    last_owner_block = client.delete(
        f"/api/v1/organizations/current/members/{owner_mem['membership_id']}",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert last_owner_block.status_code == 409
    assert last_owner_block.json()["error"]["code"] == "LAST_ORG_OWNER_REQUIRED"

    remove_admin2 = client.delete(
        f"/api/v1/organizations/current/members/{admin2_mem['membership_id']}?anonymize_user=true",
        headers={"X-CSRF-Token": csrf_owner},
    )
    assert remove_admin2.status_code == 200
    assert remove_admin2.json()["removed"] is True
    assert remove_admin2.json()["anonymized"] is True

    # Cross-tenant negative check: Org B cannot access Org A voucher audit trail
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_owner})
    csrf_b, _, _, _ = _bootstrap_org_with_ledgers(
        client,
        email="owner.other@example.com",
        org_name="Other Tenant LLC",
    )
    assert client.get(f"/api/v1/companies/{cid}/vouchers/{voucher_id}/audit-trail").status_code == 404

    # Log back in as Owner A for tamper detection check
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_b})
    owner_relogin = client.post(
        "/api/v1/auth/login",
        json={
            "email": "owner.gov@example.com",
            "password": "StrongPassword!123",
            "totp_code": pyotp.TOTP(owner_secret).now(),
        },
    )
    assert owner_relogin.status_code == 200

    # Simulate direct database tampering of sequence #1 -> integrity check detects it
    db_session.execute(text("UPDATE audit_logs SET action = 'tampered.event' WHERE sequence_no = 1"))
    db_session.commit()

    verify_tampered = client.get("/api/v1/audit-logs/verify-integrity")
    assert verify_tampered.status_code == 200
    assert verify_tampered.json()["valid"] is False
    assert verify_tampered.json()["first_broken_sequence_no"] == 1
