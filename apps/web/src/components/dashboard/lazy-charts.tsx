"use client";

import dynamic from "next/dynamic";
import { ChartSkeleton } from "@/components/ui/skeleton";

export const LazyRevenueExpenseBarChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.RevenueExpenseBarChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);

export const LazyProfitTrendAreaChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.ProfitTrendAreaChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);

export const LazyCashInflowOutflowChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.CashInflowOutflowChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);

export const LazyCashAndWorkingCapitalChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.CashAndWorkingCapitalChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);

export const LazyCompositionChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.CompositionChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);

export const LazyAgeingBucketChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.AgeingBucketChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);

export const LazyBudgetVsActualChart = dynamic(
  () =>
    import("@/components/charts/financial-charts").then(
      (mod) => mod.BudgetVsActualChart
    ),
  { ssr: false, loading: () => <ChartSkeleton /> }
);
