export type OrgRole = "org_owner" | "org_admin" | "org_member";

export type CompanyRole = "company_admin" | "accountant" | "auditor" | "viewer";

export type FinancialYearStatus = "OPEN" | "LOCKED" | "CLOSED";

export type AccountingMethod = "ACCRUAL" | "CASH";

export type AccountClassification =
  | "ASSET"
  | "LIABILITY"
  | "EQUITY"
  | "INCOME"
  | "EXPENSE";

export type BalanceDirection = "DEBIT" | "CREDIT";

export type LedgerType =
  | "GENERAL"
  | "CASH"
  | "BANK"
  | "DEBTOR"
  | "CREDITOR"
  | "TAX"
  | "EXPENSE"
  | "INCOME"
  | "ASSET"
  | "LIABILITY"
  | "EQUITY";

export type LedgerStatus = "ACTIVE" | "INACTIVE" | "ARCHIVED";

export type VoucherType =
  | "JOURNAL"
  | "CONTRA"
  | "PAYMENT"
  | "RECEIPT"
  | "SALES"
  | "PURCHASE"
  | "DEBIT_NOTE"
  | "CREDIT_NOTE";

export type VoucherStatus =
  | "DRAFT"
  | "VALIDATED"
  | "APPROVED"
  | "POSTED"
  | "REVERSED";

export type ReportStatementSection =
  | "EQUITY_SHARE_CAPITAL"
  | "EQUITY_RESERVES"
  | "NON_CURRENT_LIABILITY"
  | "CURRENT_LIABILITY"
  | "NON_CURRENT_ASSET"
  | "CURRENT_ASSET"
  | "REVENUE_OPERATIONS"
  | "OTHER_INCOME"
  | "COST_OF_GOODS_OR_DIRECT_EXPENSE"
  | "OPERATING_INDIRECT_EXPENSE"
  | "UNMAPPED";

export type CashFlowActivity =
  | "OPERATING"
  | "INVESTING"
  | "FINANCING"
  | "CASH_EQUIVALENT"
  | "NON_CASH";

export type CashFlowMethod = "INDIRECT" | "DIRECT";

export type Permission =
  | "org:read"
  | "org:manage"
  | "org:members:manage"
  | "org:governance"
  | "company:create"
  | "company:read"
  | "company:manage"
  | "company:switch"
  | "fy:create"
  | "fy:read"
  | "fy:close"
  | "fy:reopen"
  | "audit:read"
  | "ledger:read"
  | "ledger:write"
  | "voucher:read"
  | "voucher:approve"
  | "voucher:post"
  | "voucher:reverse"
  | "tax:configure"
  | "inventory:read"
  | "inventory:write"
  | "inventory:post"
  | "inventory:adjust"
  | "banking:read"
  | "banking:write"
  | "banking:reconcile"
  | "banking:authorize_post"
  | "banking:view_sensitive"
  | "tds:read"
  | "tds:write"
  | "tds:post"
  | "tds:reconcile"
  | "payroll:read"
  | "payroll:write"
  | "payroll:approve"
  | "payroll:post"
  | "payroll:pay"
  | "costing:read"
  | "costing:write"
  | "costing:approve"
  | "manufacturing:read"
  | "manufacturing:write"
  | "manufacturing:post";

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown> | Array<Record<string, unknown>> | null;
    request_id?: string | null;
  };
}

export interface HealthDependencyStatus {
  status: "ok" | "error";
  latency_ms?: number;
  detail?: string;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp_utc: string;
  dependencies: {
    postgres: HealthDependencyStatus;
    redis: HealthDependencyStatus;
  };
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  mfa_enabled: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  role: OrgRole;
  created_at: string;
}

export interface CompanySummary {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  legal_name: string | null;
  country_code: string;
  base_currency: string;
  timezone: string;
  accounting_method: AccountingMethod;
  books_beginning_from: string;
  tax_registration_id: string | null;
  pan: string | null;
  state_code: string | null;
  is_active: boolean;
  role: CompanyRole;
  created_at: string;
}

export interface FinancialYearSummary {
  id: string;
  organization_id: string;
  company_id: string;
  label: string;
  start_date: string;
  end_date: string;
  status: FinancialYearStatus;
  is_default: boolean;
  closed_at: string | null;
  created_at: string;
}

export interface SessionContext {
  user: UserProfile;
  active_organization: OrganizationSummary | null;
  active_company: CompanySummary | null;
  active_financial_year: FinancialYearSummary | null;
  permissions: Permission[];
  organizations: OrganizationSummary[];
  companies: CompanySummary[];
  financial_years: FinancialYearSummary[];
}

export interface AuditLogEntry {
  id: string;
  organization_id: string;
  company_id: string | null;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  request_id: string | null;
  ip_address: string | null;
  metadata: Record<string, unknown>;
  sequence_no?: number;
  prev_event_hash?: string;
  event_hash?: string;
  created_at: string;
}

