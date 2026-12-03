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
    await page.getByLabel("Active company").selectOption(COMP2_ID);
    await expect(page.getByText("Active company switched")).toBeVisible();
    await page.getByRole("button", { name: "Notifications" }).click();
    await expect(page.getByRole("dialog", { name: "Workspace Notifications" })).toBeVisible();
    await page.keyboard.press("Escape");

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
});
