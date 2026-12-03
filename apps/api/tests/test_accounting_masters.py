"""Comprehensive tests for Accounting Masters: groups, ledgers, opening balances, cost centres, import/export, and isolation."""

from fastapi.testclient import TestClient


def _register_and_create_company(
    client: TestClient,
    *,
    email: str,
    org_name: str,
    company_name: str,
    company_code: str,
) -> tuple[str, dict, dict]:
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "CA Test User",
            "password": "StrongPassword!123",
            "organization_name": org_name,
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    csrf = client.cookies.get("lf_csrf")
    assert csrf

    comp_resp = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": company_name,
            "code": company_code,
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
        },
    )
    assert comp_resp.status_code == 201, comp_resp.text
    company = comp_resp.json()

    fy_resp = client.post(
        f"/api/v1/companies/{company['id']}/financial-years",
        headers={"X-CSRF-Token": csrf},
        json={
            "label": "FY 2026-27",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_default": True,
        },
    )
    assert fy_resp.status_code == 201, fy_resp.text
    return csrf, company, fy_resp.json()


def test_account_groups_seeded_and_classification_enforced(client: TestClient) -> None:
    csrf, company, _ = _register_and_create_company(
        client,
        email="groups@example.com",
        org_name="Alpha Accounting Org",
        company_name="Alpha Metals Pvt Ltd",
        company_code="ALPHA",
    )

    groups_resp = client.get(f"/api/v1/companies/{company['id']}/account-groups")
    assert groups_resp.status_code == 200
    groups = groups_resp.json()
    by_code = {g["code"]: g for g in groups}

    for expected_code in ("AST", "LIA", "EQT", "INC", "EXP", "CASH", "BANK", "DEBTORS", "CREDITORS", "TAX_LIA"):
        assert expected_code in by_code

    # Subgroup must inherit parent classification
    bad_sub = client.post(
        f"/api/v1/companies/{company['id']}/account-groups",
        headers={"X-CSRF-Token": csrf},
        json={
            "code": "BAD_SUB",
            "name": "Invalid Subgroup",
            "parent_id": by_code["AST"]["id"],
            "classification": "EXPENSE",
        },
    )
    assert bad_sub.status_code == 422
    assert bad_sub.json()["error"]["code"] == "INVALID_ACCOUNT_CLASSIFICATION"

    # Valid custom subgroup under Indirect Expenses
    good_sub = client.post(
        f"/api/v1/companies/{company['id']}/account-groups",
        headers={"X-CSRF-Token": csrf},
        json={
            "code": "TRAVEL_EXP",
            "name": "Travel & Conveyance",
            "parent_id": by_code["IND_EXP"]["id"],
            "classification": "EXPENSE",
        },
    )
    assert good_sub.status_code == 201, good_sub.text
    assert good_sub.json()["nature"] == "DEBIT"


