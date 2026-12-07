"""Comprehensive two-year ERP dataset seeder for FY 2024-25 and FY 2025-26.

Populates every LedgerForge ERP module through real FastAPI API endpoints so
double-entry GL invariants, sequential voucher numbering, GST/TDS subledgers,
FIFO stock valuation layers, WIP manufacturing jobs, payroll accruals, banking
encryption/reconciliation, and suspense queues remain 100% authentic.

Usage (from ``apps/api``):
    python -m app.seed_full_demo
"""

from __future__ import annotations

import argparse
import logging
import os
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.database import Base, SessionLocal, engine
from app.main import create_app
from app.modules.auth.models import User
from app.modules.gst.validators import compute_gstin_check_digit
from app.modules.tenants.models import Organization

DEMO_EMAIL = os.environ.get("LEDGERFORGE_DEMO_EMAIL", "demo@ledgerforge.example")
DEMO_PASSWORD = os.environ.get(
    "LEDGERFORGE_DEMO_PASS", "LedgerDemo!2026"
)  # noqa: S105
DEMO_FULL_NAME = "Aarav Deshmukh (CFO)"
DEMO_ORG_NAME = "Horizon Precision Group"
DEMO_COMPANY_NAME = "Horizon Precision Engineering Pvt Ltd"
DEMO_COMPANY_CODE = "HPEPL"


def _make_gstin(state: str, pan: str, entity: str = "1") -> str:
    """Return a mathematically valid 15-character GSTIN with check digit."""
    prefix14 = f"{state}{pan}{entity}Z"
    return f"{prefix14}{compute_gstin_check_digit(prefix14)}"


def _last_day_of_month(year: int, month: int) -> date:
    """Return calendar last day for ``(year, month)``."""
    if month == 12:
        return date(year, 12, 31)
    return date(year, month + 1, 1) - timedelta(days=1)


def _fy_months(start_year: int) -> list[tuple[int, int]]:
    """Return the 12 ``(year, month)`` tuples from April to March."""
    return [(start_year, m) for m in range(4, 13)] + [
        (start_year + 1, m) for m in range(1, 4)
    ]


def _must(
    res: Any, expected_status: int | tuple[int, ...] = (200, 201), label: str = ""
) -> Any:
    """Assert HTTP status code and return parsed JSON response."""
    allowed = (
        (expected_status,) if isinstance(expected_status, int) else expected_status
    )
    if res.status_code not in allowed:
        ctx = f" [{label}]" if label else ""
        raise RuntimeError(
            f"Seed API call failed{ctx}: HTTP {res.status_code} -> {res.text}"
        )
    if res.content:
        return res.json()
    return {}


