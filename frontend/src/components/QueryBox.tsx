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
    <div className="editorial-card rounded-2xl p-5 sm:p-6">
      <form onSubmit={handleFormSubmit} className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#9CA3AF]"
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
            className="w-full rounded-xl border border-[#E5E0D5] bg-[#F4F1EA]/45 py-3.5 pl-11 pr-4 text-sm text-[#221C18] placeholder:text-[#9CA3AF] transition focus:border-[#C86D2D] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#C86D2D]/15 disabled:cursor-not-allowed disabled:opacity-70 sm:text-base"
          />
        </div>
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-[#C86D2D] px-6 py-3.5 text-sm font-semibold text-white shadow-md shadow-[#C86D2D]/25 transition hover:bg-[#b35f25] focus:outline-none focus:ring-4 focus:ring-[#C86D2D]/30 disabled:cursor-not-allowed disabled:opacity-50 sm:text-base"
        >
          {loading ? (
            <>
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              <span>Querying...</span>
            </>
          ) : (
            <span>✦ Ask AI</span>
          )}
        </button>
      </form>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <span className="mr-1 text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
          Try
        </span>
        {EXAMPLE_QUESTIONS.map((example) => (
          <button
            key={example}
            type="button"
            disabled={loading}
            onClick={() => handleChipClick(example)}
            className="rounded-full border border-[#E5E0D5] bg-[#F4F1EA]/75 px-3.5 py-1.5 text-xs font-medium text-[#221C18]/85 transition hover:border-[#C86D2D] hover:bg-[#C86D2D]/10 hover:text-[#C86D2D] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {example}
          </button>
        ))}
      </div>
    </div>
  );
}