def test_ledgers_validation_duplicates_and_opening_balance_tieout(client: TestClient) -> None:
    csrf, company, fy1 = _register_and_create_company(
        client,
        email="ledgers@example.com",
        org_name="Beta Holdings",
        company_name="Beta Trading Co",
        company_code="BETA1",
    )
    groups = client.get(f"/api/v1/companies/{company['id']}/account-groups").json()
    by_code = {g["code"]: g for g in groups}

    # Invalid ledger type for INCOME group
    invalid_type = client.post(
        f"/api/v1/companies/{company['id']}/ledgers",
        headers={"X-CSRF-Token": csrf},
        json={
            "account_group_id": by_code["SALES"]["id"],
            "code": "BAD_CASH",
            "name": "Cash Under Sales",
            "ledger_type": "CASH",
        },
    )
    assert invalid_type.status_code == 422
    assert invalid_type.json()["error"]["code"] == "INVALID_LEDGER_TYPE"

    # Negative opening balance rejected by Pydantic
    neg_ob = client.post(
        f"/api/v1/companies/{company['id']}/ledgers",
        headers={"X-CSRF-Token": csrf},
        json={
            "account_group_id": by_code["CASH"]["id"],
            "code": "CASH01",
            "name": "Petty Cash",
            "ledger_type": "CASH",
            "opening_balance": {"amount": "-500.00", "direction": "DEBIT"},
        },
    )
    assert neg_ob.status_code == 422

    # Create balanced opening entries: Cash Dr 25000, Bank Dr 75000, Capital Cr 100000
    for payload in (
        {
            "account_group_id": by_code["CASH"]["id"],
            "code": "CASH01",
            "name": "Petty Cash",
            "ledger_type": "CASH",
            "opening_balance": {"amount": "25000.0000", "direction": "DEBIT"},
        },
        {
            "account_group_id": by_code["BANK"]["id"],
            "code": "HDFC01",
            "name": "HDFC Current Account",
            "ledger_type": "BANK",
            "bank_account_number": "50200012345678",
            "bank_ifsc": "HDFC0000123",
            "bank_name": "HDFC Bank",
            "opening_balance": {"amount": "75000.0000", "direction": "DEBIT"},
        },
        {
            "account_group_id": by_code["CAPITAL"]["id"],
            "code": "CAP01",
            "name": "Proprietor Capital",
            "ledger_type": "EQUITY",
            "opening_balance": {"amount": "100000.0000", "direction": "CREDIT"},
        },
        {
            "account_group_id": by_code["DEBTORS"]["id"],
            "code": "CUST01",
            "name": "Acme Retail Pvt Ltd",
            "ledger_type": "DEBTOR",
            "maintain_bill_by_bill": True,
            "credit_limit": "500000.0000",
            "credit_days": 30,
            "tax_registration_id": "27AABCA1234F1Z5",
        },
        {
            "account_group_id": by_code["CREDITORS"]["id"],
            "code": "VEND01",
            "name": "Zenith Suppliers",
            "ledger_type": "CREDITOR",
            "maintain_bill_by_bill": True,
        },
        {
            "account_group_id": by_code["TAX_LIA"]["id"],
            "code": "CGST_OUT",
            "name": "Output CGST 9%",
            "ledger_type": "TAX",
            "tax_category": "CGST",
            "tax_rate": "9.0000",
        },
        {
            "account_group_id": by_code["IND_EXP"]["id"],
            "code": "RENT01",
            "name": "Office Rent",
            "ledger_type": "EXPENSE",
            "allow_cost_centre": True,
        },
    ):
        resp = client.post(
            f"/api/v1/companies/{company['id']}/ledgers",
            headers={"X-CSRF-Token": csrf},
            json=payload,
        )
        assert resp.status_code == 201, resp.text

    # Duplicate code within same company rejected
    dup_code = client.post(
        f"/api/v1/companies/{company['id']}/ledgers",
        headers={"X-CSRF-Token": csrf},
        json={
            "account_group_id": by_code["CASH"]["id"],
            "code": "cash01",
            "name": "Cash Duplicate",
            "ledger_type": "CASH",
        },
    )
    assert dup_code.status_code == 409
    assert dup_code.json()["error"]["code"] == "DUPLICATE_LEDGER_CODE"

    # Verify paginated listing, filtering, and exact Decimal tie-out
    list_resp = client.get(f"/api/v1/companies/{company['id']}/ledgers?page=1&page_size=5")
    assert list_resp.status_code == 200
    body = list_resp.json()
    assert body["total"] == 7
    assert body["total_pages"] == 2
    assert body["summary"]["total_debit"] == "100000.0000"
    assert body["summary"]["total_credit"] == "100000.0000"
    assert body["summary"]["difference"] == "0.0000"
    assert body["summary"]["is_balanced"] is True

    # Filter by ledger_type=TAX and search
    tax_resp = client.get(
        f"/api/v1/companies/{company['id']}/ledgers?ledger_type=TAX&search=cgst"
    )
    assert tax_resp.status_code == 200
    assert tax_resp.json()["total"] == 1
    cash_ledger = client.get(
        f"/api/v1/companies/{company['id']}/ledgers?search=CASH01"
    ).json()["items"][0]

    # Controlled edit: changing primary classification of ledger with non-zero opening balance blocked
    blocked_edit = client.patch(
        f"/api/v1/companies/{company['id']}/ledgers/{cash_ledger['id']}",
        headers={"X-CSRF-Token": csrf},
        json={
            "account_group_id": by_code["IND_EXP"]["id"],
            "ledger_type": "EXPENSE",
        },
    )
    assert blocked_edit.status_code == 409
    assert blocked_edit.json()["error"]["code"] == "CONTROLLED_EDIT_BLOCKED"

    # Deactivate and archive flow
    deact = client.post(
        f"/api/v1/companies/{company['id']}/ledgers/{cash_ledger['id']}/status",
        headers={"X-CSRF-Token": csrf},
        json={"status": "INACTIVE"},
    )
    assert deact.status_code == 200
    assert deact.json()["status"] == "INACTIVE"
    assert deact.json()["is_active"] is False

    # Same ledger code allowed in a second company of the same organization
    comp2 = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Beta Services LLP",
            "code": "BETA2",
            "books_beginning_from": "2026-04-01",
        },
    ).json()
    comp2_groups = {
        g["code"]: g
        for g in client.get(f"/api/v1/companies/{comp2['id']}/account-groups").json()
    }
    same_code_comp2 = client.post(
        f"/api/v1/companies/{comp2['id']}/ledgers",
        headers={"X-CSRF-Token": csrf},
        json={
            "account_group_id": comp2_groups["CASH"]["id"],
            "code": "CASH01",
            "name": "Petty Cash",
            "ledger_type": "CASH",
        },
    )
    assert same_code_comp2.status_code == 201

    # Opening balance migration to next FY
    client.post(
        "/api/v1/context/switch",
        headers={"X-CSRF-Token": csrf},
        json={"company_id": company["id"], "financial_year_id": fy1["id"]},
    )
    fy2 = client.post(
        f"/api/v1/companies/{company['id']}/financial-years",
        headers={"X-CSRF-Token": csrf},
        json={
            "label": "FY 2027-28",
            "start_date": "2027-04-01",
            "end_date": "2028-03-31",
            "is_default": False,
        },
    ).json()
    mig_resp = client.post(
        f"/api/v1/companies/{company['id']}/financial-years/{fy2['id']}/migrate-opening-balances",
        headers={"X-CSRF-Token": csrf},
        json={"source_financial_year_id": fy1["id"], "overwrite_existing": False},
    )
    assert mig_resp.status_code == 200
    assert mig_resp.json()["migrated_count"] == 3

    fy2_ledgers = client.get(
        f"/api/v1/companies/{company['id']}/ledgers?financial_year_id={fy2['id']}"
    ).json()
    assert fy2_ledgers["summary"]["total_debit"] == "100000.0000"
    assert fy2_ledgers["summary"]["is_balanced"] is True