class FullDemoSeeder:
    """Orchestrates end-to-end two-year LedgerForge demo data generation."""

    def __init__(
        self,
        client: TestClient | httpx.Client,
        *,
        email: str = DEMO_EMAIL,
        password: str = DEMO_PASSWORD,
        org_name: str = DEMO_ORG_NAME,
    ) -> None:
        self.client = client
        self.email = email
        self.password = password
        self.org_name = org_name
        self.hdr: dict[str, str] = {}
        self.cid: str = ""
        self.fy24_id: str = ""
        self.fy25_id: str = ""
        self.ledgers: dict[str, dict[str, Any]] = {}
        self.centres: dict[str, dict[str, Any]] = {}
        self.gst_parties: dict[str, dict[str, Any]] = {}
        self.tds_parties: dict[str, dict[str, Any]] = {}
        self.tds_rules: dict[str, dict[str, Any]] = {}
        self.tax_rules: dict[str, dict[str, Any]] = {}
        self.hsn_map: dict[str, dict[str, Any]] = {}
        self.banks: dict[str, dict[str, Any]] = {}
        self.csv_mapping_id: str = ""
        self.cheque_leaves: list[dict[str, Any]] = []
        self.cheque_idx = 0
        self.uoms: dict[str, dict[str, Any]] = {}
        self.godowns: dict[str, dict[str, Any]] = {}
        self.items: dict[str, dict[str, Any]] = {}
        self.boms: dict[str, dict[str, Any]] = {}
        self.employees: list[dict[str, Any]] = []
        self.branches: dict[str, dict[str, Any]] = {}

    def _post(self, path: str, payload: dict[str, Any], label: str = "") -> Any:
        return _must(
            self.client.post(path, headers=self.hdr, json=payload),
            (200, 201),
            label or path,
        )

    def _post_form(
        self,
        path: str,
        data: dict[str, str],
        files: dict[str, tuple[str, bytes, str]],
        label: str = "",
    ) -> Any:
        return _must(
            self.client.post(path, headers=self.hdr, data=data, files=files),
            (200, 201),
            label or path,
        )

    def _put(self, path: str, payload: dict[str, Any], label: str = "") -> Any:
        return _must(
            self.client.put(path, headers=self.hdr, json=payload),
            (200, 201),
            label or path,
        )

    def _patch(self, path: str, payload: dict[str, Any], label: str = "") -> Any:
        return _must(
            self.client.patch(path, headers=self.hdr, json=payload),
            (200, 201),
            label or path,
        )

    def _get(self, path: str, label: str = "") -> Any:
        return _must(self.client.get(path), 200, label or path)

    def register_and_create_company(self) -> None:
        """Register demo CFO organization, primary company, branches, and FY 2024-25."""
        reg_res = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": self.email,
                "full_name": DEMO_FULL_NAME,
                "password": self.password,
                "organization_name": self.org_name,
            },
        )
        reg = _must(reg_res, 201, "register demo user")
        csrf = (
            reg_res.cookies.get("lf_csrf")
            or (reg.get("csrf_token") if isinstance(reg, dict) else None)
            or self.client.cookies.get("lf_csrf")
            or ""
        )
        self.hdr = {"X-CSRF-Token": str(csrf)}

        comp = self._post(
            "/api/v1/companies",
            {
                "name": DEMO_COMPANY_NAME,
                "code": DEMO_COMPANY_CODE,
                "country_code": "IN",
                "base_currency": "INR",
                "timezone": "Asia/Kolkata",
                "books_beginning_from": "2024-04-01",
                "pan": "AABCH4821F",
                "gstin": _make_gstin("27", "AABCH4821F"),
                "state_code": "27",
            },
            "create primary company",
        )
        self.cid = comp["id"]

        fy24 = self._post(
            f"/api/v1/companies/{self.cid}/financial-years",
            {
                "label": "FY 2024-25",
                "start_date": "2024-04-01",
                "end_date": "2025-03-31",
                "is_default": True,
            },
            "create FY 2024-25",
        )
        self.fy24_id = fy24["id"]

        ho = self._post(
            f"/api/v1/companies/{self.cid}/branches",
            {
                "code": "HO",
                "name": "Mumbai Head Office",
                "state_code": "27",
                "is_head_office": True,
            },
            "branch HO",
        )
        pnq = self._post(
            f"/api/v1/companies/{self.cid}/branches",
            {
                "code": "PNQ",
                "name": "Pune Chakan CNC Plant",
                "state_code": "27",
                "is_head_office": False,
            },
            "branch PNQ",
        )
        self.branches = {"HO": ho, "PNQ": pnq}

    def setup_masters(self) -> None:
        """Create Chart of Accounts, Cost Centres, GST, TDS, Banking, Inventory, and Payroll."""
        groups_list = self._get(
            f"/api/v1/companies/{self.cid}/account-groups", "list account groups"
        )
        groups = {g["code"]: g for g in groups_list}

        def grp_id(code: str) -> str:
            if code in groups:
                return str(groups[code]["id"])
            return str(groups_list[0]["id"])

        # Balanced initial opening balances as on 2024-04-01:
        # Assets Dr 26,00,000 == Equity Cr 26,00,000
        ledger_specs: list[
            tuple[str, str, str, str, bool, dict[str, str] | None]
        ] = [
            (
                "HDFC_CA",
                "HDFC Bank Primary Current A/c",
                "BANK",
                "BANK",
                False,
                {
                    "financial_year_id": self.fy24_id,
                    "amount": "1850000.00",
                    "direction": "DEBIT",
                },
            ),
            (
                "SBI_CA",
                "SBI Working Capital Current A/c",
                "BANK",
                "BANK",
                False,
                {
                    "financial_year_id": self.fy24_id,
                    "amount": "625000.00",
                    "direction": "DEBIT",
                },
            ),
            (
                "CASH_HO",
                "Head Office Petty Cash",
                "CASH",
                "CASH",
                False,
                {
                    "financial_year_id": self.fy24_id,
                    "amount": "125000.00",
                    "direction": "DEBIT",
                },
            ),
            (
                "SHARE_CAP",
                "Paid-up Equity Share Capital",
                "CAPITAL",
                "EQUITY",
                False,
                {
                    "financial_year_id": self.fy24_id,
                    "amount": "2600000.00",
                    "direction": "CREDIT",
                },
            ),
            ("RET_EARN", "Retained Earnings & Reserves", "CAPITAL", "EQUITY", False, None),
            ("CUST_TATA", "Tata Precision Systems Ltd", "DEBTORS", "DEBTOR", True, None),
            ("CUST_BOSCH", "Bosch Mobility Solutions India Ltd", "DEBTORS", "DEBTOR", True, None),
            ("CUST_BHARAT", "Bharat Forge Components Ltd", "DEBTORS", "DEBTOR", True, None),
            ("CUST_ASHOK", "Ashok Leyland Heavy Parts Ltd", "DEBTORS", "DEBTOR", True, None),
            ("VEND_STEEL", "Jindal Alloy Steels Ltd", "CREDITORS", "CREDITOR", True, None),
            ("VEND_ALUM", "Hindalco Extrusions Ltd", "CREDITORS", "CREDITOR", True, None),
            ("VEND_LOGI", "BlueDart Industrial Freight Pvt Ltd", "CREDITORS", "CREDITOR", True, None),
            ("VEND_CONS", "KPMG Industrial Advisory LLP", "CREDITORS", "CREDITOR", True, None),
            ("VEND_NOPAN", "Shree Ganesh Cartage Contractor", "CREDITORS", "CREDITOR", True, None),
            ("CGST_OUT", "Output CGST Payable", "TAX_LIA", "TAX", False, None),
            ("SGST_OUT", "Output SGST Payable", "TAX_LIA", "TAX", False, None),
            ("IGST_OUT", "Output IGST Payable", "TAX_LIA", "TAX", False, None),
            ("CGST_IN", "Input CGST Credit", "CUR_AST", "TAX", False, None),
            ("SGST_IN", "Input SGST Credit", "CUR_AST", "TAX", False, None),
            ("IGST_IN", "Input IGST Credit", "CUR_AST", "TAX", False, None),
            ("TDS_194C", "TDS Payable u/s 194C & 194J", "TAX_LIA", "TAX", False, None),
            ("TDS_SAL_PAY", "TDS on Salary Payable", "TAX_LIA", "TAX", False, None),
            ("PF_PAY", "EPF Employer & Employee Payable", "TAX_LIA", "TAX", False, None),
            ("ESI_PAY", "ESIC Payable", "TAX_LIA", "TAX", False, None),
            ("PT_PAY", "Maharashtra Professional Tax Payable", "TAX_LIA", "TAX", False, None),
            ("ROUNDOFF", "Invoice Rounding Adjustment", "IND_EXP", "EXPENSE", False, None),
            ("RM_INV", "Raw Material Inventory", "CUR_AST", "ASSET", False, None),
            ("WIP_INV", "Manufacturing Work-in-Progress", "CUR_AST", "ASSET", False, None),
            ("FG_INV", "Finished Goods Inventory", "CUR_AST", "ASSET", False, None),
            ("SCRAP_INV", "Recoverable Metal Scrap Stock", "CUR_AST", "ASSET", False, None),
            ("STK_ADJ", "Inventory Adjustment & Opening Equity", "IND_EXP", "EXPENSE", False, None),
            ("COGS_EXP", "Cost of Goods Sold", "DIR_EXP", "EXPENSE", False, None),
            ("LAB_ABS", "Direct Labour Absorbed", "DIR_EXP", "EXPENSE", False, None),
            ("OVH_ABS", "Factory Overhead Absorbed", "DIR_EXP", "EXPENSE", False, None),
            ("WASTE_EXP", "Production Wastage & Spoilage Loss", "DIR_EXP", "EXPENSE", False, None),
            ("MFG_VAR", "Manufacturing Cost Variance", "DIR_EXP", "EXPENSE", False, None),
            ("SALES_DOM", "Domestic Precision Components Sales", "SALES", "INCOME", False, None),
            ("SALES_EXP", "Inter-State Industrial Equipment Sales", "SALES", "INCOME", False, None),
            ("PUR_RM", "Raw Material & Steel Purchases", "DIR_EXP", "EXPENSE", False, None),
            ("FAC_RENT", "Pune Chakan Factory Lease Rent", "IND_EXP", "EXPENSE", False, None),
            ("POWER_FUEL", "Industrial Power & CNC Utilities", "DIR_EXP", "EXPENSE", False, None),
            ("FREIGHT_IN", "Inward Freight & Cartage", "DIR_EXP", "EXPENSE", False, None),
            ("PROF_FEES", "Engineering & Statutory Consultancy", "IND_EXP", "EXPENSE", False, None),
            ("SAL_EXP", "Salaries, Wages & Bonus", "IND_EXP", "EXPENSE", False, None),
            ("EMPR_STAT", "Employer Statutory PF Contributions", "IND_EXP", "EXPENSE", False, None),
            ("SAL_PAY", "Net Salary Payable", "CUR_LIA", "LIABILITY", False, None),
            ("BANK_CHG", "Bank Charges & RTGS Fees", "IND_EXP", "EXPENSE", False, None),
            ("SUSPENSE_CL", "Suspense & Unclassified Clearing A/c", "CUR_LIA", "LIABILITY", False, None),
        ]

        for code, name, grp_code, ltype, bill_by_bill, ob in ledger_specs:
            self.ledgers[code] = self._post(
                f"/api/v1/companies/{self.cid}/ledgers",
                {
                    "account_group_id": grp_id(grp_code),
                    "code": code,
                    "name": name,
                    "ledger_type": ltype,
                    "allow_cost_centre": True,
                    "maintain_bill_by_bill": bill_by_bill,
                    "opening_balance": ob,
                },
                f"ledger {code}",
            )

        # Cost Categories & Centres
        cat_dept = self._post(
            f"/api/v1/companies/{self.cid}/cost-categories",
            {
                "code": "DEPT",
                "name": "Operating Departments",
                "allocate_revenue": True,
                "allocate_non_revenue": True,
            },
            "cost cat DEPT",
        )
        cat_proj = self._post(
            f"/api/v1/companies/{self.cid}/cost-categories",
            {
                "code": "PROJ",
                "name": "OEM Manufacturing Programs",
                "allocate_revenue": True,
                "allocate_non_revenue": False,
            },
            "cost cat PROJ",
        )
        for cat_id, code, name, ctype, est_rev, est_cost, mgr in [
            (cat_dept["id"], "CC_PLANT", "Pune CNC Production Plant", "DEPARTMENT", "0.00", "2400000.00", "Vikram Kulkarni"),
            (cat_dept["id"], "CC_SALES", "Enterprise Sales & Marketing", "DEPARTMENT", "0.00", "850000.00", "Ananya Nair"),
            (cat_dept["id"], "CC_RD", "Tooling & R&D Engineering", "DEPARTMENT", "0.00", "620000.00", "Rohan Deshmukh"),
            (cat_proj["id"], "CC_AUTO", "OEM Drive Line Program", "PROJECT", "6500000.00", "3200000.00", "Meera Iyer"),
            (cat_proj["id"], "CC_EV", "EV Powertrain Housing Program", "PROJECT", "5800000.00", "2900000.00", "Siddharth Rao"),
        ]:
            cc = self._post(
                f"/api/v1/companies/{self.cid}/cost-centres",
                {"category_id": cat_id, "code": code, "name": name},
                f"cost centre {code}",
            )
            self.centres[code] = cc
            self._put(
                f"/api/v1/companies/{self.cid}/costing/profiles",
                {
                    "cost_centre_id": cc["id"],
                    "centre_type": ctype,
                    "project_status": "ACTIVE",
                    "estimated_revenue": est_rev,
                    "estimated_cost": est_cost,
                    "manager_name": mgr,
                },
                f"costing profile {code}",
            )

        # GST Settings, Parties, HSN/SAC & Rules
        self._put(
            f"/api/v1/companies/{self.cid}/gst/settings",
            {
                "gstin": _make_gstin("27", "AABCH4821F"),
                "state_code": "27",
                "registration_type": "REGULAR",
                "output_cgst_ledger_id": self.ledgers["CGST_OUT"]["id"],
                "output_sgst_ledger_id": self.ledgers["SGST_OUT"]["id"],
                "output_igst_ledger_id": self.ledgers["IGST_OUT"]["id"],
                "input_cgst_ledger_id": self.ledgers["CGST_IN"]["id"],
                "input_sgst_ledger_id": self.ledgers["SGST_IN"]["id"],
                "input_igst_ledger_id": self.ledgers["IGST_IN"]["id"],
                "round_off_ledger_id": self.ledgers["ROUNDOFF"]["id"],
                "rule_verification_status": "VERIFIED_BY_PRACTITIONER",
                "verified_by_note": "Configured demo GST tax ledgers",
            },
            "gst settings",
        )

        party_specs = [
            ("CUST_TATA", "CUSTOMER", "Tata Precision Systems Ltd", "27", "AAACT2727Q"),
            ("CUST_BOSCH", "CUSTOMER", "Bosch Mobility Solutions India Ltd", "29", "AAACB1122K"),
            ("CUST_BHARAT", "CUSTOMER", "Bharat Forge Components Ltd", "27", "AAACB4321D"),
            ("CUST_ASHOK", "CUSTOMER", "Ashok Leyland Heavy Parts Ltd", "33", "AAACA7788M"),
            ("VEND_STEEL", "SUPPLIER", "Jindal Alloy Steels Ltd", "27", "AAACJ8811R"),
            ("VEND_ALUM", "SUPPLIER", "Hindalco Extrusions Ltd", "24", "AAACH9012P"),
            ("VEND_LOGI", "SUPPLIER", "BlueDart Industrial Freight Pvt Ltd", "27", "AAACB5544E"),
            ("VEND_CONS", "SUPPLIER", "KPMG Industrial Advisory LLP", "27", "AAAFK6677N"),
        ]
        for lcode, ptype, legal_name, st_code, pan in party_specs:
            self.gst_parties[lcode] = self._post(
                f"/api/v1/companies/{self.cid}/gst/parties",
                {
                    "ledger_id": self.ledgers[lcode]["id"],
                    "party_type": ptype,
                    "code": lcode,
                    "legal_name": legal_name,
                    "registration_type": "REGULAR",
                    "gstin": _make_gstin(st_code, pan),
                    "pan": pan,
                    "state_code": st_code,
                    "credit_days": 30,
                },
                f"gst party {lcode}",
            )

        for code, stype, desc, uqc, rcode in [
            ("8483", "GOODS", "Transmission Shafts, Gears and EV Housings", "NOS", "GST_GEARS_18"),
            ("7228", "GOODS", "Alloy Steel Rods and Bars", "KGS", "GST_STEEL_18"),
            ("7604", "GOODS", "Extruded Aluminium Billets", "KGS", "GST_ALUM_18"),
            ("9983", "SERVICES", "Engineering and Advisory Services", "OTH", "GST_SERV_18"),
        ]:
            hsn = self._post(
                f"/api/v1/companies/{self.cid}/gst/hsn-sac",
                {
                    "code": code,
                    "supply_type": stype,
                    "description": desc,
                    "uqc": uqc,
                },
                f"hsn {code}",
            )
            self.hsn_map[code] = hsn
            self.tax_rules[code] = self._post(
                f"/api/v1/companies/{self.cid}/gst/tax-rules",
                {
                    "rule_code": rcode,
                    "version": 1,
                    "hsn_sac_id": hsn["id"],
                    "supply_type": stype,
                    "taxability": "TAXABLE",
                    "cgst_rate": "9.0",
                    "sgst_rate": "9.0",
                    "igst_rate": "18.0",
                    "cess_rate": "0.0",
                    "effective_from": "2024-04-01",
                    "itc_eligible_default": True,
                },
                f"tax rule {code}",
            )

        # TDS Settings, Deductees & Section Rules
        self._put(
            f"/api/v1/companies/{self.cid}/tds/settings",
            {
                "tan": "MUMH12345B",
                "pan": "AABCH4821F",
                "deductor_category": "COMPANY",
                "responsible_person_name": "Aarav Deshmukh",
                "responsible_person_pan": "ABCPD4821F",
                "default_tds_payable_ledger_id": self.ledgers["TDS_194C"]["id"],
                "verification_status": "VERIFIED_BY_PRACTITIONER",
                "verified_by_note": "Configured demo TDS profile",
            },
            "tds settings",
        )
        self.tds_rules["194C"] = self._post(
            f"/api/v1/companies/{self.cid}/tds/section-rules",
            {
                "tax_type": "TDS",
                "section_code": "194C",
                "version": 1,
                "return_form_type": "26Q",
                "deductee_type": "ALL",
                "nature_of_payment": "Contractual & Freight Services",
                "base_rate_percent": "2.0000",
                "higher_rate_no_pan_percent": "20.0000",
                "single_txn_threshold": "30000.00",
                "cumulative_fy_threshold": "100000.00",
                "threshold_mode": "SINGLE_OR_CUMULATIVE_WHOLE",
                "effective_from": "2024-04-01",
                "effective_to": "2027-03-31",
                "official_reference": "Configured Demo 194C Rule",
                "verification_status": "VERIFIED",
            },
            "tds rule 194C",
        )
        self.tds_rules["194J"] = self._post(
            f"/api/v1/companies/{self.cid}/tds/section-rules",
            {
                "tax_type": "TDS",
                "section_code": "194J",
                "version": 1,
                "return_form_type": "26Q",
                "deductee_type": "ALL",
                "nature_of_payment": "Technical & Professional Fees",
                "base_rate_percent": "10.0000",
                "higher_rate_no_pan_percent": "20.0000",
                "single_txn_threshold": "30000.00",
                "cumulative_fy_threshold": "30000.00",
                "threshold_mode": "SINGLE_OR_CUMULATIVE_WHOLE",
                "effective_from": "2024-04-01",
                "effective_to": "2027-03-31",
                "official_reference": "Configured Demo 194J Rule",
                "verification_status": "VERIFIED",
            },
            "tds rule 194J",
        )
        self.tds_parties["VEND_LOGI"] = self._post(
            f"/api/v1/companies/{self.cid}/tds/parties",
            {
                "ledger_id": self.ledgers["VEND_LOGI"]["id"],
                "party_role": "DEDUCTEE",
                "code": "VLOGI",
                "legal_name": "BlueDart Industrial Freight Pvt Ltd",
                "deductee_type": "COMPANY",
                "pan": "AAACB5544E",
            },
            "tds party VEND_LOGI",
        )
        self.tds_parties["VEND_CONS"] = self._post(
            f"/api/v1/companies/{self.cid}/tds/parties",
            {
                "ledger_id": self.ledgers["VEND_CONS"]["id"],
                "party_role": "DEDUCTEE",
                "code": "VCONS",
                "legal_name": "KPMG Industrial Advisory LLP",
                "deductee_type": "PARTNERSHIP_LLP",
                "pan": "AAAFK6677N",
            },
            "tds party VEND_CONS",
        )
        self.tds_parties["VEND_NOPAN"] = self._post(
            f"/api/v1/companies/{self.cid}/tds/parties",
            {
                "ledger_id": self.ledgers["VEND_NOPAN"]["id"],
                "party_role": "DEDUCTEE",
                "code": "VNOPAN",
                "legal_name": "Shree Ganesh Cartage Contractor",
                "deductee_type": "INDIVIDUAL_HUF",
            },
            "tds party VEND_NOPAN",
        )

        # Banking Accounts, Cheque Books & Statement Import Mapping
        self.banks["HDFC"] = self._post(
            f"/api/v1/companies/{self.cid}/banking/accounts",
            {
                "ledger_id": self.ledgers["HDFC_CA"]["id"],
                "account_name": "HDFC Primary Current",
                "bank_name": "HDFC Bank Ltd",
                "branch_name": "Nariman Point Mumbai",
                "account_type": "CURRENT",
                "account_number": "50200078911220",
                "ifsc_code": "HDFC0000001",
                "currency_code": "INR",
            },
            "bank HDFC",
        )
        self.banks["SBI"] = self._post(
            f"/api/v1/companies/{self.cid}/banking/accounts",
            {
                "ledger_id": self.ledgers["SBI_CA"]["id"],
                "account_name": "SBI Chakan Working Capital",
                "bank_name": "State Bank of India",
                "branch_name": "Chakan MIDC Pune",
                "account_type": "CURRENT",
                "account_number": "30988711220045",
                "ifsc_code": "SBIN0011223",
                "currency_code": "INR",
            },
            "bank SBI",
        )
        self._post(
            f"/api/v1/companies/{self.cid}/banking/accounts/{self.banks['HDFC']['id']}/cheque-books",
            {
                "book_name": "HDFC Cheque Series A",
                "series_prefix": "",
                "start_number": 100001,
                "end_number": 100035,
                "padding": 6,
            },
            "cheque book",
        )
        self.cheque_leaves = self._get(
            f"/api/v1/companies/{self.cid}/banking/accounts/{self.banks['HDFC']['id']}/cheque-leaves",
            "list cheque leaves",
        )
        csv_map = self._post(
            f"/api/v1/companies/{self.cid}/banking/import-mappings",
            {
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
            "bank import mapping",
        )
        self.csv_mapping_id = str(csv_map["id"])

        # Inventory & Manufacturing Settings, UOMs, Godowns, Items, BOM & Opening Stock
        self._put(
            f"/api/v1/companies/{self.cid}/inventory/settings",
            {
                "default_valuation_method": "FIFO",
                "negative_stock_policy": "BLOCK",
                "inventory_gl_mode": "PERPETUAL",
                "default_inventory_asset_ledger_id": self.ledgers["RM_INV"]["id"],
                "default_cogs_ledger_id": self.ledgers["COGS_EXP"]["id"],
                "default_stock_adjustment_ledger_id": self.ledgers["STK_ADJ"]["id"],
                "default_manufacturing_wip_ledger_id": self.ledgers["WIP_INV"]["id"],
                "default_opening_stock_equity_ledger_id": self.ledgers["STK_ADJ"]["id"],
            },
            "inventory settings",
        )
        self._put(
            f"/api/v1/companies/{self.cid}/manufacturing/settings",
            {
                "default_wip_ledger_id": self.ledgers["WIP_INV"]["id"],
                "default_labour_absorbed_ledger_id": self.ledgers["LAB_ABS"]["id"],
                "default_overhead_absorbed_ledger_id": self.ledgers["OVH_ABS"]["id"],
                "default_scrap_recovery_ledger_id": self.ledgers["SCRAP_INV"]["id"],
                "default_wastage_loss_ledger_id": self.ledgers["WASTE_EXP"]["id"],
                "default_variance_ledger_id": self.ledgers["MFG_VAR"]["id"],
            },
            "manufacturing settings",
        )

        self.uoms["PCS"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/units",
            {"symbol": "PCS", "formal_name": "Pieces", "decimal_places": 2},
            "uom PCS",
        )
        self.uoms["KGS"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/units",
            {"symbol": "KGS", "formal_name": "Kilograms", "decimal_places": 2},
            "uom KGS",
        )
        self.godowns["RM"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/godowns",
            {"code": "RM_STORE", "name": "Chakan Raw Material Store"},
            "godown RM",
        )
        self.godowns["FG"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/godowns",
            {"code": "FG_STORE", "name": "Finished Goods Dispatch Bay"},
            "godown FG",
        )

        self.items["RM_STEEL"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/items",
            {
                "sku": "RM-EN19-ROD",
                "name": "EN19 Alloy Steel Rod",
                "item_type": "RAW_MATERIAL",
                "base_unit_id": self.uoms["KGS"]["id"],
                "valuation_method": "FIFO",
                "inventory_asset_ledger_id": self.ledgers["RM_INV"]["id"],
            },
            "item RM_STEEL",
        )
        self.items["RM_ALUM"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/items",
            {
                "sku": "RM-AL6061",
                "name": "6061-T6 Aluminium Billet",
                "item_type": "RAW_MATERIAL",
                "base_unit_id": self.uoms["KGS"]["id"],
                "valuation_method": "FIFO",
                "inventory_asset_ledger_id": self.ledgers["RM_INV"]["id"],
            },
            "item RM_ALUM",
        )
        self.items["FG_GEAR"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/items",
            {
                "sku": "FG-GEARBOX",
                "name": "Precision Helical Gearbox Assembly",
                "item_type": "FINISHED_GOOD",
                "base_unit_id": self.uoms["PCS"]["id"],
                "valuation_method": "FIFO",
                "inventory_asset_ledger_id": self.ledgers["FG_INV"]["id"],
            },
            "item FG_GEAR",
        )
        self.items["FG_EV"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/items",
            {
                "sku": "FG-EVHOUS",
                "name": "CNC EV Motor Stator Housing",
                "item_type": "FINISHED_GOOD",
                "base_unit_id": self.uoms["PCS"]["id"],
                "valuation_method": "FIFO",
                "inventory_asset_ledger_id": self.ledgers["FG_INV"]["id"],
            },
            "item FG_EV",
        )
        self.items["SCRAP_MTL"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/items",
            {
                "sku": "SCRAP-SWARF",
                "name": "CNC Alloy Steel & Aluminium Swarf",
                "item_type": "GOODS",
                "base_unit_id": self.uoms["KGS"]["id"],
                "valuation_method": "WEIGHTED_AVG",
                "inventory_asset_ledger_id": self.ledgers["SCRAP_INV"]["id"],
            },
            "item SCRAP",
        )

        # Bills of Materials for Finished Goods
        self.boms["FG_GEAR"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/boms",
            {
                "bom_code": "BOM-GEARBOX",
                "name": "Precision Helical Gearbox BOM",
                "finished_item_id": self.items["FG_GEAR"]["id"],
                "output_quantity": "1.0000",
                "output_unit_id": self.uoms["PCS"]["id"],
                "components": [
                    {
                        "component_item_id": self.items["RM_STEEL"]["id"],
                        "quantity_per_batch": "3.0000",
                        "unit_id": self.uoms["KGS"]["id"],
                        "scrap_percent": "2.00",
                        "default_godown_id": self.godowns["RM"]["id"],
                    },
                    {
                        "component_item_id": self.items["RM_ALUM"]["id"],
                        "quantity_per_batch": "1.5000",
                        "unit_id": self.uoms["KGS"]["id"],
                        "scrap_percent": "1.00",
                        "default_godown_id": self.godowns["RM"]["id"],
                    },
                ],
            },
            "BOM FG_GEAR",
        )
        self.boms["FG_EV"] = self._post(
            f"/api/v1/companies/{self.cid}/inventory/boms",
            {
                "bom_code": "BOM-EVHOUS",
                "name": "EV Powertrain Stator Housing BOM",
                "finished_item_id": self.items["FG_EV"]["id"],
                "output_quantity": "1.0000",
                "output_unit_id": self.uoms["PCS"]["id"],
                "components": [
                    {
                        "component_item_id": self.items["RM_STEEL"]["id"],
                        "quantity_per_batch": "2.5000",
                        "unit_id": self.uoms["KGS"]["id"],
                        "scrap_percent": "2.00",
                        "default_godown_id": self.godowns["RM"]["id"],
                    },
                    {
                        "component_item_id": self.items["RM_ALUM"]["id"],
                        "quantity_per_batch": "2.0000",
                        "unit_id": self.uoms["KGS"]["id"],
                        "scrap_percent": "1.50",
                        "default_godown_id": self.godowns["RM"]["id"],
                    },
                ],
            },
            "BOM FG_EV",
        )

        # Opening Raw Material Stock as of 2024-04-01
        open_stk = self._post(
            f"/api/v1/companies/{self.cid}/inventory/documents",
            {
                "financial_year_id": self.fy24_id,
                "document_type": "OPENING_STOCK",
                "document_date": "2024-04-01",
                "lines": [
                    {
                        "line_role": "IN",
                        "item_id": self.items["RM_STEEL"]["id"],
                        "destination_godown_id": self.godowns["RM"]["id"],
                        "txn_quantity": "2000.0000",
                        "txn_unit_id": self.uoms["KGS"]["id"],
                        "unit_cost": "180.0000",
                        "total_cost": "360000.0000",
                    },
                    {
                        "line_role": "IN",
                        "item_id": self.items["RM_ALUM"]["id"],
                        "destination_godown_id": self.godowns["RM"]["id"],
                        "txn_quantity": "1500.0000",
                        "txn_unit_id": self.uoms["KGS"]["id"],
                        "unit_cost": "260.0000",
                        "total_cost": "390000.0000",
                    },
                ],
            },
            "opening stock FY24",
        )
        self._post(
            f"/api/v1/companies/{self.cid}/inventory/documents/{open_stk['id']}/post",
            {},
            "post opening stock",
        )

        # Payroll Settings, Departments, Employees, Components & Statutory Rules
        self._put(
            f"/api/v1/companies/{self.cid}/payroll/settings",
            {
                "salary_expense_ledger_id": self.ledgers["SAL_EXP"]["id"],
                "employer_statutory_expense_ledger_id": self.ledgers["EMPR_STAT"]["id"],
                "salary_payable_ledger_id": self.ledgers["SAL_PAY"]["id"],
                "pf_payable_ledger_id": self.ledgers["PF_PAY"]["id"],
                "esi_payable_ledger_id": self.ledgers["ESI_PAY"]["id"],
                "pt_payable_ledger_id": self.ledgers["PT_PAY"]["id"],
                "tds_salary_payable_ledger_id": self.ledgers["TDS_SAL_PAY"]["id"],
                "default_payment_bank_ledger_id": self.ledgers["HDFC_CA"]["id"],
            },
            "payroll settings",
        )
        dept_mfg = self._post(
            f"/api/v1/companies/{self.cid}/payroll/departments",
            {
                "code": "MFG",
                "name": "CNC Manufacturing",
                "cost_centre_id": self.centres["CC_PLANT"]["id"],
            },
            "dept MFG",
        )
        dept_sls = self._post(
            f"/api/v1/companies/{self.cid}/payroll/departments",
            {
                "code": "SLS",
                "name": "Enterprise Sales",
                "cost_centre_id": self.centres["CC_SALES"]["id"],
            },
            "dept SLS",
        )
        dept_rd = self._post(
            f"/api/v1/companies/{self.cid}/payroll/departments",
            {
                "code": "ENG",
                "name": "R&D Engineering",
                "cost_centre_id": self.centres["CC_RD"]["id"],
            },
            "dept ENG",
        )

        comp_basic = self._post(
            f"/api/v1/companies/{self.cid}/payroll/components",
            {
                "code": "BASIC",
                "name": "Basic Pay",
                "component_type": "EARNING",
                "calculation_basis": "ATTENDANCE_PRORATED",
                "is_basic": True,
                "is_pf_wage": True,
            },
            "comp BASIC",
        )
        comp_hra = self._post(
            f"/api/v1/companies/{self.cid}/payroll/components",
            {
                "code": "HRA",
                "name": "House Rent Allowance",
                "component_type": "EARNING",
                "calculation_basis": "PERCENT_OF_BASIC",
            },
            "comp HRA",
        )
        struct = self._post(
            f"/api/v1/companies/{self.cid}/payroll/salary-structures",
            {
                "code": "EXEC_STD",
                "name": "Standard Engineering & Staff Grade",
                "lines": [
                    {"component_id": comp_basic["id"], "amount_or_percent": "0"},
                    {"component_id": comp_hra["id"], "amount_or_percent": "50.00"},
                ],
            },
            "salary structure",
        )

        self._post(
            f"/api/v1/companies/{self.cid}/payroll/statutory-rules",
            {
                "rule_code": "EPF_STD",
                "name": "Configured EPF 12% Capped",
                "statutory_type": "EPF",
                "effective_from": "2024-04-01",
                "employee_rate_percent": "12.00",
                "employer_rate_percent": "12.00",
                "wage_ceiling": "15000.00",
                "official_reference": "EPFO Configured Demo Rate",
            },
            "stat rule EPF",
        )
        self._post(
            f"/api/v1/companies/{self.cid}/payroll/statutory-rules",
            {
                "rule_code": "PT_MH",
                "name": "Maharashtra Professional Tax",
                "statutory_type": "PT",
                "state_code": "27",
                "effective_from": "2024-04-01",
                "fixed_employee_amount": "200.00",
                "min_gross_threshold": "10000.00",
            },
            "stat rule PT",
        )
        self._post(
            f"/api/v1/companies/{self.cid}/payroll/leave-types",
            {
                "code": "LOP",
                "name": "Loss of Pay",
                "is_paid": False,
                "annual_quota_days": "0",
            },
            "leave type LOP",
        )

        emp_specs = [
            ("EMP001", "Kavita Kulkarni", dept_mfg["id"], "ABCPK1234L", "502001001101", "48000.00"),
            ("EMP002", "Rohan Deshmukh", dept_rd["id"], "DEFPD5678M", "502001002202", "54000.00"),
            ("EMP003", "Ananya Nair", dept_sls["id"], "GHIPN9012K", "502001003303", "42000.00"),
            ("EMP004", "Vikram Patil", dept_mfg["id"], "JKLPP3456R", "502001004404", "34000.00"),
        ]
        for ecode, fname, did, pan, acct, base_amt in emp_specs:
            emp = self._post(
                f"/api/v1/companies/{self.cid}/payroll/employees",
                {
                    "employee_code": ecode,
                    "full_name": fname,
                    "department_id": did,
                    "date_of_joining": "2024-04-01",
                    "pan": pan,
                    "state_code": "27",
                    "pf_applicable": True,
                    "esi_applicable": False,
                    "pt_applicable": True,
                    "tds_applicable": False,
                    "bank_account_number": acct,
                    "bank_ifsc": "HDFC0000001",
                },
                f"employee {ecode}",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/payroll/salary-assignments",
                {
                    "employee_id": emp["id"],
                    "structure_id": struct["id"],
                    "effective_from": "2024-04-01",
                    "monthly_base_amount": base_amt,
                },
                f"salary assign {ecode}",
            )
            self.employees.append(emp)

    def _create_approved_budgets(self, fy_id: str, start_year: int, scale: Decimal) -> None:
        """Create approved departmental cost budgets for a financial year."""
        budget_items = [
            ("CC_PLANT", "FAC_RENT", f"BGT_RENT_{start_year}", "Factory Lease Budget", Decimal("1080000.00")),
            ("CC_PLANT", "POWER_FUEL", f"BGT_PWR_{start_year}", "Plant Power Budget", Decimal("540000.00")),
            ("CC_AUTO", "FREIGHT_IN", f"BGT_FRT_{start_year}", "Auto Freight Budget", Decimal("240000.00")),
            ("CC_SALES", "PROF_FEES", f"BGT_ADV_{start_year}", "Advisory Budget", Decimal("360000.00")),
        ]
        for cc_code, lcode, bcode, bname, base_amt in budget_items:
            amt = (base_amt * scale).quantize(Decimal("0.01"))
            b = self._post(
                f"/api/v1/companies/{self.cid}/costing/budgets",
                {
                    "financial_year_id": fy_id,
                    "cost_centre_id": self.centres[cc_code]["id"],
                    "budget_code": bcode,
                    "name": f"{bname} {start_year}",
                    "lines": [
                        {
                            "ledger_id": self.ledgers[lcode]["id"],
                            "budget_type": "EXPENSE",
                            "period_month": 0,
                            "budgeted_amount": str(amt),
                        }
                    ],
                },
                f"budget {bcode}",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/costing/budgets/{b['id']}/approve",
                {},
                f"approve budget {bcode}",
            )

    def _next_cheque_leaf(self) -> tuple[str, str]:
        """Return ``(id, cheque_number)`` for the next unused HDFC cheque leaf."""
        leaf = self.cheque_leaves[self.cheque_idx]
        self.cheque_idx += 1
        return str(leaf["id"]), str(leaf["cheque_number"])

    def _run_fy_operations(
        self,
        *,
        fy_id: str,
        start_year: int,
        is_current_fy: bool,
        revenue_scale: Decimal,
    ) -> None:
        """Seed 12 full monthly cycles across GST, TDS, Banking, Inventory, Mfg, Costing, Payroll."""
        self._create_approved_budgets(fy_id, start_year, revenue_scale)

        alloc_rule = self._post(
            f"/api/v1/companies/{self.cid}/costing/allocation-rules",
            {
                "code": f"ALLOC_PWR_{start_year}",
                "name": f"Plant Utility Pool Split {start_year}-{str(start_year + 1)[2:]}",
                "source_cost_centre_id": self.centres["CC_PLANT"]["id"],
                "source_ledger_id": self.ledgers["POWER_FUEL"]["id"],
                "allocation_basis": "PERCENTAGE",
                "effective_from": f"{start_year}-04-01",
                "targets": [
                    {"target_cost_centre_id": self.centres["CC_AUTO"]["id"], "weight_or_percent": "60.00"},
                    {"target_cost_centre_id": self.centres["CC_EV"]["id"], "weight_or_percent": "40.00"},
                ],
            },
            f"alloc rule {start_year}",
        )

        months = _fy_months(start_year)
        tds_pending_194c: list[dict[str, Any]] = []
        tds_pending_194j: list[dict[str, Any]] = []
        hdfc_csv_rows: list[str] = ["Txn Date,Description,Ref No,Debit,Credit,Balance"]
        running_bal = Decimal("1850000.00")

        for idx, (yr, mo) in enumerate(months):
            m_start = date(yr, mo, 1)
            m_end = _last_day_of_month(yr, mo)
            seasonal = Decimal("1.00") + Decimal(idx) * Decimal("0.03")
            factor = (revenue_scale * seasonal).quantize(Decimal("0.01"))
            branch_ho = self.branches["HO"]["id"]
            branch_pnq = self.branches["PNQ"]["id"]

            # 1. Quarterly Raw Material Inventory Replenishment
            if idx % 3 == 0:
                rm_doc = self._post(
                    f"/api/v1/companies/{self.cid}/inventory/documents",
                    {
                        "financial_year_id": fy_id,
                        "document_type": "STOCK_RECEIPT",
                        "document_date": str(m_start + timedelta(days=2)),
                        "lines": [
                            {
                                "line_role": "IN",
                                "item_id": self.items["RM_STEEL"]["id"],
                                "destination_godown_id": self.godowns["RM"]["id"],
                                "txn_quantity": "800.0000",
                                "txn_unit_id": self.uoms["KGS"]["id"],
                                "unit_cost": "185.0000",
                                "total_cost": "148000.0000",
                            },
                            {
                                "line_role": "IN",
                                "item_id": self.items["RM_ALUM"]["id"],
                                "destination_godown_id": self.godowns["RM"]["id"],
                                "txn_quantity": "600.0000",
                                "txn_unit_id": self.uoms["KGS"]["id"],
                                "unit_cost": "265.0000",
                                "total_cost": "159000.0000",
                            },
                        ],
                    },
                    f"stock receipt {yr}-{mo:02d}",
                )
                self._post(
                    f"/api/v1/companies/{self.cid}/inventory/documents/{rm_doc['id']}/post",
                    {},
                    f"post stock receipt {yr}-{mo:02d}",
                )

            # 2. Monthly GST Purchase Bills (Intra-state Steel + Inter-state Aluminium)
            pb_steel_qty = (Decimal("60") * factor).quantize(Decimal("1"))
            pb_steel = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices",
                {
                    "financial_year_id": fy_id,
                    "branch_id": branch_pnq,
                    "document_type": "PURCHASE_BILL",
                    "document_date": str(date(yr, mo, 5)),
                    "due_date": str(date(yr, mo, 5) + timedelta(days=30)),
                    "party_id": self.gst_parties["VEND_STEEL"]["id"],
                    "supplier_invoice_number": f"JIND/{yr}/{mo:02d}01",
                    "supplier_invoice_date": str(date(yr, mo, 5)),
                    "lines": [
                        {
                            "hsn_sac_id": self.hsn_map["7228"]["id"],
                            "supply_type": "GOODS",
                            "description": "EN19 Forging Alloy Steel Bars",
                            "account_ledger_id": self.ledgers["PUR_RM"]["id"],
                            "quantity": str(pb_steel_qty),
                            "uqc": "KGS",
                            "unit_price": "3800.00",
                            "tax_rule_id": self.tax_rules["7228"]["id"],
                        }
                    ],
                },
                f"pb steel {yr}-{mo:02d}",
            )
            pb_steel_p = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices/{pb_steel['id']}/post",
                {},
                f"post pb steel {yr}-{mo:02d}",
            )

            pb_alum_qty = (Decimal("40") * factor).quantize(Decimal("1"))
            pb_alum = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices",
                {
                    "financial_year_id": fy_id,
                    "branch_id": branch_pnq,
                    "document_type": "PURCHASE_BILL",
                    "document_date": str(date(yr, mo, 8)),
                    "due_date": str(date(yr, mo, 8) + timedelta(days=30)),
                    "party_id": self.gst_parties["VEND_ALUM"]["id"],
                    "supplier_invoice_number": f"HIND/{yr}/{mo:02d}02",
                    "supplier_invoice_date": str(date(yr, mo, 8)),
                    "lines": [
                        {
                            "hsn_sac_id": self.hsn_map["7604"]["id"],
                            "supply_type": "GOODS",
                            "description": "6061 Aluminium Extruded Billets",
                            "account_ledger_id": self.ledgers["PUR_RM"]["id"],
                            "quantity": str(pb_alum_qty),
                            "uqc": "KGS",
                            "unit_price": "4200.00",
                            "tax_rule_id": self.tax_rules["7604"]["id"],
                        }
                    ],
                },
                f"pb alum {yr}-{mo:02d}",
            )
            pb_alum_p = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices/{pb_alum['id']}/post",
                {},
                f"post pb alum {yr}-{mo:02d}",
            )

            # 3. Monthly GST Sales Invoices (Domestic CGST/SGST + Inter-State IGST)
            si_dom_qty = (Decimal("24") * factor).quantize(Decimal("1"))
            cust_dom_code = "CUST_TATA" if idx % 2 == 0 else "CUST_BHARAT"
            si_dom = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices",
                {
                    "financial_year_id": fy_id,
                    "branch_id": branch_ho,
                    "document_type": "SALES_INVOICE",
                    "document_date": str(date(yr, mo, 12)),
                    "due_date": str(date(yr, mo, 12) + timedelta(days=30)),
                    "party_id": self.gst_parties[cust_dom_code]["id"],
                    "lines": [
                        {
                            "hsn_sac_id": self.hsn_map["8483"]["id"],
                            "supply_type": "GOODS",
                            "description": "Precision Helical Gearbox Assemblies",
                            "account_ledger_id": self.ledgers["SALES_DOM"]["id"],
                            "quantity": str(si_dom_qty),
                            "uqc": "NOS",
                            "unit_price": "18500.00",
                            "tax_rule_id": self.tax_rules["8483"]["id"],
                        }
                    ],
                },
                f"si dom {yr}-{mo:02d}",
            )
            si_dom_p = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices/{si_dom['id']}/post",
                {},
                f"post si dom {yr}-{mo:02d}",
            )

            si_igst_qty = (Decimal("18") * factor).quantize(Decimal("1"))
            cust_igst_code = "CUST_BOSCH" if idx % 2 == 0 else "CUST_ASHOK"
            si_igst = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices",
                {
                    "financial_year_id": fy_id,
                    "branch_id": branch_pnq,
                    "document_type": "SALES_INVOICE",
                    "document_date": str(date(yr, mo, 18)),
                    "due_date": str(date(yr, mo, 18) + timedelta(days=30)),
                    "party_id": self.gst_parties[cust_igst_code]["id"],
                    "lines": [
                        {
                            "hsn_sac_id": self.hsn_map["8483"]["id"],
                            "supply_type": "GOODS",
                            "description": "CNC EV Powertrain Stator Housings",
                            "account_ledger_id": self.ledgers["SALES_EXP"]["id"],
                            "quantity": str(si_igst_qty),
                            "uqc": "NOS",
                            "unit_price": "22400.00",
                            "tax_rule_id": self.tax_rules["8483"]["id"],
                        }
                    ],
                },
                f"si igst {yr}-{mo:02d}",
            )
            si_igst_p = self._post(
                f"/api/v1/companies/{self.cid}/gst/invoices/{si_igst['id']}/post",
                {},
                f"post si igst {yr}-{mo:02d}",
            )

            # In FY 2025-26 November: add a Credit Note + Debit Note to exercise return adjustments
            if is_current_fy and mo == 11:
                cn = self._post(
                    f"/api/v1/companies/{self.cid}/gst/invoices",
                    {
                        "financial_year_id": fy_id,
                        "branch_id": branch_ho,
                        "document_type": "CREDIT_NOTE",
                        "document_date": str(date(yr, mo, 24)),
                        "party_id": self.gst_parties[cust_dom_code]["id"],
                        "original_invoice_id": si_dom_p["id"],
                        "notes": "2 units returned due to surface tolerance variance",
                        "lines": [
                            {
                                "hsn_sac_id": self.hsn_map["8483"]["id"],
                                "supply_type": "GOODS",
                                "description": "Returned Helical Gearbox Assemblies",
                                "account_ledger_id": self.ledgers["SALES_DOM"]["id"],
                                "quantity": "2.0000",
                                "uqc": "NOS",
                                "unit_price": "18500.00",
                                "tax_rule_id": self.tax_rules["8483"]["id"],
                            }
                        ],
                    },
                    "sales credit note",
                )
                self._post(
                    f"/api/v1/companies/{self.cid}/gst/invoices/{cn['id']}/post",
                    {},
                    "post credit note",
                )

                dn = self._post(
                    f"/api/v1/companies/{self.cid}/gst/invoices",
                    {
                        "financial_year_id": fy_id,
                        "branch_id": branch_pnq,
                        "document_type": "DEBIT_NOTE",
                        "document_date": str(date(yr, mo, 25)),
                        "party_id": self.gst_parties["VEND_STEEL"]["id"],
                        "original_invoice_id": pb_steel_p["id"],
                        "notes": "Short weight adjustment on steel bars lot",
                        "lines": [
                            {
                                "hsn_sac_id": self.hsn_map["7228"]["id"],
                                "supply_type": "GOODS",
                                "description": "Short-received Alloy Steel Bars",
                                "account_ledger_id": self.ledgers["PUR_RM"]["id"],
                                "quantity": "3.0000",
                                "uqc": "KGS",
                                "unit_price": "3800.00",
                                "tax_rule_id": self.tax_rules["7228"]["id"],
                            }
                        ],
                    },
                    "purchase debit note",
                )
                self._post(
                    f"/api/v1/companies/{self.cid}/gst/invoices/{dn['id']}/post",
                    {},
                    "post debit note",
                )

            # 4. Customer Receipts & Supplier Payments (leave realistic Q4 open items for ageing!)
            settle_customer = idx < 10 if is_current_fy else idx < 11
            if settle_customer:
                rcpt_date = date(yr, mo, 22)
                dom_total = Decimal(si_dom_p["grand_total"])
                ref_a = f"RTGS{yr}{mo:02d}A"
                self._post(
                    f"/api/v1/companies/{self.cid}/banking/vouchers",
                    {
                        "voucher_type": "RECEIPT",
                        "voucher_date": str(rcpt_date),
                        "bank_or_cash_ledger_id": self.ledgers["HDFC_CA"]["id"],
                        "contra_ledger_id": self.ledgers[cust_dom_code]["id"],
                        "amount": str(dom_total),
                        "payment_mode": "NEFT",
                        "utr_reference": ref_a,
                        "counterparty_name": cust_dom_code,
                        "narration": f"Receipt against {si_dom_p['document_number']}",
                        "post_immediately": True,
                    },
                    f"rcpt dom {yr}-{mo:02d}",
                )
                running_bal += dom_total
                hdfc_csv_rows.append(
                    f"{rcpt_date},NEFT CR {cust_dom_code},{ref_a},0.00,{dom_total},{running_bal}"
                )

                if idx % 2 == 0 or not is_current_fy:
                    igst_total = Decimal(si_igst_p["grand_total"])
                    igst_rcpt_date = date(yr, mo, 26)
                    ref_b = f"RTGS{yr}{mo:02d}B"
                    self._post(
                        f"/api/v1/companies/{self.cid}/banking/vouchers",
                        {
                            "voucher_type": "RECEIPT",
                            "voucher_date": str(igst_rcpt_date),
                            "bank_or_cash_ledger_id": self.ledgers["HDFC_CA"]["id"],
                            "contra_ledger_id": self.ledgers[cust_igst_code]["id"],
                            "amount": str(igst_total),
                            "payment_mode": "NEFT",
                            "utr_reference": ref_b,
                            "counterparty_name": cust_igst_code,
                            "narration": f"Receipt against {si_igst_p['document_number']}",
                            "post_immediately": True,
                        },
                        f"rcpt igst {yr}-{mo:02d}",
                    )
                    running_bal += igst_total
                    hdfc_csv_rows.append(
                        f"{igst_rcpt_date},NEFT CR {cust_igst_code},{ref_b},0.00,{igst_total},{running_bal}"
                    )

            settle_supplier = idx < 10 if is_current_fy else idx < 11
            if settle_supplier:
                pay_date = date(yr, mo, 20)
                steel_total = Decimal(pb_steel_p["grand_total"])
                cheque_id: str | None = None
                ref_chq = f"CHQ{yr}{mo:02d}1"
                if self.cheque_idx < len(self.cheque_leaves) - 3:
                    cheque_id, ref_chq = self._next_cheque_leaf()
                pay_payload: dict[str, Any] = {
                    "voucher_type": "PAYMENT",
                    "voucher_date": str(pay_date),
                    "bank_or_cash_ledger_id": self.ledgers["HDFC_CA"]["id"],
                    "contra_ledger_id": self.ledgers["VEND_STEEL"]["id"],
                    "amount": str(steel_total),
                    "payment_mode": "CHEQUE" if cheque_id else "NEFT",
                    "cheque_leaf_id": cheque_id,
                    "utr_reference": ref_chq if not cheque_id else None,
                    "counterparty_name": "Jindal Alloy Steels Ltd",
                    "narration": f"Supplier payment to Jindal Alloy Steels ({pb_steel_p['document_number']})",
                    "post_immediately": True,
                }
                self._post(
                    f"/api/v1/companies/{self.cid}/banking/vouchers",
                    pay_payload,
                    f"pay steel {yr}-{mo:02d}",
                )
                # Leave month idx==9 cheque in FY 2025-26 unpresented on bank statement (shows in BRS!)
                if not (is_current_fy and idx == 9):
                    running_bal -= steel_total
                    hdfc_csv_rows.append(
                        f"{pay_date},CHQ PAID JINDAL STEELS,{ref_chq},{steel_total},0.00,{running_bal}"
                    )

                alum_total = Decimal(pb_alum_p["grand_total"])
                self._post(
                    f"/api/v1/companies/{self.cid}/banking/vouchers",
                    {
                        "voucher_type": "PAYMENT",
                        "voucher_date": str(date(yr, mo, 24)),
                        "bank_or_cash_ledger_id": self.ledgers["SBI_CA"]["id"],
                        "contra_ledger_id": self.ledgers["VEND_ALUM"]["id"],
                        "amount": str(alum_total),
                        "payment_mode": "NEFT",
                        "utr_reference": f"SBI{yr}{mo:02d}",
                        "counterparty_name": "Hindalco Extrusions Ltd",
                        "narration": f"Payment to Hindalco ({pb_alum_p['document_number']})",
                        "post_immediately": True,
                    },
                    f"pay alum {yr}-{mo:02d}",
                )

            # 5. Operating Expenses with Cost Centre tags + TDS 194C / 194J
            rent_amt = (Decimal("95000.00") * revenue_scale).quantize(Decimal("0.01"))
            power_amt = (Decimal("48000.00") * factor).quantize(Decimal("0.01"))
            freight_amt = (Decimal("36000.00") * revenue_scale).quantize(Decimal("0.01"))
            prof_amt = (Decimal("40000.00") * revenue_scale).quantize(Decimal("0.01"))

            v_ops = self._post(
                f"/api/v1/companies/{self.cid}/vouchers",
                {
                    "financial_year_id": fy_id,
                    "voucher_type": "PAYMENT",
                    "voucher_date": str(date(yr, mo, 15)),
                    "posting_date": str(date(yr, mo, 15)),
                    "branch_id": branch_pnq,
                    "currency_code": "INR",
                    "exchange_rate": "1.000000",
                    "narration": f"Monthly Chakan factory rent & CNC utilities ({yr}-{mo:02d})",
                    "lines": [
                        {
                            "ledger_id": self.ledgers["FAC_RENT"]["id"],
                            "debit_amount": str(rent_amt),
                            "credit_amount": "0.00",
                            "cost_centre_id": self.centres["CC_PLANT"]["id"],
                        },
                        {
                            "ledger_id": self.ledgers["POWER_FUEL"]["id"],
                            "debit_amount": str(power_amt),
                            "credit_amount": "0.00",
                            "cost_centre_id": self.centres["CC_PLANT"]["id"],
                        },
                        {
                            "ledger_id": self.ledgers["HDFC_CA"]["id"],
                            "debit_amount": "0.00",
                            "credit_amount": str(rent_amt + power_amt),
                        },
                    ],
                },
                f"ops exp {yr}-{mo:02d}",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/vouchers/{v_ops['id']}/post",
                {},
                f"post ops exp {yr}-{mo:02d}",
            )
            running_bal -= rent_amt + power_amt
            hdfc_csv_rows.append(
                f"{date(yr, mo, 15)},FACTORY RENT AND POWER,OPS{yr}{mo:02d},{rent_amt + power_amt},0.00,{running_bal}"
            )

            # Book Freight (194C) & Advisory (194J) + TDS deduction
            v_serv = self._post(
                f"/api/v1/companies/{self.cid}/vouchers",
                {
                    "financial_year_id": fy_id,
                    "voucher_type": "JOURNAL",
                    "voucher_date": str(date(yr, mo, 16)),
                    "posting_date": str(date(yr, mo, 16)),
                    "branch_id": branch_ho,
                    "currency_code": "INR",
                    "exchange_rate": "1.000000",
                    "narration": f"Freight & Engineering Advisory Accrual ({yr}-{mo:02d})",
                    "lines": [
                        {
                            "ledger_id": self.ledgers["FREIGHT_IN"]["id"],
                            "debit_amount": str(freight_amt),
                            "credit_amount": "0.00",
                            "cost_centre_id": self.centres["CC_AUTO"]["id"],
                        },
                        {
                            "ledger_id": self.ledgers["VEND_LOGI"]["id"],
                            "debit_amount": "0.00",
                            "credit_amount": str(freight_amt),
                        },
                        {
                            "ledger_id": self.ledgers["PROF_FEES"]["id"],
                            "debit_amount": str(prof_amt),
                            "credit_amount": "0.00",
                            "cost_centre_id": self.centres["CC_SALES"]["id"],
                        },
                        {
                            "ledger_id": self.ledgers["VEND_CONS"]["id"],
                            "debit_amount": "0.00",
                            "credit_amount": str(prof_amt),
                        },
                    ],
                },
                f"serv accrual {yr}-{mo:02d}",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/vouchers/{v_serv['id']}/post",
                {},
                f"post serv accrual {yr}-{mo:02d}",
            )
            t_c = self._post(
                f"/api/v1/companies/{self.cid}/tds/transactions",
                {
                    "party_id": self.tds_parties["VEND_LOGI"]["id"],
                    "section_rule_id": self.tds_rules["194C"]["id"],
                    "txn_date": str(date(yr, mo, 16)),
                    "gross_amount": str(freight_amt),
                    "posting_mode": "RECLASSIFY_FROM_PARTY",
                    "reference_number": f"FRT-{yr}{mo:02d}",
                },
                f"tds 194C {yr}-{mo:02d}",
            )
            tds_pending_194c.append(t_c)

            t_j = self._post(
                f"/api/v1/companies/{self.cid}/tds/transactions",
                {
                    "party_id": self.tds_parties["VEND_CONS"]["id"],
                    "section_rule_id": self.tds_rules["194J"]["id"],
                    "txn_date": str(date(yr, mo, 16)),
                    "gross_amount": str(prof_amt),
                    "posting_mode": "RECLASSIFY_FROM_PARTY",
                    "reference_number": f"ADV-{yr}{mo:02d}",
                },
                f"tds 194J {yr}-{mo:02d}",
            )
            tds_pending_194j.append(t_j)

            # Quarterly Challan Deposit, Cost Allocation & Production Orders
            if idx in (2, 5, 8) or (idx == 11 and not is_current_fy):
                ch_date = date(yr, mo, 28)
                for sec_code, bucket in [
                    ("194C", tds_pending_194c),
                    ("194J", tds_pending_194j),
                ]:
                    if not bucket:
                        continue
                    allocs = [
                        {
                            "tds_transaction_id": item["id"],
                            "allocated_amount": str(
                                Decimal(item["total_tax"]).quantize(Decimal("0.01"))
                            ),
                        }
                        for item in bucket
                    ]
                    self._post(
                        f"/api/v1/companies/{self.cid}/tds/challans",
                        {
                            "tax_type": "TDS",
                            "section_code": sec_code,
                            "bsr_code": "0510342",
                            "challan_serial_no": f"{yr % 100}{mo:02d}{sec_code[-1]}",
                            "deposit_date": str(ch_date),
                            "bank_ledger_id": self.ledgers["HDFC_CA"]["id"],
                            "interest_amount": "0.00",
                            "allocations": allocs,
                            "pay_immediately": True,
                        },
                        f"challan {sec_code} {yr}-{mo:02d}",
                    )
                    bucket.clear()

                self._post(
                    f"/api/v1/companies/{self.cid}/costing/allocations",
                    {
                        "rule_id": alloc_rule["id"],
                        "financial_year_id": fy_id,
                        "period_from": str(date(yr, mo, 1) - timedelta(days=58)),
                        "period_to": str(m_end),
                        "posting_date": str(m_end),
                        "post_gl_reclassification": True,
                    },
                    f"cost alloc {yr}-{mo:02d}",
                )

            if idx in (2, 5, 8, 11):
                bom_key = "FG_GEAR" if idx % 2 == 0 else "FG_EV"
                bom_obj = self.boms[bom_key]
                cc_proj = self.centres["CC_AUTO" if bom_key == "FG_GEAR" else "CC_EV"]
                po = self._post(
                    f"/api/v1/companies/{self.cid}/manufacturing/production-orders",
                    {
                        "financial_year_id": fy_id,
                        "cost_centre_id": cc_proj["id"],
                        "order_date": str(date(yr, mo, 10)),
                        "bom_id": bom_obj["id"],
                        "planned_quantity": "40.0000",
                        "source_godown_id": self.godowns["RM"]["id"],
                        "finished_godown_id": self.godowns["FG"]["id"],
                        "scrap_godown_id": self.godowns["RM"]["id"],
                    },
                    f"prod order {yr}-{mo:02d}",
                )
                self._post(
                    f"/api/v1/companies/{self.cid}/manufacturing/production-orders/{po['id']}/issue-materials",
                    {
                        "issue_date": str(date(yr, mo, 11)),
                        "lines": [
                            {
                                "item_id": self.items["RM_STEEL"]["id"],
                                "godown_id": self.godowns["RM"]["id"],
                                "txn_quantity": "120.0000",
                            },
                            {
                                "item_id": self.items["RM_ALUM"]["id"],
                                "godown_id": self.godowns["RM"]["id"],
                                "txn_quantity": "80.0000",
                            },
                        ],
                    },
                    f"issue materials {yr}-{mo:02d}",
                )
                self._post(
                    f"/api/v1/companies/{self.cid}/manufacturing/production-orders/{po['id']}/record-cost",
                    {
                        "cost_date": str(date(yr, mo, 14)),
                        "cost_type": "DIRECT_LABOUR",
                        "description": "CNC Machining & Assembly Labour",
                        "amount": "18500.00",
                    },
                    f"labour cost {yr}-{mo:02d}",
                )
                self._post(
                    f"/api/v1/companies/{self.cid}/manufacturing/production-orders/{po['id']}/record-cost",
                    {
                        "cost_date": str(date(yr, mo, 14)),
                        "cost_type": "FACTORY_OVERHEAD",
                        "description": "Shopfloor Power & Tooling",
                        "amount": "11500.00",
                    },
                    f"overhead cost {yr}-{mo:02d}",
                )

                # Leave Q4 of FY 2025-26 open in active WIP; complete & close all other orders!
                if not (is_current_fy and idx == 11):
                    self._post(
                        f"/api/v1/companies/{self.cid}/manufacturing/production-orders/{po['id']}/complete",
                        {
                            "completion_date": str(date(yr, mo, 21)),
                            "finished_godown_id": self.godowns["FG"]["id"],
                            "finished_qty": "38.0000",
                            "scrap_item_id": self.items["SCRAP_MTL"]["id"],
                            "scrap_godown_id": self.godowns["RM"]["id"],
                            "scrap_qty": "6.0000",
                            "scrap_value": "950.00",
                            "wastage_qty": "2.0000",
                            "wastage_cost": "620.00",
                            "wastage_reason": "Trial setup machining loss",
                            "mark_completed": True,
                        },
                        f"complete prod order {yr}-{mo:02d}",
                    )
                    self._post(
                        f"/api/v1/companies/{self.cid}/manufacturing/production-orders/{po['id']}/close",
                        {"close_date": str(date(yr, mo, 22))},
                        f"close prod order {yr}-{mo:02d}",
                    )

            # 6. Monthly Payroll Run (Log LOP absence in March of FY25)
            if is_current_fy and mo == 3:
                self._post(
                    f"/api/v1/companies/{self.cid}/payroll/attendance",
                    {
                        "entries": [
                            {
                                "employee_id": self.employees[3]["id"],
                                "attendance_date": f"{yr}-03-10",
                                "status": "ABSENT",
                            },
                            {
                                "employee_id": self.employees[3]["id"],
                                "attendance_date": f"{yr}-03-11",
                                "status": "ABSENT",
                            },
                        ]
                    },
                    "mar 2026 attendance",
                )

            run = self._post(
                f"/api/v1/companies/{self.cid}/payroll/runs",
                {
                    "financial_year_id": fy_id,
                    "pay_period_start": str(m_start),
                    "pay_period_end": str(m_end),
                    "posting_date": str(m_end),
                },
                f"payroll run {yr}-{mo:02d}",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/payroll/runs/{run['id']}/approve",
                {},
                f"approve payroll {yr}-{mo:02d}",
            )
            posted_run = self._post(
                f"/api/v1/companies/{self.cid}/payroll/runs/{run['id']}/post",
                {},
                f"post payroll {yr}-{mo:02d}",
            )

            # Pay all 12 months in FY 2024-25; in FY 2025-26 pay Apr-Feb and keep Mar accrued
            if (not is_current_fy) or idx < 11:
                sal_pay_date = str(m_end)
                for liab in posted_run["liabilities"]:
                    bal_due = Decimal(liab["balance_due"])
                    if bal_due <= Decimal("0"):
                        continue
                    pay_ref = f"PAY-{yr}{mo:02d}-{liab['liability_type']}"
                    self._post(
                        f"/api/v1/companies/{self.cid}/payroll/liabilities/{liab['id']}/pay",
                        {
                            "payment_date": sal_pay_date,
                            "amount": str(bal_due),
                            "payment_reference": pay_ref,
                        },
                        f"pay {liab['liability_type']} {yr}-{mo:02d}",
                    )
                    running_bal -= bal_due
                    hdfc_csv_rows.append(
                        f"{sal_pay_date},PAYROLL {liab['liability_type']},{pay_ref},{bal_due},0.00,{running_bal}"
                    )

        # In FY 2025-26: add special operational states so every dashboard workbench shines
        if is_current_fy:
            # A. Spoiled Cheque Leaf -> VOID
            if self.cheque_idx < len(self.cheque_leaves):
                spoiled_id = self.cheque_leaves[self.cheque_idx]["id"]
                self.cheque_idx += 1
                self._post(
                    f"/api/v1/companies/{self.cid}/banking/cheque-leaves/{spoiled_id}/status",
                    {"status": "VOID", "remarks": "Printer alignment smudge"},
                    "void spoiled cheque",
                )

            # B. No-PAN Vendor TDS higher rate (20%) exception
            self._post(
                f"/api/v1/companies/{self.cid}/tds/transactions",
                {
                    "party_id": self.tds_parties["VEND_NOPAN"]["id"],
                    "section_rule_id": self.tds_rules["194C"]["id"],
                    "txn_date": "2026-03-14",
                    "gross_amount": "45000.00",
                    "posting_mode": "DEDUCT_WITH_EXPENSE",
                    "expense_or_income_ledger_id": self.ledgers["FREIGHT_IN"]["id"],
                    "reference_number": "NOPAN-MAR26",
                },
                "tds no-pan exception",
            )

            # C. Unclassified Bank Statement Lines
            running_bal -= Decimal("1180.00")
            hdfc_csv_rows.append(
                f"2026-03-29,IMPS SERVICE CHARGES AND GST,HDFCFEE03,1180.00,0.00,{running_bal}"
            )
            running_bal += Decimal("64500.00")
            hdfc_csv_rows.append(
                f"2026-03-30,UNIDENTIFIED NEFT REMITTANCE,UTR99201,0.00,64500.00,{running_bal}"
            )

            # D. Posted Suspense GL Journal Entries (appear in /suspense workbench!)
            v_susp1 = self._post(
                f"/api/v1/companies/{self.cid}/vouchers",
                {
                    "financial_year_id": fy_id,
                    "voucher_type": "RECEIPT",
                    "voucher_date": "2026-03-22",
                    "posting_date": "2026-03-22",
                    "branch_id": self.branches["HO"]["id"],
                    "currency_code": "INR",
                    "exchange_rate": "1.000000",
                    "narration": "Unidentified customer NEFT credit parked pending advice",
                    "lines": [
                        {
                            "ledger_id": self.ledgers["HDFC_CA"]["id"],
                            "debit_amount": "75000.00",
                            "credit_amount": "0.00",
                        },
                        {
                            "ledger_id": self.ledgers["SUSPENSE_CL"]["id"],
                            "debit_amount": "0.00",
                            "credit_amount": "75000.00",
                        },
                    ],
                },
                "suspense receipt",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/vouchers/{v_susp1['id']}/post",
                {},
                "post suspense receipt",
            )

            v_susp2 = self._post(
                f"/api/v1/companies/{self.cid}/vouchers",
                {
                    "financial_year_id": fy_id,
                    "voucher_type": "PAYMENT",
                    "voucher_date": "2026-03-26",
                    "posting_date": "2026-03-26",
                    "branch_id": self.branches["PNQ"]["id"],
                    "currency_code": "INR",
                    "exchange_rate": "1.000000",
                    "narration": "Urgent CNC tooling import advance pending customs invoice",
                    "lines": [
                        {
                            "ledger_id": self.ledgers["SUSPENSE_CL"]["id"],
                            "debit_amount": "18500.00",
                            "credit_amount": "0.00",
                        },
                        {
                            "ledger_id": self.ledgers["CASH_HO"]["id"],
                            "debit_amount": "0.00",
                            "credit_amount": "18500.00",
                        },
                    ],
                },
                "suspense payment",
            )
            self._post(
                f"/api/v1/companies/{self.cid}/vouchers/{v_susp2['id']}/post",
                {},
                "post suspense payment",
            )

            # E. Draft Voucher queued for Maker-Checker review
            self._post(
                f"/api/v1/companies/{self.cid}/vouchers",
                {
                    "financial_year_id": fy_id,
                    "voucher_type": "JOURNAL",
                    "voucher_date": "2026-03-31",
                    "posting_date": "2026-03-31",
                    "branch_id": self.branches["PNQ"]["id"],
                    "currency_code": "INR",
                    "exchange_rate": "1.000000",
                    "narration": "DRAFT: Year-end electricity accrual provision (pending CFO review)",
                    "lines": [
                        {
                            "ledger_id": self.ledgers["POWER_FUEL"]["id"],
                            "debit_amount": "32500.00",
                            "credit_amount": "0.00",
                            "cost_centre_id": self.centres["CC_PLANT"]["id"],
                        },
                        {
                            "ledger_id": self.ledgers["VEND_CONS"]["id"],
                            "debit_amount": "0.00",
                            "credit_amount": "32500.00",
                        },
                    ],
                },
                "draft voucher",
            )

        # Import HDFC CSV Bank Statement via multipart upload & auto-reconcile
        csv_bytes = "\n".join(hdfc_csv_rows).encode("utf-8")
        stmt = self._post_form(
            f"/api/v1/companies/{self.cid}/banking/accounts/{self.banks['HDFC']['id']}/statements/import",
            data={"mapping_id": self.csv_mapping_id, "file_format": "CSV"},
            files={"file": (f"hdfc_{start_year}.csv", csv_bytes, "text/csv")},
            label=f"import bank stmt {start_year}",
        )
        used_je_ids: set[str] = set()
        for sline in stmt.get("lines", []):
            if sline.get("match_status") != "UNMATCHED":
                continue
            if sline.get("reference_number") in ("HDFCFEE03", "UTR99201"):
                continue
            line_amt = Decimal(str(sline.get("amount") or sline.get("remaining_amount") or "0"))
            if line_amt <= Decimal("0"):
                continue
            sugg = self._get(
                f"/api/v1/companies/{self.cid}/banking/statement-lines/{sline['id']}/suggestions",
                "match suggestions",
            )
            picked = next(
                (
                    s
                    for s in (sugg or [])
                    if str(s.get("journal_entry_id")) not in used_je_ids
                    and Decimal(str(s.get("confidence_score", "0"))) >= Decimal("75")
                    and Decimal(str(s.get("remaining_amount", "0"))) == line_amt
                ),
                None,
            )
            if picked is not None:
                used_je_ids.add(str(picked["journal_entry_id"]))
                self._post(
                    f"/api/v1/companies/{self.cid}/banking/reconcile",
                    {
                        "statement_line_id": sline["id"],
                        "match_kind": "SUGGESTED_ACCEPTED",
                        "allocations": [
                            {
                                "journal_entry_id": picked["journal_entry_id"],
                                "matched_amount": str(line_amt.quantize(Decimal("0.01"))),
                            }
                        ],
                    },
                    "auto reconcile line",
                )

    def carry_forward_fy24_to_fy25(self) -> None:
        """Create FY 2025-26 as active default and carry forward FY 2024-25 closing BS + Net Profit."""
        bs24 = self._get(
            f"/api/v1/companies/{self.cid}/reports/balance-sheet?financial_year_id={self.fy24_id}",
            "FY24 balance sheet",
        )
        if not bs24["is_reconciled"]:
            raise RuntimeError(
                f"FY 2024-25 Balance Sheet is not reconciled: {bs24['difference']}"
            )

        fy25 = self._post(
            f"/api/v1/companies/{self.cid}/financial-years",
            {
                "label": "FY 2025-26",
                "start_date": "2025-04-01",
                "end_date": "2026-03-31",
                "is_default": True,
            },
            "create FY 2025-26",
        )
        self.fy25_id = fy25["id"]

        for sec in bs24["assets"]:
            for item in sec["items"]:
                lid = item.get("ledger_id")
                amt = Decimal(item["amount"])
                if not lid or amt == Decimal("0"):
                    continue
                self._patch(
                    f"/api/v1/companies/{self.cid}/ledgers/{lid}",
                    {
                        "opening_balance": {
                            "financial_year_id": self.fy25_id,
                            "amount": str(abs(amt).quantize(Decimal("0.01"))),
                            "direction": "DEBIT" if amt > 0 else "CREDIT",
                        }
                    },
                    f"carry asset {item.get('ledger_code')}",
                )

        for sec in bs24["equity_and_liabilities"]:
            for item in sec["items"]:
                lid = item.get("ledger_id")
                amt = Decimal(item["amount"])
                if not lid or amt == Decimal("0"):
                    continue
                self._patch(
                    f"/api/v1/companies/{self.cid}/ledgers/{lid}",
                    {
                        "opening_balance": {
                            "financial_year_id": self.fy25_id,
                            "amount": str(abs(amt).quantize(Decimal("0.01"))),
                            "direction": "CREDIT" if amt > 0 else "DEBIT",
                        }
                    },
                    f"carry liab/eq {item.get('ledger_code')}",
                )

        net_profit = Decimal(bs24["current_period_net_profit"])
        if net_profit != Decimal("0"):
            self._patch(
                f"/api/v1/companies/{self.cid}/ledgers/{self.ledgers['RET_EARN']['id']}",
                {
                    "opening_balance": {
                        "financial_year_id": self.fy25_id,
                        "amount": str(abs(net_profit).quantize(Decimal("0.01"))),
                        "direction": "CREDIT" if net_profit > 0 else "DEBIT",
                    }
                },
                "carry retained earnings",
            )

        self._post(
            "/api/v1/context/switch",
            {"company_id": self.cid, "financial_year_id": self.fy25_id},
            "switch context to FY 2025-26",
        )

        tb_open = self._get(
            f"/api/v1/companies/{self.cid}/reports/trial-balance?financial_year_id={self.fy25_id}",
            "FY25 opening trial balance",
        )
        if not tb_open["is_balanced"]:
            raise RuntimeError(f"FY 2025-26 opening Trial Balance unbalanced: {tb_open}")

    def verify_both_years(self) -> dict[str, Any]:
        """Verify accounting invariants and return concise metrics for both financial years."""
        summary: dict[str, Any] = {}
        for label, fy_id in [("FY 2024-25", self.fy24_id), ("FY 2025-26", self.fy25_id)]:
            tb = self._get(
                f"/api/v1/companies/{self.cid}/reports/trial-balance?financial_year_id={fy_id}",
                f"TB {label}",
            )
            bs = self._get(
                f"/api/v1/companies/{self.cid}/reports/balance-sheet?financial_year_id={fy_id}",
                f"BS {label}",
            )
            pl = self._get(
                f"/api/v1/companies/{self.cid}/reports/profit-and-loss?financial_year_id={fy_id}",
                f"PL {label}",
            )
            exec_sum = self._get(
                f"/api/v1/companies/{self.cid}/reports/executive-summary?financial_year_id={fy_id}",
                f"Exec {label}",
            )
            susp = self._get(
                f"/api/v1/companies/{self.cid}/reports/suspense?financial_year_id={fy_id}",
                f"Suspense {label}",
            )
            wip_rpt = self._get(
                f"/api/v1/companies/{self.cid}/manufacturing/reports/wip-job-costing",
                f"WIP {label}",
            )
            pay_recon = self._get(
                f"/api/v1/companies/{self.cid}/payroll/reports/reconciliation",
                f"Payroll Recon {label}",
            )
            if not tb["is_balanced"] or not bs["is_reconciled"]:
                raise RuntimeError(
                    f"{label} accounting check failed: TB={tb['is_balanced']}, BS={bs['is_reconciled']}"
                )
            op = exec_sum.get("operational", {})
            summary[label] = {
                "fy_id": fy_id,
                "comparative_fy": exec_sum.get("comparative_fy_label"),
                "total_income": pl["total_income"],
                "total_expense": pl["total_expense"],
                "net_profit": pl["net_profit"],
                "total_assets": bs["total_assets"],
                "trial_balance_debit": tb["total_closing_debit"],
                "trial_balance_credit": tb["total_closing_credit"],
                "trial_balance_balanced": tb["is_balanced"],
                "balance_sheet_reconciled": bs["is_reconciled"],
                "wip_reconciled": wip_rpt.get("reconciled"),
                "payroll_reconciled": pay_recon.get("reconciled"),
                "suspense_balance": op.get("suspense_balance"),
                "suspense_items": len(susp.get("items", [])),
                "unposted_vouchers": op.get("unposted_vouchers_count"),
                "unreconciled_bank_lines": op.get("unreconciled_bank_lines_count"),
            }
        return summary

    def run_all(self) -> dict[str, Any]:
        """Execute full two-year demo data build and verification."""
        self.register_and_create_company()
        self.setup_masters()
        self._run_fy_operations(
            fy_id=self.fy24_id,
            start_year=2024,
            is_current_fy=False,
            revenue_scale=Decimal("1.00"),
        )
        self.carry_forward_fy24_to_fy25()
        self._run_fy_operations(
            fy_id=self.fy25_id,
            start_year=2025,
            is_current_fy=True,
            revenue_scale=Decimal("1.24"),
        )
        return self.verify_both_years()


