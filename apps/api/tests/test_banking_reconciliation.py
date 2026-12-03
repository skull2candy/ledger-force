"""Tests for Banking Masters, Encryption, Cheques, CSV/XLSX Import, Reconciliation, BRS & Cash Flow."""

from decimal import Decimal
import io
import uuid

from fastapi.testclient import TestClient
import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.banking.models import BankAccount


def _register_and_setup_company(client: TestClient) -> tuple[str, str, dict[str, dict]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "treasurer@example.com",
            "full_name": "Rohan Kulkarni",
            "password": "StrongPassword!123",
            "organization_name": "Kulkarni Treasury Ltd",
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
            "name": "Kulkarni Motors Pvt Ltd",
            "code": "KMPL",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
        },
    ).json()
    cid = company["id"]

    client.post(
        f"/api/v1/companies/{cid}/financial-years",
        headers=hdr,
        json={
            "label": "FY 2026-27",
            "start_date": "2026-04-01",
            "end_date": "2027-03-31",
            "is_default": True,
        },
    )

    groups = {g["code"]: g for g in client.get(f"/api/v1/companies/{cid}/account-groups").json()}
    ledger_specs = [
        ("HDFC_GL", "HDFC Current A/c", "BANK", "BANK"),
        ("CASH_GL", "Petty Cash", "CASH", "CASH"),
        ("CUST01", "Alpha Retail", "DEBTORS", "DEBTOR"),
        ("VEND01", "Beta Spares", "CREDITORS", "CREDITOR"),
        ("BANK_CHG", "Bank Charges", "IND_EXP", "EXPENSE"),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype in ledger_specs:
        grp = groups.get(grp_code) or next(iter(groups.values()))
        res = client.post(
            f"/api/v1/companies/{cid}/ledgers",
            headers=hdr,
            json={
                "account_group_id": grp["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "opening_balance": {"amount": "100000.00", "direction": "DEBIT"}
                if code == "HDFC_GL"
                else None,
            },
        )
        assert res.status_code == 201, res.text
        ledgers[code] = res.json()

    return cid, csrf, ledgers


def test_banking_encryption_cheques_csv_xlsx_reconciliation_brs_and_rbac(
    client: TestClient, db_session: Session
) -> None:
    cid, csrf, ledgers = _register_and_setup_company(client)
    hdr = {"X-CSRF-Token": csrf}

    # 1. Create Bank Account & verify at-rest encryption + masking
    ba_res = client.post(
        f"/api/v1/companies/{cid}/banking/accounts",
        headers=hdr,
        json={
            "ledger_id": ledgers["HDFC_GL"]["id"],
            "account_name": "HDFC Primary Current",
            "bank_name": "HDFC Bank",
            "branch_name": "Fort Mumbai",
            "account_type": "CURRENT",
            "account_number": "50200044881122",
            "ifsc_code": "HDFC0000001",
            "currency_code": "INR",
        },
    )
    assert ba_res.status_code == 201, ba_res.text
    ba = ba_res.json()
    assert ba["account_number_masked"] == "XXXXXXXXXX1122"
    assert "50200044881122" not in str(ba)

    # Confirm ciphertext at rest differs from plaintext in DB
    db_acct = db_session.scalar(select(BankAccount).where(BankAccount.id == uuid.UUID(ba["id"])))
    if db_acct is not None:
        assert db_acct.account_number_encrypted != "50200044881122"

    # Duplicate bank account number blocked
    dup_ba = client.post(
        f"/api/v1/companies/{cid}/banking/accounts",
        headers=hdr,
        json={
            "ledger_id": ledgers["HDFC_GL"]["id"],
            "account_name": "Duplicate HDFC",
            "bank_name": "HDFC Bank",
            "account_number": "50200044881122",
        },
    )
    assert dup_ba.status_code == 409

    # Explicit reveal works for admin & records audit event
    rev = client.post(f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/reveal-number", headers=hdr)
    assert rev.status_code == 200
    assert rev.json()["account_number"] == "50200044881122"

    # 2. Cheque Book & Cash/Bank Vouchers
    cb = client.post(
        f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/cheque-books",
        headers=hdr,
        json={"book_name": "Book Q1", "series_prefix": "", "start_number": 101, "end_number": 105, "padding": 6},
    ).json()
    assert cb["available_count"] == 5

    leaves = client.get(f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/cheque-leaves").json()
    leaf_101 = leaves[0]
    assert leaf_101["cheque_number"] == "000101"

    # Void leaf 105
    void_res = client.post(
        f"/api/v1/companies/{cid}/banking/cheque-leaves/{leaves[-1]['id']}/status",
        headers=hdr,
        json={"status": "VOID", "remarks": "Damaged print"},
    )
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "VOID"

    # Issue Cheque 000101 Payment Voucher (Rs. 15,000)
    pmt_chq = client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "PAYMENT",
            "voucher_date": "2026-04-05",
            "bank_or_cash_ledger_id": ledgers["HDFC_GL"]["id"],
            "contra_ledger_id": ledgers["VEND01"]["id"],
            "amount": "15000.00",
            "payment_mode": "CHEQUE",
            "cheque_leaf_id": leaf_101["id"],
            "counterparty_name": "Beta Spares",
            "narration": "Payment to Beta Spares via cheque 000101",
            "post_immediately": True,
        },
    )
    assert pmt_chq.status_code == 201, pmt_chq.text

    # Re-issuing same cheque leaf must fail
    dup_chq = client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "PAYMENT",
            "voucher_date": "2026-04-06",
            "bank_or_cash_ledger_id": ledgers["HDFC_GL"]["id"],
            "contra_ledger_id": ledgers["VEND01"]["id"],
            "amount": "100.00",
            "payment_mode": "CHEQUE",
            "cheque_leaf_id": leaf_101["id"],
            "narration": "Duplicate cheque attempt",
            "post_immediately": True,
        },
    )
    assert dup_chq.status_code == 409

    # Two Receipts (Rs. 4,000 + Rs. 6,000) that settle into ONE consolidated bank deposit of Rs. 10,000 (Many-to-One)
    r_a = client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "RECEIPT",
            "voucher_date": "2026-04-06",
            "bank_or_cash_ledger_id": ledgers["HDFC_GL"]["id"],
            "contra_ledger_id": ledgers["CUST01"]["id"],
            "amount": "4000.00",
            "payment_mode": "UPI",
            "utr_reference": "BATCHDEP01",
            "narration": "Customer tranche A",
            "post_immediately": True,
        },
    ).json()
    r_b = client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "RECEIPT",
            "voucher_date": "2026-04-06",
            "bank_or_cash_ledger_id": ledgers["HDFC_GL"]["id"],
            "contra_ledger_id": ledgers["CUST01"]["id"],
            "amount": "6000.00",
            "payment_mode": "UPI",
            "utr_reference": "BATCHDEP01",
            "narration": "Customer tranche B",
            "post_immediately": True,
        },
    ).json()

    # Partial payment book entry of Rs. 5,000 + outstanding unpresented cheque 000102 of Rs. 2,000 + cash contra Rs. 1,000
    client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "PAYMENT",
            "voucher_date": "2026-04-07",
            "bank_or_cash_ledger_id": ledgers["HDFC_GL"]["id"],
            "contra_ledger_id": ledgers["VEND01"]["id"],
            "amount": "5000.00",
            "payment_mode": "NEFT",
            "utr_reference": "NEFT7788",
            "narration": "Vendor advance NEFT",
            "post_immediately": True,
        },
    )
    leaf_102 = leaves[1]
    client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "PAYMENT",
            "voucher_date": "2026-04-08",
            "bank_or_cash_ledger_id": ledgers["HDFC_GL"]["id"],
            "contra_ledger_id": ledgers["VEND01"]["id"],
            "amount": "2000.00",
            "payment_mode": "CHEQUE",
            "cheque_leaf_id": leaf_102["id"],
            "narration": "Unpresented vendor cheque 000102",
            "post_immediately": True,
        },
    )
    client.post(
        f"/api/v1/companies/{cid}/banking/vouchers",
        headers=hdr,
        json={
            "voucher_type": "CONTRA",
            "voucher_date": "2026-04-08",
            "bank_or_cash_ledger_id": ledgers["CASH_GL"]["id"],
            "contra_ledger_id": ledgers["HDFC_GL"]["id"],
            "amount": "1000.00",
            "payment_mode": "CASH",
            "narration": "Cash withdrawal for petty expenses",
            "post_immediately": True,
        },
    )

    # 3. Configurable CSV Import Mapping + Import + Duplicate Detection
    csv_map = client.post(
        f"/api/v1/companies/{cid}/banking/import-mappings",
        headers=hdr,
        json={
            "mapping_name": "HDFC Standard CSV",
            "file_format": "CSV",
            "header_row_index": 1,
            "date_column": "Txn Date",
            "date_format": "%Y-%m-%d",
            "description_column": "Description",
            "reference_column": "Ref No",
            "debit_column": "Debit",
            "credit_column": "Credit",
            "balance_column": "Balance",
        },
    ).json()

    csv_body = (
        "Txn Date,Description,Ref No,Debit,Credit,Balance\n"
        "2026-04-05,CHQ PAID BETA SPARES 000101,000101,15000.00,0,85000.00\n"
        "2026-04-06,UPI SETTLEMENT BATCH,BATCHDEP01,0,10000.00,95000.00\n"
        "2026-04-07,PARTIAL NEFT TRANCHE,NEFT7788,3000.00,0,92000.00\n"
        "2026-04-08,SMS & BANK CHARGES,CHG001,250.00,0,91750.00\n"
    ).encode("utf-8")

    imp1 = client.post(
        f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/statements/import",
        headers=hdr,
        data={"mapping_id": csv_map["id"], "file_format": "CSV"},
        files={"file": ("hdfc_apr.csv", csv_body, "text/csv")},
    )
    assert imp1.status_code == 201, imp1.text
    imp1_json = imp1.json()
    assert imp1_json["imported_rows"] == 4
    assert imp1_json["duplicate_rows"] == 0

    # Re-importing same statement must detect all 4 lines as DUPLICATE_SKIPPED
    imp2 = client.post(
        f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/statements/import",
        headers=hdr,
        data={"mapping_id": csv_map["id"], "file_format": "CSV"},
        files={"file": ("hdfc_apr_dup.csv", csv_body, "text/csv")},
    ).json()
    assert imp2["imported_rows"] == 0
    assert imp2["duplicate_rows"] == 4

    # 4. Suggested Matching + Explicit Confirmation (Never auto-posted)
    lines = imp1_json["lines"]
    line_chq = lines[0]
    line_batch = lines[1]
    line_partial = lines[2]
    line_charges = lines[3]

    sug = client.get(f"/api/v1/companies/{cid}/banking/statement-lines/{line_chq['id']}/suggestions").json()
    assert len(sug) >= 1
    assert sug[0]["instrument_number"] == "000101"
    assert sug[0]["confidence_score"] >= 85

    # Accept suggestion explicitly
    rec1 = client.post(
        f"/api/v1/companies/{cid}/banking/reconcile",
        headers=hdr,
        json={
            "statement_line_id": line_chq["id"],
            "match_kind": "SUGGESTED_ACCEPTED",
            "allocations": [{"journal_entry_id": sug[0]["journal_entry_id"], "matched_amount": "15000.00"}],
        },
    )
    assert rec1.status_code == 200
    assert rec1.json()["match_status"] == "MATCHED"

    # Cheque 000101 should now be CLEARED
    updated_101 = [
        l for l in client.get(f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/cheque-leaves").json()
        if l["cheque_number"] == "000101"
    ][0]
    assert updated_101["status"] == "CLEARED"

    # Many-to-One Match: 2 receipt journal entries (4,000 + 6,000) -> 1 statement line (10,000)
    book_txns = client.get(
        f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/book-transactions?only_unreconciled=true"
    ).json()
    receipt_je_ids = [
        b["journal_entry_id"] for b in book_txns if b["voucher_id"] in (r_a["id"], r_b["id"])
    ]
    assert len(receipt_je_ids) == 2

    m2o = client.post(
        f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/reconcile-batch",
        headers=hdr,
        json={"statement_line_ids": [line_batch["id"]], "journal_entry_ids": receipt_je_ids},
    )
    assert m2o.status_code == 200
    assert m2o.json()[0]["match_status"] == "MATCHED"

    # Partial Match (3,000 statement debit against 5,000 NEFT book payment -> remains partially unreconciled in books)
    neft_book = [b for b in book_txns if b["instrument_number"] == "NEFT7788" or b["utr_reference"] == "NEFT7788"][0]
    part = client.post(
        f"/api/v1/companies/{cid}/banking/reconcile",
        headers=hdr,
        json={
            "statement_line_id": line_partial["id"],
            "match_kind": "PARTIAL",
            "allocations": [{"journal_entry_id": neft_book["journal_entry_id"], "matched_amount": "3000.00"}],
        },
    )
    assert part.status_code == 200
    assert part.json()["match_status"] == "MATCHED"

    # Uncertain bank charges line: cannot be auto-posted; requires explicit_authorization=True + permission
    bad_auth = client.post(
        f"/api/v1/companies/{cid}/banking/statement-lines/{line_charges['id']}/authorize-post",
        headers=hdr,
        json={
            "explicit_authorization": False,
            "contra_ledger_id": ledgers["BANK_CHG"]["id"],
            "voucher_type": "PAYMENT",
            "payment_mode": "BANK_CHARGES",
            "narration": "Bank SMS fee",
            "authorization_note": "Approved",
        },
    )
    assert bad_auth.status_code == 422

    # Flag as Exception first, then explicitly authorize GL posting
    exc = client.post(
        f"/api/v1/companies/{cid}/banking/statement-lines/{line_charges['id']}/exception",
        headers=hdr,
        json={"exception_reason": "Verify quarterly bank fee schedule", "variance_amount": "250.00"},
    )
    assert exc.status_code == 200
    assert exc.json()["match_status"] == "EXCEPTION"

    auth_post = client.post(
        f"/api/v1/companies/{cid}/banking/statement-lines/{line_charges['id']}/authorize-post",
        headers=hdr,
        json={
            "explicit_authorization": True,
            "contra_ledger_id": ledgers["BANK_CHG"]["id"],
            "voucher_type": "PAYMENT",
            "payment_mode": "BANK_CHARGES",
            "narration": "Bank SMS fee",
            "authorization_note": "Verified against HDFC schedule",
        },
    )
    assert auth_post.status_code == 200
    assert auth_post.json()["match_status"] == "MATCHED"

    # 5. XLSX Import Test with Amount + DrCr Indicator Mapping
    xlsx_map = client.post(
        f"/api/v1/companies/{cid}/banking/import-mappings",
        headers=hdr,
        json={
            "mapping_name": "XLSX Single Amount",
            "file_format": "XLSX",
            "header_row_index": 1,
            "date_column": "Date",
            "date_format": "%Y-%m-%d",
            "description_column": "Particulars",
            "reference_column": "UTR",
            "amount_column": "Amount",
            "dr_cr_column": "Type",
        },
    ).json()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Date", "Particulars", "UTR", "Amount", "Type"])
    ws.append(["2026-04-09", "INTEREST CREDIT Q1", "INT001", "500.00", "CR"])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    xlsx_imp = client.post(
        f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/statements/import",
        headers=hdr,
        data={"mapping_id": xlsx_map["id"], "file_format": "XLSX"},
        files={"file": ("bank.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert xlsx_imp.status_code == 201, xlsx_imp.text
    assert xlsx_imp.json()["imported_rows"] == 1

    # 6. BRS, Unpresented Cheques & Cash Flow Analysis
    brs = client.get(f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/brs?as_of_date=2026-04-10").json()
    # Unpresented payments include: remaining 2,000 of partial NEFT + 2,000 unpresented cheque 000102 + 1,000 cash contra = 5,000
    assert Decimal(brs["unpresented_payments_total"]) == Decimal("5000.0000")
    assert Decimal(brs["unmatched_statement_credits_total"]) == Decimal("500.0000")

    cf = client.get(
        f"/api/v1/companies/{cid}/banking/cash-flow-analysis?from_date=2026-04-01&to_date=2026-04-30"
    ).json()
    assert len(cf["accounts"]) == 2
    assert Decimal(cf["total_inflows"]) > Decimal("0")

    # Controlled Unmatch reverts cheque 000101 back to ISSUED
    unm = client.post(
        f"/api/v1/companies/{cid}/banking/statement-lines/{line_chq['id']}/unmatch",
        headers=hdr,
        json={"reason": "Testing reversal of match"},
    )
    assert unm.status_code == 200
    assert unm.json()["match_status"] == "UNMATCHED"
    reverted_101 = [
        l for l in client.get(f"/api/v1/companies/{cid}/banking/accounts/{ba['id']}/cheque-leaves").json()
        if l["cheque_number"] == "000101"
    ][0]
    assert reverted_101["status"] == "ISSUED"

    # 7. Cross-Tenant Isolation
    client.post("/api/v1/auth/logout", headers=hdr)
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker.bank@example.com",
            "full_name": "Attacker",
            "password": "StrongPassword!123",
            "organization_name": "Other Co",
        },
    )
    assert client.get(f"/api/v1/companies/{cid}/banking/accounts").status_code in (403, 404)
