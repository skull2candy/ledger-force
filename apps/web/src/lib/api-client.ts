import type {
  YearEndReviewResponse,
  AccountClassification,
  AccountGroup,
  AgeingReportResponse,
  ApiErrorEnvelope,
  AuditChainVerificationReport,
  AuditLogEntry,
  BalanceDirection,
  BalanceSheetResponse,
  BankAccountSummary,
  BankAccountType,
  BankBookTransactionRow,
  BankImportMapping,
  BankReconciliationStatementResponse,
  BankStatementImportSummary,
  BankStatementLineRow,
  BranchSummary,
  CashFlowActivity,
  CashFlowAnalysisResponse,
  CashFlowMethod,
  CashFlowResponse,
  ChequeBookSummary,
  ChequeLeafRow,
  CompanySummary,
  CostCategory,
  CostCentre,
  CostCentreReportResponse,
  DayBookRow,
  ExecutiveSummaryResponse,
  FinancialYearStatus,
  FinancialYearSummary,
  FundFlowResponse,
  GroupSummaryResponse,
  GstCompanySettings,
  GstDocumentType,
  GstInvoiceSummary,
  GstItcEligibility,
  GstParty,
  GstPartyType,
  GstPricingMode,
  GstReconciliationRow,
  GstRegistrationType,
  GstSupplyType,
  GstTaxRule,
  Gstr1SummaryResponse,
  Gstr3bSummaryResponse,
  HealthResponse,
  HsnSacCode,
  BillOfMaterial,
  Godown,
  InventoryAgeingRow,
  InventoryCompanySettings,
  InventoryDocumentSummary,
  InventoryDocumentType,
  InventoryGlMode,
  InventoryGlReconciliationResponse,
  InventoryLineRole,
  ItemNegativeStockPolicy,
  LedgerImportResponse,
  NegativeStockPolicy,
  StockBalanceSummaryRow,
  StockCategory,
  StockGroup,
  StockItem,
  StockItemType,
  StockMovementRow,
  StockSerialRow,
  UnitConversion,
  UnitOfMeasure,
  ValuationMethod,
  LedgerPageResponse,
  LedgerStatementResponse,
  LedgerStatus,
  LedgerSummary,
  LedgerType,
  MatchCandidateSuggestion,
  OpeningBalanceMigrationResponse,
  OrganizationExportBundle,
  OrganizationInvitation,
  OrganizationSettings,
  OrganizationSettingsUpdatePayload,
  OrganizationSummary,
  RetentionCleanupResult,
  UserActivityEvent,
  PaymentMode,
  ProfitAndLossResponse,
  ReportAccountMapping,
  ReportStatementSection,
  SessionContext,
  StatementFileFormat,
  SuspenseWorkbenchResponse,
  TdsCalculationPreview,
  TdsChallanSummary,
  TdsCompanySettings,
  TdsDeducteeType,
  TdsDeductorCategory,
  TdsPanStatus,
  TdsParty,
  TdsPartyRole,
  TdsPostingMode,
  TdsQuarter,
  TdsReturnForm,
  TdsReturnSummaryResponse,
  TdsRuleDeducteeType,
  AllocationBasis,
  AttendanceEntry,
  AttendanceStatus,
  BudgetType,
  BudgetVarianceResponse,
  CostAllocationBatch,
  CostAllocationRule,
  CostAnalysisResponse,
  CostBudget,
  CostCentreProfile,
  CostCentreType,
  CostProjectStatus,
  EmployeeSalaryAssignment,
  EmployeeSummary,
  EmploymentStatus,
  LeaveRequestSummary,
  LeaveType,
  ManufacturingSettings,
  PayCalculationBasis,
  PayComponent,
  PayComponentType,
  PayrollCompanySettings,
  PayrollDepartment,
  PayrollReconciliationResponse,
  PayrollRunSummary,
  PayrollStatutoryRule,
  PayrollStatutorySlab,
  PayrollStatutoryType,
  ProdCostType,
  ProductionOrderSummary,
  ProjectProfitabilityResponse,
  SalaryStructure,
  WipJobCostingReportResponse,
  TdsSectionRule,
  TdsTaxType,
  TdsThresholdMode,
  TdsTransactionSummary,
  TrialBalanceResponse,
  UserSessionInfo,
  VoucherLineInput,
  VoucherPageResponse,
  VoucherStatus,
  VoucherSummary,
  VoucherType,
} from "@ledgerforge/shared";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function getRequestBaseUrl(): string {
  if (typeof window === "undefined") {
    const boundApiUrl = process.env.API_URL;
    if (boundApiUrl) {
      return new URL("/api/v1", boundApiUrl).toString().replace(/\/$/, "");
    }
    if (API_BASE_URL.startsWith("http://") || API_BASE_URL.startsWith("https://")) {
      return API_BASE_URL;
    }
    return "http://localhost:8000/api/v1";
  }
  return API_BASE_URL;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string | null;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    details?: unknown;
    requestId?: string | null;
  }) {
    super(params.message);
    this.name = "ApiClientError";
    this.status = params.status;
    this.code = params.code;
    this.details = params.details ?? null;
    this.requestId = params.requestId ?? null;
  }
}

