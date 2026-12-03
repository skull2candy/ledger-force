"""Validators for Indian TAN, PAN, BSR codes, and Indian FY Quarter resolution."""

from datetime import date
import re

from app.modules.gst.validators import validate_pan

_TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
_BSR_RE = re.compile(r"^[0-9]{7}$")

__all__ = ["validate_pan", "validate_tan", "validate_bsr_code", "resolve_indian_quarter"]


def validate_tan(tan: str) -> str:
    """Validate 10-character Indian Tax Deduction and Collection Account Number (TAN)."""
    clean = tan.strip().upper()
    if not _TAN_RE.match(clean):
        raise ValueError("TAN must follow 10-character format (e.g., MUMT12345E).")
    return clean


def validate_bsr_code(bsr: str) -> str:
    """Validate 7-digit Reserve Bank / Authorized Bank BSR branch code."""
    clean = bsr.strip()
    if not _BSR_RE.match(clean):
        raise ValueError("BSR code must be a 7-digit numeric bank branch code.")
    return clean


def resolve_indian_quarter(txn_date: date) -> str:
    """Resolve Indian tax quarter (Apr-Jun=Q1, Jul-Sep=Q2, Oct-Dec=Q3, Jan-Mar=Q4)."""
    m = txn_date.month
    if 4 <= m <= 6:
        return "Q1"
    if 7 <= m <= 9:
        return "Q2"
    if 10 <= m <= 12:
        return "Q3"
    return "Q4"
