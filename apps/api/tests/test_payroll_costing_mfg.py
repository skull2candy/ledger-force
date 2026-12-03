"""Comprehensive integration tests for Payroll, Cost Accounting & Manufacturing Execution."""

from decimal import Decimal

from fastapi.testclient import TestClient


def _setup_enterprise_company(client: TestClient) -> tuple[str, dict[str, str], str, dict[str, dict], dict[str, dict]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "cfo.ops@example.com",
            "full_name": "Vikram Deshmukh",
            "password": "StrongPassword!123",
            "organization_name": "Deshmukh Precision Works",
        },
    )
    assert reg.status_code == 201, reg.text
    csrf = client.cookies.get("lf_csrf")
    assert csrf
    hdr = {"X-CSRF-Token": csrf}

    company = client.post(
        "/api/v1/companies",
        headers=hdr,
        json={
            "name": "Deshmukh Manufacturing Ltd",
            "code": "DML",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
            "pan": "AAACD1234F",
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
        ("BANK01", "HDFC Operating Bank", "BANK", "BANK", {"amount": "1000000.00", "direction": "DEBIT"}),
        ("EQ01", "Share Capital", "CAPITAL", "EQUITY", None),
        ("RM_INV", "Raw Material Inventory", "CUR_AST", "ASSET", None),
        ("WIP_INV", "Manufacturing WIP Inventory", "CUR_AST", "ASSET", None),
        ("FG_INV", "Finished Goods Inventory", "CUR_AST", "ASSET", None),
        ("SCRAP_INV", "Recoverable Scrap Inventory", "CUR_AST", "ASSET", None),
        ("STK_ADJ", "Stock Adjustment / Opening", "IND_EXP", "EXPENSE", None),
        ("LAB_ABS", "Direct Labour Absorbed", "DIR_EXP", "EXPENSE", None),
        ("OVH_ABS", "Factory Overhead Absorbed", "DIR_EXP", "EXPENSE", None),
        ("WASTE_EXP", "Manufacturing Wastage Loss", "DIR_EXP", "EXPENSE", None),
        ("MFG_VAR", "Manufacturing Variance", "DIR_EXP", "EXPENSE", None),
        ("RENT_EXP", "Shared Factory Rent", "IND_EXP", "EXPENSE", None),
        ("PROJ_REV", "Contract Sales Revenue", "SALES", "INCOME", None),
        ("SAL_EXP", "Salaries & Wages", "IND_EXP", "EXPENSE", None),
        ("EMPR_STAT", "Employer PF & ESI Expense", "IND_EXP", "EXPENSE", None),
        ("SAL_PAY", "Net Salary Payable", "CUR_LIA", "LIABILITY", None),
        ("PF_PAY", "EPF Payable", "TAX_LIA", "TAX", "PF"),
        ("ESI_PAY", "ESI Payable", "TAX_LIA", "TAX", "ESI"),
        ("PT_PAY", "Professional Tax Payable", "TAX_LIA", "TAX", "PT"),
        ("TDS_PAY", "TDS on Salary Payable", "TAX_LIA", "TAX", "TDS"),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype, ob in ledger_specs:
        grp = groups.get(grp_code) or next(iter(groups.values()))
        res = client.post(
            f"/api/v1/companies/{cid}/ledgers",
            headers=hdr,
            json={
                "account_group_id": grp["id"],
                "code": code,
                "name": name,
                "ledger_type": ltype,
                "allow_cost_centre": True,
                "opening_balance": ob,
            },
        )
        assert res.status_code == 201, res.text
        ledgers[code] = res.json()

    # Balance opening credit on EQ01 so Trial Balance starts 100% balanced
    client.post(
        f"/api/v1/companies/{cid}/ledgers",
        headers=hdr,
        json={
            "account_group_id": groups["CAPITAL"]["id"],
            "code": "CAP_BAL",
            "name": "Opening Equity Offset",
            "ledger_type": "GENERAL",
            "opening_balance": {"amount": "1000000.00", "direction": "CREDIT"},
        },
    )

    cat = client.post(
        f"/api/v1/companies/{cid}/cost-categories",
        headers=hdr,
        json={"code": "OPER", "name": "Operations", "allocate_revenue": True, "allocate_non_revenue": True},
    )
    assert cat.status_code == 201
    cat_id = cat.json()["id"]

    centres: dict[str, dict] = {}
    for code, name in [("CC_POOL", "Shared Facility"), ("CC_ENG", "Engineering Dept"), ("CC_JOB1", "Project Alpha")]:
        cc = client.post(
            f"/api/v1/companies/{cid}/cost-centres",
            headers=hdr,
            json={"category_id": cat_id, "code": code, "name": name},
        )
        assert cc.status_code == 201
        centres[code] = cc.json()

    return cid, hdr, fy["id"], ledgers, centres


def test_cost_accounting_budgets_allocations_and_profitability(client: TestClient) -> None:
    cid, hdr, fy_id, ledgers, centres = _setup_enterprise_company(client)

    # 1. Profile & Budget
    prof = client.put(
        f"/api/v1/companies/{cid}/costing/profiles",
        headers=hdr,
        json={
            "cost_centre_id": centres["CC_JOB1"]["id"],
            "centre_type": "PROJECT",
            "project_status": "ACTIVE",
            "estimated_revenue": "250000.00",
            "estimated_cost": "120000.00",
            "manager_name": "Meera Nair",
        },
    )
    assert prof.status_code == 200

    bgt = client.post(
        f"/api/v1/companies/{cid}/costing/budgets",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "cost_centre_id": centres["CC_JOB1"]["id"],
            "budget_code": "BGT-JOB1",
            "name": "Project Alpha Operating Budget",
            "lines": [
                {
                    "ledger_id": ledgers["RENT_EXP"]["id"],
                    "budget_type": "EXPENSE",
                    "period_month": 0,
                    "budgeted_amount": "50000.00",
                }
            ],
        },
    )
    assert bgt.status_code == 201
    assert client.post(
        f"/api/v1/companies/{cid}/costing/budgets/{bgt.json()['id']}/approve", headers=hdr
    ).status_code == 200

    # 2. Book Rent Pool expense on CC_POOL + Project Revenue on CC_JOB1 via GL vouchers
    v_rent = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "voucher_type": "PAYMENT",
            "voucher_date": "2026-04-10",
            "posting_date": "2026-04-10",
            "currency_code": "INR",
            "exchange_rate": "1.000000",
            "narration": "Shared factory rent",
            "lines": [
                {
                    "ledger_id": ledgers["RENT_EXP"]["id"],
                    "cost_centre_id": centres["CC_POOL"]["id"],
                    "debit_amount": "100000.00",
                    "credit_amount": "0.00",
                },
                {
                    "ledger_id": ledgers["BANK01"]["id"],
                    "debit_amount": "0.00",
                    "credit_amount": "100000.00",
                },
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/vouchers/{v_rent['id']}/post", headers=hdr).status_code == 200

    v_rev = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "voucher_type": "JOURNAL",
            "voucher_date": "2026-04-15",
            "posting_date": "2026-04-15",
            "currency_code": "INR",
            "exchange_rate": "1.000000",
            "narration": "Project Alpha milestone billing",
            "lines": [
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "200000.00", "credit_amount": "0.00"},
                {
                    "ledger_id": ledgers["PROJ_REV"]["id"],
                    "cost_centre_id": centres["CC_JOB1"]["id"],
                    "debit_amount": "0.00",
                    "credit_amount": "200000.00",
                },
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/vouchers/{v_rev['id']}/post", headers=hdr).status_code == 200

    # 3. Create 60/40 Overhead Allocation Rule & Execute GL Reclassification
    rule = client.post(
        f"/api/v1/companies/{cid}/costing/allocation-rules",
        headers=hdr,
        json={
            "code": "ALLOC_RENT",
            "name": "Rent 60/40 Split",
            "source_cost_centre_id": centres["CC_POOL"]["id"],
            "source_ledger_id": ledgers["RENT_EXP"]["id"],
            "allocation_basis": "PERCENTAGE",
            "effective_from": "2026-04-01",
            "targets": [
                {"target_cost_centre_id": centres["CC_JOB1"]["id"], "weight_or_percent": "60.00"},
                {"target_cost_centre_id": centres["CC_ENG"]["id"], "weight_or_percent": "40.00"},
            ],
        },
    )
    assert rule.status_code == 201, rule.text

    batch = client.post(
        f"/api/v1/companies/{cid}/costing/allocations",
        headers=hdr,
        json={
            "rule_id": rule.json()["id"],
            "financial_year_id": fy_id,
            "period_from": "2026-04-01",
            "period_to": "2026-04-30",
            "posting_date": "2026-04-30",
            "post_gl_reclassification": True,
        },
    )
    assert batch.status_code == 201, batch.text
    b_data = batch.json()
    assert Decimal(b_data["total_pool_amount"]) == Decimal("100000.0000")
    assert b_data["voucher_id"] is not None

    # 4. Budget Variance & Project Profitability & Cost Analysis
    bvr = client.get(f"/api/v1/companies/{cid}/costing/reports/budget-variance").json()
    row = bvr["rows"][0]
    assert Decimal(row["actual_amount"]) == Decimal("60000.0000")
    assert row["over_budget"] is True

    prof_rpt = client.get(f"/api/v1/companies/{cid}/costing/reports/project-profitability").json()
    job1_row = next(r for r in prof_rpt["rows"] if r["cost_centre_code"] == "CC_JOB1")
    assert Decimal(job1_row["gl_revenue"]) == Decimal("200000.0000")
    assert Decimal(job1_row["allocated_overhead"]) == Decimal("60000.0000")
    assert Decimal(job1_row["net_profit"]) == Decimal("140000.0000")

    ca = client.get(f"/api/v1/companies/{cid}/costing/reports/cost-analysis").json()
    assert Decimal(ca["total_gl_expense"]) == Decimal("100000.0000")


def test_manufacturing_production_orders_wip_scrap_wastage_and_gl_tieout(client: TestClient) -> None:
    cid, hdr, fy_id, ledgers, centres = _setup_enterprise_company(client)

    # Configure Inventory + Manufacturing Settings
    assert client.put(
        f"/api/v1/companies/{cid}/inventory/settings",
        headers=hdr,
        json={
            "default_valuation_method": "FIFO",
            "negative_stock_policy": "BLOCK",
            "inventory_gl_mode": "PERPETUAL",
            "default_inventory_asset_ledger_id": ledgers["RM_INV"]["id"],
            "default_stock_adjustment_ledger_id": ledgers["STK_ADJ"]["id"],
            "default_manufacturing_wip_ledger_id": ledgers["WIP_INV"]["id"],
            "default_opening_stock_equity_ledger_id": ledgers["STK_ADJ"]["id"],
        },
    ).status_code == 200

    assert client.put(
        f"/api/v1/companies/{cid}/manufacturing/settings",
        headers=hdr,
        json={
            "default_wip_ledger_id": ledgers["WIP_INV"]["id"],
            "default_labour_absorbed_ledger_id": ledgers["LAB_ABS"]["id"],
            "default_overhead_absorbed_ledger_id": ledgers["OVH_ABS"]["id"],
            "default_scrap_recovery_ledger_id": ledgers["SCRAP_INV"]["id"],
            "default_wastage_loss_ledger_id": ledgers["WASTE_EXP"]["id"],
            "default_variance_ledger_id": ledgers["MFG_VAR"]["id"],
        },
    ).status_code == 200

    # Create UOM, Godowns, Items, BOM & Opening Raw Stock
    uom = client.post(
        f"/api/v1/companies/{cid}/inventory/units",
        headers=hdr,
        json={"code": "NOS", "name": "Numbers", "decimal_places": 2},
    ).json()
    gd_raw = client.post(f"/api/v1/companies/{cid}/inventory/godowns", headers=hdr, json={"code": "RM_GD", "name": "Raw Store"}).json()
    gd_fg = client.post(f"/api/v1/companies/{cid}/inventory/godowns", headers=hdr, json={"code": "FG_GD", "name": "FG Store"}).json()

    raw_item = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "STEEL-ROD",
            "name": "Alloy Steel Rod",
            "item_type": "RAW_MATERIAL",
            "base_unit_id": uom["id"],
            "valuation_method": "FIFO",
            "inventory_asset_ledger_id": ledgers["RM_INV"]["id"],
        },
    ).json()
    fg_item = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "SHAFT-X1",
            "name": "Precision Drive Shaft",
            "item_type": "FINISHED_GOOD",
            "base_unit_id": uom["id"],
            "valuation_method": "FIFO",
            "inventory_asset_ledger_id": ledgers["FG_INV"]["id"],
        },
    ).json()
    scrap_item = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={
            "sku": "STEEL-SCRAP",
            "name": "Steel Turnings Scrap",
            "item_type": "SCRAP",
            "base_unit_id": uom["id"],
            "valuation_method": "WEIGHTED_AVG",
            "inventory_asset_ledger_id": ledgers["SCRAP_INV"]["id"],
        },
    ).json()

    # Opening stock: 100 units @ Rs.100 = Rs.10,000
    doc_open = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "document_type": "OPENING_STOCK",
            "document_date": "2026-04-01",
            "lines": [
                {
                    "line_role": "IN",
                    "item_id": raw_item["id"],
                    "destination_godown_id": gd_raw["id"],
                    "txn_quantity": "100.0000",
                    "txn_unit_id": uom["id"],
                    "unit_cost": "100.0000",
                    "total_cost": "10000.0000",
                }
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{doc_open['id']}/post", headers=hdr).status_code == 200

    bom = client.post(
        f"/api/v1/companies/{cid}/inventory/boms",
        headers=hdr,
        json={
            "bom_code": "BOM-SHAFT",
            "name": "Drive Shaft BOM",
            "finished_item_id": fg_item["id"],
            "output_quantity": "1.0000",
            "output_unit_id": uom["id"],
            "components": [
                {
                    "component_item_id": raw_item["id"],
                    "quantity_per_batch": "2.0000",
                    "unit_id": uom["id"],
                    "scrap_percent": "0.00",
                    "default_godown_id": gd_raw["id"],
                }
            ],
        },
    ).json()

    # 1. Create Production Order for 10 shafts (planned RM = 20 rods)
    po = client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "cost_centre_id": centres["CC_JOB1"]["id"],
            "order_date": "2026-04-12",
            "bom_id": bom["id"],
            "planned_quantity": "10.0000",
            "source_godown_id": gd_raw["id"],
            "finished_godown_id": gd_fg["id"],
            "scrap_godown_id": gd_raw["id"],
        },
    )
    assert po.status_code == 201, po.text
    po_id = po.json()["id"]

    # 2. Issue 20 Steel Rods (@100 = 2,000 WIP)
    issued = client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders/{po_id}/issue-materials",
        headers=hdr,
        json={
            "issue_date": "2026-04-13",
            "lines": [{"item_id": raw_item["id"], "godown_id": gd_raw["id"], "txn_quantity": "20.0000"}],
        },
    )
    assert issued.status_code == 200, issued.text
    assert Decimal(issued.json()["wip_balance"]) == Decimal("2000.0000")

    # 3. Record Direct Labour (1,500) & Overhead (500) -> Total WIP = 4,000
    assert (
        client.post(
            f"/api/v1/companies/{cid}/manufacturing/production-orders/{po_id}/record-cost",
            headers=hdr,
            json={
                "cost_date": "2026-04-14",
                "cost_type": "DIRECT_LABOUR",
                "description": "CNC machining labour",
                "amount": "1500.00",
            },
        ).status_code
        == 200
    )
    ovh = client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders/{po_id}/record-cost",
        headers=hdr,
        json={
            "cost_date": "2026-04-14",
            "cost_type": "FACTORY_OVERHEAD",
            "description": "Power & tooling",
            "amount": "500.00",
        },
    )
    assert ovh.status_code == 200
    assert Decimal(ovh.json()["wip_balance"]) == Decimal("4000.0000")

    # 4. Complete 9 good FG units + 1 scrap unit (value 200) + 0.5 wastage (cost 150) => FG Total Cost = 4000 - 200 - 150 = 3650
    comp = client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders/{po_id}/complete",
        headers=hdr,
        json={
            "completion_date": "2026-04-16",
            "finished_godown_id": gd_fg["id"],
            "finished_qty": "9.0000",
            "scrap_item_id": scrap_item["id"],
            "scrap_godown_id": gd_raw["id"],
            "scrap_qty": "1.0000",
            "scrap_value": "200.00",
            "wastage_qty": "0.5000",
            "wastage_cost": "150.00",
            "wastage_reason": "Lathe setup burn",
            "mark_completed": True,
        },
    )
    assert comp.status_code == 200, comp.text
    c_data = comp.json()
    assert Decimal(c_data["total_finished_cost"]) == Decimal("3650.0000")
    assert Decimal(c_data["wip_balance"]) == Decimal("0.0000")

    # 5. Close Order & Verify WIP Report GL Reconciliation & Trial Balance
    closed = client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders/{po_id}/close",
        headers=hdr,
        json={"close_date": "2026-04-17"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"

    wip_rpt = client.get(f"/api/v1/companies/{cid}/manufacturing/reports/wip-job-costing").json()
    assert wip_rpt["reconciled"] is True
    assert Decimal(wip_rpt["gl_difference"]) == Decimal("0.0000")

    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True


def test_payroll_statutory_attendance_leave_gl_and_payments(client: TestClient) -> None:
    cid, hdr, fy_id, ledgers, centres = _setup_enterprise_company(client)

    # 1. Payroll Settings & Department linked to Cost Centre
    assert (
        client.put(
            f"/api/v1/companies/{cid}/payroll/settings",
            headers=hdr,
            json={
                "salary_expense_ledger_id": ledgers["SAL_EXP"]["id"],
                "employer_statutory_expense_ledger_id": ledgers["EMPR_STAT"]["id"],
                "salary_payable_ledger_id": ledgers["SAL_PAY"]["id"],
                "pf_payable_ledger_id": ledgers["PF_PAY"]["id"],
                "esi_payable_ledger_id": ledgers["ESI_PAY"]["id"],
                "pt_payable_ledger_id": ledgers["PT_PAY"]["id"],
                "tds_salary_payable_ledger_id": ledgers["TDS_PAY"]["id"],
                "default_payment_bank_ledger_id": ledgers["BANK01"]["id"],
            },
        ).status_code
        == 200
    )

    dept = client.post(
        f"/api/v1/companies/{cid}/payroll/departments",
        headers=hdr,
        json={"code": "ENG", "name": "Engineering", "cost_centre_id": centres["CC_ENG"]["id"]},
    ).json()

    # 2. Employee with PAN & Bank Masking validation
    bad_pan = client.post(
        f"/api/v1/companies/{cid}/payroll/employees",
        headers=hdr,
        json={
            "employee_code": "E999",
            "full_name": "Invalid PAN",
            "date_of_joining": "2026-04-01",
            "pan": "BADPAN",
        },
    )
    assert bad_pan.status_code == 422

    emp = client.post(
        f"/api/v1/companies/{cid}/payroll/employees",
        headers=hdr,
        json={
            "employee_code": "EMP001",
            "full_name": "Kavita Kulkarni",
            "department_id": dept["id"],
            "date_of_joining": "2026-04-01",
            "pan": "ABCPK1234L",
            "state_code": "27",
            "pf_applicable": True,
            "esi_applicable": False,
            "pt_applicable": True,
            "tds_applicable": False,
            "bank_account_number": "123456789012",
            "bank_ifsc": "HDFC0000123",
        },
    ).json()
    assert emp["bank_account_masked"].endswith("9012")
    assert "12345678" not in emp["bank_account_masked"]

    # 3. Components, Structure & Salary Assignment (Monthly Basic = 30,000 + HRA 50% = 15,000 => Gross 45,000 full month)
    comp_basic = client.post(
        f"/api/v1/companies/{cid}/payroll/components",
        headers=hdr,
        json={
            "code": "BASIC",
            "name": "Basic Pay",
            "component_type": "EARNING",
            "calculation_basis": "ATTENDANCE_PRORATED",
            "is_basic": True,
            "is_pf_wage": True,
        },
    ).json()
    comp_hra = client.post(
        f"/api/v1/companies/{cid}/payroll/components",
        headers=hdr,
        json={
            "code": "HRA",
            "name": "House Rent Allowance",
            "component_type": "EARNING",
            "calculation_basis": "PERCENT_OF_BASIC",
        },
    ).json()
    struct = client.post(
        f"/api/v1/companies/{cid}/payroll/salary-structures",
        headers=hdr,
        json={
            "code": "STR_STD",
            "name": "Standard Staff",
            "lines": [
                {"component_id": comp_basic["id"], "amount_or_percent": "0"},
                {"component_id": comp_hra["id"], "amount_or_percent": "50.00"},
            ],
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/companies/{cid}/payroll/salary-assignments",
            headers=hdr,
            json={
                "employee_id": emp["id"],
                "structure_id": struct["id"],
                "effective_from": "2026-04-01",
                "monthly_base_amount": "30000.00",
            },
        ).status_code
        == 201
    )

    # 4. Configurable EPF (12% capped at 15,000 = 1,800) & State PT Slab (fixed 200)
    assert (
        client.post(
            f"/api/v1/companies/{cid}/payroll/statutory-rules",
            headers=hdr,
            json={
                "rule_code": "EPF_STD",
                "name": "Configured EPF Rule",
                "statutory_type": "EPF",
                "effective_from": "2026-04-01",
                "employee_rate_percent": "12.00",
                "employer_rate_percent": "12.00",
                "wage_ceiling": "15000.00",
                "official_reference": "User Configured — Verify EPFO",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/companies/{cid}/payroll/statutory-rules",
            headers=hdr,
            json={
                "rule_code": "PT_MH",
                "name": "Configured State PT",
                "statutory_type": "PT",
                "state_code": "27",
                "effective_from": "2026-04-01",
                "fixed_employee_amount": "200.00",
                "min_gross_threshold": "10000.00",
            },
        ).status_code
        == 201
    )

    # 5. Log 3 LOP days (1 Approved Unpaid Leave day + 2 Absent Attendance days => 27/30 payable days => 90% pay = 40,500 gross)
    lt_unpaid = client.post(
        f"/api/v1/companies/{cid}/payroll/leave-types",
        headers=hdr,
        json={"code": "LOP", "name": "Loss of Pay", "is_paid": False, "annual_quota_days": "0"},
    ).json()
    lr = client.post(
        f"/api/v1/companies/{cid}/payroll/leave-requests",
        headers=hdr,
        json={
            "employee_id": emp["id"],
            "leave_type_id": lt_unpaid["id"],
            "from_date": "2026-04-05",
            "to_date": "2026-04-05",
            "days_count": "1.00",
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/companies/{cid}/payroll/leave-requests/{lr['id']}/decide",
            headers=hdr,
            json={"approve": True},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/companies/{cid}/payroll/attendance",
            headers=hdr,
            json={
                "entries": [
                    {"employee_id": emp["id"], "attendance_date": "2026-04-10", "status": "ABSENT"},
                    {"employee_id": emp["id"], "attendance_date": "2026-04-11", "status": "ABSENT"},
                ]
            },
        ).status_code
        == 200
    )

    # 6. Calculate -> Approve -> Post Payroll Run
    run = client.post(
        f"/api/v1/companies/{cid}/payroll/runs",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "pay_period_start": "2026-04-01",
            "pay_period_end": "2026-04-30",
            "posting_date": "2026-04-30",
        },
    )
    assert run.status_code == 201, run.text
    r_data = run.json()
    assert Decimal(r_data["total_gross_earnings"]) == Decimal("40500.0000")
    line0 = r_data["lines"][0]
    assert Decimal(line0["lop_days"]) == Decimal("3.00")
    assert Decimal(line0["pf_employee"]) == Decimal("1800.0000")
    assert Decimal(line0["pt_amount"]) == Decimal("200.0000")
    assert Decimal(line0["net_pay"]) == Decimal("38500.0000")

    run_id = r_data["id"]
    assert client.post(f"/api/v1/companies/{cid}/payroll/runs/{run_id}/approve", headers=hdr).status_code == 200
    posted = client.post(f"/api/v1/companies/{cid}/payroll/runs/{run_id}/post", headers=hdr)
    assert posted.status_code == 200, posted.text
    p_data = posted.json()
    assert p_data["voucher_id"] is not None

    # 7. Pay Net Salary liability -> ensure paid lock blocks silent reversal + GL reconciles
    net_liab = next(l for l in p_data["liabilities"] if l["liability_type"] == "NET_SALARY")
    paid_res = client.post(
        f"/api/v1/companies/{cid}/payroll/liabilities/{net_liab['id']}/pay",
        headers=hdr,
        json={"payment_date": "2026-05-02", "amount": net_liab["balance_due"], "payment_reference": "NEFT-001"},
    )
    assert paid_res.status_code == 200, paid_res.text

    rev_blocked = client.post(
        f"/api/v1/companies/{cid}/payroll/runs/{run_id}/reverse",
        headers=hdr,
        json={"reason": "Should fail because salary paid"},
    )
    assert rev_blocked.status_code == 409

    recon = client.get(f"/api/v1/companies/{cid}/payroll/reports/reconciliation").json()
    assert recon["reconciled"] is True
    assert Decimal(recon["total_difference"]) == Decimal("0.0000")

    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True

    # 8. Cross-tenant isolation test
    reg2 = client.post(
        "/api/v1/auth/register",
        json={
            "email": "intruder.ops@example.com",
            "full_name": "Intruder User",
            "password": "StrongPassword!123",
            "organization_name": "Other Org",
        },
    )
    assert reg2.status_code == 201
    assert client.get(f"/api/v1/companies/{cid}/payroll/employees").status_code == 403
    assert client.get(f"/api/v1/companies/{cid}/costing/budgets").status_code == 403
    assert client.get(f"/api/v1/companies/{cid}/manufacturing/production-orders").status_code == 403
