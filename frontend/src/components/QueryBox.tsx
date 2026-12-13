import { FormEvent } from "react";

const EXAMPLE_QUESTIONS: readonly string[] = [
  "What is the total revenue by product category?",
  "Show monthly completed order count and revenue",
  "Who are the top 10 customers by total spend?",
  "How many completed orders do we have?",
];

interface QueryBoxProps {
  question: string;
  loading: boolean;
  onQuestionChange: (value: string) => void;
  onSubmit: (question: string) => void;
}

export function QueryBox({
  question,
  loading,
  onQuestionChange,
  onSubmit,
}: QueryBoxProps) {
  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;
    onSubmit(trimmed);
  };

  const handleChipClick = (chipQuestion: string) => {
    if (loading) return;
    onQuestionChange(chipQuestion);
    onSubmit(chipQuestion);
  };

  return (
    <div className="aurora-glass-card rounded-2xl p-5 sm:p-6">
      <form onSubmit={handleFormSubmit} className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" strokeLinecap="round" />
          </svg>
          <input
            type="text"
            value={question}
            onChange={(e) => onQuestionChange(e.target.value)}
            placeholder="Ask a question about customers, products, orders, or payments..."
            aria-label="Ask a natural language question"
            disabled={loading}
            className="w-full rounded-xl border border-slate-200/90 bg-white/90 py-3.5 pl-11 pr-4 text-sm text-slate-800 placeholder:text-slate-400 shadow-sm transition focus:border-[#6C63FF] focus:outline-none focus:ring-4 focus:ring-[#6C63FF]/15 disabled:cursor-not-allowed disabled:opacity-70 sm:text-base"
          />
        </div>
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#6C63FF] px-6 py-3.5 text-sm font-semibold text-white shadow-md shadow-[#6C63FF]/25 transition hover:bg-[#5b52f0] focus:outline-none focus:ring-4 focus:ring-[#6C63FF]/30 disabled:cursor-not-allowed disabled:opacity-50 sm:text-base"
        >
          {loading ? (
            <>
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              <span>Querying...</span>
            </>
          ) : (
            <>
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                className="h-4 w-4"
              >
                <path
                  d="M12 3l1.9 4.7L18.5 9.5l-4.6 1.8L12 16l-1.9-4.7L5.5 9.5l4.6-1.8L12 3z"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Ask AI</span>
            </>
          )}
        </button>
      </form>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
          Examples
        </span>
        {EXAMPLE_QUESTIONS.map((example) => (
          <button
            key={example}
            type="button"
            disabled={loading}
            onClick={() => handleChipClick(example)}
            className="rounded-full border border-slate-200/80 bg-white/80 px-3.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-[#6C63FF]/50 hover:bg-[#6C63FF]/5 hover:text-[#6C63FF] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {example}
          </button>
        ))}
      </div>
    </div>
  );
}
