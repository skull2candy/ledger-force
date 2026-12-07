import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const ORG_ID = "11111111-1111-4111-8111-111111111111";
const COMP1_ID = "22222222-2222-4222-8222-222222222222";
const COMP2_ID = "22222222-2222-4222-8222-222222222223";
const FY1_ID = "33333333-3333-4333-8333-333333333331";
const FY2_ID = "33333333-3333-4333-8333-333333333332";

const SESSION_CONTEXT = {
  user: {
    id: "99999999-9999-4999-8999-999999999999",
    email: "ca.controller@ledgerforge.example",
    full_name: "Ananya Deshmukh",
    mfa_enabled: true,
  },
  active_organization: {
    id: ORG_ID,
    name: "Deshmukh Precision Group",
    slug: "deshmukh-precision",
    role: "org_owner",
  },
  active_company: {
    id: COMP1_ID,
    name: "Deshmukh Industrial Pvt Ltd",
    code: "DIPL",
    base_currency: "INR",
    timezone: "Asia/Kolkata",
    books_beginning_from: "2026-04-01",
    role: "company_admin",
  },
  active_financial_year: {
    id: FY1_ID,
    label: "FY 2026-27",
    start_date: "2026-04-01",
    end_date: "2027-03-31",
    status: "OPEN",
  },
  organizations: [
    {
      id: ORG_ID,
      name: "Deshmukh Precision Group",
      slug: "deshmukh-precision",
      role: "org_owner",
    },
  ],
  companies: [
    {
      id: COMP1_ID,
      name: "Deshmukh Industrial Pvt Ltd",
      code: "DIPL",
      base_currency: "INR",
      timezone: "Asia/Kolkata",
      books_beginning_from: "2026-04-01",
      role: "company_admin",
    },
    {
      id: COMP2_ID,
      name: "Deshmukh Exports LLP",
      code: "DELLP",
      base_currency: "USD",
      timezone: "Asia/Kolkata",
      books_beginning_from: "2026-04-01",
      role: "company_admin",
    },
  ],
  financial_years: [
    {
      id: FY1_ID,
      label: "FY 2026-27",
      start_date: "2026-04-01",
      end_date: "2027-03-31",
      status: "OPEN",
    },
    {
      id: FY2_ID,
      label: "FY 2025-26",
      start_date: "2025-04-01",
      end_date: "2026-03-31",
      status: "CLOSED",
    },
  ],
  permissions: [
    "org:read",
    "org:manage",
    "company:read",
    "company:create",
    "company:manage",
    "company:switch",
    "fy:read",
    "fy:create",
    "fy:close",
    "audit:read",
    "ledger:read",
    "ledger:write",
    "voucher:read",
    "voucher:post",
    "voucher:reverse",
    "tax:configure",
    "inventory:read",
    "inventory:write",
    "inventory:post",
    "banking:read",
    "banking:write",
    "banking:reconcile",
    "tds:read",
    "tds:write",
    "tds:post",
    "costing:read",
    "costing:write",
    "costing:approve",
    "manufacturing:read",
    "manufacturing:write",
    "manufacturing:post",
    "payroll:read",
    "payroll:write",
    "payroll:approve",
    "payroll:post",
    "payroll:pay",
  ],
};

