import { useState } from "react";

interface SqlViewerProps {
  sql: string;
  executionTimeMs: number;
}

const SQL_KEYWORDS = new Set([
  "SELECT",
  "FROM",
  "WHERE",
  "JOIN",
  "INNER",
  "LEFT",
  "RIGHT",
  "OUTER",
  "ON",
  "AS",
  "GROUP",
  "BY",
  "ORDER",
  "ASC",
  "DESC",
  "LIMIT",
  "OFFSET",
  "WITH",
  "AND",
  "OR",
  "NOT",
  "IN",
  "IS",
  "NULL",
  "DISTINCT",
  "HAVING",
  "CASE",
  "WHEN",
  "THEN",
  "ELSE",
  "END",
]);

function highlightSqlTokens(sql: string) {
  const tokenRegex = /('(?:''|[^'])*'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b|\s+|.)/g;
  const parts = sql.match(tokenRegex) ?? [sql];

  return parts.map((token, idx) => {
    if (token.startsWith("'") && token.endsWith("'")) {
      return (
        <span key={idx} className="text-[#8B4513]">
          {token}
        </span>
      );
    }
    if (/^\d+(?:\.\d+)?$/.test(token)) {
      return (
        <span key={idx} className="font-medium text-[#9A5B25]">
          {token}
        </span>
      );
    }
    if (SQL_KEYWORDS.has(token.toUpperCase())) {
      return (
        <span key={idx} className="font-semibold text-[#C86D2D]">
          {token.toUpperCase()}
        </span>
      );
    }
    return <span key={idx}>{token}</span>;
  });
}

export function SqlViewer({ sql, executionTimeMs }: SqlViewerProps) {
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="editorial-card rounded-2xl px-5 py-3.5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          aria-expanded={expanded}
          className="inline-flex items-center gap-2 text-sm font-semibold text-[#221C18] transition hover:text-[#C86D2D]"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className={`h-4 w-4 text-[#C86D2D] transition-transform ${
              expanded ? "rotate-90" : ""
            }`}
          >
            <path d="m9 18 6-6-6-6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>Generated SQL</span>
          <span className="rounded-full border border-[#E5E0D5] bg-[#F4F1EA] px-2.5 py-0.5 text-xs font-medium text-[#221C18]/80">
            Read-only AST Verified
          </span>
        </button>

        <div className="flex items-center gap-2.5">
          <span className="font-mono text-xs font-medium text-[#6B6259]">
            {executionTimeMs.toFixed(1)} ms
          </span>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E0D5] bg-[#F4F1EA]/60 px-3 py-1.5 text-xs font-medium text-[#221C18] transition hover:border-[#C86D2D] hover:text-[#C86D2D]"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-3.5 w-3.5"
            >
              <rect x="9" y="9" width="13" height="13" rx="2" />
              <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
            </svg>
            <span>{copied ? "Copied!" : "Copy"}</span>
          </button>
        </div>
      </div>

      {expanded && (
        <pre className="mt-3 overflow-x-auto rounded-xl border border-[#E5E0D5] bg-[#F4F1EA]/65 p-4 font-mono text-xs leading-relaxed text-[#221C18] sm:text-sm">
          <code>{highlightSqlTokens(sql)}</code>
        </pre>
      )}
    </div>
  );
}
