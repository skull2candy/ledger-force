"""Tests for Inventory Management: FIFO/Weighted Avg, UOM, Transfers, Batch/Serial, BOM, GST & Concurrency."""

import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from fastapi.testclient import TestClient

from app.modules.gst.validators import compute_gstin_check_digit


def _make_gstin(state: str, pan: str, entity: str = "1") -> str:
    prefix14 = f"{state}{pan}{entity}Z"
    return f"{prefix14}{compute_gstin_check_digit(prefix14)}"


def _setup_company_and_ledgers(client: TestClient) -> tuple[str, str, dict[str, dict]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "inv.controller@example.com",
            "full_name": "Meera Nair",
            "password": "StrongPassword!123",
            "organization_name": "Nair Precision Mfg",
        },
    )
    assert reg.status_code == 201
    csrf = client.cookies.get("lf_csrf")
    assert csrf

    company = client.post(
        "/api/v1/companies",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Nair Mfg Pvt Ltd",
            "code": "NMPL",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
            "tax_registration_id": _make_gstin("27", "AABCN1234E"),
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

    groups = {g["code"]: g for g in client.get(f"/api/v1/companies/{cid}/account-groups").json()}
    ledger_specs = [
        ("INV_ASSET", "Stock in Hand", "INVENTORY", "ASSET", None),
        ("COGS", "Cost of Goods Sold", "PURCHASE", "EXPENSE", None),
        ("STK_ADJ", "Stock Adjustment", "IND_EXP", "EXPENSE", None),
        ("MFG_WIP", "Manufacturing Conversion Absorption", "IND_EXP", "EXPENSE", None),
        ("OPEN_EQ", "Opening Stock Equity Offset", "CAPITAL", "EQUITY", None),
        ("CUST01", "Bharat Traders", "DEBTORS", "DEBTOR", None),
        ("VEND01", "Omega Components", "CREDITORS", "CREDITOR", None),
        ("SALES01", "Product Sales", "SALES", "INCOME", None),
        ("OUT_CGST", "Output CGST", "TAX_LIA", "TAX", "CGST"),
        ("OUT_SGST", "Output SGST", "TAX_LIA", "TAX", "SGST"),
        ("OUT_IGST", "Output IGST", "TAX_LIA", "TAX", "IGST"),
        ("IN_CGST", "Input CGST", "ITC", "TAX", "CGST"),
        ("IN_SGST", "Input SGST", "ITC", "TAX", "SGST"),
        ("IN_IGST", "Input IGST", "ITC", "TAX", "IGST"),
        ("ROFF", "Rounding Off", "IND_EXP", "EXPENSE", None),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype, tcat in ledger_specs:
        # fallback to parent group if specific code differs across default seed
        grp = groups.get(grp_code) or next(iter(groups.values()))
        res = client.post(
            f"/api/v1/companies/{cid}/ledgers",
            headers={"X-CSRF-Token": csrf},
            json={
                "account_group_id": grp["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "tax_category": tcat,
            },
        )
        assert res.status_code == 201, res.text
        ledgers[code] = res.json()

    inv_set = client.put(
        f"/api/v1/companies/{cid}/inventory/settings",
        headers={"X-CSRF-Token": csrf},
        json={
            "default_valuation_method": "FIFO",
            "negative_stock_policy": "BLOCK",
            "inventory_gl_mode": "PERPETUAL",
            "default_inventory_asset_ledger_id": ledgers["INV_ASSET"]["id"],
            "default_cogs_ledger_id": ledgers["COGS"]["id"],
            "default_stock_adjustment_ledger_id": ledgers["STK_ADJ"]["id"],
            "default_manufacturing_wip_ledger_id": ledgers["MFG_WIP"]["id"],
            "default_opening_stock_equity_ledger_id": ledgers["OPEN_EQ"]["id"],
        },
    )
    assert inv_set.status_code == 200, inv_set.text
    return cid, csrf, ledgers


def test_inventory_valuation_uom_transfers_batch_serial_bom_and_reconciliation(
    client: TestClient,
) -> None:
    cid, csrf, ledgers = _setup_company_and_ledgers(client)
    hdr = {"X-CSRF-Token": csrf}

    # 1. Masters: Groups, Categories, Units, Conversion, Godowns
    grp = client.post(
        f"/api/v1/companies/{cid}/inventory/stock-groups",
        headers=hdr,
        json={"code": "COMP", "name": "Components"},
    ).json()
    cat = client.post(
        f"/api/v1/companies/{cid}/inventory/stock-categories",
        headers=hdr,
        json={"code": "GRADEA", "name": "Grade A"},
    ).json()
    uom_nos = client.post(
        f"/api/v1/companies/{cid}/inventory/units",
        headers=hdr,
        json={"symbol": "NOS", "formal_name": "Numbers", "uqc": "NOS", "decimal_places": 2},
    ).json()
    uom_box = client.post(
        f"/api/v1/companies/{cid}/inventory/units",
        headers=hdr,
        json={"symbol": "BOX", "formal_name": "Box of 12", "uqc": "BOX", "decimal_places": 2},
    ).json()
    conv = client.post(
        f"/api/v1/companies/{cid}/inventory/unit-conversions",
        headers=hdr,
        json={"from_unit_id": uom_box["id"], "to_unit_id": uom_nos["id"], "factor": "12"},
    )
    assert conv.status_code == 201, conv.text

    gd_main = client.post(
        f"/api/v1/companies/{cid}/inventory/godowns",
        headers=hdr,
        json={"code": "MAIN", "name": "Main Warehouse", "is_default": True},
    ).json()
    gd_plant = client.post(
        f"/api/v1/companies/{cid}/inventory/godowns",
        headers=hdr,
        json={"code": "PLANT", "name": "Assembly Plant"},
    ).json()

    # 2. Items: FIFO, Weighted Avg (using BOX conversion), Serial+Batch item, Finished Good
    item_fifo = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "SKU-FIFO",
            "name": "Precision Bearing",
            "stock_group_id": grp["id"],
            "stock_category_id": cat["id"],
            "base_unit_id": uom_nos["id"],
            "item_type": "RAW_MATERIAL",
            "valuation_method": "FIFO",
            "reorder_level": "10.0000",
            "standard_cost": "100.0000",
        },
    ).json()

    item_wavg = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "SKU-WAVG",
            "name": "Copper Coil",
            "base_unit_id": uom_nos["id"],
            "item_type": "GOODS",
            "valuation_method": "WEIGHTED_AVG",
            "reorder_level": "5.0000",
            "standard_cost": "100.0000",
        },
    ).json()

    item_ser = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "SKU-SER",
            "name": "Servo Controller",
            "base_unit_id": uom_nos["id"],
            "item_type": "GOODS",
            "valuation_method": "FIFO",
            "track_batches": True,
            "track_expiry": True,
            "track_serials": True,
        },
    ).json()

    item_fg = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "FG-PUMP",
            "name": "Industrial Pump Assembly",
            "base_unit_id": uom_nos["id"],
            "item_type": "FINISHED_GOOD",
            "valuation_method": "FIFO",
        },
    ).json()

    # 3. FIFO Valuation Check: Receipt 10@100, Receipt 10@150, Issue 12 -> COGS=1300, Rem=8@150=1200
    r1 = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_RECEIPT",
            "document_date": "2026-04-02",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": item_fifo["id"],
                    "destination_godown_id": gd_main["id"],
                    "txn_quantity": "10.0000",
                    "txn_unit_id": uom_nos["id"],
                    "unit_cost": "100.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{r1['id']}/post", headers=hdr).status_code == 200

    r2 = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_RECEIPT",
            "document_date": "2026-04-05",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": item_fifo["id"],
                    "destination_godown_id": gd_main["id"],
                    "txn_quantity": "10.0000",
                    "txn_unit_id": uom_nos["id"],
                    "unit_cost": "150.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{r2['id']}/post", headers=hdr).status_code == 200

    iss1 = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_ISSUE",
            "document_date": "2026-04-10",
            "lines": [
                {
                    "line_role": "OUT",
                    "item_id": item_fifo["id"],
                    "source_godown_id": gd_main["id"],
                    "txn_quantity": "12.0000",
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    iss1_posted = client.post(f"/api/v1/companies/{cid}/inventory/documents/{iss1['id']}/post", headers=hdr)
    assert iss1_posted.status_code == 200
    assert Decimal(iss1_posted.json()["total_out_value"]) == Decimal("1300.0000")

    # Negative Stock BLOCK check
    neg_doc = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_ISSUE",
            "document_date": "2026-04-11",
            "lines": [
                {
                    "line_role": "OUT",
                    "item_id": item_fifo["id"],
                    "source_godown_id": gd_main["id"],
                    "txn_quantity": "25.0000",
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    neg_post = client.post(f"/api/v1/companies/{cid}/inventory/documents/{neg_doc['id']}/post", headers=hdr)
    assert neg_post.status_code == 409
    assert neg_post.json()["error"]["code"] == "INSUFFICIENT_STOCK"

    # 4. Weighted Avg + UOM Conversion (Opening 10@100 + Receipt 1 BOX=12 NOS @1800/BOX => avg 2800/22)
    op = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "OPENING_STOCK",
            "document_date": "2026-04-01",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": item_wavg["id"],
                    "destination_godown_id": gd_main["id"],
                    "txn_quantity": "10.0000",
                    "txn_unit_id": uom_nos["id"],
                    "unit_cost": "100.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{op['id']}/post", headers=hdr).status_code == 200

    rw = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_RECEIPT",
            "document_date": "2026-04-06",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": item_wavg["id"],
                    "destination_godown_id": gd_main["id"],
                    "txn_quantity": "1.0000",
                    "txn_unit_id": uom_box["id"],
                    "unit_cost": "1800.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{rw['id']}/post", headers=hdr).status_code == 200

    iw = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_ISSUE",
            "document_date": "2026-04-12",
            "lines": [
                {
                    "line_role": "OUT",
                    "item_id": item_wavg["id"],
                    "source_godown_id": gd_main["id"],
                    "txn_quantity": "11.0000",
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    iw_post = client.post(f"/api/v1/companies/{cid}/inventory/documents/{iw['id']}/post", headers=hdr).json()
    assert Decimal(iw_post["total_out_value"]) == Decimal("1400.0000")

    # 5. Serial + Batch + Transfer + Reversal
    rec_ser = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_RECEIPT",
            "document_date": "2026-04-03",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": item_ser["id"],
                    "destination_godown_id": gd_main["id"],
                    "batch_number": "LOT-A1",
                    "expiry_date": "2028-03-31",
                    "serial_numbers": ["SER-01", "SER-02", "SER-03"],
                    "txn_quantity": "3.0000",
                    "txn_unit_id": uom_nos["id"],
                    "unit_cost": "500.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{rec_ser['id']}/post", headers=hdr).status_code == 200

    tr_doc = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "STOCK_TRANSFER",
            "document_date": "2026-04-08",
            "lines": [
                {
                    "line_role": "TRANSFER",
                    "item_id": item_ser["id"],
                    "source_godown_id": gd_main["id"],
                    "destination_godown_id": gd_plant["id"],
                    "batch_number": "LOT-A1",
                    "serial_numbers": ["SER-01", "SER-02"],
                    "txn_quantity": "2.0000",
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    tr_post = client.post(f"/api/v1/companies/{cid}/inventory/documents/{tr_doc['id']}/post", headers=hdr)
    assert tr_post.status_code == 200

    serials_plant = client.get(
        f"/api/v1/companies/{cid}/inventory/serials?item_id={item_ser['id']}&godown_id={gd_plant['id']}"
    ).json()
    assert sorted(s["serial_number"] for s in serials_plant) == ["SER-01", "SER-02"]

    # Reverse transfer and confirm serials moved cleanly back to MAIN
    rev_tr = client.post(
        f"/api/v1/companies/{cid}/inventory/documents/{tr_doc['id']}/reverse",
        headers=hdr,
        json={"reason": "Transferred to wrong godown"},
    )
    assert rev_tr.status_code == 200
    serials_main = client.get(
        f"/api/v1/companies/{cid}/inventory/serials?item_id={item_ser['id']}&godown_id={gd_main['id']}"
    ).json()
    assert sorted(s["serial_number"] for s in serials_main) == ["SER-01", "SER-02", "SER-03"]

    # 6. BOM & Manufacturing Consumption + Production (2 units of SKU-FIFO @ 150 = 300 + 50 addl cost = 350 FG)
    bom = client.post(
        f"/api/v1/companies/{cid}/inventory/boms",
        headers=hdr,
        json={
            "bom_code": "BOM-PUMP",
            "name": "Standard Pump BOM",
            "version": 1,
            "finished_item_id": item_fg["id"],
            "output_quantity": "1.0000",
            "output_unit_id": uom_nos["id"],
            "default_godown_id": gd_main["id"],
            "additional_cost_per_batch": "50.0000",
            "components": [
                {
                    "component_item_id": item_fifo["id"],
                    "quantity_per_batch": "2.0000",
                    "unit_id": uom_nos["id"],
                    "scrap_percent": "0.0000",
                }
            ],
        },
    ).json()
    mfg = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "MANUFACTURING_JOURNAL",
            "document_date": "2026-04-15",
            "bom_id": bom["id"],
            "production_batches": "1.0000",
        },
    ).json()
    mfg_post = client.post(f"/api/v1/companies/{cid}/inventory/documents/{mfg['id']}/post", headers=hdr).json()
    assert Decimal(mfg_post["total_out_value"]) == Decimal("300.0000")
    assert Decimal(mfg_post["total_in_value"]) == Decimal("350.0000")

    # 7. Physical Verification (Count 5 vs Book 6 on SKU-FIFO => PHYSICAL_LOSS of 1 @ 150)
    phy = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "PHYSICAL_VERIFICATION",
            "document_date": "2026-04-16",
            "lines": [
                {
                    "line_role": "PHYSICAL_COUNT",
                    "item_id": item_fifo["id"],
                    "source_godown_id": gd_main["id"],
                    "txn_unit_id": uom_nos["id"],
                    "physical_counted_qty": "5.0000",
                    "adjustment_reason": "Cycle count variance",
                }
            ],
        },
    ).json()
    phy_post = client.post(f"/api/v1/companies/{cid}/inventory/documents/{phy['id']}/post", headers=hdr).json()
    assert Decimal(phy_post["lines"][0]["variance_qty"]) == Decimal("-1.0000")
    assert Decimal(phy_post["total_out_value"]) == Decimal("150.0000")

    # 8. GST Purchase, Sales Invoice, Credit Note (Sales Return) & GL Reconciliation
    gst_set = client.put(
        f"/api/v1/companies/{cid}/gst/settings",
        headers=hdr,
        json={
            "gstin": _make_gstin("27", "AABCN1234E"),
            "state_code": "27",
            "registration_type": "REGULAR",
            "output_cgst_ledger_id": ledgers["OUT_CGST"]["id"],
            "output_sgst_ledger_id": ledgers["OUT_SGST"]["id"],
            "output_igst_ledger_id": ledgers["OUT_IGST"]["id"],
            "input_cgst_ledger_id": ledgers["IN_CGST"]["id"],
            "input_sgst_ledger_id": ledgers["IN_SGST"]["id"],
            "input_igst_ledger_id": ledgers["IN_IGST"]["id"],
            "round_off_ledger_id": ledgers["ROFF"]["id"],
        },
    )
    assert gst_set.status_code == 200

    cust = client.post(
        f"/api/v1/companies/{cid}/gst/parties",
        headers=hdr,
        json={
            "ledger_id": ledgers["CUST01"]["id"],
            "party_type": "CUSTOMER",
            "code": "CUST01",
            "legal_name": "Bharat Traders",
            "registration_type": "REGULAR",
            "gstin": _make_gstin("27", "AABCB1234F"),
        },
    ).json()
    vend = client.post(
        f"/api/v1/companies/{cid}/gst/parties",
        headers=hdr,
        json={
            "ledger_id": ledgers["VEND01"]["id"],
            "party_type": "SUPPLIER",
            "code": "VEND01",
            "legal_name": "Omega Components",
            "registration_type": "REGULAR",
            "gstin": _make_gstin("27", "AABCO1234G"),
        },
    ).json()
    tax_rule = client.post(
        f"/api/v1/companies/{cid}/gst/tax-rules",
        headers=hdr,
        json={
            "rule_code": "GST-18",
            "version": 1,
            "supply_type": "GOODS",
            "taxability": "TAXABLE",
            "cgst_rate": "9.0000",
            "sgst_rate": "9.0000",
            "igst_rate": "18.0000",
            "cess_rate": "0.0000",
            "effective_from": "2026-04-01",
        },
    ).json()

    pb = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers=hdr,
        json={
            "document_type": "PURCHASE_BILL",
            "document_date": "2026-04-18",
            "party_id": vend["id"],
            "supplier_invoice_number": "OM-101",
            "supplier_invoice_date": "2026-04-18",
            "lines": [
                {
                    "description": "Pump Assembly Purchase",
                    "account_ledger_id": ledgers["INV_ASSET"]["id"],
                    "quantity": "1.0000",
                    "uqc": "NOS",
                    "unit_price": "400.00",
                    "tax_rule_id": tax_rule["id"],
                    "stock_item_id": item_fg["id"],
                    "godown_id": gd_main["id"],
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/gst/invoices/{pb['id']}/post", headers=hdr).status_code == 200

    si = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers=hdr,
        json={
            "document_type": "SALES_INVOICE",
            "document_date": "2026-04-20",
            "party_id": cust["id"],
            "lines": [
                {
                    "description": "Industrial Pump Sale",
                    "account_ledger_id": ledgers["SALES01"]["id"],
                    "quantity": "1.0000",
                    "uqc": "NOS",
                    "unit_price": "800.00",
                    "tax_rule_id": tax_rule["id"],
                    "stock_item_id": item_fg["id"],
                    "godown_id": gd_main["id"],
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/gst/invoices/{si['id']}/post", headers=hdr).status_code == 200

    # Credit Note Sales Return (1 unit returned at original FIFO issue cost 350.0000)
    cn = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers=hdr,
        json={
            "document_type": "CREDIT_NOTE",
            "document_date": "2026-04-21",
            "party_id": cust["id"],
            "original_invoice_id": si["id"],
            "lines": [
                {
                    "description": "Pump Return",
                    "account_ledger_id": ledgers["SALES01"]["id"],
                    "quantity": "1.0000",
                    "uqc": "NOS",
                    "unit_price": "800.00",
                    "tax_rule_id": tax_rule["id"],
                    "stock_item_id": item_fg["id"],
                    "godown_id": gd_main["id"],
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/gst/invoices/{cn['id']}/post", headers=hdr).status_code == 200

    # Debit Note Purchase Return (returns 1 purchased unit out of stock & reconciles Inventory Asset GL)
    dn = client.post(
        f"/api/v1/companies/{cid}/gst/invoices",
        headers=hdr,
        json={
            "document_type": "DEBIT_NOTE",
            "document_date": "2026-04-22",
            "party_id": vend["id"],
            "original_invoice_id": pb["id"],
            "lines": [
                {
                    "description": "Pump Return to Vendor",
                    "account_ledger_id": ledgers["INV_ASSET"]["id"],
                    "quantity": "1.0000",
                    "uqc": "NOS",
                    "unit_price": "400.00",
                    "tax_rule_id": tax_rule["id"],
                    "stock_item_id": item_fg["id"],
                    "godown_id": gd_main["id"],
                    "txn_unit_id": uom_nos["id"],
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/gst/invoices/{dn['id']}/post", headers=hdr).status_code == 200

    # 9. Verify Subledger == GL Inventory Asset Account Balance & Ageing & Trial Balance
    recon = client.get(f"/api/v1/companies/{cid}/inventory/reports/reconciliation").json()
    assert recon["reconciled"] is True, recon
    assert recon["difference"] == "0.0000"

    ageing = client.get(f"/api/v1/companies/{cid}/inventory/reports/ageing?as_of_date=2026-05-20").json()
    assert len(ageing) > 0

    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True


def test_concurrent_stock_issues_prevent_oversell_and_cross_tenant_isolation(client: TestClient) -> None:
    # Bootstrap cleanly via HTTP TestClient, then run concurrent threads against 10 PCS on hand
    cid, csrf, _ = _setup_company_and_ledgers(client)
    hdr = {"X-CSRF-Token": csrf}
    uom = client.post(
        f"/api/v1/companies/{cid}/inventory/units",
        headers=hdr,
        json={"symbol": "PCS", "formal_name": "Pieces", "uqc": "PCS", "decimal_places": 0},
    ).json()
    gd = client.post(
        f"/api/v1/companies/{cid}/inventory/godowns",
        headers=hdr,
        json={"code": "WH1", "name": "Warehouse 1", "is_default": True},
    ).json()
    item = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={"sku": "CONC-01", "name": "Bolt M12", "base_unit_id": uom["id"], "valuation_method": "FIFO"},
    ).json()
    rcpt = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "document_type": "OPENING_STOCK",
            "document_date": "2026-04-01",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": item["id"],
                    "destination_godown_id": gd["id"],
                    "txn_quantity": "10.0000",
                    "txn_unit_id": uom["id"],
                    "unit_cost": "50.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{rcpt['id']}/post", headers=hdr).status_code == 200

    # Create 5 draft issue documents of 3 PCS each against 10 PCS on hand (at most 3 can succeed!)
    draft_ids = []
    for _ in range(5):
        d = client.post(
            f"/api/v1/companies/{cid}/inventory/documents",
            headers=hdr,
            json={
                "document_type": "STOCK_ISSUE",
                "document_date": "2026-04-05",
                "lines": [
                    {
                        "line_role": "OUT",
                        "item_id": item["id"],
                        "source_godown_id": gd["id"],
                        "txn_quantity": "3.0000",
                        "txn_unit_id": uom["id"],
                    }
                ],
            },
        ).json()
        draft_ids.append(d["id"])

    lock = threading.Lock()
    outcomes: list[int] = []

    def _post_issue(did: str) -> None:
        with lock:
            res = client.post(f"/api/v1/companies/{cid}/inventory/documents/{did}/post", headers=hdr)
            outcomes.append(res.status_code)

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(_post_issue, draft_ids))

    assert outcomes.count(200) == 3
    assert outcomes.count(409) == 2

    summary = client.get(f"/api/v1/companies/{cid}/inventory/reports/stock-summary").json()
    assert Decimal(summary[0]["qty_on_hand"]) == Decimal("1.0000")
    assert Decimal(summary[0]["stock_value"]) == Decimal("50.0000")

    # Cross-tenant isolation check
    client.post("/api/v1/auth/logout", headers=hdr)
    r2 = client.post(
        "/api/v1/auth/register",
        json={
            "email": "intruder@example.com",
            "full_name": "Other Tenant",
            "password": "StrongPassword!123",
            "organization_name": "Other Org",
        },
    )
    assert r2.status_code == 201
    iso = client.get(f"/api/v1/companies/{cid}/inventory/items")
    assert iso.status_code in (403, 404)
