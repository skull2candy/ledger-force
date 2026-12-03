import { expect, test } from "@playwright/test";

test.describe("LedgerForge ERP Foundation Smoke", () => {
  test("login and registration pages render with accessible form controls", async ({
    page,
  }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "LedgerForge ERP" })).toBeVisible();
    await expect(page.getByLabel("Work email")).toBeVisible();
    await expect(page.getByLabel("Password")).toBeVisible();

    await page.getByRole("link", { name: "Create organization account" }).click();
    await expect(page).toHaveURL(/\/register$/);
    await expect(page.getByLabel("Organization name")).toBeVisible();
  });

  test("full tenant onboarding, company creation, and financial year flow", async ({
    page,
  }) => {
    const suffix = Date.now();
    await page.goto("/register");
    await page.getByLabel("Full name").fill("Rohan Kulkarni");
    await page.getByLabel("Organization name").fill(`Kulkarni Holdings ${suffix}`);
    await page.getByLabel("Work email").fill(`rohan.${suffix}@example.com`);
    await page.getByLabel("Password (min 10 characters)").fill("StrongLedger!2026");
    await page.getByRole("button", { name: "Create organization" }).click();

    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("heading", { name: "Workspace Overview" })).toBeVisible();

    await page.goto("/companies");
    await page.getByRole("button", { name: "New Company" }).click();
    await page.getByLabel("Display Name *").fill("Kulkarni Precision Pvt Ltd");
    await page.getByLabel("Short Code *").fill("KPPL");
    await page.getByRole("button", { name: "Create Company" }).click();
    await expect(page.getByText("Kulkarni Precision Pvt Ltd")).toBeVisible();

    await page.goto("/financial-years");
    await page.getByRole("button", { name: "New Financial Year" }).click();
    await page.getByRole("button", { name: "Create Financial Year" }).click();
    await expect(page.getByText("FY 2026-27")).toBeVisible();
  });
});