export function formatApiError(err: unknown): string {
  if (err instanceof ApiClientError) {
    return err.message;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return "An unexpected server error occurred.";
}

export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const cookies = document.cookie.split(";");
  for (const part of cookies) {
    const [rawKey, ...rawVal] = part.trim().split("=");
    if (rawKey === name) {
      return decodeURIComponent(rawVal.join("="));
    }
  }
  return null;
}

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (MUTATING_METHODS.has(method)) {
    const csrf = readCookie("lf_csrf");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  let response: Response;
  try {
    response = await fetch(`${getRequestBaseUrl()}${path}`, {
      ...options,
      method,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiClientError({
      status: 0,
      code: "NETWORK_UNREACHABLE",
      message: "Unable to reach the LedgerForge API server. Verify the backend is running.",
    });
  }

  const requestId = response.headers.get("X-Request-ID");
  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");
  const body = isJson ? await response.json() : null;

  if (!response.ok) {
    const envelope = body as ApiErrorEnvelope | null;
    if (envelope?.error) {
      throw new ApiClientError({
        status: response.status,
        code: envelope.error.code,
        message: envelope.error.message,
        details: envelope.error.details,
        requestId: envelope.error.request_id ?? requestId,
      });
    }
    throw new ApiClientError({
      status: response.status,
      code: `HTTP_${response.status}`,
      message: `Request failed with HTTP ${response.status}.`,
      requestId,
    });
  }

  return body as T;
}

export interface OrganizationMember {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export const apiClient = {
  getHealth: (): Promise<HealthResponse> => apiRequest("/health"),

  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    organization_name: string;
  }): Promise<SessionContext> =>
    apiRequest("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (payload: {
    email: string;
    password: string;
    totp_code?: string;
  }): Promise<SessionContext> =>
    apiRequest("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logout: (): Promise<{ logged_out: boolean }> =>
    apiRequest("/auth/logout", { method: "POST" }),

  getMe: (): Promise<SessionContext> => apiRequest("/auth/me"),

  listSessions: (): Promise<UserSessionInfo[]> => apiRequest("/auth/sessions"),

  revokeSession: (sessionId: string): Promise<{ revoked: boolean }> =>
    apiRequest(`/auth/sessions/${sessionId}`, { method: "DELETE" }),

  setupMfa: (): Promise<{ secret: string; provisioning_uri: string }> =>
    apiRequest("/auth/mfa/totp/setup", { method: "POST" }),

  verifyMfa: (code: string): Promise<{ mfa_enabled: boolean }> =>
    apiRequest("/auth/mfa/totp/verify", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),

  acceptInvitation: (payload: {
    token: string;
    full_name?: string;
    password?: string;
    totp_code?: string;
  }): Promise<SessionContext> =>
    apiRequest("/auth/accept-invitation", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listUserActivity: (limit = 50): Promise<UserActivityEvent[]> =>
    apiRequest(`/auth/activity?limit=${limit}`),

  listOrganizations: (): Promise<OrganizationSummary[]> =>
    apiRequest("/organizations"),

  createOrganization: (name: string): Promise<SessionContext> =>
    apiRequest("/organizations", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),

  listOrganizationMembers: (): Promise<OrganizationMember[]> =>
    apiRequest("/organizations/current/members"),

  addOrganizationMember: (payload: {
    email: string;
    role: string;
  }): Promise<OrganizationMember> =>
    apiRequest("/organizations/current/members", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  removeOrganizationMember: (
    membershipId: string,
    anonymizeUser = false
  ): Promise<{ removed: boolean; membership_id: string; sessions_revoked: number; anonymized: boolean }> =>
    apiRequest(
      `/organizations/current/members/${membershipId}${anonymizeUser ? "?anonymize_user=true" : ""}`,
      { method: "DELETE" }
    ),

  getOrganizationSettings: (): Promise<OrganizationSettings> =>
    apiRequest("/organizations/current/settings"),

  updateOrganizationSettings: (
    payload: OrganizationSettingsUpdatePayload
  ): Promise<OrganizationSettings> =>
    apiRequest("/organizations/current/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listOrganizationInvitations: (): Promise<OrganizationInvitation[]> =>
    apiRequest("/organizations/current/invitations"),

  createOrganizationInvitation: (payload: {
    email: string;
    role: string;
    expires_in_hours?: number;
  }): Promise<OrganizationInvitation> =>
    apiRequest("/organizations/current/invitations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeOrganizationInvitation: (invitationId: string): Promise<OrganizationInvitation> =>
    apiRequest(`/organizations/current/invitations/${invitationId}`, {
      method: "DELETE",
    }),

  exportOrganizationData: (): Promise<OrganizationExportBundle> =>
    apiRequest("/organizations/current/export"),

  runRetentionCleanup: (): Promise<RetentionCleanupResult> =>
    apiRequest("/organizations/current/retention/cleanup", { method: "POST" }),

  listCompanies: (): Promise<CompanySummary[]> => apiRequest("/companies"),

  createCompany: (payload: {
    name: string;
    code: string;
    legal_name?: string;
    country_code: string;
    base_currency: string;
    timezone: string;
    accounting_method: "ACCRUAL" | "CASH";
    books_beginning_from: string;
    tax_registration_id?: string;
    pan?: string;
    state_code?: string;
  }): Promise<CompanySummary> =>
    apiRequest("/companies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  switchContext: (payload: {
    organization_id?: string;
    company_id?: string | null;
    financial_year_id?: string | null;
  }): Promise<SessionContext> =>
    apiRequest("/context/switch", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listFinancialYears: (companyId: string): Promise<FinancialYearSummary[]> =>
    apiRequest(`/companies/${companyId}/financial-years`),

  createFinancialYear: (
    companyId: string,
    payload: {
      label: string;
      start_date: string;
      end_date: string;
      is_default?: boolean;
    }
  ): Promise<FinancialYearSummary> =>
    apiRequest(`/companies/${companyId}/financial-years`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateFinancialYearStatus: (
    companyId: string,
    fyId: string,
    status: FinancialYearStatus,
    reason?: string
  ): Promise<FinancialYearSummary> =>
    apiRequest(`/companies/${companyId}/financial-years/${fyId}/status`, {
      method: "POST",
      body: JSON.stringify({ status, ...(reason ? { reason } : {}) }),
    }),

  reopenFinancialYear: (
    companyId: string,
    fyId: string,
    payload: { status?: FinancialYearStatus; reason: string }
  ): Promise<FinancialYearSummary> =>
    apiRequest(`/companies/${companyId}/financial-years/${fyId}/reopen`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listAuditLogs: (params?: {
    company_id?: string;
    actor_user_id?: string;
    entity_type?: string;
    entity_id?: string;
    action?: string;
    limit?: number;
    offset?: number;
  }): Promise<AuditLogEntry[]> => {
    const query = new URLSearchParams();
    if (params?.company_id) query.set("company_id", params.company_id);
    if (params?.actor_user_id) query.set("actor_user_id", params.actor_user_id);
    if (params?.entity_type) query.set("entity_type", params.entity_type);
    if (params?.entity_id) query.set("entity_id", params.entity_id);
    if (params?.action) query.set("action", params.action);
    if (params?.limit) query.set("limit", String(params.limit));
    if (params?.offset) query.set("offset", String(params.offset));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/audit-logs${suffix}`);
  },

  verifyAuditChainIntegrity: (): Promise<AuditChainVerificationReport> =>
    apiRequest("/audit-logs/verify-integrity"),

  getVoucherAuditTrail: (companyId: string, voucherId: string): Promise<AuditLogEntry[]> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}/audit-trail`),

  listAccountGroups: (
    companyId: string,
    params?: { classification?: AccountClassification; include_inactive?: boolean }
  ): Promise<AccountGroup[]> => {
    const query = new URLSearchParams();
    if (params?.classification) query.set("classification", params.classification);
    if (params?.include_inactive !== undefined) {
      query.set("include_inactive", String(params.include_inactive));
    }
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/account-groups${suffix}`);
  },

  seedDefaultAccountGroups: (companyId: string): Promise<{ created_count: number }> =>
    apiRequest(`/companies/${companyId}/account-groups/seed-defaults`, {
      method: "POST",
    }),

  createAccountGroup: (
    companyId: string,
    payload: {
      code: string;
      name: string;
      parent_id?: string | null;
      classification: AccountClassification;
      affects_gross_profit?: boolean;
      sort_order?: number;
    }
  ): Promise<AccountGroup> =>
    apiRequest(`/companies/${companyId}/account-groups`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateAccountGroup: (
    companyId: string,
    groupId: string,
    payload: {
      name?: string;
      affects_gross_profit?: boolean;
      is_active?: boolean;
      sort_order?: number;
    }
  ): Promise<AccountGroup> =>
    apiRequest(`/companies/${companyId}/account-groups/${groupId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listLedgers: (
    companyId: string,
    params?: {
      search?: string;
      classification?: AccountClassification;
      ledger_type?: LedgerType;
      account_group_id?: string;
      status?: LedgerStatus;
      financial_year_id?: string;
      sort_by?: string;
      sort_order?: "asc" | "desc";
      page?: number;
      page_size?: number;
    }
  ): Promise<LedgerPageResponse> => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.classification) query.set("classification", params.classification);
    if (params?.ledger_type) query.set("ledger_type", params.ledger_type);
    if (params?.account_group_id) query.set("account_group_id", params.account_group_id);
    if (params?.status) query.set("status", params.status);
    if (params?.financial_year_id) query.set("financial_year_id", params.financial_year_id);
    if (params?.sort_by) query.set("sort_by", params.sort_by);
    if (params?.sort_order) query.set("sort_order", params.sort_order);
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/ledgers${suffix}`);
  },

  createLedger: (
    companyId: string,
    payload: {
      account_group_id: string;
      code: string;
      name: string;
      ledger_type: LedgerType;
      currency_code?: string;
      allow_cost_centre?: boolean;
      maintain_bill_by_bill?: boolean;
      credit_limit?: string | null;
      credit_days?: number | null;
      tax_registration_id?: string | null;
      pan?: string | null;
      bank_account_number?: string | null;
      bank_ifsc?: string | null;
      bank_name?: string | null;
      tax_category?: string | null;
      tax_rate?: string | null;
      notes?: string | null;
      opening_balance?: {
        financial_year_id?: string;
        amount: string;
        direction: BalanceDirection;
      } | null;
    }
  ): Promise<LedgerSummary> =>
    apiRequest(`/companies/${companyId}/ledgers`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateLedger: (
    companyId: string,
    ledgerId: string,
    payload: {
      account_group_id?: string;
      name?: string;
      ledger_type?: LedgerType;
      allow_cost_centre?: boolean;
      maintain_bill_by_bill?: boolean;
      credit_limit?: string | null;
      credit_days?: number | null;
      tax_registration_id?: string | null;
      pan?: string | null;
      bank_account_number?: string | null;
      bank_ifsc?: string | null;
      bank_name?: string | null;
      tax_category?: string | null;
      tax_rate?: string | null;
      notes?: string | null;
      opening_balance?: {
        financial_year_id?: string;
        amount: string;
        direction: BalanceDirection;
      } | null;
    }
  ): Promise<LedgerSummary> =>
    apiRequest(`/companies/${companyId}/ledgers/${ledgerId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  updateLedgerStatus: (
    companyId: string,
    ledgerId: string,
    status: LedgerStatus
  ): Promise<LedgerSummary> =>
    apiRequest(`/companies/${companyId}/ledgers/${ledgerId}/status`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),

  exportLedgersCsvUrl: (companyId: string, financialYearId?: string): string => {
    const query = new URLSearchParams({ format: "csv" });
    if (financialYearId) query.set("financial_year_id", financialYearId);
    return `${API_BASE_URL}/companies/${companyId}/ledgers/export?${query.toString()}`;
  },

  importLedgers: (
    companyId: string,
    payload: {
      dry_run: boolean;
      financial_year_id?: string;
      csv_content?: string;
    }
  ): Promise<LedgerImportResponse> =>
    apiRequest(`/companies/${companyId}/ledgers/import`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  migrateOpeningBalances: (
    companyId: string,
    targetFyId: string,
    payload: {
      source_financial_year_id: string;
      overwrite_existing: boolean;
    }
  ): Promise<OpeningBalanceMigrationResponse> =>
    apiRequest(
      `/companies/${companyId}/financial-years/${targetFyId}/migrate-opening-balances`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  listCostCategories: (companyId: string): Promise<CostCategory[]> =>
    apiRequest(`/companies/${companyId}/cost-categories`),

  createCostCategory: (
    companyId: string,
    payload: {
      code: string;
      name: string;
      allocate_revenue: boolean;
      allocate_non_revenue: boolean;
    }
  ): Promise<CostCategory> =>
    apiRequest(`/companies/${companyId}/cost-categories`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCostCentres: (companyId: string, categoryId?: string): Promise<CostCentre[]> => {
    const suffix = categoryId ? `?category_id=${encodeURIComponent(categoryId)}` : "";
    return apiRequest(`/companies/${companyId}/cost-centres${suffix}`);
  },

  createCostCentre: (
    companyId: string,
    payload: {
      category_id: string;
      parent_id?: string | null;
      code: string;
      name: string;
    }
  ): Promise<CostCentre> =>
    apiRequest(`/companies/${companyId}/cost-centres`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateCostCentre: (
    companyId: string,
    costCentreId: string,
    payload: { name?: string; is_active?: boolean }
  ): Promise<CostCentre> =>
    apiRequest(`/companies/${companyId}/cost-centres/${costCentreId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listVouchers: (
    companyId: string,
    params?: {
      search?: string;
      voucher_type?: VoucherType;
      status?: VoucherStatus;
      financial_year_id?: string;
      page?: number;
      page_size?: number;
    }
  ): Promise<VoucherPageResponse> => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.voucher_type) query.set("voucher_type", params.voucher_type);
    if (params?.status) query.set("status", params.status);
    if (params?.financial_year_id) query.set("financial_year_id", params.financial_year_id);
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/vouchers${suffix}`);
  },

  getVoucher: (companyId: string, voucherId: string): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}`),

  createVoucher: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      voucher_type: VoucherType;
      voucher_date: string;
      posting_date?: string;
      currency_code?: string;
      exchange_rate?: string;
      reference_number?: string | null;
      reference_date?: string | null;
      narration?: string | null;
      lines: VoucherLineInput[];
    }
  ): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateVoucher: (
    companyId: string,
    voucherId: string,
    payload: {
      voucher_type?: VoucherType;
      voucher_date?: string;
      posting_date?: string;
      currency_code?: string;
      exchange_rate?: string;
      reference_number?: string | null;
      reference_date?: string | null;
      narration?: string | null;
      lines?: VoucherLineInput[];
    }
  ): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  validateVoucher: (companyId: string, voucherId: string): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}/validate`, {
      method: "POST",
    }),

  approveVoucher: (companyId: string, voucherId: string): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}/approve`, {
      method: "POST",
    }),

  postVoucher: (
    companyId: string,
    voucherId: string,
    idempotencyKey?: string
  ): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}/post`, {
      method: "POST",
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      body: idempotencyKey ? JSON.stringify({ idempotency_key: idempotencyKey }) : undefined,
    }),

  reverseVoucher: (
    companyId: string,
    voucherId: string,
    payload: {
      reason: string;
      reversal_date?: string;
      idempotency_key?: string;
    }
  ): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/vouchers/${voucherId}/reverse`, {
      method: "POST",
      headers: payload.idempotency_key
        ? { "Idempotency-Key": payload.idempotency_key }
        : undefined,
      body: JSON.stringify(payload),
    }),

  getTrialBalance: (
    companyId: string,
    params?: {
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      branchId?: string;
      costCentreId?: string;
      sortBy?: string;
      sortOrder?: "asc" | "desc";
    }
  ): Promise<TrialBalanceResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.fromDate) query.set("from_date", params.fromDate);
    if (params?.toDate) query.set("to_date", params.toDate);
    if (params?.branchId) query.set("branch_id", params.branchId);
    if (params?.costCentreId) query.set("cost_centre_id", params.costCentreId);
    if (params?.sortBy) query.set("sort_by", params.sortBy);
    if (params?.sortOrder) query.set("sort_order", params.sortOrder);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/trial-balance${suffix}`);
  },

  getYearEndReview: (companyId: string, fyId: string): Promise<YearEndReviewResponse> =>
    apiRequest(`/companies/${companyId}/reports/year-end?${new URLSearchParams({
      financial_year_id: fyId,
    })}`),

  closeYearEnd: (companyId: string, fyId: string): Promise<YearEndReviewResponse> =>
    apiRequest(`/companies/${companyId}/reports/year-end/close?${new URLSearchParams({
      financial_year_id: fyId,
    })}`, { method: "POST" }),

  listBranches: (companyId: string): Promise<BranchSummary[]> =>
    apiRequest(`/companies/${companyId}/branches`),

  createBranch: (
    companyId: string,
    payload: { code: string; name: string; state_code?: string; is_head_office?: boolean }
  ): Promise<BranchSummary> =>
    apiRequest(`/companies/${companyId}/branches`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listReportMappings: (companyId: string): Promise<ReportAccountMapping[]> =>
    apiRequest(`/companies/${companyId}/reports/mappings`),

  upsertReportMapping: (
    companyId: string,
    payload: {
      account_group_id?: string | null;
      ledger_id?: string | null;
      statement_section: ReportStatementSection;
      cash_flow_activity: CashFlowActivity;
      is_working_capital: boolean;
    }
  ): Promise<ReportAccountMapping> =>
    apiRequest(`/companies/${companyId}/reports/mappings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getBalanceSheet: (
    companyId: string,
    params?: {
      financialYearId?: string;
      asOfDate?: string;
      comparativeFyId?: string;
      branchId?: string;
    }
  ): Promise<BalanceSheetResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.asOfDate) query.set("as_of_date", params.asOfDate);
    if (params?.comparativeFyId) query.set("comparative_fy_id", params.comparativeFyId);
    if (params?.branchId) query.set("branch_id", params.branchId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/balance-sheet${suffix}`);
  },

  getProfitAndLoss: (
    companyId: string,
    params?: {
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      comparativeFyId?: string;
      branchId?: string;
      costCentreId?: string;
    }
  ): Promise<ProfitAndLossResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.fromDate) query.set("from_date", params.fromDate);
    if (params?.toDate) query.set("to_date", params.toDate);
    if (params?.comparativeFyId) query.set("comparative_fy_id", params.comparativeFyId);
    if (params?.branchId) query.set("branch_id", params.branchId);
    if (params?.costCentreId) query.set("cost_centre_id", params.costCentreId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/profit-and-loss${suffix}`);
  },

  getDayBook: (
    companyId: string,
    params?: {
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      voucherType?: VoucherType;
      branchId?: string;
      sortBy?: string;
      sortOrder?: "asc" | "desc";
    }
  ): Promise<DayBookRow[]> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.fromDate) query.set("from_date", params.fromDate);
    if (params?.toDate) query.set("to_date", params.toDate);
    if (params?.voucherType) query.set("voucher_type", params.voucherType);
    if (params?.branchId) query.set("branch_id", params.branchId);
    if (params?.sortBy) query.set("sort_by", params.sortBy);
    if (params?.sortOrder) query.set("sort_order", params.sortOrder);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/day-book${suffix}`);
  },

  getGeneralLedgerStatement: (
    companyId: string,
    params: {
      ledgerId: string;
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      branchId?: string;
      costCentreId?: string;
    }
  ): Promise<LedgerStatementResponse> => {
    const query = new URLSearchParams({ ledger_id: params.ledgerId });
    if (params.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params.fromDate) query.set("from_date", params.fromDate);
    if (params.toDate) query.set("to_date", params.toDate);
    if (params.branchId) query.set("branch_id", params.branchId);
    if (params.costCentreId) query.set("cost_centre_id", params.costCentreId);
    return apiRequest(`/companies/${companyId}/reports/general-ledger?${query.toString()}`);
  },

  getGroupSummary: (
    companyId: string,
    params?: {
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      accountGroupId?: string;
      branchId?: string;
    }
  ): Promise<GroupSummaryResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.fromDate) query.set("from_date", params.fromDate);
    if (params?.toDate) query.set("to_date", params.toDate);
    if (params?.accountGroupId) query.set("account_group_id", params.accountGroupId);
    if (params?.branchId) query.set("branch_id", params.branchId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/group-summary${suffix}`);
  },

  getAgeingReport: (
    companyId: string,
    params: {
      partyType: "RECEIVABLE" | "PAYABLE";
      financialYearId?: string;
      asOfDate?: string;
      branchId?: string;
    }
  ): Promise<AgeingReportResponse> => {
    const query = new URLSearchParams({ party_type: params.partyType });
    if (params.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params.asOfDate) query.set("as_of_date", params.asOfDate);
    if (params.branchId) query.set("branch_id", params.branchId);
    return apiRequest(`/companies/${companyId}/reports/ageing?${query.toString()}`);
  },

  getCashFlow: (
    companyId: string,
    params: {
      method: CashFlowMethod;
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      branchId?: string;
    }
  ): Promise<CashFlowResponse> => {
    const query = new URLSearchParams({ method: params.method });
    if (params.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params.fromDate) query.set("from_date", params.fromDate);
    if (params.toDate) query.set("to_date", params.toDate);
    if (params.branchId) query.set("branch_id", params.branchId);
    return apiRequest(`/companies/${companyId}/reports/cash-flow?${query.toString()}`);
  },

  getFundFlow: (
    companyId: string,
    params?: {
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      branchId?: string;
    }
  ): Promise<FundFlowResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.fromDate) query.set("from_date", params.fromDate);
    if (params?.toDate) query.set("to_date", params.toDate);
    if (params?.branchId) query.set("branch_id", params.branchId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/fund-flow${suffix}`);
  },

  getCostCentreReport: (
    companyId: string,
    params?: {
      financialYearId?: string;
      fromDate?: string;
      toDate?: string;
      branchId?: string;
    }
  ): Promise<CostCentreReportResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.fromDate) query.set("from_date", params.fromDate);
    if (params?.toDate) query.set("to_date", params.toDate);
    if (params?.branchId) query.set("branch_id", params.branchId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/cost-centres${suffix}`);
  },

  getExecutiveSummary: (
    companyId: string,
    params?: {
      financialYearId?: string;
      asOfDate?: string;
    }
  ): Promise<ExecutiveSummaryResponse> => {
    const query = new URLSearchParams();
    if (params?.financialYearId) query.set("financial_year_id", params.financialYearId);
    if (params?.asOfDate) query.set("as_of_date", params.asOfDate);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/executive-summary${suffix}`);
  },

  getSuspenseWorkbench: (
    companyId: string,
    financialYearId?: string
  ): Promise<SuspenseWorkbenchResponse> => {
    const query = new URLSearchParams();
    if (financialYearId) query.set("financial_year_id", financialYearId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/reports/suspense${suffix}`);
  },

  reportExportUrl: (
    companyId: string,
    reportSlug: string,
    format: "xlsx" | "pdf",
    extra?: Record<string, string | undefined>
  ): string => {
    const query = new URLSearchParams({ format });
    if (extra) {
      for (const [k, v] of Object.entries(extra)) {
        if (v) query.set(k, v);
      }
    }
    return `${API_BASE_URL}/companies/${companyId}/reports/${reportSlug}/export?${query.toString()}`;
  },

  getGstSettings: (companyId: string): Promise<GstCompanySettings> =>
    apiRequest(`/companies/${companyId}/gst/settings`),

  upsertGstSettings: (
    companyId: string,
    payload: Partial<GstCompanySettings>
  ): Promise<GstCompanySettings> =>
    apiRequest(`/companies/${companyId}/gst/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listGstParties: (companyId: string, partyType?: GstPartyType): Promise<GstParty[]> => {
    const suffix = partyType ? `?party_type=${partyType}` : "";
    return apiRequest(`/companies/${companyId}/gst/parties${suffix}`);
  },

  createGstParty: (
    companyId: string,
    payload: {
      ledger_id: string;
      party_type: GstPartyType;
      code: string;
      legal_name: string;
      trade_name?: string | null;
      registration_type: GstRegistrationType;
      gstin?: string | null;
      pan?: string | null;
      state_code?: string | null;
      billing_address?: string | null;
    }
  ): Promise<GstParty> =>
    apiRequest(`/companies/${companyId}/gst/parties`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listHsnSac: (companyId: string): Promise<HsnSacCode[]> =>
    apiRequest(`/companies/${companyId}/gst/hsn-sac`),

  createHsnSac: (
    companyId: string,
    payload: { code: string; supply_type: GstSupplyType; description: string; uqc: string }
  ): Promise<HsnSacCode> =>
    apiRequest(`/companies/${companyId}/gst/hsn-sac`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listTaxRules: (companyId: string): Promise<GstTaxRule[]> =>
    apiRequest(`/companies/${companyId}/gst/tax-rules`),

  createTaxRule: (
    companyId: string,
    payload: {
      rule_code: string;
      version: number;
      hsn_sac_id?: string | null;
      supply_type: "GOODS" | "SERVICES" | "ALL";
      taxability: "TAXABLE" | "EXEMPT" | "NIL_RATED" | "NON_GST";
      cgst_rate: string;
      sgst_rate: string;
      igst_rate: string;
      cess_rate: string;
      is_reverse_charge_default?: boolean;
      itc_eligible_default?: boolean;
      effective_from: string;
      effective_to?: string | null;
      notification_reference?: string | null;
      verification_status?: "PENDING_VERIFICATION" | "VERIFIED";
    }
  ): Promise<GstTaxRule> =>
    apiRequest(`/companies/${companyId}/gst/tax-rules`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listGstInvoices: (
    companyId: string,
    documentType?: GstDocumentType
  ): Promise<GstInvoiceSummary[]> => {
    const suffix = documentType ? `?document_type=${documentType}` : "";
    return apiRequest(`/companies/${companyId}/gst/invoices${suffix}`);
  },

  getGstInvoice: (companyId: string, invoiceId: string): Promise<GstInvoiceSummary> =>
    apiRequest(`/companies/${companyId}/gst/invoices/${invoiceId}`),

  createGstInvoice: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      branch_id?: string | null;
      document_type: GstDocumentType;
      document_date: string;
      due_date?: string | null;
      party_id: string;
      original_invoice_id?: string | null;
      supplier_invoice_number?: string | null;
      supplier_invoice_date?: string | null;
      place_of_supply_state_code?: string | null;
      pricing_mode: GstPricingMode;
      is_reverse_charge: boolean;
      itc_eligibility?: GstItcEligibility;
      apply_round_off: boolean;
      notes?: string | null;
      lines: Array<{
        hsn_sac_id?: string | null;
        supply_type: GstSupplyType;
        description: string;
        account_ledger_id: string;
        quantity: string;
        uqc: string;
        unit_price: string;
        discount_percent: string;
        tax_rule_id?: string | null;
        stock_item_id?: string | null;
        godown_id?: string | null;
        batch_id?: string | null;
        txn_unit_id?: string | null;
        serial_numbers?: string[];
      }>;
    }
  ): Promise<GstInvoiceSummary> =>
    apiRequest(`/companies/${companyId}/gst/invoices`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  postGstInvoice: (companyId: string, invoiceId: string): Promise<GstInvoiceSummary> =>
    apiRequest(`/companies/${companyId}/gst/invoices/${invoiceId}/post`, {
      method: "POST",
    }),

  previewEInvoice: (
    companyId: string,
    invoiceId: string
  ): Promise<{ status: string; message: string; payload: Record<string, unknown> }> =>
    apiRequest(`/companies/${companyId}/gst/invoices/${invoiceId}/e-invoice/preview`, {
      method: "POST",
    }),

  previewEWayBill: (
    companyId: string,
    invoiceId: string
  ): Promise<{ status: string; message: string; payload: Record<string, unknown> }> =>
    apiRequest(`/companies/${companyId}/gst/invoices/${invoiceId}/eway-bill/preview`, {
      method: "POST",
    }),

  getGstr1Summary: (
    companyId: string,
    fromDate: string,
    toDate: string
  ): Promise<Gstr1SummaryResponse> =>
    apiRequest(
      `/companies/${companyId}/gst/returns/gstr1?from_date=${fromDate}&to_date=${toDate}`
    ),

  getGstr3bSummary: (
    companyId: string,
    fromDate: string,
    toDate: string
  ): Promise<Gstr3bSummaryResponse> =>
    apiRequest(
      `/companies/${companyId}/gst/returns/gstr3b?from_date=${fromDate}&to_date=${toDate}`
    ),

  runGstReconciliation: (
    companyId: string,
    payload: {
      from_date: string;
      to_date: string;
      portal_rows: Array<{
        counterparty_gstin: string;
        document_number: string;
        document_date: string;
        taxable_value: string;
        tax_total: string;
      }>;
    }
  ): Promise<GstReconciliationRow[]> =>
    apiRequest(`/companies/${companyId}/gst/reconciliation/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listGstReconciliation: (companyId: string): Promise<GstReconciliationRow[]> =>
    apiRequest(`/companies/${companyId}/gst/reconciliation`),

  getInventorySettings: (companyId: string): Promise<InventoryCompanySettings> =>
    apiRequest(`/companies/${companyId}/inventory/settings`),

  upsertInventorySettings: (
    companyId: string,
    payload: {
      default_valuation_method: ValuationMethod;
      negative_stock_policy: NegativeStockPolicy;
      inventory_gl_mode: InventoryGlMode;
      default_inventory_asset_ledger_id?: string | null;
      default_cogs_ledger_id?: string | null;
      default_stock_adjustment_ledger_id?: string | null;
      default_manufacturing_wip_ledger_id?: string | null;
      default_opening_stock_equity_ledger_id?: string | null;
    }
  ): Promise<InventoryCompanySettings> =>
    apiRequest(`/companies/${companyId}/inventory/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listStockGroups: (companyId: string): Promise<StockGroup[]> =>
    apiRequest(`/companies/${companyId}/inventory/stock-groups`),

  createStockGroup: (
    companyId: string,
    payload: { code: string; name: string; parent_id?: string | null; description?: string | null }
  ): Promise<StockGroup> =>
    apiRequest(`/companies/${companyId}/inventory/stock-groups`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listStockCategories: (companyId: string): Promise<StockCategory[]> =>
    apiRequest(`/companies/${companyId}/inventory/stock-categories`),

  createStockCategory: (
    companyId: string,
    payload: { code: string; name: string; description?: string | null }
  ): Promise<StockCategory> =>
    apiRequest(`/companies/${companyId}/inventory/stock-categories`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listUnits: (companyId: string): Promise<UnitOfMeasure[]> =>
    apiRequest(`/companies/${companyId}/inventory/units`),

  createUnit: (
    companyId: string,
    payload: { symbol: string; formal_name: string; uqc: string; decimal_places: number }
  ): Promise<UnitOfMeasure> =>
    apiRequest(`/companies/${companyId}/inventory/units`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listUnitConversions: (companyId: string): Promise<UnitConversion[]> =>
    apiRequest(`/companies/${companyId}/inventory/unit-conversions`),

  createUnitConversion: (
    companyId: string,
    payload: { item_id?: string | null; from_unit_id: string; to_unit_id: string; factor: string }
  ): Promise<UnitConversion> =>
    apiRequest(`/companies/${companyId}/inventory/unit-conversions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listGodowns: (companyId: string): Promise<Godown[]> =>
    apiRequest(`/companies/${companyId}/inventory/godowns`),

  createGodown: (
    companyId: string,
    payload: {
      code: string;
      name: string;
      branch_id?: string | null;
      parent_id?: string | null;
      address?: string | null;
      state_code?: string | null;
      is_default?: boolean;
    }
  ): Promise<Godown> =>
    apiRequest(`/companies/${companyId}/inventory/godowns`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listStockItems: (companyId: string): Promise<StockItem[]> =>
    apiRequest(`/companies/${companyId}/inventory/items`),

  createStockItem: (
    companyId: string,
    payload: {
      sku: string;
      name: string;
      description?: string | null;
      stock_group_id?: string | null;
      stock_category_id?: string | null;
      base_unit_id: string;
      hsn_sac_id?: string | null;
      item_type: StockItemType;
      valuation_method: ValuationMethod;
      negative_stock_policy: ItemNegativeStockPolicy;
      track_batches: boolean;
      track_expiry: boolean;
      track_serials: boolean;
      reorder_level: string;
      reorder_quantity: string;
      standard_cost: string;
      standard_selling_price: string;
      inventory_asset_ledger_id?: string | null;
      cogs_ledger_id?: string | null;
    }
  ): Promise<StockItem> =>
    apiRequest(`/companies/${companyId}/inventory/items`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listStockSerials: (
    companyId: string,
    params?: { item_id?: string; godown_id?: string }
  ): Promise<StockSerialRow[]> => {
    const query = new URLSearchParams();
    if (params?.item_id) query.set("item_id", params.item_id);
    if (params?.godown_id) query.set("godown_id", params.godown_id);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/inventory/serials${suffix}`);
  },

  listBoms: (companyId: string): Promise<BillOfMaterial[]> =>
    apiRequest(`/companies/${companyId}/inventory/boms`),

  createBom: (
    companyId: string,
    payload: {
      bom_code: string;
      name: string;
      version: number;
      finished_item_id: string;
      output_quantity: string;
      output_unit_id: string;
      default_godown_id?: string | null;
      additional_cost_per_batch: string;
      notes?: string | null;
      components: Array<{
        component_item_id: string;
        quantity_per_batch: string;
        unit_id: string;
        scrap_percent: string;
        default_godown_id?: string | null;
      }>;
    }
  ): Promise<BillOfMaterial> =>
    apiRequest(`/companies/${companyId}/inventory/boms`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listInventoryDocuments: (
    companyId: string,
    documentType?: InventoryDocumentType
  ): Promise<InventoryDocumentSummary[]> => {
    const suffix = documentType ? `?document_type=${documentType}` : "";
    return apiRequest(`/companies/${companyId}/inventory/documents${suffix}`);
  },

  getInventoryDocument: (
    companyId: string,
    documentId: string
  ): Promise<InventoryDocumentSummary> =>
    apiRequest(`/companies/${companyId}/inventory/documents/${documentId}`),

  createInventoryDocument: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      branch_id?: string | null;
      document_type: InventoryDocumentType;
      document_date: string;
      reference_number?: string | null;
      bom_id?: string | null;
      production_batches?: string | null;
      additional_manufacturing_cost?: string;
      destination_godown_id?: string | null;
      source_godown_id?: string | null;
      notes?: string | null;
      lines: Array<{
        line_role: InventoryLineRole;
        item_id: string;
        source_godown_id?: string | null;
        destination_godown_id?: string | null;
        batch_number?: string | null;
        mfg_date?: string | null;
        expiry_date?: string | null;
        serial_numbers?: string[];
        txn_quantity: string;
        txn_unit_id?: string | null;
        unit_cost?: string;
        physical_counted_qty?: string | null;
        adjustment_reason?: string | null;
        contra_ledger_id?: string | null;
      }>;
    }
  ): Promise<InventoryDocumentSummary> =>
    apiRequest(`/companies/${companyId}/inventory/documents`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  postInventoryDocument: (
    companyId: string,
    documentId: string
  ): Promise<InventoryDocumentSummary> =>
    apiRequest(`/companies/${companyId}/inventory/documents/${documentId}/post`, {
      method: "POST",
    }),

  reverseInventoryDocument: (
    companyId: string,
    documentId: string,
    reason: string
  ): Promise<InventoryDocumentSummary> =>
    apiRequest(`/companies/${companyId}/inventory/documents/${documentId}/reverse`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  getStockSummaryReport: (
    companyId: string,
    params?: { godown_id?: string; below_reorder_only?: boolean }
  ): Promise<StockBalanceSummaryRow[]> => {
    const query = new URLSearchParams();
    if (params?.godown_id) query.set("godown_id", params.godown_id);
    if (params?.below_reorder_only) query.set("below_reorder_only", "true");
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/inventory/reports/stock-summary${suffix}`);
  },

  getStockMovementsReport: (
    companyId: string,
    params?: { item_id?: string; godown_id?: string; from_date?: string; to_date?: string }
  ): Promise<StockMovementRow[]> => {
    const query = new URLSearchParams();
    if (params?.item_id) query.set("item_id", params.item_id);
    if (params?.godown_id) query.set("godown_id", params.godown_id);
    if (params?.from_date) query.set("from_date", params.from_date);
    if (params?.to_date) query.set("to_date", params.to_date);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/inventory/reports/movements${suffix}`);
  },

  getInventoryAgeingReport: (
    companyId: string,
    asOfDate: string
  ): Promise<InventoryAgeingRow[]> =>
    apiRequest(`/companies/${companyId}/inventory/reports/ageing?as_of_date=${asOfDate}`),

  getInventoryGlReconciliation: (
    companyId: string
  ): Promise<InventoryGlReconciliationResponse> =>
    apiRequest(`/companies/${companyId}/inventory/reports/reconciliation`),

  listBankImportMappings: (companyId: string): Promise<BankImportMapping[]> =>
    apiRequest(`/companies/${companyId}/banking/import-mappings`),

  createBankImportMapping: (
    companyId: string,
    payload: {
      mapping_name: string;
      file_format: StatementFileFormat;
      header_row_index: number;
      date_column: string;
      date_format: string;
      description_column: string;
      reference_column?: string | null;
      debit_column?: string | null;
      credit_column?: string | null;
      amount_column?: string | null;
      dr_cr_column?: string | null;
      balance_column?: string | null;
    }
  ): Promise<BankImportMapping> =>
    apiRequest(`/companies/${companyId}/banking/import-mappings`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listBankAccounts: (companyId: string): Promise<BankAccountSummary[]> =>
    apiRequest(`/companies/${companyId}/banking/accounts`),

  createBankAccount: (
    companyId: string,
    payload: {
      ledger_id: string;
      account_name: string;
      bank_name: string;
      branch_name?: string | null;
      account_type: BankAccountType;
      account_number: string;
      ifsc_code?: string | null;
      currency_code?: string;
      overdraft_limit?: string;
      default_import_mapping_id?: string | null;
    }
  ): Promise<BankAccountSummary> =>
    apiRequest(`/companies/${companyId}/banking/accounts`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revealBankAccountNumber: (
    companyId: string,
    bankAccountId: string
  ): Promise<{ bank_account_id: string; account_number: string; account_number_masked: string; warning: string }> =>
    apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/reveal-number`, {
      method: "POST",
    }),

  listChequeBooks: (companyId: string, bankAccountId: string): Promise<ChequeBookSummary[]> =>
    apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/cheque-books`),

  createChequeBook: (
    companyId: string,
    bankAccountId: string,
    payload: {
      book_name: string;
      series_prefix?: string;
      start_number: number;
      end_number: number;
      padding: number;
    }
  ): Promise<ChequeBookSummary> =>
    apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/cheque-books`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listChequeLeaves: (
    companyId: string,
    bankAccountId: string,
    statusFilter?: string
  ): Promise<ChequeLeafRow[]> => {
    const suffix = statusFilter ? `?status=${statusFilter}` : "";
    return apiRequest(
      `/companies/${companyId}/banking/accounts/${bankAccountId}/cheque-leaves${suffix}`
    );
  },

  updateChequeLeafStatus: (
    companyId: string,
    leafId: string,
    payload: { status: "BOUNCED" | "CANCELLED" | "VOID"; remarks?: string | null }
  ): Promise<ChequeLeafRow> =>
    apiRequest(`/companies/${companyId}/banking/cheque-leaves/${leafId}/status`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createBankingVoucher: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      voucher_type: "PAYMENT" | "RECEIPT" | "CONTRA";
      voucher_date: string;
      bank_or_cash_ledger_id: string;
      contra_ledger_id: string;
      amount: string;
      payment_mode: PaymentMode;
      instrument_number?: string | null;
      instrument_date?: string | null;
      utr_reference?: string | null;
      cheque_leaf_id?: string | null;
      counterparty_name?: string | null;
      cost_centre_id?: string | null;
      narration: string;
      post_immediately?: boolean;
    }
  ): Promise<VoucherSummary> =>
    apiRequest(`/companies/${companyId}/banking/vouchers`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listBankBookTransactions: (
    companyId: string,
    bankAccountId: string,
    onlyUnreconciled = false
  ): Promise<BankBookTransactionRow[]> =>
    apiRequest(
      `/companies/${companyId}/banking/accounts/${bankAccountId}/book-transactions?only_unreconciled=${onlyUnreconciled}`
    ),

  importBankStatement: (
    companyId: string,
    bankAccountId: string,
    file: File,
    mappingId?: string | null,
    fileFormat?: StatementFileFormat
  ): Promise<BankStatementImportSummary> => {
    const form = new FormData();
    form.append("file", file);
    if (mappingId) form.append("mapping_id", mappingId);
    if (fileFormat) form.append("file_format", fileFormat);
    return apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/statements/import`, {
      method: "POST",
      body: form,
    });
  },

  listStatementLines: (
    companyId: string,
    bankAccountId: string
  ): Promise<BankStatementLineRow[]> =>
    apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/statement-lines`),

  getMatchSuggestions: (
    companyId: string,
    statementLineId: string
  ): Promise<MatchCandidateSuggestion[]> =>
    apiRequest(`/companies/${companyId}/banking/statement-lines/${statementLineId}/suggestions`),

  reconcileStatementLine: (
    companyId: string,
    payload: {
      statement_line_id: string;
      match_kind: "MANUAL" | "SUGGESTED_ACCEPTED" | "PARTIAL";
      allocations: Array<{ journal_entry_id: string; matched_amount: string }>;
      notes?: string | null;
    }
  ): Promise<BankStatementLineRow> =>
    apiRequest(`/companies/${companyId}/banking/reconcile`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reconcileManyToOne: (
    companyId: string,
    bankAccountId: string,
    payload: {
      statement_line_ids: string[];
      journal_entry_ids: string[];
      notes?: string | null;
    }
  ): Promise<BankStatementLineRow[]> =>
    apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/reconcile-batch`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  markStatementException: (
    companyId: string,
    statementLineId: string,
    payload: { exception_reason: string; variance_amount?: string }
  ): Promise<BankStatementLineRow> =>
    apiRequest(`/companies/${companyId}/banking/statement-lines/${statementLineId}/exception`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  explicitAuthorizePostStatementLine: (
    companyId: string,
    statementLineId: string,
    payload: {
      explicit_authorization: true;
      contra_ledger_id: string;
      voucher_type: "PAYMENT" | "RECEIPT";
      payment_mode: PaymentMode;
      narration: string;
      authorization_note: string;
    }
  ): Promise<BankStatementLineRow> =>
    apiRequest(`/companies/${companyId}/banking/statement-lines/${statementLineId}/authorize-post`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  unmatchStatementLine: (
    companyId: string,
    statementLineId: string,
    reason: string
  ): Promise<BankStatementLineRow> =>
    apiRequest(`/companies/${companyId}/banking/statement-lines/${statementLineId}/unmatch`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  getBankReconciliationStatement: (
    companyId: string,
    bankAccountId: string,
    asOfDate: string
  ): Promise<BankReconciliationStatementResponse> =>
    apiRequest(`/companies/${companyId}/banking/accounts/${bankAccountId}/brs?as_of_date=${asOfDate}`),

  getCashFlowAnalysis: (
    companyId: string,
    fromDate: string,
    toDate: string
  ): Promise<CashFlowAnalysisResponse> =>
    apiRequest(
      `/companies/${companyId}/banking/cash-flow-analysis?from_date=${fromDate}&to_date=${toDate}`
    ),

  getTdsSettings: (companyId: string): Promise<TdsCompanySettings> =>
    apiRequest(`/companies/${companyId}/tds/settings`),

  upsertTdsSettings: (
    companyId: string,
    payload: {
      tan?: string | null;
      pan?: string | null;
      deductor_category: TdsDeductorCategory;
      responsible_person_name?: string | null;
      responsible_person_designation?: string | null;
      responsible_person_pan?: string | null;
      responsible_person_email?: string | null;
      default_tds_payable_ledger_id?: string | null;
      default_tcs_payable_ledger_id?: string | null;
      default_interest_late_fee_ledger_id?: string | null;
      verification_status?: "UNVERIFIED_USER_CONFIGURED" | "VERIFIED_BY_PRACTITIONER";
      verified_by_note?: string | null;
    }
  ): Promise<TdsCompanySettings> =>
    apiRequest(`/companies/${companyId}/tds/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listTdsParties: (companyId: string): Promise<TdsParty[]> =>
    apiRequest(`/companies/${companyId}/tds/parties`),

  createTdsParty: (
    companyId: string,
    payload: {
      ledger_id: string;
      party_role: TdsPartyRole;
      code: string;
      legal_name: string;
      deductee_type: TdsDeducteeType;
      residential_status?: "RESIDENT" | "NON_RESIDENT";
      pan?: string | null;
      pan_status?: TdsPanStatus;
      lower_deduction_cert_no?: string | null;
      lower_deduction_rate?: string | null;
      lower_cert_valid_from?: string | null;
      lower_cert_valid_to?: string | null;
      lower_cert_limit?: string | null;
    }
  ): Promise<TdsParty> =>
    apiRequest(`/companies/${companyId}/tds/parties`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listTdsSectionRules: (companyId: string, taxType?: TdsTaxType): Promise<TdsSectionRule[]> => {
    const suffix = taxType ? `?tax_type=${taxType}` : "";
    return apiRequest(`/companies/${companyId}/tds/section-rules${suffix}`);
  },

  createTdsSectionRule: (
    companyId: string,
    payload: {
      tax_type: TdsTaxType;
      section_code: string;
      version: number;
      return_form_type: TdsReturnForm;
      deductee_type: TdsRuleDeducteeType;
      nature_of_payment: string;
      base_rate_percent: string;
      surcharge_percent?: string;
      health_education_cess_percent?: string;
      higher_rate_no_pan_percent?: string | null;
      single_txn_threshold?: string;
      cumulative_fy_threshold?: string;
      threshold_mode: TdsThresholdMode;
      effective_from: string;
      effective_to?: string | null;
      liability_ledger_id?: string | null;
      official_reference?: string | null;
      verification_status?: "PENDING_VERIFICATION" | "VERIFIED";
    }
  ): Promise<TdsSectionRule> =>
    apiRequest(`/companies/${companyId}/tds/section-rules`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calculateTdsPreview: (
    companyId: string,
    payload: {
      party_id: string;
      section_rule_id: string;
      txn_date: string;
      gross_amount: string;
      override_rate_percent?: string | null;
      override_reason?: string | null;
      round_tax_to_rupee?: boolean;
    }
  ): Promise<TdsCalculationPreview> =>
    apiRequest(`/companies/${companyId}/tds/calculate-preview`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listTdsTransactions: (
    companyId: string,
    params?: { tax_type?: TdsTaxType; quarter?: TdsQuarter }
  ): Promise<TdsTransactionSummary[]> => {
    const query = new URLSearchParams();
    if (params?.tax_type) query.set("tax_type", params.tax_type);
    if (params?.quarter) query.set("quarter", params.quarter);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`/companies/${companyId}/tds/transactions${suffix}`);
  },

  createTdsTransaction: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      party_id: string;
      section_rule_id: string;
      txn_date: string;
      gross_amount: string;
      posting_mode: TdsPostingMode;
      expense_or_income_ledger_id?: string | null;
      source_gst_invoice_id?: string | null;
      override_rate_percent?: string | null;
      override_reason?: string | null;
      round_tax_to_rupee?: boolean;
      reference_number?: string | null;
      narration?: string | null;
    }
  ): Promise<TdsTransactionSummary> =>
    apiRequest(`/companies/${companyId}/tds/transactions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reverseTdsTransaction: (
    companyId: string,
    transactionId: string,
    reason: string
  ): Promise<TdsTransactionSummary> =>
    apiRequest(`/companies/${companyId}/tds/transactions/${transactionId}/reverse`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  listTdsChallans: (companyId: string): Promise<TdsChallanSummary[]> =>
    apiRequest(`/companies/${companyId}/tds/challans`),

  createTdsChallan: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      tax_type: TdsTaxType;
      section_code: string;
      bsr_code: string;
      challan_serial_no: string;
      deposit_date: string;
      minor_head_code?: string;
      bank_ledger_id: string;
      liability_ledger_id?: string | null;
      interest_amount?: string;
      late_fee_amount?: string;
      penalty_amount?: string;
      allocations: Array<{ tds_transaction_id: string; allocated_amount: string }>;
      pay_immediately?: boolean;
      notes?: string | null;
    }
  ): Promise<TdsChallanSummary> =>
    apiRequest(`/companies/${companyId}/tds/challans`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getTdsReturns: (
    companyId: string,
    financialYearId: string,
    quarter: TdsQuarter,
    formType: TdsReturnForm
  ): Promise<TdsReturnSummaryResponse> =>
    apiRequest(
      `/companies/${companyId}/tds/returns?financial_year_id=${financialYearId}&quarter=${quarter}&form_type=${formType}`
    ),

  // ------------------------------------------------------------------
  // Cost Accounting, Allocations, Budgets & Analytics
  // ------------------------------------------------------------------
  listCostCentreProfiles: (companyId: string): Promise<CostCentreProfile[]> =>
    apiRequest(`/companies/${companyId}/costing/profiles`),

  upsertCostCentreProfile: (
    companyId: string,
    payload: {
      cost_centre_id: string;
      branch_id?: string | null;
      centre_type: CostCentreType;
      project_status: CostProjectStatus;
      start_date?: string | null;
      end_date?: string | null;
      estimated_revenue: string;
      estimated_cost: string;
      manager_name?: string | null;
      notes?: string | null;
    }
  ): Promise<CostCentreProfile> =>
    apiRequest(`/companies/${companyId}/costing/profiles`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listCostAllocationRules: (companyId: string): Promise<CostAllocationRule[]> =>
    apiRequest(`/companies/${companyId}/costing/allocation-rules`),

  createCostAllocationRule: (
    companyId: string,
    payload: {
      code: string;
      name: string;
      source_cost_centre_id?: string | null;
      source_ledger_id?: string | null;
      allocation_basis: AllocationBasis;
      effective_from: string;
      effective_to?: string | null;
      description?: string | null;
      targets: Array<{
        target_cost_centre_id: string;
        target_ledger_id?: string | null;
        weight_or_percent: string;
      }>;
    }
  ): Promise<CostAllocationRule> =>
    apiRequest(`/companies/${companyId}/costing/allocation-rules`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCostAllocationBatches: (companyId: string): Promise<CostAllocationBatch[]> =>
    apiRequest(`/companies/${companyId}/costing/allocations`),

  executeCostAllocation: (
    companyId: string,
    payload: {
      rule_id: string;
      financial_year_id?: string;
      period_from: string;
      period_to: string;
      posting_date: string;
      source_ledger_id?: string | null;
      explicit_pool_amount?: string | null;
      post_gl_reclassification?: boolean;
      notes?: string | null;
    }
  ): Promise<CostAllocationBatch> =>
    apiRequest(`/companies/${companyId}/costing/allocations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reverseCostAllocation: (
    companyId: string,
    batchId: string,
    reason: string
  ): Promise<CostAllocationBatch> =>
    apiRequest(`/companies/${companyId}/costing/allocations/${batchId}/reverse`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  listCostBudgets: (companyId: string, financialYearId?: string): Promise<CostBudget[]> =>
    apiRequest(
      `/companies/${companyId}/costing/budgets${financialYearId ? `?financial_year_id=${financialYearId}` : ""}`
    ),

  createCostBudget: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      cost_centre_id: string;
      budget_code: string;
      name: string;
      version?: number;
      notes?: string | null;
      lines: Array<{
        ledger_id: string;
        budget_type: BudgetType;
        period_month: number;
        budgeted_amount: string;
        notes?: string | null;
      }>;
    }
  ): Promise<CostBudget> =>
    apiRequest(`/companies/${companyId}/costing/budgets`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  approveCostBudget: (companyId: string, budgetId: string): Promise<CostBudget> =>
    apiRequest(`/companies/${companyId}/costing/budgets/${budgetId}/approve`, {
      method: "POST",
    }),

  getProjectProfitabilityReport: (
    companyId: string,
    params?: { financialYearId?: string; centreType?: string }
  ): Promise<ProjectProfitabilityResponse> => {
    const q = new URLSearchParams();
    if (params?.financialYearId) q.set("financial_year_id", params.financialYearId);
    if (params?.centreType) q.set("centre_type", params.centreType);
    const qs = q.toString();
    return apiRequest(
      `/companies/${companyId}/costing/reports/project-profitability${qs ? `?${qs}` : ""}`
    );
  },

  getBudgetVarianceReport: (
    companyId: string,
    params?: { financialYearId?: string; includeDraft?: boolean }
  ): Promise<BudgetVarianceResponse> => {
    const q = new URLSearchParams();
    if (params?.financialYearId) q.set("financial_year_id", params.financialYearId);
    if (params?.includeDraft) q.set("include_draft", "true");
    const qs = q.toString();
    return apiRequest(
      `/companies/${companyId}/costing/reports/budget-variance${qs ? `?${qs}` : ""}`
    );
  },

  getCostAnalysisReport: (
    companyId: string,
    financialYearId?: string
  ): Promise<CostAnalysisResponse> =>
    apiRequest(
      `/companies/${companyId}/costing/reports/cost-analysis${
        financialYearId ? `?financial_year_id=${financialYearId}` : ""
      }`
    ),

  // ------------------------------------------------------------------
  // Manufacturing Execution, Production Orders, WIP & Job Costing
  // ------------------------------------------------------------------
  getMfgSettings: (companyId: string): Promise<ManufacturingSettings> =>
    apiRequest(`/companies/${companyId}/manufacturing/settings`),

  upsertMfgSettings: (
    companyId: string,
    payload: Partial<Omit<ManufacturingSettings, "id" | "company_id">>
  ): Promise<ManufacturingSettings> =>
    apiRequest(`/companies/${companyId}/manufacturing/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listProductionOrders: (companyId: string): Promise<ProductionOrderSummary[]> =>
    apiRequest(`/companies/${companyId}/manufacturing/production-orders`),

  createProductionOrder: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      branch_id?: string | null;
      cost_centre_id?: string | null;
      order_date: string;
      target_completion_date?: string | null;
      bom_id?: string | null;
      finished_item_id?: string | null;
      output_unit_id?: string | null;
      planned_quantity: string;
      source_godown_id?: string | null;
      finished_godown_id?: string | null;
      scrap_godown_id?: string | null;
      wip_ledger_id?: string | null;
      notes?: string | null;
      components?: Array<{
        component_item_id: string;
        unit_id: string;
        planned_qty: string;
        scrap_allowance_percent?: string;
        default_godown_id?: string | null;
      }>;
    }
  ): Promise<ProductionOrderSummary> =>
    apiRequest(`/companies/${companyId}/manufacturing/production-orders`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  issueProductionMaterials: (
    companyId: string,
    orderId: string,
    payload: {
      issue_date: string;
      notes?: string | null;
      lines: Array<{
        item_id: string;
        godown_id?: string | null;
        batch_number?: string | null;
        txn_unit_id?: string | null;
        txn_quantity: string;
      }>;
    }
  ): Promise<ProductionOrderSummary> =>
    apiRequest(`/companies/${companyId}/manufacturing/production-orders/${orderId}/issue-materials`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  recordProductionCost: (
    companyId: string,
    orderId: string,
    payload: {
      cost_date: string;
      cost_type: ProdCostType;
      description: string;
      hours_or_units?: string;
      rate_per_unit?: string;
      amount?: string | null;
      offset_ledger_id?: string | null;
    }
  ): Promise<ProductionOrderSummary> =>
    apiRequest(`/companies/${companyId}/manufacturing/production-orders/${orderId}/record-cost`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  completeProductionOrder: (
    companyId: string,
    orderId: string,
    payload: {
      completion_date: string;
      finished_godown_id?: string | null;
      batch_number?: string | null;
      finished_qty: string;
      finished_total_cost?: string | null;
      scrap_item_id?: string | null;
      scrap_godown_id?: string | null;
      scrap_qty?: string;
      scrap_value?: string;
      wastage_qty?: string;
      wastage_cost?: string;
      wastage_reason?: string | null;
      mark_completed?: boolean;
      notes?: string | null;
    }
  ): Promise<ProductionOrderSummary> =>
    apiRequest(`/companies/${companyId}/manufacturing/production-orders/${orderId}/complete`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  closeProductionOrder: (
    companyId: string,
    orderId: string,
    closeDate: string,
    varianceLedgerId?: string | null
  ): Promise<ProductionOrderSummary> =>
    apiRequest(`/companies/${companyId}/manufacturing/production-orders/${orderId}/close`, {
      method: "POST",
      body: JSON.stringify({ close_date: closeDate, variance_ledger_id: varianceLedgerId ?? null }),
    }),

  getWipJobCostingReport: (companyId: string): Promise<WipJobCostingReportResponse> =>
    apiRequest(`/companies/${companyId}/manufacturing/reports/wip-job-costing`),

  // ------------------------------------------------------------------
  // Payroll, Attendance, Leave, Statutory Rules & Liabilities
  // ------------------------------------------------------------------
  getPayrollSettings: (companyId: string): Promise<PayrollCompanySettings> =>
    apiRequest(`/companies/${companyId}/payroll/settings`),

  upsertPayrollSettings: (
    companyId: string,
    payload: Partial<Omit<PayrollCompanySettings, "id" | "company_id" | "compliance_notice">>
  ): Promise<PayrollCompanySettings> =>
    apiRequest(`/companies/${companyId}/payroll/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listPayrollDepartments: (companyId: string): Promise<PayrollDepartment[]> =>
    apiRequest(`/companies/${companyId}/payroll/departments`),

  createPayrollDepartment: (
    companyId: string,
    payload: { code: string; name: string; cost_centre_id?: string | null; branch_id?: string | null }
  ): Promise<PayrollDepartment> =>
    apiRequest(`/companies/${companyId}/payroll/departments`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listEmployees: (companyId: string): Promise<EmployeeSummary[]> =>
    apiRequest(`/companies/${companyId}/payroll/employees`),

  createEmployee: (
    companyId: string,
    payload: {
      employee_code: string;
      full_name: string;
      email?: string | null;
      phone?: string | null;
      designation?: string | null;
      department_id?: string | null;
      cost_centre_id?: string | null;
      branch_id?: string | null;
      date_of_joining: string;
      employment_status?: EmploymentStatus;
      pan?: string | null;
      uan?: string | null;
      pf_member_id?: string | null;
      esi_ip_number?: string | null;
      state_code?: string | null;
      tax_regime_label?: string;
      pf_applicable?: boolean;
      esi_applicable?: boolean;
      pt_applicable?: boolean;
      tds_applicable?: boolean;
      bank_name?: string | null;
      bank_ifsc?: string | null;
      bank_account_number?: string | null;
    }
  ): Promise<EmployeeSummary> =>
    apiRequest(`/companies/${companyId}/payroll/employees`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPayComponents: (companyId: string): Promise<PayComponent[]> =>
    apiRequest(`/companies/${companyId}/payroll/components`),

  createPayComponent: (
    companyId: string,
    payload: {
      code: string;
      name: string;
      component_type: PayComponentType;
      calculation_basis: PayCalculationBasis;
      is_basic?: boolean;
      is_pf_wage?: boolean;
      is_esi_wage?: boolean;
      is_taxable?: boolean;
      default_rate_or_amount?: string;
      ledger_id?: string | null;
    }
  ): Promise<PayComponent> =>
    apiRequest(`/companies/${companyId}/payroll/components`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPayrollStatutoryRules: (companyId: string): Promise<PayrollStatutoryRule[]> =>
    apiRequest(`/companies/${companyId}/payroll/statutory-rules`),

  createPayrollStatutoryRule: (
    companyId: string,
    payload: {
      rule_code: string;
      name: string;
      statutory_type: PayrollStatutoryType;
      version?: number;
      state_code?: string | null;
      effective_from: string;
      effective_to?: string | null;
      employee_rate_percent?: string;
      employer_rate_percent?: string;
      wage_ceiling?: string | null;
      min_gross_threshold?: string | null;
      max_gross_threshold?: string | null;
      fixed_employee_amount?: string;
      fixed_employer_amount?: string;
      slabs?: PayrollStatutorySlab[];
      liability_ledger_id?: string | null;
      verification_status?: "UNVERIFIED_USER_CONFIGURED" | "USER_VERIFIED";
      official_reference?: string | null;
    }
  ): Promise<PayrollStatutoryRule> =>
    apiRequest(`/companies/${companyId}/payroll/statutory-rules`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listSalaryStructures: (companyId: string): Promise<SalaryStructure[]> =>
    apiRequest(`/companies/${companyId}/payroll/salary-structures`),

  createSalaryStructure: (
    companyId: string,
    payload: {
      code: string;
      name: string;
      description?: string | null;
      lines: Array<{ component_id: string; amount_or_percent: string }>;
    }
  ): Promise<SalaryStructure> =>
    apiRequest(`/companies/${companyId}/payroll/salary-structures`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listSalaryAssignments: (companyId: string): Promise<EmployeeSalaryAssignment[]> =>
    apiRequest(`/companies/${companyId}/payroll/salary-assignments`),

  assignEmployeeSalary: (
    companyId: string,
    payload: {
      employee_id: string;
      structure_id: string;
      effective_from: string;
      monthly_base_amount: string;
    }
  ): Promise<EmployeeSalaryAssignment> =>
    apiRequest(`/companies/${companyId}/payroll/salary-assignments`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listLeaveTypes: (companyId: string): Promise<LeaveType[]> =>
    apiRequest(`/companies/${companyId}/payroll/leave-types`),

  createLeaveType: (
    companyId: string,
    payload: { code: string; name: string; is_paid: boolean; annual_quota_days: string }
  ): Promise<LeaveType> =>
    apiRequest(`/companies/${companyId}/payroll/leave-types`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listLeaveRequests: (companyId: string): Promise<LeaveRequestSummary[]> =>
    apiRequest(`/companies/${companyId}/payroll/leave-requests`),

  createLeaveRequest: (
    companyId: string,
    payload: {
      employee_id: string;
      leave_type_id: string;
      from_date: string;
      to_date: string;
      days_count: string;
      reason?: string | null;
    }
  ): Promise<LeaveRequestSummary> =>
    apiRequest(`/companies/${companyId}/payroll/leave-requests`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  decideLeaveRequest: (
    companyId: string,
    leaveId: string,
    approve: boolean
  ): Promise<LeaveRequestSummary> =>
    apiRequest(`/companies/${companyId}/payroll/leave-requests/${leaveId}/decide`, {
      method: "POST",
      body: JSON.stringify({ approve }),
    }),

  listAttendance: (companyId: string): Promise<AttendanceEntry[]> =>
    apiRequest(`/companies/${companyId}/payroll/attendance`),

  recordAttendanceBatch: (
    companyId: string,
    entries: Array<{
      employee_id: string;
      attendance_date: string;
      status: AttendanceStatus;
      overtime_hours?: string;
      notes?: string | null;
    }>
  ): Promise<AttendanceEntry[]> =>
    apiRequest(`/companies/${companyId}/payroll/attendance`, {
      method: "POST",
      body: JSON.stringify({ entries }),
    }),

  listPayrollRuns: (companyId: string): Promise<PayrollRunSummary[]> =>
    apiRequest(`/companies/${companyId}/payroll/runs`),

  createPayrollRun: (
    companyId: string,
    payload: {
      financial_year_id?: string;
      pay_period_start: string;
      pay_period_end: string;
      posting_date: string;
      employee_ids?: string[];
      overrides?: Array<{
        employee_id: string;
        extra_lop_days?: string;
        overtime_pay?: string;
        bonus_amount?: string;
        manual_tds_override?: string | null;
        extra_other_deduction?: string;
      }>;
      notes?: string | null;
    }
  ): Promise<PayrollRunSummary> =>
    apiRequest(`/companies/${companyId}/payroll/runs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  approvePayrollRun: (companyId: string, runId: string): Promise<PayrollRunSummary> =>
    apiRequest(`/companies/${companyId}/payroll/runs/${runId}/approve`, { method: "POST" }),

  postPayrollRun: (companyId: string, runId: string): Promise<PayrollRunSummary> =>
    apiRequest(`/companies/${companyId}/payroll/runs/${runId}/post`, { method: "POST" }),

  reversePayrollRun: (companyId: string, runId: string, reason: string): Promise<PayrollRunSummary> =>
    apiRequest(`/companies/${companyId}/payroll/runs/${runId}/reverse`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  payPayrollLiability: (
    companyId: string,
    liabilityId: string,
    payload: {
      payment_date: string;
      bank_ledger_id?: string | null;
      amount: string;
      payment_reference?: string | null;
    }
  ): Promise<PayrollRunSummary> =>
    apiRequest(`/companies/${companyId}/payroll/liabilities/${liabilityId}/pay`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getPayrollReconciliation: (companyId: string): Promise<PayrollReconciliationResponse> =>
    apiRequest(`/companies/${companyId}/payroll/reports/reconciliation`),
};
