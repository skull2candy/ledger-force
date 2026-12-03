import assert from "node:assert/strict";
import test from "node:test";
import {
  formatDecimalDisplay,
  suggestIndianFinancialYear,
} from "../../../../packages/shared/dist/index.js";

test("shared decimal display formats INR and USD consistently for web", () => {
  assert.equal(formatDecimalDisplay("250000.50", "INR"), "2,50,000.50");
  assert.equal(formatDecimalDisplay("250000.50", "USD"), "250,000.50");
});

test("shared Indian financial year helper resolves fiscal boundary", () => {
  const fy = suggestIndianFinancialYear("2026-12-02");
  assert.equal(fy.label, "FY 2026-27");
  assert.equal(fy.start_date, "2026-04-01");
  assert.equal(fy.end_date, "2027-03-31");
});
