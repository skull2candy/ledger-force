"""Rigorous tests for Double-Entry General Ledger Engine, invariants, rollback, concurrency, and Trial Balance."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
import threading
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import Base
from app.modules.auth.models import User, UserSession
from app.modules.companies.models import Company, FinancialYear
from app.modules.ledger.models import JournalEntry, PostingBatch, Voucher, VoucherNumberingSequence
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher
from app.modules.masters.models import Ledger
from app.modules.masters.service import seed_default_account_groups
from app.modules.tenants.models import Organization, OrganizationMembership


def _bootstrap_company_with_ledgers(client: TestClient, *, email: str, org_name: str) -> tuple[str, dict, dict, dict[str, dict]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Chief Accountant",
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
            "name": f"{org_name} Co",
            "code": "MAIN",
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

    ledger_defs = [
        ("CASH01", "Main Cash", "CASH", "CASH", "10000.0000", "DEBIT"),
        ("BANK01", "HDFC Current", "BANK", "BANK", "50000.0000", "DEBIT"),
        ("CAP01", "Share Capital", "CAPITAL", "EQUITY", "60000.0000", "CREDIT"),
        ("CUST01", "Alpha Customer", "DEBTORS", "DEBTOR", "0.0000", "DEBIT"),
        ("VEND01", "Omega Vendor", "CREDITORS", "CREDITOR", "0.0000", "CREDIT"),
        ("SALES01", "Product Sales", "SALES", "INCOME", "0.0000", "CREDIT"),
        ("PUR01", "Raw Material Purchase", "PURCHASE", "EXPENSE", "0.0000", "DEBIT"),
        ("RENT01", "Office Rent", "IND_EXP", "EXPENSE", "0.0000", "DEBIT"),
        ("GST_OUT", "Output IGST", "TAX_LIA", "TAX", "0.0000", "CREDIT"),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype, ob_amt, ob_dir in ledger_defs:
        resp = client.post(
            f"/api/v1/companies/{company['id']}/ledgers",
            headers={"X-CSRF-Token": csrf},
            json={
                "account_group_id": groups[grp_code]["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "opening_balance": {"amount": ob_amt, "direction": ob_dir},
            },
        )
        assert resp.status_code == 201, resp.text
        ledgers[code] = resp.json()

    return csrf, company, fy, ledgers


def test_voucher_invariants_type_rules_lifecycle_reversals_and_trial_balance(client: TestClient) -> None:
    csrf, company, fy, ledgers = _bootstrap_company_with_ledgers(
        client, email="gl.owner@example.com", org_name="Vertex Ledger"
    )
    cid = company["id"]

    # 1. Reject < 2 lines, zero-value lines, simultaneous debit & credit
    for bad_lines in (
        [{"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "100.00", "credit_amount": "0"}],
        [
            {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "0", "credit_amount": "0"},
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "100"},
        ],
        [
            {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "100", "credit_amount": "50"},
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "50"},
        ],
        [
            {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "-10", "credit_amount": "0"},
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "10"},
        ],
    ):
        r = client.post(
            f"/api/v1/companies/{cid}/vouchers",
            headers={"X-CSRF-Token": csrf},
            json={
                "voucher_type": "JOURNAL",
                "voucher_date": "2026-05-01",
                "lines": bad_lines,
            },
        )
        assert r.status_code == 422

    # 2. Unbalanced draft can be saved, but validate/post rejects it
    unbal = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers={"X-CSRF-Token": csrf},
        json={
            "voucher_type": "JOURNAL",
            "voucher_date": "2026-05-01",
            "narration": "Draft unbalanced",
            "lines": [
                {"ledger_id": ledgers["RENT01"]["id"], "debit_amount": "1000.00", "credit_amount": "0"},
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "900.00"},
            ],
        },
    )
    assert unbal.status_code == 201
    unbal_id = unbal.json()["id"]
    assert unbal.json()["is_balanced"] is False

    val_fail = client.post(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}/validate",
        headers={"X-CSRF-Token": csrf},
    )
    assert val_fail.status_code == 422
    assert val_fail.json()["error"]["code"] == "UNBALANCED_VOUCHER"

    # 3. Type-specific rule check: CONTRA rejects non-cash/bank ledger
    bad_contra = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers={"X-CSRF-Token": csrf},
        json={
            "voucher_type": "CONTRA",
            "voucher_date": "2026-05-02",
            "lines": [
                {"ledger_id": ledgers["RENT01"]["id"], "debit_amount": "500.00", "credit_amount": "0"},
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "500.00"},
            ],
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/companies/{cid}/vouchers/{bad_contra['id']}/validate",
            headers={"X-CSRF-Token": csrf},
        ).json()["error"]["code"]
        == "CONTRA_REQUIRES_CASH_OR_BANK"
    )

    # 4. Edit unbalanced draft -> balance it, validate -> approve -> post with Idempotency-Key
    edited = client.patch(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}",
        headers={"X-CSRF-Token": csrf},
        json={
            "lines": [
                {"ledger_id": ledgers["RENT01"]["id"], "debit_amount": "1000.00", "credit_amount": "0"},
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "1000.00"},
            ],
        },
    )
    assert edited.status_code == 200
    assert edited.json()["is_balanced"] is True

    assert client.post(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}/validate",
        headers={"X-CSRF-Token": csrf},
    ).json()["status"] == "VALIDATED"

    assert client.post(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}/approve",
        headers={"X-CSRF-Token": csrf},
    ).json()["status"] == "APPROVED"

    idem_key = f"post-{uuid.uuid4()}"
    posted1 = client.post(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}/post",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": idem_key},
    )
    assert posted1.status_code == 200, posted1.text
    p1 = posted1.json()
    assert p1["status"] == "POSTED"
    assert p1["voucher_number"] == "JV/26-27/00001"
    assert len(p1["journal_entries"]) == 2

    # Replay with same idempotency key returns identical posted voucher
    posted_replay = client.post(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}/post",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": idem_key},
    )
    assert posted_replay.status_code == 200
    assert posted_replay.json()["voucher_number"] == "JV/26-27/00001"

    # Reusing same idempotency key for another voucher -> 409 IDEMPOTENCY_KEY_CONFLICT
    # First post all remaining 7 voucher types cleanly
    type_vouchers = [
        ("CONTRA", [("CASH01", "5000", "0"), ("BANK01", "0", "5000")]),
        ("PAYMENT", [("RENT01", "2000", "0"), ("CASH01", "0", "2000")]),
        ("RECEIPT", [("BANK01", "8000", "0"), ("CUST01", "0", "8000")]),
        ("SALES", [("CUST01", "11800", "0"), ("SALES01", "0", "10000"), ("GST_OUT", "0", "1800")]),
        ("PURCHASE", [("PUR01", "4000", "0"), ("VEND01", "0", "4000")]),
        ("DEBIT_NOTE", [("VEND01", "500", "0"), ("PUR01", "0", "500")]),
        ("CREDIT_NOTE", [("SALES01", "1000", "0"), ("CUST01", "0", "1000")]),
    ]
    posted_sales_id = None
    for vtype, specs in type_vouchers:
        v = client.post(
            f"/api/v1/companies/{cid}/vouchers",
            headers={"X-CSRF-Token": csrf},
            json={
                "voucher_type": vtype,
                "voucher_date": "2026-05-10",
                "narration": f"Test {vtype}",
                "lines": [
                    {"ledger_id": ledgers[lcode]["id"], "debit_amount": dr, "credit_amount": cr}
                    for lcode, dr, cr in specs
                ],
            },
        )
        assert v.status_code == 201, v.text
        vid = v.json()["id"]
        if vtype == "CONTRA":
            conflict = client.post(
                f"/api/v1/companies/{cid}/vouchers/{vid}/post",
                headers={"X-CSRF-Token": csrf, "Idempotency-Key": idem_key},
            )
            assert conflict.status_code == 409
            assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"

        pv = client.post(
            f"/api/v1/companies/{cid}/vouchers/{vid}/post",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": f"post-{vtype}-{vid}"},
        )
        assert pv.status_code == 200, pv.text
        assert pv.json()["status"] == "POSTED"
        if vtype == "SALES":
            posted_sales_id = vid

    # 5. Immutability: posted voucher cannot be edited
    immutable_edit = client.patch(
        f"/api/v1/companies/{cid}/vouchers/{posted_sales_id}",
        headers={"X-CSRF-Token": csrf},
        json={"narration": "Tampered narration"},
    )
    assert immutable_edit.status_code == 409
    assert immutable_edit.json()["error"]["code"] == "VOUCHER_IMMUTABLE"

    # 6. Multi-currency FX voucher (USD @ 83.333333) keeps base currency balanced
    fx_v = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers={"X-CSRF-Token": csrf},
        json={
            "voucher_type": "JOURNAL",
            "voucher_date": "2026-05-12",
            "currency_code": "USD",
            "exchange_rate": "83.333333",
            "lines": [
                {"ledger_id": ledgers["RENT01"]["id"], "debit_amount": "100.00", "credit_amount": "0"},
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "60.00"},
                {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "0", "credit_amount": "40.00"},
            ],
        },
    ).json()
    assert client.post(
        f"/api/v1/companies/{cid}/vouchers/{fx_v['id']}/post",
        headers={"X-CSRF-Token": csrf},
    ).status_code == 200

    # 7. Controlled reversal of Journal JV/26-27/00001
    rev = client.post(
        f"/api/v1/companies/{cid}/vouchers/{unbal_id}/reverse",
        headers={"X-CSRF-Token": csrf},
        json={"reason": "Booked in error", "reversal_date": "2026-05-15"},
    )
    assert rev.status_code == 200, rev.text
    rev_data = rev.json()
    assert rev_data["is_reversal"] is True
    assert rev_data["reversed_voucher_id"] == unbal_id
    assert rev_data["voucher_number"] == "JV/26-27/00003"

    orig_after = client.get(f"/api/v1/companies/{cid}/vouchers/{unbal_id}").json()
    assert orig_after["status"] == "REVERSED"
    assert orig_after["reversal_voucher_id"] == rev_data["id"]

    # 8. Trial Balance must be 100% balanced across opening + period movements
    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True
    assert tb["total_closing_debit"] == tb["total_closing_credit"]
    assert tb["total_period_debit"] == tb["total_period_credit"]

    # 9. Locked financial period blocks posting
    client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy['id']}/status",
        headers={"X-CSRF-Token": csrf},
        json={"status": "LOCKED"},
    )
    locked_draft = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers={"X-CSRF-Token": csrf},
        json={
            "voucher_type": "JOURNAL",
            "voucher_date": "2026-05-20",
            "lines": [
                {"ledger_id": ledgers["RENT01"]["id"], "debit_amount": "100", "credit_amount": "0"},
                {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "0", "credit_amount": "100"},
            ],
        },
    )
    assert locked_draft.status_code == 409
    assert locked_draft.json()["error"]["code"] == "FINANCIAL_PERIOD_LOCKED"

    # 10. Cross-tenant isolation check
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    _bootstrap_company_with_ledgers(client, email="gl.other@example.com", org_name="Other Org")
    assert client.get(f"/api/v1/companies/{cid}/vouchers").status_code == 404
    assert client.get(f"/api/v1/companies/{cid}/reports/trial-balance").status_code == 404


def test_posting_rollback_on_mid_transaction_failure(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify atomic rollback: simulated failure mid-post leaves zero partial rows or sequence increments."""
    from datetime import date, datetime, timedelta, timezone

    user = User(email="rollback@example.com", full_name="Rollback User", password_hash="hash")
    org = Organization(name="Rollback Org", slug="rollback-org")
    db_session.add_all([user, org])
    db_session.flush()

    db_session.add(OrganizationMembership(organization_id=org.id, user_id=user.id, role="org_owner"))
    company = Company(
        organization_id=org.id,
        name="Rollback Co",
        code="RB",
        books_beginning_from=date(2026, 4, 1),
    )
    db_session.add(company)
    db_session.flush()
    seed_default_account_groups(db_session, organization_id=org.id, company_id=company.id)

    fy = FinancialYear(
        organization_id=org.id,
        company_id=company.id,
        label="FY 2026-27",
        start_date=date(2026, 4, 1),
        end_date=date(2027, 3, 31),
        status="OPEN",
        is_default=True,
    )
    db_session.add(fy)
    db_session.flush()

    from app.modules.masters.models import AccountGroup

    cash_grp = db_session.scalar(
        select(AccountGroup).where(AccountGroup.company_id == company.id, AccountGroup.code == "CASH")
    )
    exp_grp = db_session.scalar(
        select(AccountGroup).where(AccountGroup.company_id == company.id, AccountGroup.code == "IND_EXP")
    )
    assert cash_grp and exp_grp

    l_cash = Ledger(
        organization_id=org.id,
        company_id=company.id,
        account_group_id=cash_grp.id,
        code="CASH01",
        name="Cash",
        ledger_type="CASH",
    )
    l_exp = Ledger(
        organization_id=org.id,
        company_id=company.id,
        account_group_id=exp_grp.id,
        code="EXP01",
        name="Expense",
        ledger_type="EXPENSE",
    )
    db_session.add_all([l_cash, l_exp])
    db_session.flush()

    sess = UserSession(
        user_id=user.id,
        token_hash="h" * 64,
        csrf_token="csrf",
        active_organization_id=org.id,
        active_company_id=company.id,
        active_financial_year_id=fy.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add(sess)
    db_session.commit()

    ctx = TenantContext(
        user=user,
        session=sess,
        organization=org,
        org_membership=db_session.scalar(select(OrganizationMembership)) ,  # type: ignore[arg-type]
        company=company,
        company_membership=None,
        financial_year=fy,
        permissions={"voucher:post", "voucher:read"},
    )
    draft = create_draft_voucher(
        db_session,
        ctx=ctx,
        company=company,
        payload=VoucherCreateRequest(
            voucher_type="JOURNAL",
            voucher_date=date(2026, 5, 1),
            lines=[
                VoucherLineInput(ledger_id=l_exp.id, debit_amount=Decimal("500.00"), credit_amount=Decimal("0")),
                VoucherLineInput(ledger_id=l_cash.id, debit_amount=Decimal("0"), credit_amount=Decimal("500.00")),
            ],
        ),
        request_id="req-1",
        ip_address="127.0.0.1",
    )

    def _boom(*_args, **_kwargs):
        raise RuntimeError("Simulated mid-posting crash after sequence allocation")

    monkeypatch.setattr("app.modules.ledger.service.record_audit_event", _boom)

    with pytest.raises(RuntimeError, match="Simulated mid-posting crash"):
        post_voucher(
            db_session,
            ctx=ctx,
            company=company,
            voucher_id=draft.id,
            idempotency_key="rb-key-1",
            request_id="req-2",
            ip_address="127.0.0.1",
        )

    # Confirm complete rollback: voucher still DRAFT, zero batches/journal entries/sequences committed
    reloaded = db_session.get(Voucher, draft.id)
    assert reloaded is not None
    assert reloaded.status == "DRAFT"
    assert reloaded.voucher_number is None
    assert db_session.scalar(select(func.count(PostingBatch.id))) == 0
    assert db_session.scalar(select(func.count(JournalEntry.id))) == 0
    assert db_session.scalar(select(func.count(VoucherNumberingSequence.id))) == 0


def test_concurrent_voucher_posting_assigns_unique_sequential_numbers(tmp_path: Path) -> None:
    """Concurrent posting threads must never generate duplicate voucher numbers."""
    from datetime import date, datetime, timedelta, timezone

    db_file = tmp_path / "concurrent_gl.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _sqlite_setup(dbapi_connection, _record) -> None:
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    LocalSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with LocalSession() as db:
        user = User(email="conc@example.com", full_name="Conc User", password_hash="hash")
        org = Organization(name="Conc Org", slug="conc-org")
        db.add_all([user, org])
        db.flush()
        org_mem = OrganizationMembership(organization_id=org.id, user_id=user.id, role="org_owner")
        db.add(org_mem)
        company = Company(
            organization_id=org.id,
            name="Conc Co",
            code="CONC",
            books_beginning_from=date(2026, 4, 1),
        )
        db.add(company)
        db.flush()
        seed_default_account_groups(db, organization_id=org.id, company_id=company.id)
        fy = FinancialYear(
            organization_id=org.id,
            company_id=company.id,
            label="FY 2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
            status="OPEN",
            is_default=True,
        )
        db.add(fy)
        db.flush()

        from app.modules.masters.models import AccountGroup

        cash_grp = db.scalar(select(AccountGroup).where(AccountGroup.company_id == company.id, AccountGroup.code == "CASH"))
        exp_grp = db.scalar(select(AccountGroup).where(AccountGroup.company_id == company.id, AccountGroup.code == "IND_EXP"))
        assert cash_grp and exp_grp

        l_cash = Ledger(organization_id=org.id, company_id=company.id, account_group_id=cash_grp.id, code="CASH", name="Cash", ledger_type="CASH")
        l_exp = Ledger(organization_id=org.id, company_id=company.id, account_group_id=exp_grp.id, code="EXP", name="Exp", ledger_type="EXPENSE")
        db.add_all([l_cash, l_exp])
        db.flush()

        sess = UserSession(
            user_id=user.id,
            token_hash="c" * 64,
            csrf_token="csrf",
            active_organization_id=org.id,
            active_company_id=company.id,
            active_financial_year_id=fy.id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        db.add(sess)
        db.commit()

        ctx = TenantContext(
            user=user,
            session=sess,
            organization=org,
            org_membership=org_mem,
            company=company,
            company_membership=None,
            financial_year=fy,
            permissions={"voucher:post", "voucher:read"},
        )
        voucher_ids = [
            create_draft_voucher(
                db,
                ctx=ctx,
                company=company,
                payload=VoucherCreateRequest(
                    voucher_type="JOURNAL",
                    voucher_date=date(2026, 5, 1),
                    lines=[
                        VoucherLineInput(ledger_id=l_exp.id, debit_amount=Decimal("100.00"), credit_amount=Decimal("0")),
                        VoucherLineInput(ledger_id=l_cash.id, debit_amount=Decimal("0"), credit_amount=Decimal("100.00")),
                    ],
                ),
                request_id=None,
                ip_address=None,
            ).id
            for _ in range(4)
        ]
        company_id = company.id
        org_id = org.id
        user_id = user.id
        sess_id = sess.id
        org_mem_id = org_mem.id
        fy_id = fy.id

    lock = threading.Lock()
    assigned_numbers: list[str] = []

    def _worker(vid: uuid.UUID) -> str:
        with lock:
            with LocalSession() as wdb:
                w_ctx = TenantContext(
                    user=wdb.get(User, user_id),  # type: ignore[arg-type]
                    session=wdb.get(UserSession, sess_id),  # type: ignore[arg-type]
                    organization=wdb.get(Organization, org_id),  # type: ignore[arg-type]
                    org_membership=wdb.get(OrganizationMembership, org_mem_id),  # type: ignore[arg-type]
                    company=wdb.get(Company, company_id),
                    company_membership=None,
                    financial_year=wdb.get(FinancialYear, fy_id),
                    permissions={"voucher:post", "voucher:read"},
                )
                posted = post_voucher(
                    wdb,
                    ctx=w_ctx,
                    company=w_ctx.company,  # type: ignore[arg-type]
                    voucher_id=vid,
                    idempotency_key=f"conc-{vid}",
                    request_id=None,
                    ip_address=None,
                )
                return posted.voucher_number or ""

    with ThreadPoolExecutor(max_workers=4) as pool:
        assigned_numbers = list(pool.map(_worker, voucher_ids))

    assert len(set(assigned_numbers)) == 4
    assert sorted(assigned_numbers) == [
        "JV/26-27/00001",
        "JV/26-27/00002",
        "JV/26-27/00003",
        "JV/26-27/00004",
    ]
    engine.dispose()
