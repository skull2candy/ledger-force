"""Authoritative Indian GSTIN, PAN, and State Code validation helpers."""

import re

INDIAN_GST_STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "26": "Dadra & Nagar Haveli and Daman & Diu",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
}

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def compute_gstin_check_digit(first14: str) -> str:
    """Compute Mod-36 GSTIN check digit for the first 14 characters."""
    total = 0
    for idx, ch in enumerate(first14):
        code_point = _GSTIN_CHARS.find(ch)
        if code_point < 0:
            raise ValueError(f"Invalid GSTIN character '{ch}'.")
        factor = 1 if idx % 2 == 0 else 2
        prod = code_point * factor
        total += (prod // 36) + (prod % 36)
    check_code = (36 - (total % 36)) % 36
    return _GSTIN_CHARS[check_code]


def validate_pan(pan: str) -> str:
    """Normalize and validate 10-character Indian PAN."""
    clean = pan.strip().upper()
    if not _PAN_RE.match(clean):
        raise ValueError("PAN must follow 10-character format (e.g. AABCS1234F).")
    return clean


def validate_gstin(gstin: str) -> tuple[str, str, str]:
    """Validate 15-character Indian GSTIN and return (gstin, state_code, pan)."""
    clean = gstin.strip().upper()
    if not _GSTIN_RE.match(clean):
        raise ValueError("GSTIN must match 15-character Indian GSTIN structure.")
    state_code = clean[:2]
    if state_code not in INDIAN_GST_STATE_CODES:
        raise ValueError(f"Invalid Indian GST state code '{state_code}'.")
    expected = compute_gstin_check_digit(clean[:14])
    if clean[14] != expected:
        raise ValueError(f"Invalid GSTIN checksum digit (expected '{expected}').")
    return clean, state_code, clean[2:12]


def validate_state_code(state_code: str) -> str:
    """Validate 2-digit Indian GST state/UT code."""
    clean = state_code.strip()
    if clean not in INDIAN_GST_STATE_CODES:
        raise ValueError(f"Unsupported GST state code '{clean}'.")
    return clean