export interface UserSessionInfo {
  id: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface AccountGroup {
  id: string;
  organization_id: string;
  company_id: string;
  parent_id: string | null;
  code: string;
  name: string;
  classification: AccountClassification;
  nature: BalanceDirection;
  affects_gross_profit: boolean;
  is_system: boolean;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface LedgerOpeningBalance {
  id: string;
  financial_year_id: string;
  ledger_id: string;
  amount: string;
  direction: BalanceDirection;
  source: string;
  migrated_from_fy_id: string | null;
  effective_date: string;
}

export interface LedgerSummary {
  id: string;
  organization_id: string;
  company_id: string;
  account_group_id: string;
  account_group_code: string;
  account_group_name: string;
  classification: AccountClassification;
  code: string;
  name: string;
  ledger_type: LedgerType;
  status: LedgerStatus;
  is_active: boolean;
  currency_code: string;
  allow_cost_centre: boolean;
  maintain_bill_by_bill: boolean;
  credit_limit: string | null;
  credit_days: number | null;
  tax_registration_id: string | null;
  pan: string | null;
  bank_account_number: string | null;
  bank_ifsc: string | null;
  bank_name: string | null;
  tax_category: string | null;
  tax_rate: string | null;
  notes: string | null;
  version: number;
  opening_balance: LedgerOpeningBalance | null;
  created_at: string;
  updated_at: string;
}

export interface OpeningBalanceTotals {
  financial_year_id: string | null;
  total_debit: string;
  total_credit: string;
  difference: string;
  is_balanced: boolean;
}

export interface LedgerPageResponse {
  items: LedgerSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  summary: OpeningBalanceTotals;
}

export interface LedgerImportRowResult {
  row_number: number;
  code: string;
  name: string;
  status: "valid" | "error";
  errors: string[];
}

export interface LedgerImportResponse {
  dry_run: boolean;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  imported_count: number;
  results: LedgerImportRowResult[];
}

export interface OpeningBalanceMigrationResponse {
  source_financial_year_id: string;
  target_financial_year_id: string;
  migrated_count: number;
  skipped_count: number;
}

export interface CostCategory {
  id: string;
  organization_id: string;
  company_id: string;
  code: string;
  name: string;
  allocate_revenue: boolean;
  allocate_non_revenue: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CostCentre {
  id: string;
  organization_id: string;
  company_id: string;
  category_id: string;
  category_name: string;
  parent_id: string | null;
  code: string;
  name: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface VoucherLineInput {
  ledger_id: string;
  cost_centre_id?: string | null;
  debit_amount: string;
  credit_amount: string;
  line_narration?: string | null;
  party_reference?: string | null;
}

export interface VoucherLineSummary {
  id: string;
  line_number: number;
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  ledger_type: LedgerType;
  classification: AccountClassification;
  cost_centre_id: string | null;
  cost_centre_name: string | null;
  debit_amount: string;
  credit_amount: string;
  base_debit_amount: string;
  base_credit_amount: string;
  line_narration: string | null;
  party_reference: string | null;
}

export interface JournalEntrySummary {
  id: string;
  posting_batch_id: string;
  voucher_id: string;
  voucher_line_id: string;
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  cost_centre_id: string | null;
  entry_date: string;
  voucher_type: VoucherType;
  voucher_number: string;
  currency_code: string;
  debit_amount: string;
  credit_amount: string;
  base_debit_amount: string;
  base_credit_amount: string;
  is_reversal: boolean;
  created_at: string;
}

export interface VoucherSummary {
  id: string;
  organization_id: string;
  company_id: string;
  financial_year_id: string;
  voucher_type: VoucherType;
  voucher_number: string | null;
  status: VoucherStatus;
  voucher_date: string;
  posting_date: string;
  currency_code: string;
  exchange_rate: string;
  reference_number: string | null;
  reference_date: string | null;
  narration: string | null;
  total_debit: string;
  total_credit: string;
  is_balanced: boolean;
  is_reversal: boolean;
  reversed_voucher_id: string | null;
  reversal_voucher_id: string | null;
  reversal_reason: string | null;
  validated_at: string | null;
  approved_at: string | null;
  posted_at: string | null;
  reversed_at: string | null;
  version: number;
  lines: VoucherLineSummary[];
  journal_entries: JournalEntrySummary[];
  created_at: string;
  updated_at: string;
}

export interface VoucherPageResponse {
  items: VoucherSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface TrialBalanceRow {
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  account_group_name: string;
  classification: AccountClassification;
  opening_debit: string;
  opening_credit: string;
  period_debit: string;
  period_credit: string;
  closing_debit: string;
  closing_credit: string;
}

export interface TrialBalanceResponse {
  company_id: string;
  financial_year_id: string;
  financial_year_label: string;
  currency_code: string;
  rows: TrialBalanceRow[];
  total_opening_debit: string;
  total_opening_credit: string;
  total_period_debit: string;
  total_period_credit: string;
  total_closing_debit: string;
  total_closing_credit: string;
  is_balanced: boolean;
}

export interface YearEndReviewResponse {
  financial_year_id: string;
  label: string;
  status: FinancialYearStatus;
  start_date: string;
  end_date: string;
  trial_balance_balanced: boolean;
  balance_sheet_reconciled: boolean;
  cash_flow_reconciled: boolean;
  unposted_vouchers: number;
  imported_bank_lines: number;
  unreconciled_bank_lines: number;
  is_ready: boolean;
}

export interface BranchSummary {
  id: string;
  organization_id: string;
  company_id: string;
  code: string;
  name: string;
  state_code: string | null;
  is_head_office: boolean;
  is_active: boolean;
}

export interface ReportAccountMapping {
  id: string;
  account_group_id: string | null;
  account_group_code: string | null;
  account_group_name: string | null;
  ledger_id: string | null;
  ledger_code: string | null;
  ledger_name: string | null;
  statement_section: ReportStatementSection;
  cash_flow_activity: CashFlowActivity;
  is_working_capital: boolean;
}

export interface StatementLineItem {
  ledger_id: string | null;
  ledger_code: string | null;
  ledger_name: string;
  account_group_name: string;
  section: ReportStatementSection;
  amount: string;
  comparative_amount: string | null;
  variance: string | null;
}

export interface StatementSectionGroup {
  section: ReportStatementSection;
  label: string;
  total: string;
  comparative_total: string | null;
  items: StatementLineItem[];
}

export interface BalanceSheetResponse {
  company_id: string;
  financial_year_id: string;
  as_of_date: string;
  comparative_as_of_date: string | null;
  currency_code: string;
  equity_and_liabilities: StatementSectionGroup[];
  assets: StatementSectionGroup[];
  current_period_net_profit: string;
  comparative_net_profit: string | null;
  total_equity_and_liabilities: string;
  total_assets: string;
  comparative_total_equity_and_liabilities: string | null;
  comparative_total_assets: string | null;
  difference: string;
  is_reconciled: boolean;
}

export interface ProfitAndLossResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  comparative_from_date: string | null;
  comparative_to_date: string | null;
  currency_code: string;
  income_sections: StatementSectionGroup[];
  expense_sections: StatementSectionGroup[];
  total_direct_income: string;
  total_direct_expense: string;
  gross_profit: string;
  total_income: string;
  total_expense: string;
  net_profit: string;
  comparative_net_profit: string | null;
}

export interface DayBookRow {
  voucher_id: string;
  voucher_number: string | null;
  voucher_type: VoucherType;
  status: VoucherStatus;
  posting_date: string;
  reference_number: string | null;
  narration: string | null;
  branch_name: string | null;
  total_debit: string;
  total_credit: string;
  currency_code: string;
}

export interface LedgerBookEntryRow {
  journal_entry_id: string;
  voucher_id: string;
  voucher_number: string;
  voucher_type: VoucherType;
  entry_date: string;
  narration: string | null;
  particulars: string;
  debit_amount: string;
  credit_amount: string;
  running_balance: string;
  running_direction: BalanceDirection;
}

export interface LedgerStatementResponse {
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  currency_code: string;
  from_date: string;
  to_date: string;
  opening_balance: string;
  opening_direction: BalanceDirection;
  entries: LedgerBookEntryRow[];
  total_debit: string;
  total_credit: string;
  closing_balance: string;
  closing_direction: BalanceDirection;
}

export interface GroupSummaryRow {
  account_group_id: string;
  code: string;
  name: string;
  classification: AccountClassification;
  opening_debit: string;
  opening_credit: string;
  period_debit: string;
  period_credit: string;
  closing_debit: string;
  closing_credit: string;
}

export interface GroupSummaryResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  currency_code: string;
  rows: GroupSummaryRow[];
  total_closing_debit: string;
  total_closing_credit: string;
}

export interface AgeingRow {
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  party_type: "RECEIVABLE" | "PAYABLE";
  outstanding_amount: string;
  balance_direction: BalanceDirection;
  bucket_0_30: string;
  bucket_31_60: string;
  bucket_61_90: string;
  bucket_91_180: string;
  bucket_over_180: string;
}

export interface AgeingReportResponse {
  company_id: string;
  as_of_date: string;
  party_type: "RECEIVABLE" | "PAYABLE";
  currency_code: string;
  rows: AgeingRow[];
  total_outstanding: string;
  total_0_30: string;
  total_31_60: string;
  total_61_90: string;
  total_91_180: string;
  total_over_180: string;
}

export interface CashFlowLineItem {
  label: string;
  amount: string;
  ledger_id: string | null;
}

export interface CashFlowResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  method: CashFlowMethod;
  currency_code: string;
  operating_items: CashFlowLineItem[];
  investing_items: CashFlowLineItem[];
  financing_items: CashFlowLineItem[];
  net_operating: string;
  net_investing: string;
  net_financing: string;
  net_change_in_cash: string;
  opening_cash_and_equivalents: string;
  closing_cash_and_equivalents: string;
  computed_closing_cash: string;
  is_reconciled: boolean;
}

export interface WorkingCapitalItem {
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  category: "CURRENT_ASSET" | "CURRENT_LIABILITY";
  opening_balance: string;
  closing_balance: string;
  working_capital_change: string;
}

export interface FundFlowResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  currency_code: string;
  funds_from_operations: string;
  sources_of_funds: CashFlowLineItem[];
  applications_of_funds: CashFlowLineItem[];
  total_sources: string;
  total_applications: string;
  net_fund_flow: string;
  working_capital_items: WorkingCapitalItem[];
  net_working_capital_change: string;
  is_reconciled: boolean;
}

export interface CostCentreReportRow {
  cost_centre_id: string;
  cost_centre_code: string;
  cost_centre_name: string;
  category_name: string;
  total_debit: string;
  total_credit: string;
  net_amount: string;
  net_direction: BalanceDirection;
  entry_count: number;
}

export interface CostCentreReportResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  currency_code: string;
  rows: CostCentreReportRow[];
  total_debit: string;
  total_credit: string;
}

