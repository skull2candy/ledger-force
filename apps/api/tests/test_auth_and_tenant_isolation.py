"""Integration tests for auth, CSRF, company switching, FY rules, and tenant isolation."""

from fastapi.testclient import TestClient


def _register(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    password: str,
    organization_name: str,
) -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": password,
            "organization_name": organization_name,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_registration_csrf_company_fy_and_cross_tenant_idor_protection(
    client: TestClient,
) -> None:
    # 1. Tenant A registers and establishes session + CSRF cookie
    ctx_a = _register(
        client,
        email="owner.a@example.com",
        full_name="Aarav Sharma",
        password="StrongPassword!123",
        organization_name="Sharma Advisory LLP",
    )
    assert ctx_a["active_organization"]["name"] == "Sharma Advisory LLP"
    csrf_a = client.cookies.get("lf_csrf")
    assert csrf_a

    # 2. Mutating request without CSRF token must fail with 403
    missing_csrf_resp = client.post(
        "/api/v1/companies",
        json={
            "name": "Sharma Manufacturing Pvt Ltd",
            "code": "SMPL",
            "books_beginning_from": "2026-04-01",
        },
    )
    assert missing_csrf_resp.status_code == 403
    assert missing_csrf_resp.json()["error"]["code"] == "CSRF_INVALID"

    # 3. Create two companies in Tenant A
    c1_resp = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "name": "Sharma Manufacturing Pvt Ltd",
            "code": "smpl",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
            "tax_registration_id": "27AABCS1234F1Z5",
        },
    )
    assert c1_resp.status_code == 201, c1_resp.text
    company_a1 = c1_resp.json()
    assert company_a1["code"] == "SMPL"

    c2_resp = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "name": "Sharma Retail Services",
            "code": "SRS",
            "books_beginning_from": "2026-04-01",
        },
    )
    assert c2_resp.status_code == 201
    company_a2 = c2_resp.json()

    # 4. Create Financial Year for company_a1 and verify overlap rejection
    fy1_resp = client.post(
        f"/api/v1/companies/{company_a1['id']}/financial-years",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "label": "FY 2026-27",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_default": True,
        },
    )
    assert fy1_resp.status_code == 201, fy1_resp.text
    fy1 = fy1_resp.json()
    assert fy1["status"] == "OPEN"

    overlap_resp = client.post(
        f"/api/v1/companies/{company_a1['id']}/financial-years",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "label": "FY Overlap",
            "start_date": "2026-10-01",
            "end_date": "2027-06-30",
        },
    )
    assert overlap_resp.status_code == 409
    assert overlap_resp.json()["error"]["code"] == "FINANCIAL_YEAR_OVERLAP"

    # 5. Switch active company back to company_a1 and verify context persists
    switch_resp = client.post(
        "/api/v1/context/switch",
        headers={"X-CSRF-Token": csrf_a},
        json={"company_id": company_a1["id"], "financial_year_id": fy1["id"]},
    )
    assert switch_resp.status_code == 200
    assert switch_resp.json()["active_company"]["id"] == company_a1["id"]
    assert switch_resp.json()["active_financial_year"]["id"] == fy1["id"]
    assert company_a2["id"] != company_a1["id"]

    # 6. Close FY and verify silent reopening is blocked
    close_resp = client.post(
        f"/api/v1/companies/{company_a1['id']}/financial-years/{fy1['id']}/status",
        headers={"X-CSRF-Token": csrf_a},
        json={"status": "CLOSED"},
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "CLOSED"

    reopen_resp = client.post(
        f"/api/v1/companies/{company_a1['id']}/financial-years/{fy1['id']}/status",
        headers={"X-CSRF-Token": csrf_a},
        json={"status": "OPEN"},
    )
    assert reopen_resp.status_code == 409

    # 7. Audit logs contain Tenant A events
    audit_resp = client.get("/api/v1/audit-logs")
    assert audit_resp.status_code == 200
    actions = {item["action"] for item in audit_resp.json()}
    assert "company.created" in actions
    assert "financial_year.created" in actions
    assert "financial_year.status_changed" in actions

    # 8. Logout Tenant A and register Tenant B to verify strict cross-tenant IDOR isolation
    logout_resp = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_a})
    assert logout_resp.status_code == 200

    _register(
        client,
        email="owner.b@example.com",
        full_name="Meera Nair",
        password="AnotherStrongPass!456",
        organization_name="Nair Logistics Group",
    )
    csrf_b = client.cookies.get("lf_csrf")
    assert csrf_b

    # Tenant B must NOT see or access Tenant A's company or financial years
    idor_company_resp = client.get(f"/api/v1/companies/{company_a1['id']}")
    assert idor_company_resp.status_code == 404

    idor_fy_resp = client.post(
        f"/api/v1/companies/{company_a1['id']}/financial-years",
        headers={"X-CSRF-Token": csrf_b},
        json={
            "label": "FY Malicious",
            "start_date": "2028-04-01",
            "end_date": "2029-03-31",
        },
    )
    assert idor_fy_resp.status_code == 404

    idor_switch_resp = client.post(
        "/api/v1/context/switch",
        headers={"X-CSRF-Token": csrf_b},
        json={"organization_id": ctx_a["active_organization"]["id"]},
    )
    assert idor_switch_resp.status_code == 403
