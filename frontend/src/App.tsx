import { useEffect, useState } from "react";
import { runNaturalLanguageQuery, warmUpBackend } from "./api/client";
import { ChartPanel } from "./components/ChartPanel";
import { ErrorBanner } from "./components/ErrorBanner";
import { QueryBox } from "./components/QueryBox";
import { ResultTable } from "./components/ResultTable";
import { SqlViewer } from "./components/SqlViewer";
import { TerrainHeroCanvas } from "./components/TerrainHeroCanvas";
import { AskDbApiError, QueryResponse } from "./types/api";

function LoadingSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading query results">
      <div className="editorial-card flex items-center gap-3 rounded-2xl px-5 py-4">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#C86D2D]/30 border-t-[#C86D2D]" />
        <span className="text-sm font-medium text-[#221C18]">
          Generating SQL, verifying AST safety, and querying read-only database...
        </span>
      </div>
      <div className="editorial-card h-64 animate-pulse rounded-2xl p-6">
        <div className="h-4 w-44 rounded bg-[#E5E0D5]" />
        <div className="mt-5 h-44 rounded-xl bg-[#F4F1EA]" />
      </div>
    </div>
  );
}

export default function App() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [error, setError] = useState<AskDbApiError | null>(null);

  useEffect(() => {
    void warmUpBackend();
  }, []);

  const handleRunQuery = async (targetQuestion: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await runNaturalLanguageQuery(targetQuestion);
      setResult(data);
    } catch (err) {
      if (err instanceof AskDbApiError) {
        setError(err);
      } else {
        setError(new AskDbApiError("An unexpected error occurred.", 500));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F4F1EA] text-[#221C18]">
      {/* Dark Charcoal Obsidian Hero Section (~450px) */}
      <header className="relative flex min-h-[450px] flex-col justify-between overflow-hidden bg-gradient-to-b from-[#121212] via-[#161412] to-[#1C1917] pb-28 pt-10 sm:pb-32 sm:pt-14">
        {/* Soft warm golden-bronze radial ambient glow */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_72%_44%,rgba(200,109,45,0.16),transparent_58%)]"
        />

        <TerrainHeroCanvas loading={loading} />

        <div className="relative z-10 mx-auto w-full max-w-5xl px-4 sm:px-6">
          <div className="max-w-xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3.5 py-1 text-xs font-semibold tracking-wide text-[#F4F1EA] backdrop-blur-sm">
              <span className="h-2 w-2 rounded-full bg-[#C86D2D]" />
              <span>AST-Guarded Text-to-SQL</span>
            </div>
            <h1 className="mt-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">
              Ask<span className="text-[#C86D2D]">DB</span>
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-[#9CA3AF] sm:text-base">
              Ask natural-language analytics questions over your e-commerce database with
              read-only SQL safety and instant editorial visualizations.
            </p>
          </div>
        </div>
      </header>

      {/* Lower-positioned Search Card bridging the dark hero & warm alabaster workspace */}
      <div className="relative z-20 mx-auto -mt-20 max-w-5xl px-4 sm:-mt-24 sm:px-6">
        <QueryBox
          question={question}
          loading={loading}
          onQuestionChange={setQuestion}
          onSubmit={handleRunQuery}
        />
      </div>

      {/* Warm Alabaster Results Workspace */}
      <main className="mx-auto max-w-5xl space-y-5 px-4 pb-16 pt-8 sm:px-6">
        {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}

        {loading && <LoadingSkeleton />}

        {!loading && result && (
          <>
            <SqlViewer sql={result.sql} executionTimeMs={result.execution_time_ms} />
            <ChartPanel chart={result.chart} rows={result.rows} />
            <ResultTable
              columns={result.columns}
              rows={result.rows}
              rowCount={result.row_count}
            />
          </>
        )}

        {!loading && !result && !error && (
          <div className="editorial-card rounded-2xl px-6 py-12 text-center">
            <p className="text-sm font-medium text-[#6B6259]">
              Select an example query above or ask your own question to explore the 5,000-order
              e-commerce dataset.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}
