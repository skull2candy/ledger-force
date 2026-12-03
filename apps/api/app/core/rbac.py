"""Role-Based Access Control (RBAC) permission definitions and resolution."""

from enum import StrEnum


class OrgRole(StrEnum):
    """Organization-level membership roles."""

    ORG_OWNER = "org_owner"
    ORG_ADMIN = "org_admin"
    ORG_MEMBER = "org_member"


class CompanyRole(StrEnum):
    """Company-level membership roles."""

    COMPANY_ADMIN = "company_admin"
    ACCOUNTANT = "accountant"
    AUDITOR = "auditor"
    VIEWER = "viewer"


ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "org:read",
        "org:manage",
        "org:members:manage",
        "org:governance",
        "company:create",
        "company:read",
        "company:manage",
        "company:switch",
        "fy:create",
        "fy:read",
        "fy:close",
        "fy:reopen",
        "audit:read",
        "ledger:read",
        "ledger:write",
        "voucher:read",
        "voucher:approve",
        "voucher:post",
        "voucher:reverse",
        "tax:configure",
        "inventory:read",
        "inventory:write",
        "inventory:post",
        "inventory:adjust",
        "banking:read",
        "banking:write",
        "banking:reconcile",
        "banking:authorize_post",
        "banking:view_sensitive",
        "tds:read",
        "tds:write",
        "tds:post",
        "tds:reconcile",
        "payroll:read",
        "payroll:write",
        "payroll:approve",
        "payroll:post",
        "payroll:pay",
        "costing:read",
        "costing:write",
        "costing:approve",
        "manufacturing:read",
        "manufacturing:write",
        "manufacturing:post",
    }
)

ORG_ROLE_PERMISSIONS: dict[OrgRole, frozenset[str]] = {
    OrgRole.ORG_OWNER: ALL_PERMISSIONS,
    OrgRole.ORG_ADMIN: frozenset(
        {
            "org:read",
            "org:manage",
            "org:members:manage",
            "company:create",
            "company:read",
            "company:manage",
            "company:switch",
            "fy:create",
            "fy:read",
            "fy:close",
            "audit:read",
            "ledger:read",
            "ledger:write",
            "voucher:read",
            "voucher:approve",
            "voucher:post",
            "voucher:reverse",
            "tax:configure",
            "inventory:read",
            "inventory:write",
            "inventory:post",
            "inventory:adjust",
            "banking:read",
            "banking:write",
            "banking:reconcile",
            "banking:authorize_post",
            "banking:view_sensitive",
            "tds:read",
            "tds:write",
            "tds:post",
            "tds:reconcile",
            "payroll:read",
            "payroll:write",
            "payroll:approve",
            "payroll:post",
            "payroll:pay",
            "costing:read",
            "costing:write",
            "costing:approve",
            "manufacturing:read",
            "manufacturing:write",
            "manufacturing:post",
        }
    ),
    OrgRole.ORG_MEMBER: frozenset({"org:read", "company:switch"}),
}

COMPANY_ROLE_PERMISSIONS: dict[CompanyRole, frozenset[str]] = {
    CompanyRole.COMPANY_ADMIN: frozenset(
        {
            "company:read",
            "company:manage",
            "company:switch",
            "fy:create",
            "fy:read",
            "fy:close",
            "audit:read",
            "ledger:read",
            "ledger:write",
            "voucher:read",
            "voucher:approve",
            "voucher:post",
            "voucher:reverse",
            "tax:configure",
            "inventory:read",
            "inventory:write",
            "inventory:post",
            "inventory:adjust",
            "banking:read",
            "banking:write",
            "banking:reconcile",
            "banking:authorize_post",
            "banking:view_sensitive",
            "tds:read",
            "tds:write",
            "tds:post",
            "tds:reconcile",
            "payroll:read",
            "payroll:write",
            "payroll:approve",
            "payroll:post",
            "payroll:pay",
            "costing:read",
            "costing:write",
            "costing:approve",
            "manufacturing:read",
            "manufacturing:write",
            "manufacturing:post",
        }
    ),
    CompanyRole.ACCOUNTANT: frozenset(
        {
            "company:read",
            "company:switch",
            "fy:read",
            "ledger:read",
            "ledger:write",
            "voucher:read",
            "voucher:approve",
            "voucher:post",
            "voucher:reverse",
            "inventory:read",
            "inventory:write",
            "inventory:post",
            "inventory:adjust",
            "banking:read",
            "banking:write",
            "banking:reconcile",
            "tds:read",
            "tds:write",
            "tds:post",
            "tds:reconcile",
            "payroll:read",
            "payroll:write",
            "payroll:approve",
            "payroll:post",
            "payroll:pay",
            "costing:read",
            "costing:write",
            "costing:approve",
            "manufacturing:read",
            "manufacturing:write",
            "manufacturing:post",
        }
    ),
    CompanyRole.AUDITOR: frozenset(
        {
            "company:read",
            "company:switch",
            "fy:read",
            "audit:read",
            "ledger:read",
            "voucher:read",
            "inventory:read",
            "banking:read",
            "tds:read",
            "payroll:read",
            "costing:read",
            "manufacturing:read",
        }
    ),
    CompanyRole.VIEWER: frozenset(
        {
            "company:read",
            "company:switch",
            "fy:read",
            "ledger:read",
            "voucher:read",
            "inventory:read",
            "banking:read",
            "tds:read",
            "payroll:read",
            "costing:read",
            "manufacturing:read",
        }
    ),
}


def resolve_effective_permissions(
    org_role: OrgRole | None,
    company_role: CompanyRole | None,
) -> set[str]:
    """Compute effective permissions from organization and company roles."""
    permissions: set[str] = set()
    if org_role is not None:
        permissions.update(ORG_ROLE_PERMISSIONS.get(org_role, frozenset()))
    if company_role is not None:
        permissions.update(COMPANY_ROLE_PERMISSIONS.get(company_role, frozenset()))
    return permissions
