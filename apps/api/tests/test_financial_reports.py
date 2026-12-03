"""Automated reconciliation tests verifying accounting identities across all financial reports."""

from decimal import Decimal
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook


def _post_voucher(
    client: TestClient,
    *,
    company_id: str,
    csrf: str,
    voucher_type: str,
    voucher_date: str,
    lines: list[dict],
    branch_id: str | None = None,
    financial_year_id: str | None = None,
    narration: str = "Test entry",
) -> dict:
    draft = client.post(
        f"/api/v1/companies/{company_id}/vouchers",
        headers={"X-CSRF-Token": csrf},
        json={
            "branch_id": branch_id,
            "financial_year_id": financial_year_id,
            "voucher_type": voucher_type,
            "voucher_date": voucher_date,
            "narration": narration,
            "lines": lines,
        },
    )
    assert draft.status_code == 201, draft.text
    posted = client.post(
        f"/api/v1/companies/{company_id}/vouchers/{draft.json()['id']}/post",
        headers={"X-CSRF-Token": csrf},
    )
    assert posted.status_code == 200, posted.text
    return posted.json()


def test_full_financial_reporting_reconciliation_and_identities(client: TestClient) -> None:
    # 1. Register org, create company, branches, FY 2026-27 & FY 2027-28
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "reports.ca@example.com",
            "full_name": "Priya Menon FCA",
            "password": "StrongPassword!123",
            "organization_name": "Menon Advisory",
        },
    )
    assert reg.status_code == 201
    csrf = client.cookies.get("lf_csrf")
    assert csrf

    company = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Menon Precision Industries",
            "code": "MPI",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
        },
    ).json()
    cid = company["id"]

    branch_ho = client.post(
        f"/api/v1/companies/{cid}/branches",
        headers={"X-CSRF-Token": csrf},
        json={"code": "MUM_HO", "name": "Mumbai Head Office", "is_head_office": True},
    ).json()
    branch_blr = client.post(
        f"/api/v1/companies/{cid}/branches",
        headers={"X-CSRF-Token": csrf},
        json={"code": "BLR_BR", "name": "Bengaluru Branch"},
    ).json()

    fy1 = client.post(
        f"/api/v1/companies/{cid}/financial-years",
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
        for g in client.get(f"/api/v1/companies/{cid}/account-groups").json()
    }

    # Cost category & centre
    cat = client.post(
        f"/api/v1/companies/{cid}/cost-categories",
        headers={"X-CSRF-Token": csrf},
        json={"code": "DEPT", "name": "Departments"},
    ).json()
    cc_mfg = client.post(
        f"/api/v1/companies/{cid}/cost-centres",
        headers={"X-CSRF-Token": csrf},
        json={"category_id": cat["id"], "code": "MFG", "name": "Manufacturing"},
    ).json()

    # Ledgers with balanced opening balances: Bank Dr 100,000 + Cash Dr 20,000 = Capital Cr 120,000
    ledger_specs = [
        ("CASH01", "Petty Cash", "CASH", "CASH", "20000.0000", "DEBIT", False),
        ("BANK01", "HDFC Bank", "BANK", "BANK", "100000.0000", "DEBIT", False),
        ("CAP01", "Share Capital", "CAPITAL", "EQUITY", "120000.0000", "CREDIT", False),
        ("MACH01", "Plant & Machinery", "FIX_AST", "ASSET", "0.0000", "DEBIT", False),
        ("LOAN01", "Term Loan", "LT_LIA", "LIABILITY", "0.0000", "CREDIT", False),
        ("CUST01", "Tata Motors Ltd", "DEBTORS", "DEBTOR", "0.0000", "DEBIT", False),
        ("VEND01", "Bharat Steel", "CREDITORS", "CREDITOR", "0.0000", "CREDIT", False),
        ("SALES01", "Domestic Sales", "SALES", "INCOME", "0.0000", "CREDIT", True),
        ("PUR01", "Steel Purchases", "PURCHASE", "EXPENSE", "0.0000", "DEBIT", True),
        ("RENT01", "Factory Rent", "IND_EXP", "EXPENSE", "0.0000", "DEBIT", True),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp, ltype, amt, direction, allow_cc in ledger_specs:
        r = client.post(
            f"/api/v1/companies/{cid}/ledgers",
            headers={"X-CSRF-Token": csrf},
            json={
                "account_group_id": groups[grp]["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "allow_cost_centre": allow_cc,
                "opening_balance": {"amount": amt, "direction": direction},
            },
        )
        assert r.status_code == 201, r.text
        ledgers[code] = r.json()

    # 2. Post realistic multi-type, multi-branch transactions
    # Financing inflow: Term Loan 50,000 into Bank (2026-04-10, Mumbai HO)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="RECEIPT",
        voucher_date="2026-04-10",
        branch_id=branch_ho["id"],
        lines=[
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "50000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["LOAN01"]["id"], "debit_amount": "0", "credit_amount": "50000.00"},
        ],
    )
    # Investing outflow: Buy Machinery 40,000 via Bank (2026-04-15, Mumbai HO)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="PAYMENT",
        voucher_date="2026-04-15",
        branch_id=branch_ho["id"],
        lines=[
            {"ledger_id": ledgers["MACH01"]["id"], "debit_amount": "40000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "40000.00"},
        ],
    )
    # Contra internal transfer: 5,000 Bank -> Cash (2026-04-20)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="CONTRA",
        voucher_date="2026-04-20",
        branch_id=branch_ho["id"],
        lines=[
            {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "5000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0", "credit_amount": "5000.00"},
        ],
    )
    # Credit Purchase 30,000 (2026-05-01, Bengaluru Branch, Manufacturing CC)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="PURCHASE",
        voucher_date="2026-05-01",
        branch_id=branch_blr["id"],
        lines=[
            {"ledger_id": ledgers["PUR01"]["id"], "cost_centre_id": cc_mfg["id"], "debit_amount": "30000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["VEND01"]["id"], "debit_amount": "0", "credit_amount": "30000.00"},
        ],
    )
    # Old Credit Sale 45,000 (2026-05-05) & Newer Credit Sale 20,000 (2026-07-10)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="SALES",
        voucher_date="2026-05-05",
        branch_id=branch_blr["id"],
        lines=[
            {"ledger_id": ledgers["CUST01"]["id"], "debit_amount": "45000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["SALES01"]["id"], "cost_centre_id": cc_mfg["id"], "debit_amount": "0", "credit_amount": "45000.00"},
        ],
    )
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="SALES",
        voucher_date="2026-07-10",
        branch_id=branch_blr["id"],
        lines=[
            {"ledger_id": ledgers["CUST01"]["id"], "debit_amount": "20000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["SALES01"]["id"], "cost_centre_id": cc_mfg["id"], "debit_amount": "0", "credit_amount": "20000.00"},
        ],
    )
    # Partial Customer Receipt 30,000 on 2026-07-15 (FIFO settles 30,000 of the 2026-05-05 invoice -> leaves 15,000 from 2026-05-05 + 20,000 from 2026-07-10)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="RECEIPT",
        voucher_date="2026-07-15",
        branch_id=branch_blr["id"],
        lines=[
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "30000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["CUST01"]["id"], "debit_amount": "0", "credit_amount": "30000.00"},
        ],
    )
    # Rent Expense paid in Cash 8,000 (2026-07-20)
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="PAYMENT",
        voucher_date="2026-07-20",
        branch_id=branch_ho["id"],
        lines=[
            {"ledger_id": ledgers["RENT01"]["id"], "cost_centre_id": cc_mfg["id"], "debit_amount": "8000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "0", "credit_amount": "8000.00"},
        ],
    )

    # 3. Verify Profit & Loss
    pl = client.get(f"/api/v1/companies/{cid}/reports/profit-and-loss").json()
    # Sales = 65,000; Purchases = 30,000 -> Gross Profit = 35,000; Rent = 8,000 -> Net Profit = 27,000
    assert Decimal(pl["total_direct_income"]) == Decimal("65000.0000")
    assert Decimal(pl["total_direct_expense"]) == Decimal("30000.0000")
    assert Decimal(pl["gross_profit"]) == Decimal("35000.0000")
    assert Decimal(pl["net_profit"]) == Decimal("27000.0000")

    # 4. Verify Balance Sheet Accounting Identity: Assets == Equity + Liabilities + Net Profit
    bs = client.get(f"/api/v1/companies/{cid}/reports/balance-sheet").json()
    assert bs["is_reconciled"] is True
    assert Decimal(bs["difference"]) == Decimal("0.0000")
    assert bs["current_period_net_profit"] == pl["net_profit"]
    assert bs["total_assets"] == bs["total_equity_and_liabilities"]
    # Expected Assets: Bank (100k+50k-40k-5k+30k=135k) + Cash (20k+5k-8k=17k) + Mach (40k) + Cust (35k) = 227,000
    assert Decimal(bs["total_assets"]) == Decimal("227000.0000")

    # 5. Verify Trial Balance reconciliation & General Ledger statement tie-out
    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True
    assert tb["total_closing_debit"] == tb["total_closing_credit"]

    gl_bank = client.get(
        f"/api/v1/companies/{cid}/reports/general-ledger?ledger_id={ledgers['BANK01']['id']}"
    ).json()
    assert Decimal(gl_bank["opening_balance"]) == Decimal("100000.0000")
    assert Decimal(gl_bank["closing_balance"]) == Decimal("135000.0000")
    assert gl_bank["closing_direction"] == "DEBIT"

    # 6. Verify BOTH Direct and Indirect Cash Flow Statements reconcile to Cash & Equivalents
    # Opening Cash+Bank = 120,000; Closing Cash+Bank = 135,000 + 17,000 = 152,000 -> Net Change = +32,000
    cf_ind = client.get(f"/api/v1/companies/{cid}/reports/cash-flow?method=INDIRECT").json()
    cf_dir = client.get(f"/api/v1/companies/{cid}/reports/cash-flow?method=DIRECT").json()

    for cf in (cf_ind, cf_dir):
        assert cf["is_reconciled"] is True
        assert Decimal(cf["opening_cash_and_equivalents"]) == Decimal("120000.0000")
        assert Decimal(cf["closing_cash_and_equivalents"]) == Decimal("152000.0000")
        assert Decimal(cf["net_change_in_cash"]) == Decimal("32000.0000")
        assert Decimal(cf["net_investing"]) == Decimal("-40000.0000")
        assert Decimal(cf["net_financing"]) == Decimal("50000.0000")
        assert Decimal(cf["net_operating"]) == Decimal("22000.0000")

    # 7. Verify Fund Flow Statement reconciles to Schedule of Changes in Working Capital
    ff = client.get(f"/api/v1/companies/{cid}/reports/fund-flow").json()
    assert ff["is_reconciled"] is True
    assert ff["net_fund_flow"] == ff["net_working_capital_change"]

    # 8. Verify FIFO Receivables Ageing Analysis as of 2026-07-31:
    # 15,000 from 2026-05-05 (87 days -> 61-90d) + 20,000 from 2026-07-10 (21 days -> 0-30d)
    ageing = client.get(
        f"/api/v1/companies/{cid}/reports/ageing?party_type=RECEIVABLE&as_of_date=2026-07-31"
    ).json()
    assert Decimal(ageing["total_outstanding"]) == Decimal("35000.0000")
    assert Decimal(ageing["total_0_30"]) == Decimal("20000.0000")
    assert Decimal(ageing["total_61_90"]) == Decimal("15000.0000")

    # 9. Verify Day Book, Group Summary, Cost Centre Report, and Branch Filtering
    day_all = client.get(f"/api/v1/companies/{cid}/reports/day-book").json()
    day_blr = client.get(
        f"/api/v1/companies/{cid}/reports/day-book?branch_id={branch_blr['id']}"
    ).json()
    assert len(day_all) == 8
    assert len(day_blr) == 4

    grp_sum = client.get(f"/api/v1/companies/{cid}/reports/group-summary").json()
    assert grp_sum["total_closing_debit"] == grp_sum["total_closing_credit"]

    cc_rep = client.get(f"/api/v1/companies/{cid}/reports/cost-centres").json()
    assert len(cc_rep["rows"]) == 1
    assert cc_rep["rows"][0]["cost_centre_code"] == "MFG"

    # 10. Configurable Mapping Override Test (reassign RENT01 to COST_OF_GOODS_OR_DIRECT_EXPENSE)
    map_resp = client.put(
        f"/api/v1/companies/{cid}/reports/mappings",
        headers={"X-CSRF-Token": csrf},
        json={
            "ledger_id": ledgers["RENT01"]["id"],
            "statement_section": "COST_OF_GOODS_OR_DIRECT_EXPENSE",
            "cash_flow_activity": "OPERATING",
            "is_working_capital": False,
        },
    )
    assert map_resp.status_code == 200
    pl_after_remap = client.get(f"/api/v1/companies/{cid}/reports/profit-and-loss").json()
    assert Decimal(pl_after_remap["total_direct_expense"]) == Decimal("38000.0000")
    assert Decimal(pl_after_remap["gross_profit"]) == Decimal("27000.0000")

    # 11. Comparative FY Period Test
    fy2 = client.post(
        f"/api/v1/companies/{cid}/financial-years",
        headers={"X-CSRF-Token": csrf},
        json={
            "label": "FY 2027-28",
            "start_date": "2027-04-01",
            "end_date": "2028-03-31",
            "is_default": False,
        },
    ).json()
    _post_voucher(
        client,
        company_id=cid,
        csrf=csrf,
        voucher_type="SALES",
        voucher_date="2027-04-15",
        financial_year_id=fy2["id"],
        lines=[
            {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "12000.00", "credit_amount": "0"},
            {"ledger_id": ledgers["SALES01"]["id"], "debit_amount": "0", "credit_amount": "12000.00"},
        ],
    )
    pl_comp = client.get(
        f"/api/v1/companies/{cid}/reports/profit-and-loss?financial_year_id={fy2['id']}&comparative_fy_id={fy1['id']}"
    ).json()
    assert Decimal(pl_comp["net_profit"]) == Decimal("12000.0000")
    assert Decimal(pl_comp["comparative_net_profit"]) == Decimal("27000.0000")

    # 12. Excel (.xlsx) & PDF Export Verification
    xlsx_resp = client.get(f"/api/v1/companies/{cid}/reports/balance-sheet/export?format=xlsx")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"

    comparison = client.get(
        f"/api/v1/companies/{cid}/reports/profit-and-loss/export",
        params={"financial_year_id": fy2["id"], "comparative_fy_id": fy1["id"]},
    )
    assert comparison.status_code == 200, comparison.text
    with BytesIO(comparison.content) as contents:
        workbook = load_workbook(contents)
        assert workbook.active is not None
        assert workbook.active["E4"].value == "Comparative"
        assert [cell.value for cell in workbook.active[workbook.active.max_row]][-2:] == [12000, 27000]
        workbook.close()

    pdf_resp = client.get(f"/api/v1/companies/{cid}/reports/trial-balance/export?format=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content[:4] == b"%PDF"

    # Review and export the full year, then verify the guarded and retriable close.
    year_report = f"/api/v1/companies/{cid}/reports/year-end"
    year_params = {"financial_year_id": fy2["id"]}
    headers = {"X-CSRF-Token": csrf}
    review = client.get(year_report, params=year_params)
    assert review.status_code == 200, review.text
    assert review.json()["is_ready"] is True
    assert review.json()["imported_bank_lines"] == 0

    pack = client.get(f"{year_report}/export", params=year_params)
    assert pack.status_code == 200, pack.text
    with BytesIO(pack.content) as contents:
        workbook = load_workbook(contents)
        assert workbook.sheetnames == ["Year-end review", "Balance Sheet", "Profit and Loss",
                                      "Trial Balance", "Cash Flow"]
        workbook.close()

    assert client.post(f"{year_report}/close", headers=headers, params=year_params).status_code == 409
    pending = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers=headers,
        json={
            "financial_year_id": fy2["id"],
            "voucher_type": "JOURNAL",
            "voucher_date": "2027-04-16",
            "lines": [
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "10"},
                {"ledger_id": ledgers["SALES01"]["id"], "credit_amount": "10"},
            ],
        },
    )
    assert pending.status_code == 201, pending.text
    locked = client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy2['id']}/status",
        headers=headers,
        json={"status": "LOCKED"},
    )
    assert locked.status_code == 200, locked.text
    assert client.get(year_report, params=year_params).json()["unposted_vouchers"] == 1
    assert client.post(f"{year_report}/close", headers=headers, params=year_params).status_code == 409
    reopened = client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy2['id']}/reopen",
        headers=headers,
        json={"reason": "Post the remaining journal before year-end"},
    )
    assert reopened.status_code == 200, reopened.text
    posted = client.post(f"/api/v1/companies/{cid}/vouchers/{pending.json()['id']}/post", headers=headers)
    assert posted.status_code == 200, posted.text
    assert client.post(
        f"/api/v1/companies/{cid}/financial-years/{fy2['id']}/status", headers=headers,
        json={"status": "LOCKED"},
    ).status_code == 200
    for _ in range(2):
        closed = client.post(f"{year_report}/close", headers=headers, params=year_params)
        assert closed.status_code == 200, closed.text
        assert closed.json()["status"] == "CLOSED"

    # Cross-tenant isolation on all report endpoints
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "other.reports@example.com",
            "full_name": "Other User",
            "password": "StrongPassword!123",
            "organization_name": "Other Org",
        },
    )
    assert client.get(f"/api/v1/companies/{cid}/reports/balance-sheet").status_code == 404
    assert client.get(f"/api/v1/companies/{cid}/reports/cash-flow").status_code == 404
    assert client.get(f"/api/v1/companies/{cid}/reports/mappings").status_code == 404
    assert client.get(year_report, params=year_params).status_code == 404