def test_import_export_cost_centres_and_cross_tenant_isolation(client: TestClient) -> None:
    csrf_a, company_a, _ = _register_and_create_company(
        client,
        email="iso.a@example.com",
        org_name="Org A",
        company_name="Company A",
        company_code="COMPA",
    )

    # Dry-run import catches bad row without inserting valid rows
    bad_csv = (
        "code,name,account_group_code,ledger_type,opening_amount,opening_direction\n"
        "EXP01,Electricity,IND_EXP,EXPENSE,1200.50,DEBIT\n"
        "BAD01,Broken Ledger,UNKNOWN_GRP,CASH,-10,DEBIT\n"
    )
    dry_resp = client.post(
        f"/api/v1/companies/{company_a['id']}/ledgers/import",
        headers={"X-CSRF-Token": csrf_a},
        json={"dry_run": True, "csv_content": bad_csv},
    )
    assert dry_resp.status_code == 200
    assert dry_resp.json()["valid_rows"] == 1
    assert dry_resp.json()["error_rows"] == 1

    # Valid CSV atomic commit + export
    good_csv = (
        "code,name,account_group_code,ledger_type,opening_amount,opening_direction\n"
        "EXP01,Electricity,IND_EXP,EXPENSE,1200.50,DEBIT\n"
        "INC01,Interest Received,IND_INC,INCOME,1200.50,CREDIT\n"
    )
    commit_resp = client.post(
        f"/api/v1/companies/{company_a['id']}/ledgers/import",
        headers={"X-CSRF-Token": csrf_a},
        json={"dry_run": False, "csv_content": good_csv},
    )
    assert commit_resp.status_code == 200, commit_resp.text
    assert commit_resp.json()["imported_count"] == 2

    export_resp = client.get(f"/api/v1/companies/{company_a['id']}/ledgers/export?format=csv")
    assert export_resp.status_code == 200
    assert "EXP01,Electricity" in export_resp.text

    # Cost category & hierarchical cost centre
    cat_resp = client.post(
        f"/api/v1/companies/{company_a['id']}/cost-categories",
        headers={"X-CSRF-Token": csrf_a},
        json={"code": "DEPT", "name": "Departments"},
    )
    assert cat_resp.status_code == 201
    cat = cat_resp.json()

    cc_parent = client.post(
        f"/api/v1/companies/{company_a['id']}/cost-centres",
        headers={"X-CSRF-Token": csrf_a},
        json={"category_id": cat["id"], "code": "OPS", "name": "Operations"},
    ).json()
    cc_child = client.post(
        f"/api/v1/companies/{company_a['id']}/cost-centres",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "category_id": cat["id"],
            "parent_id": cc_parent["id"],
            "code": "OPS_BLR",
            "name": "Bengaluru Hub",
        },
    )
    assert cc_child.status_code == 201

    # Switch to Tenant B and verify Company A masters are completely isolated
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_a})
    csrf_b, _, _ = _register_and_create_company(
        client,
        email="iso.b@example.com",
        org_name="Org B",
        company_name="Company B",
        company_code="COMPB",
    )

    assert client.get(f"/api/v1/companies/{company_a['id']}/account-groups").status_code == 404
    assert client.get(f"/api/v1/companies/{company_a['id']}/ledgers").status_code == 404
    assert client.get(f"/api/v1/companies/{company_a['id']}/cost-centres").status_code == 404
    assert (
        client.post(
            f"/api/v1/companies/{company_a['id']}/cost-categories",
            headers={"X-CSRF-Token": csrf_b},
            json={"code": "HIJACK", "name": "Hijack"},
        ).status_code
        == 404
    )
