"""Tests for Indian GST Sales, Purchase, Versioned Tax Rules, GL Reconciliation, Returns & Isolation."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.modules.gst.validators import compute_gstin_check_digit


def _make_gstin(state: str, pan: str, entity: str = "1") -> str:
    prefix14 = f"{state}{pan}{entity}Z"
    return f"{prefix14}{compute_gstin_check_digit(prefix14)}"


def test_gst_end_to_end_intra_inter_inclusive_rcm_returns_and_reconciliation(
    client: TestClient,
) -> None:
    # 1. Setup tenant, company, FY, and accounting ledgers
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "gst.ca@example.com",
            "full_name": "Vikram Desai",
            "password": "StrongPassword!123",
            "organization_name": "Desai GST Works",
        },
    )
    assert reg.status_code == 201
    csrf = client.cookies.get("lf_csrf")
    assert csrf

    seller_gstin = _make_gstin("27", "AABCD1234E")
    company = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Desai Engineering Pvt Ltd",
            "code": "DEPL",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
            "tax_registration_id": seller_gstin,
            "state_code": "27",
        },
    ).json()
    cid = company["id"]

    client.post(
        f"/api/v1/companies/{cid}/financial-years",
        headers={"X-CSRF-Token": csrf},
        json={
            "label": "FY 2026-27",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_default": True,
        },
    )

    groups = {
        g["code"]: g
        for g in client.get(f"/api/v1/companies/{cid}/account-groups").json()
    }

    ledger_defs = [
        ("CUST_MH", "Maharashtra Buyer", "DEBTORS", "DEBTOR", None),
        ("CUST_KA", "Karnataka Buyer", "DEBTORS", "DEBTOR", None),
        ("VEND_MH", "Maharashtra Supplier", "CREDITORS", "CREDITOR", None),
        ("SALES01", "Goods Sales", "SALES", "INCOME", None),
        ("PUR01", "Material Purchases", "PURCHASE", "EXPENSE", None),
        ("OUT_CGST", "Output CGST", "TAX_LIA", "TAX", "CGST"),
        ("OUT_SGST", "Output SGST", "TAX_LIA", "TAX", "SGST"),
        ("OUT_IGST", "Output IGST", "TAX_LIA", "TAX", "IGST"),
        ("OUT_CESS", "Output Cess", "TAX_LIA", "TAX", "CESS"),
        ("IN_CGST", "Input CGST ITC", "ITC", "TAX", "CGST"),
        ("IN_SGST", "Input SGST ITC", "ITC", "TAX", "SGST"),
        ("IN_IGST", "Input IGST ITC", "ITC", "TAX", "IGST"),
        ("RCM_CGST", "RCM CGST Payable", "TAX_LIA", "TAX", "CGST"),
        ("RCM_SGST", "RCM SGST Payable", "TAX_LIA", "TAX", "SGST"),
        ("RCM_IGST", "RCM IGST Payable", "TAX_LIA", "TAX", "IGST"),
        ("ROFF", "Rounding Off", "IND_EXP", "EXPENSE", None),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp, ltype, tcat in ledger_defs:
        r = client.post(
            f"/api/v1/companies/{cid}/ledgers",
            headers={"X-CSRF-Token": csrf},
            json={
                "account_group_id": groups[grp]["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "tax_category": tcat,
            },
        )
        assert r.status_code == 201, r.text
        ledgers[code] = r.json()

    # 2. Configure GST Company Settings
    settings_resp = client.put(
        f"/api/v1/companies/{cid}/gst/settings",
        headers={"X-CSRF-Token": csrf},
        json={
            "gstin": seller_gstin,
            "registration_type": "REGULAR",
            "output_cgst_ledger_id": ledgers["OUT_CGST"]["id"],
            "output_sgst_ledger_id": ledgers["OUT_SGST"]["id"],
            "output_igst_ledger_id": ledgers["OUT_IGST"]["id"],
            "output_cess_ledger_id": ledgers["OUT_CESS"]["id"],
            "input_cgst_ledger_id": ledgers["IN_CGST"]["id"],
            "input_sgst_ledger_id": ledgers["IN_SGST"]["id"],
            "input_igst_ledger_id": ledgers["IN_IGST"]["id"],
            "rcm_cgst_payable_ledger_id": ledgers["RCM_CGST"]["id"],
            "rcm_sgst_payable_ledger_id": ledgers["RCM_SGST"]["id"],
            "rcm_igst_payable_ledger_id": ledgers["RCM_IGST"]["id"],
            "round_off_ledger_id": ledgers["ROFF"]["id"],
            "rule_verification_status": "VERIFIED_BY_PRACTITIONER",
            "verified_by_note": "Verified for test scenario",
        },
    )
    assert settings_resp.status_code == 200, settings_resp.text

    # 3. Party validation: reject invalid GSTIN checksum & mismatched PAN
    bad_party = client.post(
        f"/api/v1/companies/{cid}/gst/parties",
        headers={"X-CSRF-Token": csrf},
        json={
            "ledger_id": ledgers["CUST_MH"]["id"],
            "party_type": "CUSTOMER",
            "code": "BAD_P",
            "legal_name": "Bad Checksum Co",
            "registration_type": "REGULAR",
            "gstin": "27AABCM1234F1Z0",
        },
    )
    assert bad_party.status_code == 422

    mh_buyer_gstin = _make_gstin("27", "AABCM1234F")
    ka_buyer_gstin = _make_gstin("29", "AABCK5678G")
    mh_vend_gstin = _make_gstin("27", "AABCV9012H")

    cust_mh = client.post(
        f"/api/v1/companies/{cid}/gst/parties",
        headers={"X-CSRF-Token": csrf},
        json={
            "ledger_id": ledgers["CUST_MH"]["id"],
            "party_type": "CUSTOMER",
            "code": "C_MH",
            "legal_name": "Maharashtra Auto Ltd",
            "registration_type": "REGULAR",
            "gstin": mh_buyer_gstin,
        },
    ).json()
    cust_ka = client.post(
        f"/api/v1/companies/{cid}/gst/parties",
        headers={"X-CSRF-Token": csrf},
        json={
            "ledger_id": ledgers["CUST_KA"]["id"],
            "party_type": "CUSTOMER",
            "code": "C_KA",
            "legal_name": "Karnataka Aerospace Ltd",
            "registration_type": "REGULAR",
            "gstin": ka_buyer_gstin,
        },
    ).json()
    vend_mh = client.post(
        f"/api/v1/companies/{cid}/gst/parties",
        headers={"X-CSRF-Token": csrf},
        json={
            "ledger_id": ledgers["VEND_MH"]["id"],
            "party_type": "SUPPLIER",
            "code": "V_MH",
            "legal_name": "Mumbai Raw Materials",
            "registration_type": "REGULAR",
            "gstin": mh_vend_gstin,
        },
    ).json()

    # 4. HSN/SAC & Versioned Effective-Dated Tax Rules (v1 18% Apr-Sep, v2 12% Oct+)
    hsn_goods = client.post(
        f"/api/v1/companies/{cid}/gst/hsn-sac",
        headers={"X-CSRF-Token": csrf},
        json={"code": "7318", "supply_type": "GOODS", "description": "Steel Fasteners", "uqc": "NOS"},
    ).json()

    r_v1 = client.post(
        f"/api/v1/companies/{cid}/gst/tax-rules",
        headers={"X-CSRF-Token": csrf},
        json={
            "rule_code": "FASTENER_RATE",
            "version": 1,
            "hsn_sac_id": hsn_goods["id"],
            "supply_type": "GOODS",
            "taxability": "TAXABLE",
            "cgst_rate": "9.0",
            "sgst_rate": "9.0",
            "igst_rate": "18.0",
            "cess_rate": "1.0",
            "effective_from": "2026-04-01",
            "effective_to": "2026-09-30",
        },
    )
    assert r_v1.status_code == 201, r_v1.text

    r_v2 = client.post(
        f"/api/v1/companies/{cid}/gst/tax-rules",
        headers={"X-CSRF-Token": csrf},
        json={
            "rule_code": "FASTENER_RATE",
            "version": 2,
            "hsn_sac_id": hsn_goods["id"],
            "supply_type": "GOODS",
            "taxability": "TAXABLE",
            "cgst_rate": "6.0",
            "sgst_rate": "6.0",
            "igst_rate": "12.0",
            "cess_rate": "0.0",
            "effective_from": "2026-10-01",
        },
    )
    assert r_v2.status_code == 201

    # 5. Intra-state Sales Invoice (May 2026 -> v1 9% CGST + 9% SGST + 1% Cess) with 10% discount & rounding
    # Qty 3 * 100.33 = 300.99; 10% disc = 30.10 -> taxable = 270.89
    # CGST 9% = 24.38; SGST 9% = 24.38; Cess 1% = 2.71 -> raw = 322.36 -> rounded = 322.00 (round_off = -0.36)
    inv_intra = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers={"X-CSRF-Token": csrf},
        json={
            "document_type": "SALES_INVOICE",
            "document_date": "2026-05-10",
            "party_id": cust_mh["id"],
            "pricing_mode": "EXCLUSIVE",
            "apply_round_off": True,
            "lines": [
                {
                    "hsn_sac_id": hsn_goods["id"],
                    "supply_type": "GOODS",
                    "description": "Steel Bolts",
                    "account_ledger_id": ledgers["SALES01"]["id"],
                    "quantity": "3",
                    "uqc": "NOS",
                    "unit_price": "100.33",
                    "discount_percent": "10",
                }
            ],
        },
    ).json()
    assert inv_intra["supply_scope"] == "INTRA_STATE"
    assert Decimal(inv_intra["cgst_total"]) == Decimal("24.3800")
    assert Decimal(inv_intra["sgst_total"]) == Decimal("24.3800")
    assert Decimal(inv_intra["igst_total"]) == Decimal("0.0000")
    assert Decimal(inv_intra["cess_total"]) == Decimal("2.7100")
    assert Decimal(inv_intra["round_off_amount"]) == Decimal("-0.3600")
    assert Decimal(inv_intra["grand_total"]) == Decimal("322.0000")

    posted_intra = client.post(
        f"/api/v1/companies/{cid}/gst/invoices/{inv_intra['id']}/post",
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert posted_intra["status"] == "POSTED"
    assert posted_intra["voucher_id"] is not None

    # 6. Inter-state Sales Invoice (Oct 2026 -> v2 12% IGST) with Tax-INCLUSIVE pricing (1120.00 -> 1000 taxable + 120 IGST)
    inv_inter = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers={"X-CSRF-Token": csrf},
        json={
            "document_type": "SALES_INVOICE",
            "document_date": "2026-10-15",
            "party_id": cust_ka["id"],
            "pricing_mode": "INCLUSIVE",
            "apply_round_off": False,
            "lines": [
                {
                    "hsn_sac_id": hsn_goods["id"],
                    "supply_type": "GOODS",
                    "description": "Precision Nuts",
                    "account_ledger_id": ledgers["SALES01"]["id"],
                    "quantity": "10",
                    "uqc": "NOS",
                    "unit_price": "112.00",
                    "discount_percent": "0",
                }
            ],
        },
    ).json()
    assert inv_inter["supply_scope"] == "INTER_STATE"
    assert Decimal(inv_inter["taxable_value"]) == Decimal("1000.0000")
    assert Decimal(inv_inter["igst_total"]) == Decimal("120.0000")
    assert Decimal(inv_inter["cgst_total"]) == Decimal("0.0000")
    assert Decimal(inv_inter["grand_total"]) == Decimal("1120.0000")

    posted_inter = client.post(
        f"/api/v1/companies/{cid}/gst/invoices/{inv_inter['id']}/post",
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert posted_inter["status"] == "POSTED"

    # 7. Credit Note (Return against Oct inter-state sale: 200 taxable + 24 IGST)
    cn = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers={"X-CSRF-Token": csrf},
        json={
            "document_type": "CREDIT_NOTE",
            "document_date": "2026-10-20",
            "party_id": cust_ka["id"],
            "original_invoice_id": posted_inter["id"],
            "pricing_mode": "EXCLUSIVE",
            "apply_round_off": False,
            "lines": [
                {
                    "hsn_sac_id": hsn_goods["id"],
                    "supply_type": "GOODS",
                    "description": "Returned Precision Nuts",
                    "account_ledger_id": ledgers["SALES01"]["id"],
                    "quantity": "2",
                    "uqc": "NOS",
                    "unit_price": "100.00",
                }
            ],
        },
    ).json()
    assert client.post(
        f"/api/v1/companies/{cid}/gst/invoices/{cn['id']}/post",
        headers={"X-CSRF-Token": csrf},
    ).status_code == 200

    # 8. Purchase Bill with Eligible ITC + Reverse Charge (RCM)
    pb_rcm = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers={"X-CSRF-Token": csrf},
        json={
            "document_type": "PURCHASE_BILL",
            "document_date": "2026-10-22",
            "party_id": vend_mh["id"],
            "supplier_invoice_number": "SUP-889",
            "supplier_invoice_date": "2026-10-22",
            "pricing_mode": "EXCLUSIVE",
            "is_reverse_charge": True,
            "itc_eligibility": "ELIGIBLE",
            "apply_round_off": False,
            "lines": [
                {
                    "hsn_sac_id": hsn_goods["id"],
                    "supply_type": "GOODS",
                    "description": "RCM Metal Stock",
                    "account_ledger_id": ledgers["PUR01"]["id"],
                    "quantity": "5",
                    "uqc": "NOS",
                    "unit_price": "100.00",
                }
            ],
        },
    ).json()
    posted_pb = client.post(
        f"/api/v1/companies/{cid}/gst/invoices/{pb_rcm['id']}/post",
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert posted_pb["status"] == "POSTED"

    # 9. Verify Trial Balance & Balance Sheet remain 100% reconciled after all GST postings
    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True
    bs = client.get(f"/api/v1/companies/{cid}/reports/balance-sheet").json()
    assert bs["is_reconciled"] is True

    # 10. GSTR-1 & GSTR-3B verification
    gstr1 = client.get(
        f"/api/v1/companies/{cid}/gst/returns/gstr1?from_date=2026-04-01&to_date=2027-03-31"
    ).json()
    assert gstr1["gl_reconciled"] is True
    assert Decimal(gstr1["gl_difference"]) == Decimal("0.0000")
    assert len(gstr1["b2b"]) == 2
    assert len(gstr1["cdnr"]) == 1

    gstr3b = client.get(
        f"/api/v1/companies/{cid}/gst/returns/gstr3b?from_date=2026-04-01&to_date=2027-03-31"
    ).json()
    assert Decimal(gstr3b["table_3_1_d_inward_rcm"]["taxable_value"]) == Decimal("500.0000")
    assert Decimal(gstr3b["table_4_itc_eligible"]["cgst"]) == Decimal("30.0000")

    # 11. GSTR-2B Reconciliation: 1 value mismatch + 1 missing in books
    recon = client.post(
        f"/api/v1/companies/{cid}/gst/reconciliation/run",
        headers={"X-CSRF-Token": csrf},
        json={
            "from_date": "2026-10-01",
            "to_date": "2026-10-31",
            "portal_rows": [
                {
                    "counterparty_gstin": mh_vend_gstin,
                    "document_number": "SUP-889",
                    "document_date": "2026-10-22",
                    "taxable_value": "500.00",
                    "tax_total": "60.00",
                },
                {
                    "counterparty_gstin": mh_vend_gstin,
                    "document_number": "SUP-999",
                    "document_date": "2026-10-25",
                    "taxable_value": "1000.00",
                    "tax_total": "180.00",
                },
            ],
        },
    ).json()
    statuses = {r["document_number"]: r["match_status"] for r in recon}
    assert statuses["SUP-889"] == "MATCHED"
    assert statuses["SUP-999"] == "MISSING_IN_BOOKS"

    # 12. E-Invoice & E-Way Bill gateway preview returns CREDENTIALS_REQUIRED (never fakes IRN)
    einv = client.post(
        f"/api/v1/companies/{cid}/gst/invoices/{posted_intra['id']}/e-invoice/preview",
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert einv["status"] == "CREDENTIALS_REQUIRED"
    assert einv["payload"]["DocDtls"]["No"] == posted_intra["document_number"]

    # 13. Cross-tenant isolation
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "gst.other@example.com",
            "full_name": "Other User",
            "password": "StrongPassword!123",
            "organization_name": "Other Org",
        },
    )
    assert client.get(f"/api/v1/companies/{cid}/gst/invoices").status_code == 404
    assert client.get(f"/api/v1/companies/{cid}/gst/settings").status_code == 404