def _reset_demo_org_if_exists() -> None:
    """Delete prior demo organization and user so seeding is cleanly idempotent."""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        existing_org = db.scalar(
            select(Organization).where(Organization.name == DEMO_ORG_NAME)
        )
        if existing_org is not None:
            db.execute(delete(Organization).where(Organization.id == existing_org.id))
        existing_user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if existing_user is not None:
            db.execute(delete(User).where(User.id == existing_user.id))
        db.commit()


def main() -> None:
    """Seed a fresh two-year LedgerForge demo database and print verified summary."""
    parser = argparse.ArgumentParser(description="Seed LedgerForge two-year full ERP demo data.")
    parser.add_argument(
        "--base-url",
        default=None,
        help="Optional remote base URL (e.g. https://your-app.vercel.app) instead of local DB.",
    )
    parser.add_argument("--email", default=DEMO_EMAIL, help="Demo account email.")
    parser.add_argument("--password", default=DEMO_PASSWORD, help="Demo account password.")
    parser.add_argument("--org-name", default=DEMO_ORG_NAME, help="Demo organization name.")
    args = parser.parse_args()

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("ledgerforge.http").setLevel(logging.WARNING)

    if args.base_url:
        with httpx.Client(
            base_url=args.base_url.rstrip("/"),
            timeout=30.0,
            follow_redirects=True,
        ) as remote_client:
            seeder = FullDemoSeeder(
                remote_client,
                email=args.email,
                password=args.password,
                org_name=args.org_name,
            )
            metrics = seeder.run_all()
            remote_client.post("/api/v1/auth/logout", headers=seeder.hdr)
    else:
        app = create_app()
        _reset_demo_org_if_exists()
        with TestClient(app) as client:
            seeder = FullDemoSeeder(
                client,
                email=args.email,
                password=args.password,
                org_name=args.org_name,
            )
            metrics = seeder.run_all()
            client.post("/api/v1/auth/logout", headers=seeder.hdr)

    print("\n=== LedgerForge 2-Year Full Demo Seed Complete ===")
    print(f"Email        : {args.email}")
    print(f"Password     : {args.password}")
    print(f"Organization : {args.org_name}")
    print(f"Company      : {DEMO_COMPANY_NAME} ({DEMO_COMPANY_CODE})")
    for fy_label, m in metrics.items():
        print(f"\n[{fy_label}]")
        for key, val in m.items():
            print(f"  {key:<22}: {val}")


if __name__ == "__main__":
    main()
