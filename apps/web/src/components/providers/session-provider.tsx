"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import type { Permission, SessionContext } from "@ledgerforge/shared";
import { ApiClientError, apiClient } from "@/lib/api-client";

interface SessionState {
  context: SessionContext | null;
  loading: boolean;
  error: string | null;
  refreshContext: () => Promise<void>;
  setContext: (ctx: SessionContext | null) => void;
  switchOrganization: (organizationId: string) => Promise<void>;
  switchCompany: (companyId: string) => Promise<void>;
  switchFinancialYear: (financialYearId: string) => Promise<void>;
  hasPermission: (permission: Permission) => boolean;
  logout: () => Promise<void>;
}

const SessionReactContext = React.createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [context, setContext] = React.useState<SessionContext | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const refreshContext = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const me = await apiClient.getMe();
      setContext(me);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        setContext(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load session context.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void refreshContext();
  }, [refreshContext]);

  const switchOrganization = React.useCallback(async (organizationId: string) => {
    const next = await apiClient.switchContext({
      organization_id: organizationId,
      company_id: null,
      financial_year_id: null,
    });
    setContext(next);
  }, []);

  const switchCompany = React.useCallback(async (companyId: string) => {
    const next = await apiClient.switchContext({ company_id: companyId });
    setContext(next);
  }, []);

  const switchFinancialYear = React.useCallback(
    async (financialYearId: string) => {
      if (!context?.active_company) return;
      const next = await apiClient.switchContext({
        company_id: context.active_company.id,
        financial_year_id: financialYearId,
      });
      setContext(next);
    },
    [context?.active_company]
  );

  const hasPermission = React.useCallback(
    (permission: Permission) => {
      return context?.permissions.includes(permission) ?? false;
    },
    [context?.permissions]
  );

  const logout = React.useCallback(async () => {
    try {
      await apiClient.logout();
    } finally {
      setContext(null);
      router.push("/login");
    }
  }, [router]);

  return (
    <SessionReactContext.Provider
      value={{
        context,
        loading,
        error,
        refreshContext,
        setContext,
        switchOrganization,
        switchCompany,
        switchFinancialYear,
        hasPermission,
        logout,
      }}
    >
      {children}
    </SessionReactContext.Provider>
  );
}

export function useSession(): SessionState {
  const ctx = React.useContext(SessionReactContext);
  if (!ctx) {
    throw new Error("useSession must be used within SessionProvider");
  }
  return ctx;
}
