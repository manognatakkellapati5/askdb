import { useState } from "react";
import { runNaturalLanguageQuery } from "./api/client";
import { AuroraHeroCanvas } from "./components/AuroraHeroCanvas";
import { ChartPanel } from "./components/ChartPanel";
import { ErrorBanner } from "./components/ErrorBanner";
import { QueryBox } from "./components/QueryBox";
import { ResultTable } from "./components/ResultTable";
import { SqlViewer } from "./components/SqlViewer";
import { AskDbApiError, QueryResponse } from "./types/api";

function LoadingSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading query results">
      <div className="aurora-glass-card flex items-center gap-3 rounded-2xl px-5 py-4">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#6C63FF]/30 border-t-[#6C63FF]" />
        <span className="text-sm font-medium text-slate-600">
          Generating SQL, verifying AST safety, and querying read-only database...
        </span>
      </div>
      <div className="aurora-glass-card h-64 animate-pulse rounded-2xl p-6">
        <div className="h-4 w-40 rounded bg-slate-200/80" />
        <div className="mt-5 h-44 rounded-xl bg-slate-200/50" />
      </div>
    </div>
  );
}

export default function App() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [error, setError] = useState<AskDbApiError | null>(null);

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
    <div className="min-h-screen bg-[#F5F7FA] text-slate-800">
      <header className="relative overflow-hidden border-b border-white/70 bg-gradient-to-b from-white/70 via-[#F5F7FA]/80 to-[#F5F7FA]">
        <AuroraHeroCanvas />

        <div className="relative z-10 mx-auto max-w-5xl px-4 pb-12 pt-10 sm:px-6 sm:pt-14">
          <div className="mb-7 flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-white/80 bg-white/80 px-3 py-1 text-xs font-semibold text-[#6C63FF] shadow-sm backdrop-blur-md">
                <span className="h-2 w-2 rounded-full bg-[#2DD4BF]" />
                <span>AST-Guarded Text-to-SQL</span>
              </div>
              <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
                Ask<span className="text-[#6C63FF]">DB</span>
              </h1>
              <p className="mt-1.5 max-w-xl text-sm text-slate-600 sm:text-base">
                Ask natural-language analytics questions over your e-commerce database with
                read-only SQL safety and instant visualizations.
              </p>
            </div>
          </div>

          <QueryBox
            question={question}
            loading={loading}
            onQuestionChange={setQuestion}
            onSubmit={handleRunQuery}
          />
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-5 px-4 py-8 sm:px-6">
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
          <div className="aurora-glass-card rounded-2xl px-6 py-12 text-center">
            <p className="text-sm font-medium text-slate-600">
              Select an example chip above or ask your own question to explore the 5,000-order
              e-commerce dataset.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}
