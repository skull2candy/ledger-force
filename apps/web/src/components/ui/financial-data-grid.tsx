"use client";

import * as React from "react";
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
  type VisibilityState,
} from "@tanstack/react-table";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Columns3,
  Download,
  Search,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/state-blocks";

export interface FinancialDataGridProps<TData> {
  title?: string;
  description?: string;
  data: TData[];
  columns: ColumnDef<TData, unknown>[];
  searchPlaceholder?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyMessage?: string;
  pageSize?: number;
  exportFilename?: string;
  onRowClick?: (row: TData) => void;
  toolbarExtras?: React.ReactNode;
  toolbarActions?: React.ReactNode;
  footerSummary?: React.ReactNode;
  stickyHeader?: boolean;
}

export function FinancialDataGrid<TData>({
  title,
  description,
  data,
  columns,
  searchPlaceholder = "Filter rows...",
  emptyTitle = "No records found",
  emptyDescription = "Adjust filters or create a new record to populate this table.",
  emptyMessage,
  pageSize = 20,
  exportFilename,
  onRowClick,
  toolbarExtras,
  toolbarActions,
  footerSummary,
  stickyHeader = true,
}: FinancialDataGridProps<TData>) {
  const extras = toolbarExtras ?? toolbarActions;
  const resolvedEmptyDescription = emptyMessage ?? emptyDescription;
  const [sorting, setSorting] = React.useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = React.useState("");
  const [columnVisibility, setColumnVisibility] = React.useState<VisibilityState>({});
  const [columnsOpen, setColumnsOpen] = React.useState(false);

  const table = useReactTable({
    data,
    columns,
    state: {
      sorting,
      globalFilter,
      columnVisibility,
    },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    onColumnVisibilityChange: setColumnVisibility,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: {
      pagination: { pageSize },
    },
  });

  const handleExportCsv = () => {
    if (!exportFilename) return;
    const visibleCols = table.getVisibleLeafColumns();
    const headerRow = visibleCols.map((c) =>
      typeof c.columnDef.header === "string" ? c.columnDef.header : c.id
    );
    const bodyRows = table.getFilteredRowModel().rows.map((row) =>
      visibleCols.map((col) => {
        const val = row.getValue(col.id);
        const text = val === null || val === undefined ? "" : String(val);
        return `"${text.replace(/"/g, '""')}"`;
      })
    );
    const csv = [headerRow.map((h) => `"${h}"`).join(","), ...bodyRows.map((r) => r.join(","))].join(
      "\n"
    );
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = exportFilename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="rounded-xl border border-[var(--lf-border)] bg-[var(--lf-surface)] shadow-xs overflow-hidden space-y-2">
      {title || description ? (
        <div className="border-b border-[var(--lf-border)] px-4 py-3">
          {title ? <h3 className="text-sm font-semibold text-[var(--lf-ink)]">{title}</h3> : null}
          {description ? (
            <p className="mt-0.5 text-xs text-[var(--lf-ink-muted)]">{description}</p>
          ) : null}
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2.5 px-4 pt-3">
        <div className="relative min-w-[220px] flex-1 max-w-sm">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[var(--lf-ink-subtle)]" />
          <Input
            value={globalFilter}
            onChange={(e) => setGlobalFilter(e.target.value)}
            placeholder={searchPlaceholder}
            aria-label={searchPlaceholder}
            className="h-8 pl-8 text-xs"
          />
        </div>

        <div className="relative flex flex-wrap items-center gap-2">
          {extras}

          <div className="relative">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setColumnsOpen((o) => !o)}
            >
              <Columns3 className="h-3.5 w-3.5" />
              Columns
            </Button>
            {columnsOpen ? (
              <div className="absolute right-0 z-30 mt-1.5 w-52 rounded-lg border border-[var(--lf-border-strong)] bg-[var(--lf-surface)] p-2 shadow-lg">
                <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--lf-ink-subtle)]">
                  Visible Columns
                </div>
                <div className="max-h-56 space-y-1 overflow-y-auto pt-1">
                  {table.getAllLeafColumns().map((col) => {
                    const title =
                      typeof col.columnDef.header === "string" ? col.columnDef.header : col.id;
                    return (
                      <label
                        key={col.id}
                        className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-xs text-[var(--lf-ink)] hover:bg-[var(--lf-surface-muted)]"
                      >
                        <input
                          type="checkbox"
                          checked={col.getIsVisible()}
                          onChange={col.getToggleVisibilityHandler()}
                          className="h-3.5 w-3.5 rounded border-[var(--lf-border-strong)]"
                        />
                        <span className="truncate">{title}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>

          {exportFilename ? (
            <Button type="button" size="sm" variant="outline" onClick={handleExportCsv}>
              <Download className="h-3.5 w-3.5" />
              CSV
            </Button>
          ) : null}
        </div>
      </div>

      {table.getRowModel().rows.length === 0 ? (
        <div className="px-4 pb-4">
          <EmptyState title={emptyTitle} description={resolvedEmptyDescription} />
        </div>
      ) : (
        <div className="w-full overflow-x-auto border-t border-[var(--lf-border)]">
          <table className="w-full border-collapse text-left text-xs">
            <thead
              className={cn(
                "border-b border-[var(--lf-border)] bg-[var(--lf-surface-muted)] text-[11px] font-semibold uppercase tracking-wider text-[var(--lf-ink-subtle)]",
                stickyHeader && "sticky top-0 z-10"
              )}
            >
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((header) => {
                    const meta = header.column.columnDef.meta as
                      | { align?: "left" | "right" }
                      | undefined;
                    const isRight = meta?.align === "right";
                    const canSort = header.column.getCanSort();
                    const sortDir = header.column.getIsSorted();
                    return (
                      <th
                        key={header.id}
                        className={cn(
                          "px-3.5 py-2.5 whitespace-nowrap select-none",
                          isRight && "text-right"
                        )}
                      >
                        {canSort ? (
                          <button
                            type="button"
                            onClick={header.column.getToggleSortingHandler()}
                            className={cn(
                              "inline-flex items-center gap-1 hover:text-[var(--lf-ink)] cursor-pointer",
                              isRight && "flex-row-reverse"
                            )}
                          >
                            <span>
                              {flexRender(
                                header.column.columnDef.header,
                                header.getContext()
                              )}
                            </span>
                            {sortDir === "asc" ? (
                              <ArrowUp className="h-3 w-3 text-[var(--lf-accent)]" />
                            ) : sortDir === "desc" ? (
                              <ArrowDown className="h-3 w-3 text-[var(--lf-accent)]" />
                            ) : (
                              <ArrowUpDown className="h-3 w-3 opacity-40" />
                            )}
                          </button>
                        ) : (
                          flexRender(header.column.columnDef.header, header.getContext())
                        )}
                      </th>
                    );
                  })}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-[var(--lf-border)] bg-[var(--lf-surface)]">
              {table.getRowModel().rows.map((row) => (
                <tr
                  key={row.id}
                  onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                  className={cn(
                    "transition-colors hover:bg-[var(--lf-surface-hover)]",
                    onRowClick && "cursor-pointer"
                  )}
                >
                  {row.getVisibleCells().map((cell) => {
                    const meta = cell.column.columnDef.meta as
                      | { align?: "left" | "right" }
                      | undefined;
                    return (
                      <td
                        key={cell.id}
                        className={cn(
                          "px-3.5 py-2.5 align-middle text-[var(--lf-ink)]",
                          meta?.align === "right" && "text-right font-mono-tabular"
                        )}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
            {footerSummary ? (
              <tfoot className="border-t-2 border-[var(--lf-border-strong)] bg-[var(--lf-surface-muted)]/70 font-semibold text-[var(--lf-ink)]">
                {footerSummary}
              </tfoot>
            ) : null}
          </table>
        </div>
      )}

      {table.getPageCount() > 1 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--lf-border)] px-4 py-2.5 text-xs text-[var(--lf-ink-muted)]">
          <div className="font-mono-tabular">
            Showing page {table.getState().pagination.pageIndex + 1} of {table.getPageCount()} (
            {table.getFilteredRowModel().rows.length} rows)
          </div>
          <div className="flex items-center gap-1.5">
            <Button
              size="sm"
              variant="outline"
              disabled={!table.getCanPreviousPage()}
              onClick={() => table.previousPage()}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={!table.getCanNextPage()}
              onClick={() => table.nextPage()}
            >
              Next
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
