"""E-Invoicing (IRP) & E-Way Bill integration interfaces and payload builders.

Live government IRP/NIC/GSTN submissions require authorized GSP/IRP credentials
and formal sandbox/production certification. This module defines strict interfaces
and schema payloads without fabricating live IRNs or claiming government filing.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from app.modules.companies.models import Company
from app.modules.gst.models import GstCompanySettings, GstInvoice, GstParty


@dataclass(slots=True)
class GatewayDispatchResult:
    """Outcome of an E-Invoice or E-Way Bill gateway call."""

    status: str
    message: str
    payload: dict[str, Any]
    irn: str | None = None
    eway_bill_number: str | None = None


class EInvoiceGatewayAdapter(Protocol):
    """Interface for NIC/IRP E-Invoice generation."""

    def generate_irn(self, *, payload: dict[str, Any]) -> GatewayDispatchResult: ...


class EWayBillGatewayAdapter(Protocol):
    """Interface for NIC E-Way Bill generation."""

    def generate_eway_bill(self, *, payload: dict[str, Any]) -> GatewayDispatchResult: ...


class UnconfiguredGatewayAdapter:
    """Default safe adapter when authorized IRP/GSP credentials are not configured."""

    def generate_irn(self, *, payload: dict[str, Any]) -> GatewayDispatchResult:
        return GatewayDispatchResult(
            status="CREDENTIALS_REQUIRED",
            message=(
                "Live IRP E-Invoice generation is disabled: authorized NIC/IRP/GSP credentials "
                "and sandbox integration testing are required."
            ),
            payload=payload,
        )

    def generate_eway_bill(self, *, payload: dict[str, Any]) -> GatewayDispatchResult:
        return GatewayDispatchResult(
            status="CREDENTIALS_REQUIRED",
            message=(
                "Live NIC E-Way Bill generation is disabled: authorized EWB API credentials "
                "and sandbox integration testing are required."
            ),
            payload=payload,
        )


def build_einvoice_irn_payload(
    *,
    company: Company,
    settings: GstCompanySettings,
    invoice: GstInvoice,
    party: GstParty,
) -> dict[str, Any]:
    """Assemble NIC E-Invoice v1.1 schema payload from a posted GST document."""
    doc_type_code = "INV" if invoice.document_type == "SALES_INVOICE" else (
        "CRN" if invoice.document_type == "CREDIT_NOTE" else "DBN"
    )
    return {
        "Version": "1.1",
        "TranDtls": {
            "TaxSch": "GST",
            "SupTyp": "SEZWP" if party.registration_type == "SEZ_WITH_PAY" else "B2B",
            "RegRev": "Y" if invoice.is_reverse_charge else "N",
        },
        "DocDtls": {
            "Typ": doc_type_code,
            "No": invoice.document_number,
            "Dt": invoice.document_date.strftime("%d/%m/%Y"),
        },
        "SellerDtls": {
            "Gstin": settings.gstin,
            "LglNm": company.legal_name or company.name,
            "Stcd": invoice.company_state_code,
        },
        "BuyerDtls": {
            "Gstin": party.gstin or "URP",
            "LglNm": party.legal_name,
            "Pos": invoice.place_of_supply_state_code,
            "Stcd": party.state_code or invoice.place_of_supply_state_code,
        },
        "ItemList": [
            {
                "SlNo": str(line.line_number),
                "PrdDesc": line.description,
                "IsServc": "Y" if line.supply_type == "SERVICES" else "N",
                "HsnCd": line.hsn_sac_code or "",
                "Qty": str(line.quantity),
                "Unit": line.uqc,
                "UnitPrice": str(line.unit_price),
                "Discount": str(line.discount_amount),
                "AssAmt": str(line.taxable_value),
                "GstRt": str(
                    line.igst_rate
                    if invoice.supply_scope == "INTER_STATE"
                    else (line.cgst_rate + line.sgst_rate)
                ),
                "IgstAmt": str(line.igst_amount),
                "CgstAmt": str(line.cgst_amount),
                "SgstAmt": str(line.sgst_amount),
                "CesAmt": str(line.cess_amount),
                "TotItemVal": str(line.line_total),
            }
            for line in invoice.lines
        ],
        "ValDtls": {
            "AssVal": str(invoice.taxable_value),
            "CgstVal": str(invoice.cgst_total),
            "SgstVal": str(invoice.sgst_total),
            "IgstVal": str(invoice.igst_total),
            "CesVal": str(invoice.cess_total),
            "RndOffAmt": str(invoice.round_off_amount),
            "TotInvVal": str(invoice.grand_total),
        },
    }


def build_eway_bill_payload(
    *,
    company: Company,
    settings: GstCompanySettings,
    invoice: GstInvoice,
    party: GstParty,
    transporter_id: str | None,
    vehicle_number: str | None,
    distance_km: int | None,
) -> dict[str, Any]:
    """Assemble NIC E-Way Bill payload from a posted GST document."""
    return {
        "supplyType": "O" if invoice.document_type in ("SALES_INVOICE", "CREDIT_NOTE") else "I",
        "subSupplyType": "1",
        "docType": "INV" if invoice.document_type == "SALES_INVOICE" else "BIL",
        "docNo": invoice.document_number,
        "docDate": invoice.document_date.strftime("%d/%m/%Y"),
        "fromGstin": settings.gstin,
        "fromTrdName": company.name,
        "fromStateCode": int(invoice.company_state_code) if invoice.company_state_code.isdigit() else None,
        "toGstin": party.gstin or "URP",
        "toTrdName": party.legal_name,
        "toStateCode": int(invoice.place_of_supply_state_code) if invoice.place_of_supply_state_code.isdigit() else None,
        "totalValue": str(invoice.taxable_value),
        "cgstValue": str(invoice.cgst_total),
        "sgstValue": str(invoice.sgst_total),
        "igstValue": str(invoice.igst_total),
        "cessValue": str(invoice.cess_total),
        "totInvValue": str(invoice.grand_total),
        "transporterId": transporter_id or "",
        "vehicleNo": vehicle_number or "",
        "transDistance": str(distance_km or 0),
    }