export type GstRegistrationType =
  | "REGULAR"
  | "COMPOSITION"
  | "UNREGISTERED"
  | "SEZ_WITH_PAY"
  | "SEZ_WITHOUT_PAY"
  | "OVERSEAS"
  | "DEEMED_EXPORT";

export type GstPartyType = "CUSTOMER" | "SUPPLIER" | "BOTH";
export type GstSupplyType = "GOODS" | "SERVICES";
export type GstPricingMode = "EXCLUSIVE" | "INCLUSIVE";
export type GstDocumentType =
  | "SALES_INVOICE"
  | "PURCHASE_BILL"
  | "CREDIT_NOTE"
  | "DEBIT_NOTE";
export type GstDocumentStatus = "DRAFT" | "POSTED" | "CANCELLED";
export type GstItcEligibility =
  | "ELIGIBLE"
  | "INELIGIBLE"
  | "BLOCKED"
  | "NOT_APPLICABLE";

export interface GstCompanySettings {
  id: string;
  company_id: string;
  gstin: string | null;
  state_code: string | null;
  registration_type: GstRegistrationType;
  output_cgst_ledger_id: string | null;
  output_sgst_ledger_id: string | null;
  output_igst_ledger_id: string | null;
  output_cess_ledger_id: string | null;
  input_cgst_ledger_id: string | null;
  input_sgst_ledger_id: string | null;
  input_igst_ledger_id: string | null;
  input_cess_ledger_id: string | null;
  rcm_cgst_payable_ledger_id: string | null;
  rcm_sgst_payable_ledger_id: string | null;
  rcm_igst_payable_ledger_id: string | null;
  rcm_cess_payable_ledger_id: string | null;
  round_off_ledger_id: string | null;
  e_invoice_threshold_note: string | null;
  eway_bill_threshold_note: string | null;
  rule_verification_status: "UNVERIFIED_USER_CONFIGURED" | "VERIFIED_BY_PRACTITIONER";
  verified_by_note: string | null;
}

export interface GstParty {
  id: string;
  company_id: string;
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  party_type: GstPartyType;
  code: string;
  legal_name: string;
  trade_name: string | null;
  registration_type: GstRegistrationType;
  gstin: string | null;
  pan: string | null;
  state_code: string | null;
  billing_address: string | null;
  shipping_address: string | null;
  email: string | null;
  phone: string | null;
  credit_days: number | null;
  is_active: boolean;
}

export interface HsnSacCode {
  id: string;
  company_id: string;
  code: string;
  supply_type: GstSupplyType;
  description: string;
  uqc: string;
  is_active: boolean;
}

export interface GstTaxRule {
  id: string;
  company_id: string;
  rule_code: string;
  version: number;
  hsn_sac_id: string | null;
  hsn_sac_code: string | null;
  supply_type: "GOODS" | "SERVICES" | "ALL";
  taxability: "TAXABLE" | "EXEMPT" | "NIL_RATED" | "NON_GST";
  cgst_rate: string;
  sgst_rate: string;
  igst_rate: string;
  cess_rate: string;
  is_reverse_charge_default: boolean;
  itc_eligible_default: boolean;
  effective_from: string;
  effective_to: string | null;
  notification_reference: string | null;
  verification_status: "PENDING_VERIFICATION" | "VERIFIED";
  is_active: boolean;
}

export interface GstInvoiceLine {
  id: string;
  line_number: number;
  hsn_sac_id: string | null;
  hsn_sac_code: string | null;
  supply_type: GstSupplyType;
  description: string;
  account_ledger_id: string;
  account_ledger_code: string;
  account_ledger_name: string;
  quantity: string;
  uqc: string;
  unit_price: string;
  discount_percent: string;
  discount_amount: string;
  tax_rule_id: string | null;
  taxability: string;
  cgst_rate: string;
  sgst_rate: string;
  igst_rate: string;
  cess_rate: string;
  taxable_value: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  cess_amount: string;
  line_total: string;
  stock_item_id?: string | null;
  godown_id?: string | null;
  batch_id?: string | null;
  txn_unit_id?: string | null;
  serial_numbers?: string[];
}

export interface GstInvoiceSummary {
  id: string;
  company_id: string;
  financial_year_id: string;
  branch_id: string | null;
  document_type: GstDocumentType;
  document_number: string | null;
  status: GstDocumentStatus;
  document_date: string;
  due_date: string | null;
  party_id: string;
  party_name: string;
  party_gstin: string | null;
  party_registration_type: GstRegistrationType;
  original_invoice_id: string | null;
  supplier_invoice_number: string | null;
  supplier_invoice_date: string | null;
  place_of_supply_state_code: string;
  company_state_code: string;
  supply_scope: "INTRA_STATE" | "INTER_STATE";
  pricing_mode: GstPricingMode;
  is_reverse_charge: boolean;
  itc_eligibility: GstItcEligibility;
  currency_code: string;
  exchange_rate: string;
  gross_amount: string;
  discount_total: string;
  taxable_value: string;
  cgst_total: string;
  sgst_total: string;
  igst_total: string;
  cess_total: string;
  round_off_amount: string;
  grand_total: string;
  voucher_id: string | null;
  e_invoice_status: string;
  irn: string | null;
  eway_bill_status: string;
  eway_bill_number: string | null;
  notes: string | null;
  lines: GstInvoiceLine[];
  created_at: string;
}

export interface Gstr1SummaryResponse {
  company_id: string;
  from_date: string;
  to_date: string;
  b2b: Array<Record<string, unknown>>;
  b2cl: Array<Record<string, unknown>>;
  b2cs: Array<Record<string, unknown>>;
  cdnr: Array<Record<string, unknown>>;
  hsn_summary: Array<Record<string, unknown>>;
  total_taxable_value: string;
  total_tax: string;
  gl_reconciled: boolean;
  gl_difference: string;
  compliance_notice: string;
}

export interface Gstr3bSummaryResponse {
  company_id: string;
  from_date: string;
  to_date: string;
  table_3_1_a_outward_taxable: Record<string, string>;
  table_3_1_d_inward_rcm: Record<string, string>;
  table_3_1_e_exempt_nil_non_gst: string;
  table_4_itc_eligible: Record<string, string>;
  table_4_itc_ineligible: Record<string, string>;
  net_tax_payable_working: Record<string, string>;
  compliance_notice: string;
}

export interface GstReconciliationRow {
  id: string;
  counterparty_gstin: string;
  document_number: string;
  document_date: string;
  portal_taxable_value: string;
  portal_tax_total: string;
  books_taxable_value: string;
  books_tax_total: string;
  variance_amount: string;
  match_status: "MATCHED" | "VALUE_MISMATCH" | "MISSING_IN_BOOKS" | "MISSING_IN_PORTAL";
  matched_invoice_id: string | null;
}

export type ValuationMethod = "FIFO" | "WEIGHTED_AVG";
export type NegativeStockPolicy = "BLOCK" | "WARN" | "ALLOW";
export type ItemNegativeStockPolicy = "INHERIT" | "BLOCK" | "WARN" | "ALLOW";
export type InventoryGlMode = "PERPETUAL" | "PERIODIC";
export type StockItemType =
  | "GOODS"
  | "RAW_MATERIAL"
  | "FINISHED_GOOD"
  | "CONSUMABLE"
  | "SERVICE";
export type InventoryDocumentType =
  | "OPENING_STOCK"
  | "STOCK_RECEIPT"
  | "STOCK_ISSUE"
  | "STOCK_TRANSFER"
  | "STOCK_ADJUSTMENT"
  | "PHYSICAL_VERIFICATION"
  | "STOCK_JOURNAL"
  | "MANUFACTURING_JOURNAL";
export type InventoryLineRole =
  | "IN"
  | "OUT"
  | "TRANSFER"
  | "PHYSICAL_COUNT"
  | "CONSUMPTION"
  | "PRODUCTION";

