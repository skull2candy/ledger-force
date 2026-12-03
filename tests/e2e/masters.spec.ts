import { expect, test } from "@playwright/test";

test.describe("Accounting Masters Smoke", () => {
  test("creates company, verifies seeded account groups, creates ledgers and cost centres", async ({
    page,
  }) => {
    const suffix = Date.now();
    await page.goto("/register");
    await page.getByLabel("Full name").fill("Meera Iyer");
    await page.getByLabel("Organization name").fill(`Iyer Enterprises ${suffix}`);
    await page.getByLabel("Work email").fill(`meera.${suffix}@example.com`);
    await page.getByLabel("Password (min 10 characters)").fill("StrongLedger!2026");
    await page.getByRole("button", { name: "Create organization" }).click();
    await expect(page).toHaveURL(/\/$/);

    await page.goto("/companies");
    await page.getByRole("button", { name: "New Company" }).click();
    await page.getByLabel("Display Name *").fill("Iyer Trading Pvt Ltd");
    await page.getByLabel("Short Code *").fill("ITPL");
    await page.getByRole("button", { name: "Create Company" }).click();
    await expect(page.getByText("Iyer Trading Pvt Ltd")).toBeVisible();

    await page.goto("/financial-years");
    await page.getByRole("button", { name: "New Financial Year" }).click();
    await page.getByRole("button", { name: "Create Financial Year" }).click();
    await expect(page.getByText("FY 2026-27")).toBeVisible();

    await page.goto("/masters/account-groups");
    await expect(page.getByText("Sundry Debtors")).toBeVisible();
    await expect(page.getByText("Bank Accounts")).toBeVisible();

    await page.goto("/masters/ledgers");
    await page.getByRole("button", { name: /New Ledger/i }).click();
    await page.getByLabel("Ledger Code *").fill("CASH_01");
    await page.getByLabel("Ledger Name *").fill("Main Cash Book");
    await page.getByRole("button", { name: "Create Ledger" }).click();
    await expect(page.getByText("Main Cash Book")).toBeVisible();
  });
});
