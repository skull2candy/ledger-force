import { expect, test } from "@playwright/test";

test.describe("General Ledger Voucher & Trial Balance Smoke", () => {
  test("creates balanced journal voucher, posts atomically, and checks Trial Balance", async ({
    page,
  }) => {
    const suffix = Date.now();
    await page.goto("/register");
    await page.getByLabel("Full name").fill("Arjun Mehta");
    await page.getByLabel("Organization name").fill(`Mehta Exports ${suffix}`);
    await page.getByLabel("Work email").fill(`arjun.${suffix}@example.com`);
    await page.getByLabel("Password (min 10 characters)").fill("StrongLedger!2026");
    await page.getByRole("button", { name: "Create organization" }).click();
    await expect(page).toHaveURL(/\/$/);

    await page.goto("/companies");
    await page.getByRole("button", { name: "New Company" }).click();
    await page.getByLabel("Display Name *").fill("Mehta Exports Pvt Ltd");
    await page.getByLabel("Short Code *").fill("MEPL");
    await page.getByRole("button", { name: "Create Company" }).click();
    await expect(page.getByText("Mehta Exports Pvt Ltd")).toBeVisible();

    await page.goto("/financial-years");
    await page.getByRole("button", { name: "New Financial Year" }).click();
    await page.getByRole("button", { name: "Create Financial Year" }).click();
    await expect(page.getByText("FY 2026-27")).toBeVisible();

    await page.goto("/masters/ledgers");
    for (const [code, name, amt, dir] of [
      ["CASH01", "Petty Cash", "10000.00", "DEBIT"],
      ["CAP01", "Owner Capital", "10000.00", "CREDIT"],
    ]) {
      await page.getByRole("button", { name: /New Ledger/i }).click();
      await page.getByLabel("Ledger Code *").fill(code);
      await page.getByLabel("Ledger Name *").fill(name);
      await page.getByLabel(/Opening Balance/i).fill(amt);
      await page.getByLabel("Opening Direction").selectOption(dir);
      await page.getByRole("button", { name: "Create Ledger" }).click();
      await expect(page.getByText(name)).toBeVisible();
    }

    await page.goto("/vouchers/new");
    await page.getByLabel("Ledger for line 1").click();
    await page.getByRole("option", { name: /CASH01/i }).click();
    await page.getByLabel("Debit amount line 1").fill("1500.00");

    await page.getByLabel("Ledger for line 2").click();
    await page.getByRole("option", { name: /CAP01/i }).click();
    await page.getByLabel("Credit amount line 2").fill("1500.00");

    await expect(page.getByText("BALANCED")).toBeVisible();
    await page.getByRole("button", { name: "Post to GL" }).click();
    await page.getByRole("button", { name: "Confirm & Post" }).click();
    await expect(page.getByText(/JV\/\d{2}-\d{2}\/00001/)).toBeVisible();

    await page.goto("/reports/trial-balance");
    await expect(page.getByText("BOOKS BALANCED (Dr = Cr)")).toBeVisible();
  });
});
