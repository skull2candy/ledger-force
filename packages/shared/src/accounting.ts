export interface KeyboardShortcut {
  id: string;
  combo: string;
  label: string;
  scope: "global" | "navigation" | "workspace";
  href?: string;
}

export const KEYBOARD_SHORTCUTS: KeyboardShortcut[] = [
  {
    id: "command-palette",
    combo: "Ctrl+K",
    label: "Open command & navigation palette",
    scope: "global"
  },
  {
    id: "company-switcher",
    combo: "Alt+C",
    label: "Switch active company",
    scope: "global"
  },
  {
    id: "shortcut-help",
    combo: "Alt+/",
    label: "Open keyboard shortcuts & keybinding config",
    scope: "global"
  },
  {
    id: "toggle-theme",
    combo: "Alt+D",
    label: "Toggle dark / light color theme",
    scope: "global"
  },
  {
    id: "nav-dashboard",
    combo: "Alt+1",
    label: "Go to Workspace Overview",
    scope: "navigation",
    href: "/"
  },
  {
    id: "nav-companies",
    combo: "Alt+2",
    label: "Go to Companies",
    scope: "navigation",
    href: "/companies"
  },
  {
    id: "nav-fy",
    combo: "Alt+3",
    label: "Go to Financial Years",
    scope: "navigation",
    href: "/financial-years"
  },
  {
    id: "nav-audit",
    combo: "Alt+4",
    label: "Go to Audit Trail",
    scope: "navigation",
    href: "/audit-logs"
  },
  {
    id: "nav-ledgers",
    combo: "Alt+5",
    label: "Go to Ledgers & Opening Balances",
    scope: "navigation",
    href: "/masters/ledgers"
  },
  {
    id: "nav-account-groups",
    combo: "Alt+6",
    label: "Go to Account Groups",
    scope: "navigation",
    href: "/masters/account-groups"
  },
  {
    id: "nav-cost-centres",
    combo: "Alt+7",
    label: "Go to Cost Centres",
    scope: "navigation",
    href: "/masters/cost-centres"
  },
  {
    id: "nav-vouchers",
    combo: "Alt+V",
    label: "Go to Vouchers & Journal Register",
    scope: "navigation",
    href: "/vouchers"
  },
  {
    id: "nav-trial-balance",
    combo: "Alt+T",
    label: "Go to Trial Balance",
    scope: "navigation",
    href: "/reports/trial-balance"
  },
  {
    id: "nav-costing",
    combo: "Alt+O",
    label: "Go to Cost Accounting & Budgets",
    scope: "navigation",
    href: "/costing/overview"
  },
  {
    id: "nav-manufacturing",
    combo: "Alt+M",
    label: "Go to Production Orders & WIP",
    scope: "navigation",
    href: "/manufacturing/orders"
  },
  {
    id: "nav-payroll",
    combo: "Alt+Y",
    label: "Go to Payroll Runs & Payslips",
    scope: "navigation",
    href: "/payroll/runs"
  },
  {
    id: "new-ledger",
    combo: "Alt+N",
    label: "New Ledger (on Ledgers screen)",
    scope: "workspace"
  },
  {
    id: "voucher-add-line",
    combo: "Ctrl+Enter",
    label: "Add voucher posting line",
    scope: "workspace"
  },
  {
    id: "voucher-auto-balance",
    combo: "Alt+B",
    label: "Auto-balance active voucher line",
    scope: "workspace"
  }
];

export function normalizeShortcutCombo(input: {
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  shiftKey: boolean;
  key: string;
}): string | null {
  const rawKey = input.key;
  if (!rawKey) return null;
  const ignoreOnlyModifiers = ["Control", "Meta", "Alt", "Shift"];
  if (ignoreOnlyModifiers.includes(rawKey)) return null;
  const parts: string[] = [];
  if (input.ctrlKey || input.metaKey) parts.push("Ctrl");
  if (input.altKey) parts.push("Alt");
  if (input.shiftKey) parts.push("Shift");
  if (parts.length === 0) return null;
  const normalizedKey =
    rawKey === "Enter"
      ? "Enter"
      : rawKey === "/"
        ? "/"
        : rawKey.length === 1
          ? rawKey.toUpperCase()
          : rawKey;
  parts.push(normalizedKey);
  return parts.join("+");
}

