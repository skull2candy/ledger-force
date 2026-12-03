"""Tests for configurable Indian TDS/TCS, Thresholds, Exceptions, Challans, Returns & GL Reconciliation."""

from decimal import Decimal

from fastapi.testclient import TestClient


def _setup_company_for_tds(client: TestClient) -> tuple[str, str, str, dict[str, dict]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "tax.head@example.com",
            "full_name": "Ananya Iyer",
            "password": "StrongPassword!123",
            "organization_name": "Iyer Advisory Pvt Ltd",
        },
    )
    assert reg.status_code == 201
    csrf = client.cookies.get("lf_csrf")
    assert csrf
    hdr = {"X-CSRF-Token": csrf}

    company = client.post(
        "/api/v1/companies",
        headers=hdr,
        json={
            "name": "Iyer Infrastructure Ltd",
            "code": "IIL",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
            "pan": "AAACI1234F",
            "state_code": "27",
        },
    ).json()
    cid = company["id"]

    fy = client.post(
        f"/api/v1/companies/{cid}/financial-years",
        headers=hdr,
        json={
            "label": "FY 2026-27",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_default": True,
        },
    ).json()

    groups = {g["code"]: g for g in client.get(f"/api/v1/companies/{cid}/account-groups").json()}
    ledger_specs = [
        ("TDS_PAY", "TDS Payable", "TAX_LIA", "TAX", "TDS"),
        ("TCS_PAY", "TCS Payable", "TAX_LIA", "TAX", "TCS"),
        ("TDS_INT", "TDS Interest & Late Fee", "IND_EXP", "EXPENSE", None),
        ("EXP_CON", "Contractor Expenses", "DIR_EXP", "EXPENSE", None),
        ("VEND_STD", "Standard Contractor", "CREDITORS", "CREDITOR", None),
        ("VEND_CERT", "Certified Vendor", "CREDITORS", "CREDITOR", None),
        ("VEND_NOPAN", "Unverified Vendor", "CREDITORS", "CREDITOR", None),
        ("CUST_TCS", "Large Steel Buyer", "DEBTORS", "DEBTOR", None),
        ("BANK01", "SBI Current Account", "BANK", "BANK", None),
        ("CAP01", "Opening Share Capital", "CAPITAL", "EQUITY", None),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype, tcat in ledger_specs:
        grp = groups.get(grp_code) or next(iter(groups.values()))
        res = client.post(
            f"/api/v1/companies/{cid}/ledgers",
            headers=hdr,
            json={
                "account_group_id": grp["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "tax_category": tcat,
                "opening_balance": {
                    "amount": "500000.00",
                    "direction": "DEBIT" if code == "BANK01" else "CREDIT",
                } if code in ("BANK01", "CAP01") else None,
            },
        )
        assert res.status_code == 201, res.text
        ledgers[code] = res.json()

    return cid, csrf, fy["id"], ledgers


def test_tds_tcs_thresholds_exceptions_challans_returns_and_reconciliation(
    client: TestClient,
) -> None:
    cid, csrf, fy_id, ledgers = _setup_company_for_tds(client)
    hdr = {"X-CSRF-Token": csrf}

    # 1. Deductor Profile & TAN validation
    bad_tan = client.put(
        f"/api/v1/companies/{cid}/tds/settings",
        headers=hdr,
        json={"tan": "INVALIDTAN"},
    )
    assert bad_tan.status_code == 422

    tds_set = client.put(
        f"/api/v1/companies/{cid}/tds/settings",
        headers=hdr,
        json={
            "tan": "MUMT12345E",
            "pan": "AAACI1234F",
            "deductor_category": "COMPANY",
            "responsible_person_name": "Ananya Iyer",
            "responsible_person_pan": "ABCPK1234L",
            "default_tds_payable_ledger_id": ledgers["TDS_PAY"]["id"],
            "default_tcs_payable_ledger_id": ledgers["TCS_PAY"]["id"],
            "default_interest_late_fee_ledger_id": ledgers["TDS_INT"]["id"],
            "verification_status": "VERIFIED_BY_PRACTITIONER",
            "verified_by_note": "Configured & reviewed against Finance Act notifications",
        },
    )
    assert tds_set.status_code == 200, tds_set.text
    assert tds_set.json()["tan"] == "MUMT12345E"

    # 2. Deductee & Collectee Masters
    p_std = client.post(
        f"/api/v1/companies/{cid}/tds/parties",
        headers=hdr,
        json={
            "ledger_id": ledgers["VEND_STD"]["id"],
            "party_role": "DEDUCTEE",
            "code": "VSTD",
            "legal_name": "Apex Contractors Pvt Ltd",
            "deductee_type": "COMPANY",
            "pan": "AAACA1111B",
        },
    ).json()
    assert p_std["pan_status"] == "VALID_FORMAT"

    p_cert = client.post(
        f"/api/v1/companies/{cid}/tds/parties",
        headers=hdr,
        json={
            "ledger_id": ledgers["VEND_CERT"]["id"],
            "party_role": "DEDUCTEE",
            "code": "VCERT",
            "legal_name": "Zenith Infra LLP",
            "deductee_type": "PARTNERSHIP_LLP",
            "pan": "AABFZ2222C",
            "lower_deduction_cert_no": "CERT-197-001",
            "lower_deduction_rate": "0.5000",
            "lower_cert_valid_from": "2026-04-01",
            "lower_cert_valid_to": "2027-03-31",
            "lower_cert_limit": "500000.00",
        },
    ).json()

    p_nopan = client.post(
        f"/api/v1/companies/{cid}/tds/parties",
        headers=hdr,
        json={
            "ledger_id": ledgers["VEND_NOPAN"]["id"],
            "party_role": "DEDUCTEE",
            "code": "VNOPAN",
            "legal_name": "Unregistered Labour Supply",
            "deductee_type": "INDIVIDUAL_HUF",
        },
    ).json()
    assert p_nopan["pan_status"] == "NO_PAN_OR_INVALID"

    p_tcs = client.post(
        f"/api/v1/companies/{cid}/tds/parties",
        headers=hdr,
        json={
            "ledger_id": ledgers["CUST_TCS"]["id"],
            "party_role": "COLLECTEE",
            "code": "CTCS",
            "legal_name": "Metro Builders Ltd",
            "deductee_type": "COMPANY",
            "pan": "AAACM3333D",
        },
    ).json()

    # 3. Versioned Effective-Dated Statutory Rules
    rule_con = client.post(
        f"/api/v1/companies/{cid}/tds/section-rules",
        headers=hdr,
        json={
            "tax_type": "TDS",
            "section_code": "194C-USER",
            "version": 1,
            "return_form_type": "26Q",
            "deductee_type": "ALL",
            "nature_of_payment": "Contractual Work (User Configured)",
            "base_rate_percent": "2.0000",
            "higher_rate_no_pan_percent": "20.0000",
            "single_txn_threshold": "30000.00",
            "cumulative_fy_threshold": "100000.00",
            "threshold_mode": "SINGLE_OR_CUMULATIVE_WHOLE",
            "effective_from": "2026-04-01",
            "effective_to": "2027-03-31",
            "official_reference": "CBDT Circular Ref (User Verified)",
            "verification_status": "VERIFIED",
        },
    ).json()

    rule_tcs = client.post(
        f"/api/v1/companies/{cid}/tds/section-rules",
        headers=hdr,
        json={
            "tax_type": "TCS",
            "section_code": "206C-USER",
            "version": 1,
            "return_form_type": "27EQ",
            "deductee_type": "ALL",
            "nature_of_payment": "Collection on Sale Over Threshold",
            "base_rate_percent": "0.1000",
            "cumulative_fy_threshold": "5000000.00",
            "threshold_mode": "CUMULATIVE_EXCESS_ONLY",
            "effective_from": "2026-04-01",
            "verification_status": "PENDING_VERIFICATION",
        },
    ).json()

    # 4. Calculation Preview + Threshold Crossing + Lower Cert + No-PAN Higher Rate
    # 4a. Below Threshold (20,000 < 30,000 single & <= 100,000 cumulative) -> 0 tax
    t1 = client.post(
        f"/api/v1/companies/{cid}/tds/transactions",
        headers=hdr,
        json={
            "party_id": p_std["id"],
            "section_rule_id": rule_con["id"],
            "txn_date": "2026-04-05",
            "gross_amount": "20000.00",
            "posting_mode": "DEDUCT_WITH_EXPENSE",
            "expense_or_income_ledger_id": ledgers["EXP_CON"]["id"],
            "reference_number": "BILL-01",
        },
    ).json()
    assert Decimal(t1["total_tax"]) == Decimal("0.0000")
    assert t1["applied_exception_type"] == "BELOW_THRESHOLD"

    # 4b. Second bill 90,000 crosses cumulative 100,000 (20k + 90k = 110k) -> taxes whole 110,000 @ 2% = 2,200
    t2 = client.post(
        f"/api/v1/companies/{cid}/tds/transactions",
        headers=hdr,
        json={
            "party_id": p_std["id"],
            "section_rule_id": rule_con["id"],
            "txn_date": "2026-04-12",
            "gross_amount": "90000.00",
            "posting_mode": "DEDUCT_WITH_EXPENSE",
            "expense_or_income_ledger_id": ledgers["EXP_CON"]["id"],
            "reference_number": "BILL-02",
        },
    ).json()
    assert Decimal(t2["taxable_base_amount"]) == Decimal("110000.0000")
    assert Decimal(t2["total_tax"]) == Decimal("2200.0000")
    assert Decimal(t2["net_party_amount"]) == Decimal("87800.0000")

    # 4c. Lower Deduction Certificate (50,000 @ 0.5% = 250)
    t3 = client.post(
        f"/api/v1/companies/{cid}/tds/transactions",
        headers=hdr,
        json={
            "party_id": p_cert["id"],
            "section_rule_id": rule_con["id"],
            "txn_date": "2026-04-15",
            "gross_amount": "50000.00",
            "posting_mode": "RECLASSIFY_FROM_PARTY",
            "reference_number": "BILL-03",
        },
    ).json()
    assert t3["applied_exception_type"] == "LOWER_OR_NIL_CERT"
    assert Decimal(t3["total_tax"]) == Decimal("250.0000")

    # 4d. No-PAN Higher Rate (40,000 @ 20% = 8,000)
    t4 = client.post(
        f"/api/v1/companies/{cid}/tds/transactions",
        headers=hdr,
        json={
            "party_id": p_nopan["id"],
            "section_rule_id": rule_con["id"],
            "txn_date": "2026-04-18",
            "gross_amount": "40000.00",
            "posting_mode": "RECLASSIFY_FROM_PARTY",
            "reference_number": "BILL-04",
        },
    ).json()
    assert t4["applied_exception_type"] == "NO_PAN_HIGHER_RATE"
    assert Decimal(t4["total_tax"]) == Decimal("8000.0000")

    # 4e. TCS Collection over Cumulative Threshold (55,00,000 -> excess 5,00,000 @ 0.1% = 500)
    tcs1 = client.post(
        f"/api/v1/companies/{cid}/tds/transactions",
        headers=hdr,
        json={
            "party_id": p_tcs["id"],
            "section_rule_id": rule_tcs["id"],
            "txn_date": "2026-04-20",
            "gross_amount": "5500000.00",
            "posting_mode": "RECLASSIFY_FROM_PARTY",
        },
    ).json()
    assert Decimal(tcs1["taxable_base_amount"]) == Decimal("500000.0000")
    assert Decimal(tcs1["total_tax"]) == Decimal("500.0000")

    # 5. Challan Deposit Payment (t2=2200 + t3=250 + interest=50 -> Bank Payment 2,500)
    chln = client.post(
        f"/api/v1/companies/{cid}/tds/challans",
        headers=hdr,
        json={
            "tax_type": "TDS",
            "section_code": "194C-USER",
            "bsr_code": "0210456",
            "challan_serial_no": "00912",
            "deposit_date": "2026-05-05",
            "bank_ledger_id": ledgers["BANK01"]["id"],
            "interest_amount": "50.00",
            "allocations": [
                {"tds_transaction_id": t2["id"], "allocated_amount": "2200.00"},
                {"tds_transaction_id": t3["id"], "allocated_amount": "250.00"},
            ],
            "pay_immediately": True,
        },
    )
    assert chln.status_code == 201, chln.text
    assert chln.json()["status"] == "PAID"
    assert Decimal(chln.json()["total_amount"]) == Decimal("2500.0000")

    # Cannot reverse a transaction already allocated to a paid challan
    bad_rev = client.post(
        f"/api/v1/companies/{cid}/tds/transactions/{t2['id']}/reverse",
        headers=hdr,
        json={"reason": "Should fail"},
    )
    assert bad_rev.status_code == 409

    # 6. Return Data (26Q & 27EQ), Exceptions & Live GL Liability Reconciliation
    ret_26q = client.get(
        f"/api/v1/companies/{cid}/tds/returns?financial_year_id={fy_id}&quarter=Q1&form_type=26Q"
    ).json()
    assert ret_26q["gl_reconciled"] is True, ret_26q
    assert ret_26q["gl_difference"] == "0.0000"
    assert Decimal(ret_26q["pending_deposit_amount"]) == Decimal("8000.0000")

    cert_map = {r["deduction_number"]: r["certificate_ready"] for r in ret_26q["deductee_rows"]}
    assert cert_map[t2["deduction_number"]] is True
    assert cert_map[t3["deduction_number"]] is True
    assert cert_map[t4["deduction_number"]] is False  # Missing PAN & Unpaid

    exc_codes = {e["exception_code"] for e in ret_26q["exceptions"]}
    assert "PAN_NO_PAN_OR_INVALID" in exc_codes
    assert "UNPAID_CHALLAN_BALANCE" in exc_codes

    ret_27eq = client.get(
        f"/api/v1/companies/{cid}/tds/returns?financial_year_id={fy_id}&quarter=Q1&form_type=27EQ"
    ).json()
    assert ret_27eq["gl_reconciled"] is True
    assert any(e["exception_code"] == "UNVERIFIED_SECTION_RULE" for e in ret_27eq["exceptions"])

    # Reverse unallocated NO_PAN transaction -> GL stays balanced
    rev_t4 = client.post(
        f"/api/v1/companies/{cid}/tds/transactions/{t4['id']}/reverse",
        headers=hdr,
        json={"reason": "Vendor submitted valid PAN retroactively"},
    )
    assert rev_t4.status_code == 200
    assert rev_t4.json()["status"] == "REVERSED"

    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True

    # Cross-tenant isolation check
    client.post("/api/v1/auth/logout", headers=hdr)
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "other.tds@example.com",
            "full_name": "Other User",
            "password": "StrongPassword!123",
            "organization_name": "Other Org",
        },
    )
    assert client.get(f"/api/v1/companies/{cid}/tds/settings").status_code in (403, 404)