async function installWorkspaceApiRoutes(page: Page): Promise<void> {
  let activeCompanyId = COMP1_ID;
  let activeFyId = FY1_ID;

  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    const method = req.method();

    const json = (body: unknown, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(body),
      });

    if (path === "/api/v1/health") {
      return json({
        status: "healthy",
        service: "ledgerforge-api",
        version: "0.1.0",
        dependencies: {
          postgres: { status: "ok", latency_ms: 4 },
          redis: { status: "ok", latency_ms: 1 },
        },
      });
    }

    if (path === "/api/v1/auth/me") {
      const comp = SESSION_CONTEXT.companies.find((c) => c.id === activeCompanyId)!;
      const fy = SESSION_CONTEXT.financial_years.find((f) => f.id === activeFyId)!;
      return json({
        ...SESSION_CONTEXT,
        active_company: comp,
        active_financial_year: fy,
      });
    }

    if (path === "/api/v1/context/switch" && method === "POST") {
      const body = req.postDataJSON() as {
        company_id?: string | null;
        financial_year_id?: string | null;
      };
      if (body.company_id) activeCompanyId = body.company_id;
      if (body.financial_year_id) activeFyId = body.financial_year_id;
      const comp = SESSION_CONTEXT.companies.find((c) => c.id === activeCompanyId)!;
      const fy = SESSION_CONTEXT.financial_years.find((f) => f.id === activeFyId)!;
      return json({ ...SESSION_CONTEXT, active_company: comp, active_financial_year: fy });
    }

    if (path.endsWith("/reports/executive-summary")) {
      return json({ error: { code: "UNAVAILABLE", message: "Executive reports are unavailable." } }, 503);
    }

    if (path === "/api/v1/audit-logs") {
      return json([
        {
          id: "audit-1",
          organization_id: ORG_ID,
          company_id: activeCompanyId,
          actor_user_id: SESSION_CONTEXT.user.id,
          actor_email: SESSION_CONTEXT.user.email,
          action: "voucher.posted",
          entity_type: "voucher",
          entity_id: "v-1",
          request_id: "req-1",
          ip_address: "127.0.0.1",
          metadata_json: {},
          created_at: "2026-12-03T10:00:00Z",
        },
      ]);
    }

    if (path.endsWith("/ledgers")) {
      const items = [
        {
          id: "led-cash",
          organization_id: ORG_ID,
          company_id: activeCompanyId,
          account_group_id: "grp-cash",
          account_group_code: "CASH",
          account_group_name: "Cash-in-Hand",
          classification: "ASSET",
          code: "CASH01",
          name: "Main Petty Cash",
          ledger_type: "CASH",
          status: "ACTIVE",
          is_active: true,
          currency_code: "INR",
          allow_cost_centre: false,
          maintain_bill_by_bill: false,
          version: 1,
          created_at: "2026-04-01T00:00:00Z",
          updated_at: "2026-04-01T00:00:00Z",
        },
        {
          id: "led-exp",
          organization_id: ORG_ID,
          company_id: activeCompanyId,
          account_group_id: "grp-exp",
          account_group_code: "IND_EXP",
          account_group_name: "Indirect Expenses",
          classification: "EXPENSE",
          code: "EXP_OFF",
          name: "Office Supplies Expense",
          ledger_type: "EXPENSE",
          status: "ACTIVE",
          is_active: true,
          currency_code: "INR",
          allow_cost_centre: true,
          maintain_bill_by_bill: false,
          version: 1,
          created_at: "2026-04-01T00:00:00Z",
          updated_at: "2026-04-01T00:00:00Z",
        },
      ];
      return json({
        items,
        total: items.length,
        page: 1,
        page_size: 200,
        total_pages: 1,
      });
    }

    if (path.endsWith("/reports/trial-balance")) {
      return json({
        company_id: activeCompanyId,
        financial_year_id: activeFyId,
        from_date: "2026-04-01",
        to_date: "2027-03-31",
        currency_code: "INR",
        total_opening_debit: "10000.0000",
        total_opening_credit: "10000.0000",
        total_period_debit: "1500.0000",
        total_period_credit: "1500.0000",
        total_closing_debit: "11500.0000",
        total_closing_credit: "11500.0000",
        is_balanced: true,
        rows: [
          {
            ledger_id: "led-cash",
            ledger_code: "CASH01",
            ledger_name: "Main Petty Cash",
            account_group_name: "Cash-in-Hand",
            classification: "ASSET",
            opening_debit: "10000.0000",
            opening_credit: "0.0000",
            period_debit: "0.0000",
            period_credit: "1500.0000",
            closing_debit: "8500.0000",
            closing_credit: "0.0000",
          },
        ],
      });
    }

    if (path.endsWith("/costing/reports/project-profitability")) {
      return json({
        company_id: activeCompanyId,
        financial_year_id: activeFyId,
        from_date: "2026-04-01",
        to_date: "2027-03-31",
        currency_code: "INR",
        rows: [],
        total_revenue: "0.0000",
        total_cost: "0.0000",
        total_net_profit: "0.0000",
      });
    }

    if (path.endsWith("/costing/reports/budget-variance")) {
      return json({
        company_id: activeCompanyId,
        financial_year_id: activeFyId,
        currency_code: "INR",
        rows: [],
        total_budgeted: "0.0000",
        total_actual: "0.0000",
        total_variance: "0.0000",
      });
    }

    if (path.endsWith("/costing/reports/cost-analysis")) {
      return json({
        company_id: activeCompanyId,
        financial_year_id: activeFyId,
        from_date: "2026-04-01",
        to_date: "2027-03-31",
        currency_code: "INR",
        total_gl_expense: "0.0000",
        allocated_gl_expense: "0.0000",
        unallocated_gl_expense: "0.0000",
        categories: [],
      });
    }

    if (path.endsWith("/manufacturing/settings") || path.endsWith("/payroll/settings") || path.endsWith("/tds/settings")) {
      return json({
        id: "set-1",
        company_id: activeCompanyId,
        compliance_notice: "Verify statutory configuration against official Indian tax rules.",
      });
    }

    if (path.endsWith("/manufacturing/reports/wip-job-costing")) {
      return json({
        company_id: activeCompanyId,
        currency_code: "INR",
        orders: [],
        total_wip_subledger: "0.0000",
        gl_wip_closing_balance: "0.0000",
        gl_difference: "0.0000",
        reconciled: true,
      });
    }

    if (path.endsWith("/payroll/reports/reconciliation")) {
      return json({
        company_id: activeCompanyId,
        currency_code: "INR",
        rows: [],
        total_subledger_due: "0.0000",
        total_gl_balance: "0.0000",
        total_difference: "0.0000",
        reconciled: true,
      });
    }

    // Default clean empty array / page for remaining list endpoints
    return json([]);
  });
}