export const DEFAULT_INDIAN_TIMEZONE = "Asia/Kolkata";
export const DEFAULT_CURRENCY = "INR";

export const SUPPORTED_CURRENCIES = [
  { code: "INR", symbol: "₹", name: "Indian Rupee", decimals: 2 },
  { code: "USD", symbol: "$", name: "US Dollar", decimals: 2 },
  { code: "EUR", symbol: "€", name: "Euro", decimals: 2 },
  { code: "GBP", symbol: "£", name: "British Pound", decimals: 2 },
  { code: "AED", symbol: "AED", name: "UAE Dirham", decimals: 2 },
  { code: "SGD", symbol: "S$", name: "Singapore Dollar", decimals: 2 }
] as const;

export const CURRENCY_DECIMAL_REGEX = /^-?\d+(\.\d{1,4})?$/;

/**
 * Formats an exact decimal string for display without converting to binary floating point
 * for precision-critical integer/fractional splitting.
 */
export function formatDecimalDisplay(
  value: string,
  currencyCode: string = DEFAULT_CURRENCY
): string {
  const trimmed = value.trim();
  if (!CURRENCY_DECIMAL_REGEX.test(trimmed)) {
    return trimmed;
  }
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const [intPart, fracPart = "00"] = unsigned.split(".");
  const paddedFrac = (fracPart + "00").slice(0, 2);

  const grouped =
    currencyCode === "INR" ? formatIndianGrouping(intPart) : formatStandardGrouping(intPart);

  return `${negative ? "-" : ""}${grouped}.${paddedFrac}`;
}

export function getCurrencySymbol(currencyCode: string = DEFAULT_CURRENCY): string {
  const found = SUPPORTED_CURRENCIES.find((c) => c.code === currencyCode.toUpperCase());
  return found ? found.symbol : currencyCode;
}

/**
 * Formats an exact currency amount with symbol and optional accounting parentheses for negatives.
 */
export function formatCurrencyAmount(
  value: string | number,
  currencyCode: string = DEFAULT_CURRENCY,
  options?: { negativeInParentheses?: boolean }
): string {
  const raw = typeof value === "number" ? value.toFixed(2) : String(value);
  const trimmed = raw.trim();
  const negative = trimmed.startsWith("-");
  const formattedUnsigned = formatDecimalDisplay(negative ? trimmed.slice(1) : trimmed, currencyCode);
  const sym = getCurrencySymbol(currencyCode);
  const space = sym.length > 1 ? " " : "";
  if (negative && options?.negativeInParentheses) {
    return `(${sym}${space}${formattedUnsigned})`;
  }
  return `${negative ? "-" : ""}${sym}${space}${formattedUnsigned}`;
}