export interface InventoryCompanySettings {
  id: string;
  company_id: string;
  default_valuation_method: ValuationMethod;
  negative_stock_policy: NegativeStockPolicy;
  inventory_gl_mode: InventoryGlMode;
  default_inventory_asset_ledger_id: string | null;
  default_cogs_ledger_id: string | null;
  default_stock_adjustment_ledger_id: string | null;
  default_manufacturing_wip_ledger_id: string | null;
  default_opening_stock_equity_ledger_id: string | null;
}

export interface StockGroup {
  id: string;
  company_id: string;
  parent_id: string | null;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface StockCategory {
  id: string;
  company_id: string;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface UnitOfMeasure {
  id: string;
  company_id: string;
  symbol: string;
  formal_name: string;
  uqc: string;
  decimal_places: number;
  is_active: boolean;
}

export interface UnitConversion {
  id: string;
  company_id: string;
  item_id: string | null;
  from_unit_id: string;
  from_unit_symbol: string;
  to_unit_id: string;
  to_unit_symbol: string;
  factor: string;
  is_active: boolean;
}

export interface Godown {
  id: string;
  company_id: string;
  branch_id: string | null;
  parent_id: string | null;
  code: string;
  name: string;
  address: string | null;
  state_code: string | null;
  is_default: boolean;
  is_active: boolean;
}

export interface StockItem {
  id: string;
  company_id: string;
  sku: string;
  name: string;
  description: string | null;
  stock_group_id: string | null;
  stock_group_name: string | null;
  stock_category_id: string | null;
  stock_category_name: string | null;
  base_unit_id: string;
  base_unit_symbol: string;
  hsn_sac_id: string | null;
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
  inventory_asset_ledger_id: string | null;
  cogs_ledger_id: string | null;
  is_active: boolean;
}

export interface BomComponent {
  id: string;
  line_number: number;
  component_item_id: string;
  component_sku: string;
  component_name: string;
  quantity_per_batch: string;
  unit_id: string;
  unit_symbol: string;
  scrap_percent: string;
  default_godown_id: string | null;
}

export interface BillOfMaterial {
  id: string;
  company_id: string;
  bom_code: string;
  name: string;
  version: number;
  finished_item_id: string;
  finished_sku: string;
  finished_name: string;
  output_quantity: string;
  output_unit_id: string;
  output_unit_symbol: string;
  default_godown_id: string | null;
  additional_cost_per_batch: string;
  notes: string | null;
  is_active: boolean;
  components: BomComponent[];
}

export interface InventoryDocumentLine {
  id: string;
  line_number: number;
  line_role: InventoryLineRole;
  item_id: string;
  item_sku: string;
  item_name: string;
  source_godown_id: string | null;
  destination_godown_id: string | null;
  batch_id: string | null;
  batch_number: string | null;
  mfg_date: string | null;
  expiry_date: string | null;
  serial_numbers: string[];
  txn_quantity: string;
  txn_unit_id: string;
  txn_unit_symbol: string;
  conversion_factor: string;
  base_quantity: string;
  unit_cost: string;
  total_cost: string;
  physical_counted_qty: string | null;
  book_qty_snapshot: string | null;
  variance_qty: string | null;
  adjustment_reason: string | null;
}

export interface InventoryDocumentSummary {
  id: string;
  company_id: string;
  financial_year_id: string;
  branch_id: string | null;
  document_type: InventoryDocumentType;
  document_number: string | null;
  status: string;
  document_date: string;
  reference_number: string | null;
  bom_id: string | null;
  production_batches: string | null;
  additional_manufacturing_cost: string;
  voucher_id: string | null;
  reversed_document_id: string | null;
  notes: string | null;
  total_in_value: string;
  total_out_value: string;
  lines: InventoryDocumentLine[];
  created_at: string;
}

export interface StockBalanceSummaryRow {
  item_id: string;
  sku: string;
  item_name: string;
  base_unit_symbol: string;
  valuation_method: ValuationMethod;
  godown_id: string;
  godown_code: string;
  godown_name: string;
  batch_id: string | null;
  batch_number: string | null;
  expiry_date: string | null;
  qty_on_hand: string;
  avg_unit_cost: string;
  stock_value: string;
  reorder_level: string;
  below_reorder: boolean;
}

export interface StockMovementRow {
  id: string;
  movement_date: string;
  source_type: string;
  source_id: string;
  source_number: string;
  movement_type: string;
  direction: "IN" | "OUT";
  item_id: string;
  sku: string;
  item_name: string;
  godown_id: string;
  godown_name: string;
  batch_number: string | null;
  serial_numbers: string[];
  txn_quantity: string;
  txn_unit_symbol: string;
  conversion_factor: string;
  base_quantity: string;
  unit_cost: string;
  total_cost: string;
  running_qty_after: string;
  running_value_after: string;
  warning_flags: string | null;
  voucher_id: string | null;
}

export interface InventoryAgeingRow {
  item_id: string;
  sku: string;
  item_name: string;
  godown_name: string;
  base_unit_symbol: string;
  qty_0_30: string;
  val_0_30: string;
  qty_31_60: string;
  val_31_60: string;
  qty_61_90: string;
  val_61_90: string;
  qty_90_plus: string;
  val_90_plus: string;
  total_qty: string;
  total_value: string;
}

export interface StockSerialRow {
  id: string;
  item_id: string;
  sku: string;
  item_name: string;
  serial_number: string;
  batch_number: string | null;
  godown_id: string | null;
  godown_name: string | null;
  status: string;
  unit_cost: string;
}

export interface InventoryGlReconciliationResponse {
  company_id: string;
  gl_mode: InventoryGlMode;
  stock_subledger_value: string;
  inventory_asset_gl_balance: string;
  difference: string;
  reconciled: boolean;
  tracked_asset_ledger_ids: string[];
}

export type BankAccountType = "CURRENT" | "SAVINGS" | "OD_CC" | "ESCROW";
export type PaymentMode =
  | "CHEQUE"
  | "NEFT"
  | "RTGS"
  | "IMPS"
  | "UPI"
  | "ACH"
  | "CARD"
  | "CASH"
  | "BANK_CHARGES"
  | "INTEREST"
  | "OTHER";
export type ChequeLeafStatus =
  | "AVAILABLE"
  | "ISSUED"
  | "CLEARED"
  | "BOUNCED"
  | "CANCELLED"
  | "VOID";
export type StatementFileFormat = "CSV" | "TSV" | "XLSX";
export type StatementDirection = "CR" | "DR";
export type StatementMatchStatus =
  | "UNMATCHED"
  | "PARTIALLY_MATCHED"
  | "MATCHED"
  | "EXCEPTION"
  | "DUPLICATE_SKIPPED";

export interface BankImportMapping {
  id: string;
  company_id: string;
  mapping_name: string;
  file_format: StatementFileFormat;
  header_row_index: number;
  date_column: string;
  date_format: string;
  description_column: string;
  reference_column: string | null;
  debit_column: string | null;
  credit_column: string | null;
  amount_column: string | null;
  dr_cr_column: string | null;
  balance_column: string | null;
  value_date_column: string | null;
  is_active: boolean;
}

export interface BankAccountSummary {
  id: string;
  company_id: string;
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  account_name: string;
  bank_name: string;
  branch_name: string | null;
  account_type: BankAccountType;
  account_number_masked: string;
  ifsc_code: string | null;
  swift_code: string | null;
  currency_code: string;
  overdraft_limit: string;
  default_import_mapping_id: string | null;
  book_balance: string;
  is_active: boolean;
}

export interface ChequeBookSummary {
  id: string;
  bank_account_id: string;
  book_name: string;
  series_prefix: string;
  start_number: number;
  end_number: number;
  next_number: number;
  padding: number;
  available_count: number;
  issued_count: number;
  cleared_count: number;
  is_active: boolean;
}

export interface ChequeLeafRow {
  id: string;
  cheque_book_id: string;
  bank_account_id: string;
  cheque_number: string;
  status: ChequeLeafStatus;
  voucher_id: string | null;
  payee_name: string | null;
  issue_date: string | null;
  amount: string | null;
  clearing_date: string | null;
  remarks: string | null;
}

export interface BankBookTransactionRow {
  journal_entry_id: string;
  voucher_id: string;
  voucher_number: string | null;
  voucher_type: string;
  posting_date: string;
  direction: "DEBIT" | "CREDIT";
  amount: string;
  reconciled_amount: string;
  remaining_amount: string;
  payment_mode: string | null;
  instrument_number: string | null;
  utr_reference: string | null;
  counterparty_name: string | null;
  narration: string | null;
}

export interface BankStatementLineRow {
  id: string;
  import_id: string;
  bank_account_id: string;
  row_number: number;
  txn_date: string;
  value_date: string | null;
  direction: StatementDirection;
  amount: string;
  balance_after: string | null;
  description: string;
  reference_number: string | null;
  is_duplicate: boolean;
  reconciled_amount: string;
  remaining_amount: string;
  match_status: StatementMatchStatus;
  exception_reason: string | null;
  variance_amount: string;
  reconciled_at: string | null;
}

export interface BankStatementImportSummary {
  id: string;
  bank_account_id: string;
  mapping_id: string | null;
  file_name: string;
  file_format: StatementFileFormat;
  total_rows: number;
  imported_rows: number;
  duplicate_rows: number;
  statement_closing_balance: string | null;
  created_at: string;
  lines: BankStatementLineRow[];
}

export interface MatchCandidateSuggestion {
  journal_entry_id: string;
  voucher_id: string;
  voucher_number: string | null;
  voucher_type: string;
  posting_date: string;
  amount: string;
  remaining_amount: string;
  payment_mode: string | null;
  instrument_number: string | null;
  utr_reference: string | null;
  narration: string | null;
  confidence_score: number;
  match_reasons: string[];
}

export interface BankReconciliationStatementResponse {
  bank_account_id: string;
  account_name: string;
  account_number_masked: string;
  as_of_date: string;
  book_balance_as_of_date: string;
  unpresented_cheques_and_payments: BankBookTransactionRow[];
  unpresented_payments_total: string;
  deposits_in_transit: BankBookTransactionRow[];
  deposits_in_transit_total: string;
  reconciled_book_balance: string;
  unmatched_statement_credits: BankStatementLineRow[];
  unmatched_statement_credits_total: string;
  unmatched_statement_debits: BankStatementLineRow[];
  unmatched_statement_debits_total: string;
  exception_lines_count: number;
  latest_statement_balance: string | null;
  reconciliation_difference: string | null;
  is_reconciled: boolean;
}

export interface LiquidityAccountRow {
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  ledger_type: string;
  opening_balance: string;
  inflows: string;
  outflows: string;
  closing_book_balance: string;
  uncleared_deposits: string;
  uncleared_payments: string;
  estimated_available_bank_balance: string;
}

export interface CashFlowAnalysisResponse {
  company_id: string;
  from_date: string;
  to_date: string;
  total_opening_liquidity: string;
  total_inflows: string;
  total_outflows: string;
  net_cash_flow: string;
  total_closing_book_liquidity: string;
  accounts: LiquidityAccountRow[];
  by_payment_mode: Record<string, string>;
}

export type TdsTaxType = "TDS" | "TCS";
export type TdsDeductorCategory =
  | "COMPANY"
  | "PARTNERSHIP_FIRM"
  | "INDIVIDUAL_HUF"
  | "GOVERNMENT"
  | "LOCAL_AUTHORITY"
  | "AOP_BOI"
  | "TRUST";
export type TdsPartyRole = "DEDUCTEE" | "COLLECTEE" | "BOTH";
export type TdsDeducteeType =
  | "COMPANY"
  | "INDIVIDUAL_HUF"
  | "PARTNERSHIP_LLP"
  | "GOVT_BODY"
  | "NON_RESIDENT"
  | "OTHER";
export type TdsRuleDeducteeType = TdsDeducteeType | "ALL";
export type TdsPanStatus =
  | "VALID_FORMAT"
  | "NO_PAN_OR_INVALID"
  | "INOPERATIVE_PAN"
  | "USER_VERIFIED";
export type TdsReturnForm = "26Q" | "27Q" | "27EQ" | "24Q" | "OTHER";
export type TdsThresholdMode =
  | "NONE"
  | "SINGLE_OR_CUMULATIVE_WHOLE"
  | "CUMULATIVE_EXCESS_ONLY";
export type TdsPostingMode =
  | "DEDUCT_WITH_EXPENSE"
  | "RECLASSIFY_FROM_PARTY"
  | "WITHHOLDING_ONLY";
export type TdsQuarter = "Q1" | "Q2" | "Q3" | "Q4";

export interface TdsCompanySettings {
  id: string;
  company_id: string;
  tan: string | null;
  pan: string | null;
  deductor_category: TdsDeductorCategory;
  responsible_person_name: string | null;
  responsible_person_designation: string | null;
  responsible_person_pan: string | null;
  responsible_person_email: string | null;
  responsible_person_phone: string | null;
  state_code: string | null;
  default_tds_payable_ledger_id: string | null;
  default_tcs_payable_ledger_id: string | null;
  default_interest_late_fee_ledger_id: string | null;
  verification_status: string;
  verified_by_note: string | null;
}

export interface TdsParty {
  id: string;
  company_id: string;
  ledger_id: string;
  ledger_code: string;
  ledger_name: string;
  party_role: TdsPartyRole;
  code: string;
  legal_name: string;
  deductee_type: TdsDeducteeType;
  residential_status: string;
  pan: string | null;
  pan_status: TdsPanStatus;
  pan_aadhaar_linked: boolean | null;
  lower_deduction_cert_no: string | null;
  lower_deduction_rate: string | null;
  lower_cert_valid_from: string | null;
  lower_cert_valid_to: string | null;
  lower_cert_limit: string | null;
  is_active: boolean;
}

export interface TdsSectionRule {
  id: string;
  company_id: string;
  tax_type: TdsTaxType;
  section_code: string;
  version: number;
  return_form_type: TdsReturnForm;
  deductee_type: TdsRuleDeducteeType;
  nature_of_payment: string;
  base_rate_percent: string;
  surcharge_percent: string;
  health_education_cess_percent: string;
  higher_rate_no_pan_percent: string | null;
  single_txn_threshold: string;
  cumulative_fy_threshold: string;
  threshold_mode: TdsThresholdMode;
  effective_from: string;
  effective_to: string | null;
  liability_ledger_id: string | null;
  official_reference: string | null;
  verification_status: string;
  is_active: boolean;
}

export interface TdsCalculationPreview {
  tax_type: TdsTaxType;
  section_code: string;
  rule_version: number;
  verification_status: string;
  official_reference: string | null;
  quarter: TdsQuarter;
  gross_amount: string;
  ytd_prior_gross: string;
  taxable_base_amount: string;
  applied_rate_percent: string;
  base_tax_amount: string;
  surcharge_amount: string;
  cess_amount: string;
  total_tax: string;
  net_party_amount: string;
  applied_exception_type: string;
  exception_notes: string | null;
  warnings: string[];
}

export interface TdsTransactionSummary {
  id: string;
  company_id: string;
  financial_year_id: string;
  deduction_number: string;
  tax_type: TdsTaxType;
  section_rule_id: string;
  section_code: string;
  return_form_type: TdsReturnForm;
  party_id: string;
  party_code: string;
  party_name: string;
  party_pan: string | null;
  txn_date: string;
  quarter: TdsQuarter;
  gross_amount: string;
  ytd_prior_gross: string;
  taxable_base_amount: string;
  applied_rate_percent: string;
  base_tax_amount: string;
  surcharge_amount: string;
  cess_amount: string;
  total_tax: string;
  net_party_amount: string;
  deposited_amount: string;
  posting_mode: TdsPostingMode;
  voucher_id: string | null;
  source_gst_invoice_id: string | null;
  applied_exception_type: string;
  exception_notes: string | null;
  status: string;
  reference_number: string | null;
  created_at: string;
}

export interface TdsChallanSummary {
  id: string;
  company_id: string;
  financial_year_id: string;
  challan_number: string;
  tax_type: TdsTaxType;
  section_code: string;
  quarter: TdsQuarter;
  bsr_code: string;
  challan_serial_no: string;
  deposit_date: string;
  minor_head_code: string;
  tax_amount: string;
  interest_amount: string;
  late_fee_amount: string;
  penalty_amount: string;
  total_amount: string;
  status: string;
  voucher_id: string | null;
  allocations: Array<{
    tds_transaction_id: string;
    deduction_number: string;
    party_name: string;
    allocated_amount: string;
  }>;
}

export interface TdsReturnSummaryResponse {
  company_id: string;
  financial_year_id: string;
  quarter: TdsQuarter;
  form_type: TdsReturnForm;
  deductor_tan: string | null;
  deductor_pan: string | null;
  responsible_person_name: string | null;
  total_gross_amount: string;
  total_tax_deducted: string;
  total_tax_deposited: string;
  pending_deposit_amount: string;
  gl_liability_balance: string;
  gl_reconciled: boolean;
  gl_difference: string;
  deductee_rows: Array<Record<string, unknown>>;
  challan_rows: Array<Record<string, unknown>>;
  exceptions: Array<{
    deduction_number: string;
    exception_code: string;
    detail: string;
  }>;
  compliance_notice: string;
}

// ------------------------------------------------------------------
// Cost Accounting, Allocations, Budgets & Profitability
// ------------------------------------------------------------------
export type CostCentreType = "DEPARTMENT" | "PROJECT" | "JOB" | "PRODUCT_LINE" | "BRANCH";
export type CostProjectStatus = "PLANNED" | "ACTIVE" | "ON_HOLD" | "COMPLETED" | "CANCELLED";
export type AllocationBasis = "PERCENTAGE" | "FIXED_WEIGHT";
export type BudgetType = "EXPENSE" | "REVENUE" | "CAPITAL";
export type BudgetStatus = "DRAFT" | "APPROVED" | "ARCHIVED";

export interface CostCentreProfile {
  id: string;
  company_id: string;
  cost_centre_id: string;
  cost_centre_code: string;
  cost_centre_name: string;
  category_name: string;
  branch_id: string | null;
  centre_type: CostCentreType;
  project_status: CostProjectStatus;
  start_date: string | null;
  end_date: string | null;
  estimated_revenue: string;
  estimated_cost: string;
  manager_name: string | null;
  notes: string | null;
}

export interface CostAllocationTarget {
  id: string;
  target_cost_centre_id: string;
  target_cost_centre_code: string;
  target_cost_centre_name: string;
  target_ledger_id: string | null;
  weight_or_percent: string;
}

export interface CostAllocationRule {
  id: string;
  company_id: string;
  code: string;
  name: string;
  source_cost_centre_id: string | null;
  source_ledger_id: string | null;
  allocation_basis: AllocationBasis;
  effective_from: string;
  effective_to: string | null;
  description: string | null;
  is_active: boolean;
  targets: CostAllocationTarget[];
}

export interface CostAllocationBatch {
  id: string;
  company_id: string;
  financial_year_id: string;
  rule_id: string;
  rule_code: string;
  batch_number: string;
  period_from: string;
  period_to: string;
  posting_date: string;
  source_ledger_id: string;
  source_cost_centre_id: string | null;
  total_pool_amount: string;
  status: string;
  voucher_id: string | null;
  reversal_voucher_id: string | null;
  notes: string | null;
  posted_at: string;
  lines: Array<{
    id: string;
    target_cost_centre_id: string;
    target_cost_centre_code: string;
    target_cost_centre_name: string;
    target_ledger_id: string;
    share_percent: string;
    allocated_amount: string;
  }>;
}

export interface CostBudget {
  id: string;
  company_id: string;
  financial_year_id: string;
  cost_centre_id: string;
  cost_centre_code: string;
  cost_centre_name: string;
  budget_code: string;
  name: string;
  version: number;
  status: BudgetStatus;
  total_budget_amount: string;
  notes: string | null;
  approved_at: string | null;
  lines: Array<{
    id: string;
    ledger_id: string;
    ledger_code: string;
    ledger_name: string;
    budget_type: BudgetType;
    period_month: number;
    budgeted_amount: string;
    notes: string | null;
  }>;
}

export interface ProjectProfitabilityResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  currency_code: string;
  rows: Array<{
    cost_centre_id: string;
    cost_centre_code: string;
    cost_centre_name: string;
    category_name: string;
    centre_type: string;
    project_status: string;
    estimated_revenue: string;
    estimated_cost: string;
    gl_revenue: string;
    gl_direct_expense: string;
    allocated_overhead: string;
    total_cost: string;
    net_profit: string;
    margin_percent: string;
    entry_count: number;
  }>;
  total_revenue: string;
  total_cost: string;
  total_net_profit: string;
}

export interface BudgetVarianceResponse {
  company_id: string;
  financial_year_id: string;
  currency_code: string;
  rows: Array<{
    budget_id: string;
    budget_code: string;
    cost_centre_id: string;
    cost_centre_code: string;
    cost_centre_name: string;
    ledger_id: string;
    ledger_code: string;
    ledger_name: string;
    budget_type: BudgetType;
    period_month: number;
    budgeted_amount: string;
    actual_amount: string;
    variance_amount: string;
    utilization_percent: string;
    over_budget: boolean;
  }>;
  total_budgeted: string;
  total_actual: string;
  total_variance: string;
}

export interface CostAnalysisResponse {
  company_id: string;
  financial_year_id: string;
  from_date: string;
  to_date: string;
  currency_code: string;
  total_gl_expense: string;
  allocated_gl_expense: string;
  unallocated_gl_expense: string;
  categories: Array<{
    category_id: string;
    category_code: string;
    category_name: string;
    centre_count: number;
    total_debit: string;
    total_credit: string;
    net_expense: string;
    share_percent: string;
  }>;
}

// ------------------------------------------------------------------
// Manufacturing Execution, Production Orders, WIP & Job Costing
// ------------------------------------------------------------------
export type ProdOrderStatus = "DRAFT" | "RELEASED" | "IN_PROGRESS" | "COMPLETED" | "CLOSED" | "CANCELLED";
export type ProdCostType = "DIRECT_LABOUR" | "FACTORY_OVERHEAD" | "MACHINE_HOURS" | "SUBCONTRACTING";

export interface ManufacturingSettings {
  id: string;
  company_id: string;
  default_wip_ledger_id: string | null;
  default_labour_absorbed_ledger_id: string | null;
  default_overhead_absorbed_ledger_id: string | null;
  default_scrap_recovery_ledger_id: string | null;
  default_wastage_loss_ledger_id: string | null;
  default_variance_ledger_id: string | null;
  default_raw_godown_id: string | null;
  default_fg_godown_id: string | null;
  default_scrap_godown_id: string | null;
}

export interface ProductionOrderSummary {
  id: string;
  company_id: string;
  financial_year_id: string;
  branch_id: string | null;
  cost_centre_id: string | null;
  order_number: string;
  order_date: string;
  target_completion_date: string | null;
  bom_id: string | null;
  finished_item_id: string;
  finished_item_sku: string;
  finished_item_name: string;
  output_unit_id: string;
  output_unit_code: string;
  source_godown_id: string | null;
  finished_godown_id: string | null;
  scrap_godown_id: string | null;
  wip_ledger_id: string;
  planned_quantity: string;
  produced_quantity: string;
  scrap_quantity: string;
  wastage_quantity: string;
  status: ProdOrderStatus;
  total_material_issued_cost: string;
  total_labour_cost: string;
  total_overhead_cost: string;
  total_scrap_credit: string;
  total_wastage_cost: string;
  total_finished_cost: string;
  total_variance_closed: string;
  unit_finished_cost: string;
  wip_balance: string;
  close_voucher_id: string | null;
  notes: string | null;
  components: Array<{
    id: string;
    line_number: number;
    component_item_id: string;
    component_sku: string;
    component_name: string;
    unit_id: string;
    unit_code: string;
    planned_qty: string;
    scrap_allowance_percent: string;
    issued_qty: string;
    issued_cost: string;
    default_godown_id: string | null;
  }>;
  material_issues: Array<{
    id: string;
    issue_number: string;
    issue_date: string;
    total_cost: string;
    voucher_id: string | null;
    notes: string | null;
    lines: Array<{
      id: string;
      item_id: string;
      item_sku: string;
      item_name: string;
      godown_id: string;
      batch_number: string | null;
      txn_quantity: string;
      base_quantity: string;
      unit_cost: string;
      total_cost: string;
      stock_movement_id: string | null;
    }>;
  }>;
  cost_entries: Array<{
    id: string;
    cost_date: string;
    cost_type: ProdCostType;
    description: string;
    hours_or_units: string;
    rate_per_unit: string;
    amount: string;
    offset_ledger_id: string;
    voucher_id: string | null;
  }>;
  completions: Array<{
    id: string;
    completion_number: string;
    completion_date: string;
    finished_godown_id: string;
    batch_number: string | null;
    finished_qty: string;
    finished_unit_cost: string;
    finished_total_cost: string;
    scrap_qty: string;
    scrap_value: string;
    wastage_qty: string;
    wastage_cost: string;
    wastage_reason: string | null;
    fg_movement_id: string | null;
    scrap_movement_id: string | null;
    voucher_id: string | null;
  }>;
}

export interface WipJobCostingReportResponse {
  company_id: string;
  currency_code: string;
  orders: Array<{
    order_id: string;
    order_number: string;
    order_date: string;
    status: ProdOrderStatus;
    finished_item_sku: string;
    finished_item_name: string;
    cost_centre_id: string | null;
    cost_centre_code: string | null;
    planned_quantity: string;
    produced_quantity: string;
    material_cost: string;
    labour_cost: string;
    overhead_cost: string;
    scrap_credit: string;
    wastage_cost: string;
    finished_cost: string;
    unit_finished_cost: string;
    wip_balance: string;
    planned_vs_issued_qty_variance: string;
  }>;
  total_wip_subledger: string;
  gl_wip_closing_balance: string;
  gl_difference: string;
  reconciled: boolean;
}

// ------------------------------------------------------------------
// Payroll, Attendance, Leave, Statutory Rules & Payslips
// ------------------------------------------------------------------
export type EmploymentStatus = "ACTIVE" | "ON_LEAVE" | "SUSPENDED" | "EXITED";
export type PayComponentType = "EARNING" | "DEDUCTION" | "EMPLOYER_CONTRIBUTION";
export type PayCalculationBasis = "FIXED" | "PERCENT_OF_BASIC" | "ATTENDANCE_PRORATED";
export type PayrollStatutoryType = "EPF" | "ESI" | "PT" | "LWF" | "TDS_SALARY" | "CUSTOM_STATUTORY";
export type LeaveStatus = "PENDING" | "APPROVED" | "REJECTED";
export type AttendanceStatus = "PRESENT" | "ABSENT" | "HALF_DAY" | "PAID_LEAVE" | "UNPAID_LEAVE" | "HOLIDAY" | "WEEK_OFF";
export type PayrollRunStatus = "CALCULATED" | "APPROVED" | "POSTED" | "REVERSED";

export interface PayrollCompanySettings {
  id: string;
  company_id: string;
  pf_establishment_code: string | null;
  esi_employer_code: string | null;
  pt_registration_number: string | null;
  lwf_registration_number: string | null;
  salary_expense_ledger_id: string | null;
  employer_statutory_expense_ledger_id: string | null;
  salary_payable_ledger_id: string | null;
  pf_payable_ledger_id: string | null;
  esi_payable_ledger_id: string | null;
  pt_payable_ledger_id: string | null;
  tds_salary_payable_ledger_id: string | null;
  other_deduction_payable_ledger_id: string | null;
  default_payment_bank_ledger_id: string | null;
  verification_status: "UNVERIFIED_USER_CONFIGURED" | "USER_VERIFIED";
  verified_by_note: string | null;
  compliance_notice: string;
}

export interface PayrollDepartment {
  id: string;
  company_id: string;
  code: string;
  name: string;
  cost_centre_id: string | null;
  cost_centre_code: string | null;
  branch_id: string | null;
  is_active: boolean;
}

export interface EmployeeSummary {
  id: string;
  company_id: string;
  employee_code: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  designation: string | null;
  department_id: string | null;
  department_name: string | null;
  cost_centre_id: string | null;
  branch_id: string | null;
  date_of_joining: string;
  date_of_exit: string | null;
  employment_status: EmploymentStatus;
  pan: string | null;
  uan: string | null;
  pf_member_id: string | null;
  esi_ip_number: string | null;
  state_code: string | null;
  tax_regime_label: string;
  pf_applicable: boolean;
  esi_applicable: boolean;
  pt_applicable: boolean;
  tds_applicable: boolean;
  bank_name: string | null;
  bank_ifsc: string | null;
  bank_account_masked: string | null;
}

export interface PayComponent {
  id: string;
  company_id: string;
  code: string;
  name: string;
  component_type: PayComponentType;
  calculation_basis: PayCalculationBasis;
  is_basic: boolean;
  is_pf_wage: boolean;
  is_esi_wage: boolean;
  is_taxable: boolean;
  default_rate_or_amount: string;
  ledger_id: string | null;
  is_active: boolean;
}

export interface PayrollStatutorySlab {
  min_amount: string;
  max_amount: string | null;
  rate_percent: string;
  fixed_amount: string;
}

export interface PayrollStatutoryRule {
  id: string;
  company_id: string;
  rule_code: string;
  name: string;
  statutory_type: PayrollStatutoryType;
  version: number;
  state_code: string | null;
  effective_from: string;
  effective_to: string | null;
  employee_rate_percent: string;
  employer_rate_percent: string;
  wage_ceiling: string | null;
  min_gross_threshold: string | null;
  max_gross_threshold: string | null;
  fixed_employee_amount: string;
  fixed_employer_amount: string;
  slabs: PayrollStatutorySlab[];
  liability_ledger_id: string | null;
  verification_status: "UNVERIFIED_USER_CONFIGURED" | "USER_VERIFIED";
  official_reference: string | null;
  is_active: boolean;
  compliance_notice: string;
}

export interface SalaryStructure {
  id: string;
  company_id: string;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
  lines: Array<{
    id: string;
    line_number: number;
    component_id: string;
    component_code: string;
    component_name: string;
    component_type: PayComponentType;
    calculation_basis: PayCalculationBasis;
    amount_or_percent: string;
  }>;
}

export interface EmployeeSalaryAssignment {
  id: string;
  employee_id: string;
  employee_code: string;
  employee_name: string;
  structure_id: string;
  structure_code: string;
  effective_from: string;
  monthly_base_amount: string;
}

export interface LeaveType {
  id: string;
  company_id: string;
  code: string;
  name: string;
  is_paid: boolean;
  annual_quota_days: string;
  is_active: boolean;
}

export interface LeaveRequestSummary {
  id: string;
  employee_id: string;
  employee_code: string;
  employee_name: string;
  leave_type_id: string;
  leave_type_code: string;
  leave_type_name: string;
  is_paid: boolean;
  from_date: string;
  to_date: string;
  days_count: string;
  reason: string | null;
  status: LeaveStatus;
}

export interface AttendanceEntry {
  id: string;
  employee_id: string;
  employee_code: string;
  employee_name: string;
  attendance_date: string;
  status: AttendanceStatus;
  overtime_hours: string;
  notes: string | null;
}

export interface PayrollRunLine {
  id: string;
  payroll_run_id: string;
  employee_id: string;
  employee_code: string;
  employee_name: string;
  department_name: string | null;
  cost_centre_id: string | null;
  payslip_number: string;
  calendar_days: string;
  payable_days: string;
  lop_days: string;
  overtime_hours: string;
  gross_earnings: string;
  pf_employee: string;
  pf_employer: string;
  esi_employee: string;
  esi_employer: string;
  pt_amount: string;
  tds_amount: string;
  other_deductions: string;
  total_deductions: string;
  net_pay: string;
  total_employer_contributions: string;
  components: Array<{
    component_code: string;
    component_name: string;
    component_type: PayComponentType;
    amount: string;
  }>;
}

export interface PayrollRunSummary {
  id: string;
  company_id: string;
  financial_year_id: string;
  run_number: string;
  pay_period_start: string;
  pay_period_end: string;
  posting_date: string;
  status: PayrollRunStatus;
  total_gross_earnings: string;
  total_employee_deductions: string;
  total_net_pay: string;
  total_employer_contributions: string;
  voucher_id: string | null;
  reversal_voucher_id: string | null;
  notes: string | null;
  compliance_notice: string;
  warnings: string[];
  lines: PayrollRunLine[];
  liabilities: Array<{
    id: string;
    payroll_run_id: string;
    liability_type: string;
    ledger_id: string;
    ledger_code: string;
    ledger_name: string;
    assessed_amount: string;
    paid_amount: string;
    balance_due: string;
    status: string;
    due_date: string | null;
  }>;
}

export interface PayrollReconciliationResponse {
  company_id: string;
  currency_code: string;
  rows: Array<{
    liability_type: string;
    ledger_id: string;
    ledger_code: string;
    ledger_name: string;
    subledger_due: string;
    gl_credit_balance: string;
    gl_difference: string;
  }>;
  total_subledger_due: string;
  total_gl_balance: string;
  total_difference: string;
  reconciled: boolean;
}

export interface AuditChainVerificationReport {
  organization_id: string;
  valid: boolean;
  total_events: number;
  verified_events: number;
  latest_sequence_no: number;
  latest_event_hash: string | null;
  first_broken_sequence_no: number | null;
  failure_reason: string | null;
}

export interface OrganizationSettings {
  organization_id: string;
  plan_tier: "starter" | "growth" | "enterprise";
  subscription_status: "trial" | "active" | "past_due" | "suspended";
  max_companies: number;
  max_users: number;
  active_companies_count: number;
  active_users_count: number;
  pending_invitations_count: number;
  require_mfa_for_admins: boolean;
  require_maker_checker_vouchers: boolean;
  maker_checker_threshold: string;
  data_retention_days: number;
  session_idle_timeout_minutes: number;
  billing_email: string | null;
  updated_at: string;
}

export interface OrganizationSettingsUpdatePayload {
  plan_tier?: "starter" | "growth" | "enterprise";
  subscription_status?: "trial" | "active" | "past_due" | "suspended";
  max_companies?: number;
  max_users?: number;
  require_mfa_for_admins?: boolean;
  require_maker_checker_vouchers?: boolean;
  maker_checker_threshold?: string;
  data_retention_days?: number;
  session_idle_timeout_minutes?: number;
  billing_email?: string | null;
}

export interface OrganizationInvitation {
  id: string;
  organization_id: string;
  email: string;
  role: OrgRole;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED";
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
  invitation_token?: string | null;
}

export interface OrganizationExportBundle {
  exported_at: string;
  organization: Record<string, unknown>;
  settings: Record<string, unknown>;
  members: Array<Record<string, unknown>>;
  companies: Array<Record<string, unknown>>;
  audit_integrity: AuditChainVerificationReport;
}

export interface RetentionCleanupResult {
  executed_at: string;
  retention_days: number;
  expired_sessions_purged: number;
  expired_invitations_marked: number;
  accounting_and_audit_records_preserved: boolean;
}

export interface UserActivityEvent {
  id: string;
  organization_id: string;
  company_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  ip_address: string | null;
  request_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ExecutiveKpiMetric {
  key: string;
  label: string;
  value: string;
  previous_value?: string | null;
  change_pct?: string | null;
  unit: "CURRENCY" | "PERCENT" | "RATIO" | "COUNT";
}

export interface ExecutiveMonthlyPoint {
  month: string;
  label: string;
  revenue: string;
  expenses: string;
  gross_profit: string;
  net_profit: string;
  cash_inflow: string;
  cash_outflow: string;
  cash_balance: string;
  working_capital: string;
}

export interface ExecutiveBreakdownItem {
  id?: string | null;
  name: string;
  code?: string | null;
  amount: string;
  secondary_amount?: string | null;
  share_pct?: string | null;
}

export interface ExecutiveAgeingBucket {
  bucket: string;
  receivables: string;
  payables: string;
}

export interface ExecutiveRatios {
  current_ratio: string | null;
  quick_ratio: string | null;
  debt_to_equity: string | null;
  gross_margin_pct: string | null;
  net_margin_pct: string | null;
  working_capital: string;
}

export interface ExecutiveWarning {
  severity: "info" | "warning" | "critical";
  code: string;
  title: string;
  detail: string;
  href: string;
}

export interface ExecutiveRecentVoucher {
  id: string;
  voucher_type: VoucherType;
  voucher_number: string | null;
  status: VoucherStatus;
  voucher_date: string;
  total_debit: string;
  narration: string | null;
}

export interface ExecutiveOperationalSummary {
  today_vouchers_count: number;
  pending_approvals_count: number;
  unposted_vouchers_count: number;
  unreconciled_bank_lines_count: number;
  unclassified_bank_lines_count: number;
  suspense_debit: string;
  suspense_credit: string;
  suspense_balance: string;
  suspense_items_count: number;
  overdue_receivables_count: number;
  overdue_payables_count: number;
  gst_exceptions_count: number;
  fy_status: FinancialYearStatus;
  recent_vouchers: ExecutiveRecentVoucher[];
}

export interface ExecutiveSummaryResponse {
  company_id: string;
  financial_year_id: string;
  financial_year_label: string;
  comparative_fy_label: string | null;
  as_of_date: string;
  currency_code: string;
  kpis: ExecutiveKpiMetric[];
  monthly_series: ExecutiveMonthlyPoint[];
  revenue_composition: ExecutiveBreakdownItem[];
  expense_composition: ExecutiveBreakdownItem[];
  ageing_comparison: ExecutiveAgeingBucket[];
  customer_concentration: ExecutiveBreakdownItem[];
  supplier_concentration: ExecutiveBreakdownItem[];
  budget_vs_actual: ExecutiveBreakdownItem[];
  ratios: ExecutiveRatios;
  operational: ExecutiveOperationalSummary;
  warnings: ExecutiveWarning[];
}

export interface SuspenseItem {
  id: string;
  source_type: "GL_ENTRY" | "BANK_STATEMENT_LINE";
  txn_date: string;
  reference: string | null;
  description: string;
  ledger_id?: string | null;
  ledger_name?: string | null;
  debit_amount: string;
  credit_amount: string;
  age_days: number;
  status: string;
  suggested_action: string;
}

export interface SuspenseWorkbenchResponse {
  company_id: string;
  financial_year_id: string;
  currency_code: string;
  total_debit: string;
  total_credit: string;
  net_balance: string;
  unresolved_count: number;
  ageing_buckets: ExecutiveBreakdownItem[];
  movement_series: ExecutiveBreakdownItem[];
  items: SuspenseItem[];
}