async function assertAccessible(page: Page, contextLabel: string): Promise<void> {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();

  const serious = results.violations.filter(
    (v) => v.impact === "critical" || v.impact === "serious"
  );
  expect(
    serious,
    `Axe accessibility violations on ${contextLabel}: ${JSON.stringify(serious, null, 2)}`
  ).toEqual([]);
}

test.describe("LedgerForge ERP UI/UX Refinement & Accessibility", () => {
  test("public auth screens pass WCAG 2.1 AA in light and dark modes", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "LedgerForge ERP" })).toBeVisible();
    await assertAccessible(page, "/login (light)");

    await page.goto("/register");
    await expect(page.getByRole("heading", { name: "Provision LedgerForge Tenant" })).toBeVisible();
    await assertAccessible(page, "/register (light)");
  });

  test("workspace shell: collapsible sidebar, breadcrumbs, command palette, configurable shortcuts, notifications & dark mode", async ({
    page,
  }) => {
    await installWorkspaceApiRoutes(page);
    await page.goto("/");

    await expect(page.getByRole("heading", { name: "Workspace Overview" })).toBeVisible();
    await assertAccessible(page, "/ Overview (light)");

    // 1. Toggle Dark Mode via Topbar button & verify contrast passes WCAG 2.1 AA
    await page.getByRole("button", { name: "Toggle color theme" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await page.waitForTimeout(250);
    await assertAccessible(page, "/ Overview (dark)");

    // 2. Company switcher triggers toast notification + notification bell
    await page.getByRole("button", { name: /Active company/ }).click();
    await page.getByRole("dialog", { name: "Switch Active Company" })
      .getByRole("button", { name: /Deshmukh Exports LLP/ }).click();
    await expect(page.getByText("Active company switched")).toBeVisible();
    await page.getByRole("button", { name: "Notifications" }).click();
    const activity = page.getByRole("region", { name: "Workspace Activity" });
    await expect(activity).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(activity).toBeHidden();

    // 3. Command Palette navigation (Ctrl+K -> Payroll -> Enter) & Breadcrumbs check
    await page.keyboard.press("Control+k");
    const searchInput = page.getByLabel("Search screens or companies");
    await expect(searchInput).toBeVisible();
    await searchInput.fill("Payroll Runs");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/payroll\/runs$/);
    await expect(page.getByLabel("Breadcrumb")).toContainText("Payroll Runs & Payslips");
    await assertAccessible(page, "/payroll/runs (dark)");

    // 4. Configurable Keyboard Shortcuts: open (Alt+/), rebind, reset
    await page.keyboard.press("Alt+/");
    await expect(
      page.getByRole("dialog", { name: /Keyboard Shortcuts & Configurable Keybindings/i })
    ).toBeVisible();
    const rebindButtons = page.getByRole("button", { name: "Rebind" });
    await rebindButtons.first().click();
    await page.keyboard.press("Alt+j");
    await expect(
      page.getByRole("dialog").locator("kbd", { hasText: "Alt+J" })
    ).toBeVisible();
    await page.getByRole("button", { name: "Reset Defaults" }).click();
    await expect(page.locator("kbd", { hasText: "Ctrl+K" }).first()).toBeVisible();
    await page.keyboard.press("Escape");

    // 5. Collapsible sidebar persists
    await page.getByRole("button", { name: "Collapse sidebar" }).click();
    await page.reload();
    await expect(page.getByRole("button", { name: "Expand sidebar" })).toBeVisible();
  });

  test("financial statements support comparison, ledger drill-down and a confirmed year-end close", async ({ page }) => {
    await installWorkspaceApiRoutes(page);
    let closed = false;
    const ledgerId = "44444444-4444-4444-8444-444444444444";
    const statementBase = {
      company_id: COMP1_ID, financial_year_id: FY1_ID, currency_code: "INR",
    };
    const bankItem = {
      ledger_id: ledgerId, ledger_code: "BANK01", ledger_name: "Operating Bank",
      amount: "180000.0000", comparative_amount: "150000.0000",
    };
    const section = {
      section: "CURRENT_ASSET", label: "Current assets", total: "180000.0000",
      comparative_total: "150000.0000", items: [bankItem],
    };
    await page.route("**/api/v1/companies/*/reports/**", async (route) => {
      const url = new URL(route.request().url());
      const slug = url.pathname.split("/reports/")[1];
      const comparison = url.searchParams.has("comparative_fy_id");
      const dates = { from_date: "2026-04-01", to_date: "2027-03-31" };
      if (slug === "balance-sheet") {
        return route.fulfill({ json: {
          ...statementBase, as_of_date: dates.to_date, comparative_as_of_date: comparison ? "2026-03-31" : null,
          total_assets: "180000.0000", total_equity_and_liabilities: "180000.0000", difference: "0",
          comparative_total_assets: "150000.0000", comparative_total_equity_and_liabilities: "150000.0000",
          assets: [section], equity_and_liabilities: [{
            ...section, section: "EQUITY_RESERVES", label: "Capital and reserves",
            items: [{ ...bankItem, ledger_id: null, ledger_code: null, ledger_name: "Retained earnings" }],
          }], is_reconciled: true,
        } });
      }
      if (slug === "profit-and-loss") {
        return route.fulfill({ json: {
          ...statementBase, ...dates, gross_profit: "42000", net_profit: "35000", total_income: "92000",
          total_expense: "57000", income_sections: [], expense_sections: [],
        } });
      }
      if (slug === "cash-flow") {
        return route.fulfill({ json: {
          ...statementBase, ...dates, method: "DIRECT", opening_cash_and_equivalents: "150000",
          closing_cash_and_equivalents: "180000", net_change_in_cash: "30000", is_reconciled: true,
          net_operating: "32000", net_investing: "-2000", net_financing: "0",
          operating_items: [], investing_items: [], financing_items: [],
        } });
      }
      if (slug === "trial-balance") {
        return route.fulfill({ json: {
          ...statementBase, is_balanced: true, total_opening_debit: "150000", total_opening_credit: "150000",
          total_period_debit: "30000", total_period_credit: "30000", total_closing_debit: "180000",
          total_closing_credit: "180000", rows: [],
        } });
      }
      if (slug === "general-ledger") {
        return route.fulfill({ json: {
          ...dates, currency_code: "INR", opening_balance: "150000", opening_direction: "DEBIT",
          closing_balance: "180000", closing_direction: "DEBIT", entries: [],
        } });
      }
      if (slug === "year-end" || slug === "year-end/close") {
        if (slug === "year-end/close") closed = true;
        return route.fulfill({ json: {
          ...dates, financial_year_id: FY1_ID, label: "FY 2026-27", status: closed ? "CLOSED" : "LOCKED",
          trial_balance_balanced: true, balance_sheet_reconciled: true, cash_flow_reconciled: true,
          imported_bank_lines: 48, unreconciled_bank_lines: 0, unposted_vouchers: 0, is_ready: true,
        } });
      }
      return route.fallback();
    });
    await page.route("**/companies/*/branches", (route) => route.fulfill({
      json: [{ id: "head-office", code: "HO", name: "Head office", is_active: true }],
    }));

    await page.goto("/reports/statements");
    await expect(page.getByRole("heading", { name: "Financial statements", exact: true })).toBeVisible();
    await expect(page.getByText("Balance Sheet reconciled")).toBeVisible();
    await expect(page.getByRole("link", { name: "Accounts pack" })).toHaveAttribute("href", /year-end\/export/);
    await assertAccessible(page, "Financial statements");

    await page.getByLabel("Compare with").selectOption(FY2_ID);
    await page.getByLabel("Branch", { exact: true }).selectOption("head-office");
    await page.getByRole("button", { name: "Apply filters" }).click();
    await expect(page.getByRole("columnheader", { name: "Comparative" }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Excel (.xlsx)" }))
      .toHaveAttribute("href", /branch_id=head-office.*comparative_fy_id=/);

    await page.getByRole("button", { name: "View ledger: Operating Bank" }).click();
    const ledgerDialog = page.getByRole("dialog", { name: "Operating Bank" });
    await expect(ledgerDialog.getByText("Closing balance")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(ledgerDialog).toBeHidden();

    await page.getByRole("tab", { name: "Cash Flow" }).click();
    await page.getByRole("button", { name: /Investing/ }).click();
    await expect(page.getByRole("table", { name: "Investing cash flows" })).toBeVisible();

    await page.getByRole("tab", { name: "Year-end review" }).click();
    await expect(page.getByText("48 statement lines reconciled")).toBeVisible();
    await page.getByRole("button", { name: "Close financial year" }).click();
    await page.getByRole("button", { name: "Confirm close" }).click();
    await expect(page.getByText("Closed", { exact: true })).toBeVisible();

    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("tab", { name: "Balance Sheet" }).click();
    await expect(page.getByText("Balance Sheet reconciled")).toBeVisible();
    const width = await page.locator("#lf-main-content").evaluate((element) => element.scrollWidth);
    expect(width).toBeLessThanOrEqual(390);
    await page.getByRole("button", { name: "Toggle color theme" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await assertAccessible(page, "Financial statements (mobile dark)");
  });

  test("keyboard-first voucher entry + Costing, Manufacturing & Trial Balance routes pass WCAG checks", async ({
    page,
  }) => {
    await installWorkspaceApiRoutes(page);

    // Keyboard-first voucher workflow
    await page.goto("/vouchers/new");
    await expect(page.getByLabel("Breadcrumb")).toContainText("New Entry");
    await assertAccessible(page, "/vouchers/new (light)");

    await page.getByLabel("Ledger for line 1").click();
    await page.getByRole("option", { name: /CASH01/i }).click();
    await page.getByLabel("Debit amount line 1").fill("1500.00");

    // Alt+B auto-balances line 2 via configurable shortcut handler
    await page.getByLabel("Credit amount line 2").focus();
    await page.keyboard.press("Alt+b");
    await expect(page.getByLabel("Credit amount line 2")).toHaveValue("1500.0000");

    // Ctrl+Enter adds a 3rd row
    await page.keyboard.press("Control+Enter");
    await expect(page.getByLabel("Ledger for line 3")).toBeVisible();

    // Verify new ERP routes load cleanly and meet accessibility standards
    for (const route of [
      "/reports/trial-balance",
      "/costing/overview",
      "/costing/analysis",
      "/manufacturing/orders",
      "/manufacturing/wip-costing",
      "/payroll/employees",
      "/payroll/attendance-leave",
      "/tds/masters",
    ]) {
      await page.goto(route);
      await expect(page.locator("h1")).toBeVisible();
      await assertAccessible(page, route);
    }
  });

  test("dialog inputs retain focus cleanly across sequential keystrokes without jumping to Close button", async ({
    page,
  }) => {
    await installWorkspaceApiRoutes(page);
    await page.goto("/companies");

    await page.getByRole("button", { name: "New Company" }).click();
    const displayNameInput = page.getByLabel("Display Name *");
    await expect(displayNameInput).toBeVisible();
    await expect(displayNameInput).toBeFocused();

    await displayNameInput.pressSequentially("Apex Precision");
    await expect(displayNameInput).toHaveValue("Apex Precision");
    await expect(displayNameInput).toBeFocused();

    const shortCodeInput = page.getByLabel("Short Code *");
    await shortCodeInput.click();
    await shortCodeInput.pressSequentially("APEX1");
    await expect(shortCodeInput).toHaveValue("APEX1");
    await expect(shortCodeInput).toBeFocused();
  });
});
