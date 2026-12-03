import assert from "node:assert/strict";
import test from "node:test";
import {
  computeGstinCheckDigit,
  formatDecimalDisplay,
  normalizeShortcutCombo,
  suggestIndianFinancialYear,
  validateGstin,
  validatePan,
  validateTan
} from "./accounting.js";

test("formatDecimalDisplay uses Indian numbering grouping for INR", () => {
  assert.equal(formatDecimalDisplay("1234567.5", "INR"), "12,34,567.50");
  assert.equal(formatDecimalDisplay("-100000.25", "INR"), "-1,00,000.25");
  assert.equal(formatDecimalDisplay("500", "INR"), "500.00");
});

test("formatDecimalDisplay uses international grouping for USD", () => {
  assert.equal(formatDecimalDisplay("1234567.89", "USD"), "1,234,567.89");
});

test("suggestIndianFinancialYear resolves April-March boundary correctly", () => {
  assert.deepEqual(suggestIndianFinancialYear("2026-04-01"), {
    label: "FY 2026-27",
    start_date: "2026-04-01",
    end_date: "2027-03-31"
  });
  assert.deepEqual(suggestIndianFinancialYear("2026-03-31"), {
    label: "FY 2025-26",
    start_date: "2025-04-01",
    end_date: "2026-03-31"
  });
});

test("validatePan and validateGstin enforce structure and mod-36 checksum", () => {
  assert.equal(validatePan("AABCS1234F"), true);
  assert.equal(validatePan("INVALID123"), false);

  const prefix14 = "27AABCS1234F1Z";
  const validGstin = `${prefix14}${computeGstinCheckDigit(prefix14)}`;
  const ok = validateGstin(validGstin);
  assert.equal(ok.valid, true);
  assert.equal(ok.stateCode, "27");
  assert.equal(ok.pan, "AABCS1234F");

  const badChecksum = validateGstin(`${prefix14}${validGstin[14] === "A" ? "B" : "A"}`);
  assert.equal(badChecksum.valid, false);
});

test("validateTan enforces AAAA99999A structure", () => {
  assert.equal(validateTan("MUMT12345E"), true);
  assert.equal(validateTan("mumt12345e"), true);
  assert.equal(validateTan("BADTAN123"), false);
  assert.equal(validateTan("1234567890"), false);
});

test("normalizeShortcutCombo normalizes modified key combinations", () => {
  assert.equal(
    normalizeShortcutCombo({ ctrlKey: true, metaKey: false, altKey: false, shiftKey: false, key: "k" }),
    "Ctrl+K"
  );
  assert.equal(
    normalizeShortcutCombo({ ctrlKey: false, metaKey: false, altKey: true, shiftKey: false, key: "v" }),
    "Alt+V"
  );
  assert.equal(
    normalizeShortcutCombo({ ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, key: "a" }),
    null
  );
});
