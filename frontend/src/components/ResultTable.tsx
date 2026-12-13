import { useMemo, useState } from "react";
import { CellValue } from "../types/api";

interface ResultTableProps {
  columns: string[];
  rows: Record<string, CellValue>[];
  rowCount: number;
}

type SortDirection = "asc" | "desc";

function compareCells(a: CellValue, b: CellValue): number {
  if (a === b) return 0;
  if (a === null || a === undefined) return 1;
  if (b === null || b === undefined) return -1;
  if (typeof a === "number" && typeof b === "number") {
    return a - b;
  }
  return String(a).localeCompare(String(b), undefined, { numeric: true });
}

function formatCell(value: CellValue): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") {
    return Number.isInteger(value)
      ? value.toLocaleString()
      : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  return String(value);
}

export function ResultTable({ columns, rows, rowCount }: ResultTableProps) {
  const [sortColumn, setSortColumn] = useState<string | null>(null);
  const [sortDirection, setSortDirection] = useState<SortDirection>("asc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const sortedRows = useMemo(() => {
    if (!sortColumn) return rows;
    const copy = [...rows];
    copy.sort((left, right) => {
      const cmp = compareCells(left[sortColumn] ?? null, right[sortColumn] ?? null);
      return sortDirection === "asc" ? cmp : -cmp;
    });
    return copy;
  }, [rows, sortColumn, sortDirection]);

  const totalPages = Math.max(1, Math.ceil(sortedRows.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const startIndex = (safePage - 1) * pageSize;
  const pageRows = sortedRows.slice(startIndex, startIndex + pageSize);

  const handleSort = (column: string) => {
    setPage(1);
    if (sortColumn === column) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortColumn(column);
      setSortDirection("asc");
    }
  };

  return (
    <div className="editorial-card overflow-hidden rounded-2xl">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E5E0D5] px-5 py-4">
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-semibold text-[#221C18] sm:text-base">Query Results</h2>
          <span className="rounded-full bg-[#C86D2D]/12 px-2.5 py-0.5 text-xs font-semibold text-[#C86D2D]">
            {rowCount.toLocaleString()} {rowCount === 1 ? "row" : "rows"}
          </span>
        </div>

        <div className="flex items-center gap-2 text-xs text-[#6B6259]">
          <label htmlFor="page-size-select">Rows per page:</label>
          <select
            id="page-size-select"
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setPage(1);
            }}
            className="rounded-lg border border-[#E5E0D5] bg-[#F4F1EA]/60 px-2 py-1 text-xs font-medium text-[#221C18] focus:border-[#C86D2D] focus:outline-none"
          >
            <option value={10}>10</option>
            <option value={25}>25</option>
            <option value={50}>50</option>
          </select>
        </div>
      </div>

      {columns.length === 0 || rows.length === 0 ? (
        <div className="px-6 py-12 text-center text-sm text-[#6B6259]">
          Query returned 0 rows.
        </div>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E5E0D5] text-left text-sm">
              <thead className="bg-[#221C18]">
                <tr>
                  {columns.map((col) => {
                    const isSorted = sortColumn === col;
                    return (
                      <th
                        key={col}
                        scope="col"
                        className="whitespace-nowrap px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[#F4F1EA]"
                      >
                        <button
                          type="button"
                          onClick={() => handleSort(col)}
                          className="inline-flex items-center gap-1.5 transition hover:text-[#E6A15C]"
                        >
                          <span>{col}</span>
                          <span
                            className={`text-[10px] ${
                              isSorted ? "text-[#C86D2D]" : "text-[#F4F1EA]/45"
                            }`}
                          >
                            {isSorted ? (sortDirection === "asc" ? "▲" : "▼") : "⇅"}
                          </span>
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E0D5]/75 bg-white">
                {pageRows.map((row, rowIdx) => (
                  <tr
                    key={`${startIndex + rowIdx}`}
                    className="transition even:bg-[#F4F1EA]/45 hover:bg-[#C86D2D]/[0.06]"
                  >
                    {columns.map((col) => {
                      const val = row[col] ?? null;
                      const isNumeric = typeof val === "number";
                      return (
                        <td
                          key={col}
                          className={`whitespace-nowrap px-4 py-3 text-[#221C18] ${
                            isNumeric ? "font-mono text-xs sm:text-sm" : ""
                          } ${val === null ? "text-[#9CA3AF]" : ""}`}
                        >
                          {formatCell(val)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E5E0D5] bg-[#F4F1EA]/35 px-5 py-3 text-xs text-[#6B6259]">
            <span>
              Showing {startIndex + 1}–{Math.min(startIndex + pageSize, sortedRows.length)} of{" "}
              {sortedRows.length}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-[#E5E0D5] bg-white px-3 py-1.5 font-medium text-[#221C18] transition hover:border-[#C86D2D] hover:text-[#C86D2D] disabled:cursor-not-allowed disabled:opacity-45"
              >
                Previous
              </button>
              <span className="font-medium text-[#221C18]">
                Page {safePage} of {totalPages}
              </span>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-lg border border-[#E5E0D5] bg-white px-3 py-1.5 font-medium text-[#221C18] transition hover:border-[#C86D2D] hover:text-[#C86D2D] disabled:cursor-not-allowed disabled:opacity-45"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