function formatIndianGrouping(intPart: string): string {
  if (intPart.length <= 3) return intPart;
  const lastThree = intPart.slice(-3);
  const rest = intPart.slice(0, -3);
  const groupedRest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${groupedRest},${lastThree}`;
}

function formatStandardGrouping(intPart: string): string {
  return intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/**
 * Suggests an Indian standard financial year (April 1 to March 31) for a given ISO date string.
 */
export function suggestIndianFinancialYear(isoDate: string): {
  label: string;
  start_date: string;
  end_date: string;
} {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate);
  if (!match) {
    throw new Error(`Invalid ISO date: ${isoDate}`);
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const fyStartYear = month >= 4 ? year : year - 1;
  const fyEndYear = fyStartYear + 1;
  const shortEnd = String(fyEndYear).slice(-2);

  return {
    label: `FY ${fyStartYear}-${shortEnd}`,
    start_date: `${fyStartYear}-04-01`,
    end_date: `${fyEndYear}-03-31`
  };
}

export const INDIAN_STATE_CODES: ReadonlyArray<{ code: string; name: string }> = [
  { code: "01", name: "Jammu & Kashmir" },
  { code: "02", name: "Himachal Pradesh" },
  { code: "03", name: "Punjab" },
  { code: "04", name: "Chandigarh" },
  { code: "05", name: "Uttarakhand" },
  { code: "06", name: "Haryana" },
  { code: "07", name: "Delhi" },
  { code: "08", name: "Rajasthan" },
  { code: "09", name: "Uttar Pradesh" },
  { code: "10", name: "Bihar" },
  { code: "11", name: "Sikkim" },
  { code: "12", name: "Arunachal Pradesh" },
  { code: "13", name: "Nagaland" },
  { code: "14", name: "Manipur" },
  { code: "15", name: "Mizoram" },
  { code: "16", name: "Tripura" },
  { code: "17", name: "Meghalaya" },
  { code: "18", name: "Assam" },
  { code: "19", name: "West Bengal" },
  { code: "20", name: "Jharkhand" },
  { code: "21", name: "Odisha" },
  { code: "22", name: "Chhattisgarh" },
  { code: "23", name: "Madhya Pradesh" },
  { code: "24", name: "Gujarat" },
  { code: "26", name: "Dadra & Nagar Haveli and Daman & Diu" },
  { code: "27", name: "Maharashtra" },
  { code: "29", name: "Karnataka" },
  { code: "30", name: "Goa" },
  { code: "31", name: "Lakshadweep" },
  { code: "32", name: "Kerala" },
  { code: "33", name: "Tamil Nadu" },
  { code: "34", name: "Puducherry" },
  { code: "35", name: "Andaman & Nicobar Islands" },
  { code: "36", name: "Telangana" },
  { code: "37", name: "Andhra Pradesh" },
  { code: "38", name: "Ladakh" },
  { code: "97", name: "Other Territory" }
];

const GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const PAN_REGEX = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
const GSTIN_STRUCTURE_REGEX = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

export function computeGstinCheckDigit(first14: string): string {
  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const codePoint = GSTIN_CHARS.indexOf(first14[i]);
    if (codePoint < 0) {
      throw new Error(`Invalid character in GSTIN: ${first14[i]}`);
    }
    const factor = i % 2 === 0 ? 1 : 2;
    const prod = codePoint * factor;
    sum += Math.floor(prod / 36) + (prod % 36);
  }
  const checkCode = (36 - (sum % 36)) % 36;
  return GSTIN_CHARS[checkCode];
}

export function validatePan(pan: string): boolean {
  return PAN_REGEX.test(pan.trim().toUpperCase());
}

const TAN_REGEX = /^[A-Z]{4}[0-9]{5}[A-Z]$/;

export function validateTan(tan: string): boolean {
  return TAN_REGEX.test(tan.trim().toUpperCase());
}

export function validateGstin(gstin: string): {
  valid: boolean;
  reason?: string;
  stateCode?: string;
  pan?: string;
} {
  const clean = gstin.trim().toUpperCase();
  if (!GSTIN_STRUCTURE_REGEX.test(clean)) {
    return { valid: false, reason: "GSTIN must match 15-character Indian GSTIN format." };
  }
  const stateCode = clean.slice(0, 2);
  if (!INDIAN_STATE_CODES.some((s) => s.code === stateCode)) {
    return { valid: false, reason: `Unknown GST state code '${stateCode}'.` };
  }
  const expected = computeGstinCheckDigit(clean.slice(0, 14));
  if (clean[14] !== expected) {
    return { valid: false, reason: `Invalid GSTIN checksum digit (expected '${expected}').` };
  }
  return { valid: true, stateCode, pan: clean.slice(2, 12) };
}
