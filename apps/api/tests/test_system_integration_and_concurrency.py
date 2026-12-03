"""Full-system cross-module integration, security hardening, production config & idempotency concurrency tests."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_production_security_settings_and_headers_enforced() -> None:
    """Ensure insecure dev defaults fail fast in production and security headers attach to responses."""
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            environment="production",
            secret_key="a-very-strong-random-production-secret-key-over-32-chars",
            session_cookie_secure=True,
            database_url="postgresql+psycopg://ledgerforge:ledgerforge_dev_change_me@pg:5432/ledgerforge",
        )

    with pytest.raises(ValueError, match="Wildcard CORS"):
        Settings(
            environment="production",
            secret_key="a-very-strong-random-production-secret-key-over-32-chars",
            session_cookie_secure=True,
            database_url="postgresql+psycopg://app:StrongProdPass99@pg.internal:5432/ledgerforge?sslmode=require",
            allowed_origins="*",
        )

    prod_settings = Settings(
        environment="test",
        secret_key="a-very-strong-random-production-secret-key-over-32-chars",
        session_cookie_secure=True,
        enable_hsts=True,
        allowed_origins="https://erp.example.com",
    )
    app = create_app(prod_settings)
    local_client = TestClient(app)

    live = local_client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"
    assert live.headers["X-Content-Type-Options"] == "nosniff"
    assert live.headers["X-Frame-Options"] == "DENY"
    assert "Strict-Transport-Security" in live.headers
    assert "X-Request-ID" in live.headers

    metrics = local_client.get("/api/v1/health/metrics")
    assert metrics.status_code == 200
    assert metrics.json()["uptime_seconds"] >= 0


def test_end_to_end_cross_module_accounting_reconciliation_and_isolation(client: TestClient) -> None:
    """Verify full ERP lifecycle across Auth, Masters, GL, Inventory, Mfg, Payroll, Costing & Financial Statements."""
    # 1. Tenant onboarding + company + FY setup
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "erp.integrator@example.com",
            "full_name": "Siddharth Rao",
            "password": "StrongPassword!123",
            "organization_name": "Rao Industrial Group",
        },
    )
    assert reg.status_code == 201
    csrf = client.cookies.get("lf_csrf")
    assert csrf
    hdr = {"X-CSRF-Token": csrf}

    comp = client.post(
        "/api/v1/companies",
        headers=hdr,
        json={
            "name": "Rao Engineering Pvt Ltd",
            "code": "REPL",
            "country_code": "IN",
            "base_currency": "INR",
            "timezone": "Asia/Kolkata",
            "books_beginning_from": "2026-04-01",
            "pan": "AAACR1234F",
            "state_code": "27",
        },
    ).json()
    cid = comp["id"]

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
    fy_id = fy["id"]

    # 2. Seed masters & balanced opening balances
    groups = {g["code"]: g for g in client.get(f"/api/v1/companies/{cid}/account-groups").json()}
    ledger_specs = [
        ("BANK01", "ICICI Current A/c", "BANK", "BANK", {"amount": "1500000.00", "direction": "DEBIT"}),
        ("CAP01", "Paid-up Capital", "CAPITAL", "GENERAL", {"amount": "1500000.00", "direction": "CREDIT"}),
        ("CASH01", "Petty Cash", "CASH", "CASH", None),
        ("CUST01", "Titan Motors Ltd", "DEBTORS", "DEBTOR", None),
        ("SALES01", "Manufactured Goods Sales", "SALES", "INCOME", None),
        ("RENT_EXP", "Factory Rent", "IND_EXP", "EXPENSE", None),
        ("RM_INV", "Raw Material Inventory", "CUR_AST", "ASSET", None),
        ("WIP_INV", "Manufacturing WIP", "CUR_AST", "ASSET", None),
        ("FG_INV", "Finished Goods Inventory", "CUR_AST", "ASSET", None),
        ("STK_ADJ", "Inventory Adjustment / Opening", "IND_EXP", "EXPENSE", None),
        ("LAB_ABS", "Direct Labour Absorbed", "DIR_EXP", "EXPENSE", None),
        ("SAL_EXP", "Salaries & Wages", "IND_EXP", "EXPENSE", None),
        ("SAL_PAY", "Net Salary Payable", "CUR_LIA", "LIABILITY", None),
        ("PF_PAY", "EPF Payable", "TAX_LIA", "TAX", None),
    ]
    ledgers: dict[str, dict] = {}
    for code, name, grp_code, ltype, ob in ledger_specs:
        grp = groups.get(grp_code) or next(iter(groups.values()))
        r = client.post(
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
        assert r.status_code == 201, r.text
        ledgers[code] = r.json()

    # 3. Journal + Sales voucher with idempotency check
    v1 = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "voucher_type": "CONTRA",
            "voucher_date": "2026-04-02",
            "posting_date": "2026-04-02",
            "currency_code": "INR",
            "exchange_rate": "1.000000",
            "narration": "Cash withdrawal",
            "lines": [
                {"ledger_id": ledgers["CASH01"]["id"], "debit_amount": "50000.00", "credit_amount": "0.00"},
                {"ledger_id": ledgers["BANK01"]["id"], "debit_amount": "0.00", "credit_amount": "50000.00"},
            ],
        },
    ).json()
    p1 = client.post(
        f"/api/v1/companies/{cid}/vouchers/{v1['id']}/post",
        headers={**hdr, "Idempotency-Key": "sys-int-v1"},
    )
    assert p1.status_code == 200
    # Replaying identical idempotency key returns identical voucher without double posting
    p1_dup = client.post(
        f"/api/v1/companies/{cid}/vouchers/{v1['id']}/post",
        headers={**hdr, "Idempotency-Key": "sys-int-v1"},
    )
    assert p1_dup.status_code == 200
    assert p1_dup.json()["voucher_number"] == p1.json()["voucher_number"]

    # 4. Sales voucher for revenue recognition
    v2 = client.post(
        f"/api/v1/companies/{cid}/vouchers",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "voucher_type": "SALES",
            "voucher_date": "2026-04-10",
            "posting_date": "2026-04-10",
            "currency_code": "INR",
            "exchange_rate": "1.000000",
            "narration": "Initial batch sale",
            "lines": [
                {"ledger_id": ledgers["CUST01"]["id"], "debit_amount": "120000.00", "credit_amount": "0.00"},
                {"ledger_id": ledgers["SALES01"]["id"], "debit_amount": "0.00", "credit_amount": "120000.00"},
            ],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/vouchers/{v2['id']}/post", headers=hdr).status_code == 200

    # 5. Inventory + Manufacturing Production Order WIP cycle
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
        },
    ).status_code == 200

    uom = client.post(
        f"/api/v1/companies/{cid}/inventory/units",
        headers=hdr,
        json={"symbol": "PCS", "formal_name": "Pieces"},
    ).json()
    gd = client.post(f"/api/v1/companies/{cid}/inventory/godowns", headers=hdr, json={"code": "MAIN", "name": "Main Plant"}).json()
    rm = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={"sku": "RM-AL", "name": "Aluminium Billet", "item_type": "RAW_MATERIAL", "base_unit_id": uom["id"], "inventory_asset_ledger_id": ledgers["RM_INV"]["id"]},
    ).json()
    fg = client.post(
        f"/api/v1/companies/{cid}/inventory/items",
        headers=hdr,
        json={"sku": "FG-GEAR", "name": "Precision Gear", "item_type": "FINISHED_GOOD", "base_unit_id": uom["id"], "inventory_asset_ledger_id": ledgers["FG_INV"]["id"]},
    ).json()
    open_doc = client.post(
        f"/api/v1/companies/{cid}/inventory/documents",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "document_type": "OPENING_STOCK",
            "document_date": "2026-04-01",
            "lines": [{"line_role": "IN", "item_id": rm["id"], "destination_godown_id": gd["id"], "txn_quantity": "50.0000", "txn_unit_id": uom["id"], "unit_cost": "200.0000", "total_cost": "10000.0000"}],
        },
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/inventory/documents/{open_doc['id']}/post", headers=hdr).status_code == 200

    po = client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders",
        headers=hdr,
        json={
            "financial_year_id": fy_id,
            "order_date": "2026-04-12",
            "finished_item_id": fg["id"],
            "output_unit_id": uom["id"],
            "planned_quantity": "10.0000",
            "source_godown_id": gd["id"],
            "finished_godown_id": gd["id"],
            "components": [{"component_item_id": rm["id"], "unit_id": uom["id"], "planned_qty": "10.0000"}],
        },
    ).json()
    assert client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders/{po['id']}/issue-materials",
        headers=hdr,
        json={"issue_date": "2026-04-12", "lines": [{"item_id": rm["id"], "godown_id": gd["id"], "txn_quantity": "10.0000"}]},
    ).status_code == 200
    assert client.post(
        f"/api/v1/companies/{cid}/manufacturing/production-orders/{po['id']}/complete",
        headers=hdr,
        json={"completion_date": "2026-04-14", "finished_godown_id": gd["id"], "finished_qty": "10.0000", "mark_completed": True},
    ).status_code == 200

    # 6. Payroll run + GL posting
    assert client.put(
        f"/api/v1/companies/{cid}/payroll/settings",
        headers=hdr,
        json={"salary_expense_ledger_id": ledgers["SAL_EXP"]["id"], "salary_payable_ledger_id": ledgers["SAL_PAY"]["id"], "pf_payable_ledger_id": ledgers["PF_PAY"]["id"], "default_payment_bank_ledger_id": ledgers["BANK01"]["id"]},
    ).status_code == 200
    emp = client.post(
        f"/api/v1/companies/{cid}/payroll/employees",
        headers=hdr,
        json={"employee_code": "E01", "full_name": "Plant Supervisor", "date_of_joining": "2026-04-01", "pf_applicable": False, "pt_applicable": False},
    ).json()
    comp_basic = client.post(
        f"/api/v1/companies/{cid}/payroll/components",
        headers=hdr,
        json={"code": "BASIC", "name": "Basic", "component_type": "EARNING", "calculation_basis": "FIXED", "is_basic": True},
    ).json()
    st = client.post(
        f"/api/v1/companies/{cid}/payroll/salary-structures",
        headers=hdr,
        json={"code": "STD", "name": "Fixed Salary", "lines": [{"component_id": comp_basic["id"], "amount_or_percent": "25000.00"}]},
    ).json()
    client.post(
        f"/api/v1/companies/{cid}/payroll/salary-assignments",
        headers=hdr,
        json={"employee_id": emp["id"], "structure_id": st["id"], "effective_from": "2026-04-01", "monthly_base_amount": "25000.00"},
    )
    run = client.post(
        f"/api/v1/companies/{cid}/payroll/runs",
        headers=hdr,
        json={"financial_year_id": fy_id, "pay_period_start": "2026-04-01", "pay_period_end": "2026-04-30", "posting_date": "2026-04-30"},
    ).json()
    assert client.post(f"/api/v1/companies/{cid}/payroll/runs/{run['id']}/post", headers=hdr).status_code == 200

    # 7. Verify ALL Accounting & Subledger Reconciliation Identities
    tb = client.get(f"/api/v1/companies/{cid}/reports/trial-balance").json()
    assert tb["is_balanced"] is True
    assert Decimal(tb["total_closing_debit"]) == Decimal(tb["total_closing_credit"])

    bs = client.get(f"/api/v1/companies/{cid}/reports/balance-sheet").json()
    assert bs["is_reconciled"] is True

    pl = client.get(f"/api/v1/companies/{cid}/reports/profit-and-loss").json()
    assert Decimal(pl["total_income"]) == Decimal("120000.0000")

    wip_recon = client.get(f"/api/v1/companies/{cid}/manufacturing/reports/wip-job-costing").json()
    assert wip_recon["reconciled"] is True

    pay_recon = client.get(f"/api/v1/companies/{cid}/payroll/reports/reconciliation").json()
    assert pay_recon["reconciled"] is True

    # 8. Cross-tenant isolation verification across protected ERP endpoints
    reg2 = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "full_name": "External Attacker",
            "password": "StrongPassword!123",
            "organization_name": "Attacker Org",
        },
    )
    assert reg2.status_code == 201
    for protected_url in [
        f"/api/v1/companies/{cid}/vouchers",
        f"/api/v1/companies/{cid}/reports/trial-balance",
        f"/api/v1/companies/{cid}/reports/balance-sheet",
        f"/api/v1/companies/{cid}/inventory/items",
        f"/api/v1/companies/{cid}/manufacturing/production-orders",
        f"/api/v1/companies/{cid}/payroll/runs",
        f"/api/v1/companies/{cid}/costing/budgets",
    ]:
        res = client.get(protected_url)
        assert res.status_code == 404, f"Expected 404 on {protected_url}, got {res.status_code}"
