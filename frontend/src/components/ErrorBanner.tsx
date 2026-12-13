import { AskDbApiError } from "../types/api";

interface ErrorBannerProps {
  error: AskDbApiError;
  onDismiss?: () => void;
}

export function ErrorBanner({ error, onDismiss }: ErrorBannerProps) {
  if (error.isSafetyBlocked) {
    return (
      <div
        role="alert"
        className="aurora-glass-card rounded-2xl border border-amber-300/80 bg-amber-50/90 p-5 shadow-md shadow-amber-900/5"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-500/15 text-amber-700">
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                className="h-5 w-5"
              >
                <path
                  d="M12 3 4 7v5c0 5 3.4 9.3 8 10 4.6-.7 8-5 8-10V7l-8-4Z"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path d="M12 9v4" strokeLinecap="round" />
                <circle cx="12" cy="16" r="0.5" fill="currentColor" />
              </svg>
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-amber-600 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide text-white">
                  Blocked by Safety Layer
                </span>
                <h3 className="text-sm font-semibold text-amber-950">
                  Query rejected by AST read-only guardrails
                </h3>
              </div>
              <p className="mt-1.5 text-sm text-amber-900">{error.message}</p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-amber-800 sm:text-sm">
                {error.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </div>
          </div>
          {onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label="Dismiss error"
              className="rounded-lg p-1 text-amber-700 transition hover:bg-amber-200/50"
            >
              ✕
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      role="alert"
      className="aurora-glass-card rounded-2xl border border-rose-200 bg-rose-50/90 p-5"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3.5">
          <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-500/15 text-rose-600">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-5 w-5"
            >
              <circle cx="12" cy="12" r="9" />
              <path d="M12 8v5" strokeLinecap="round" />
              <circle cx="12" cy="16" r="0.5" fill="currentColor" />
            </svg>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-rose-950">Unable to run query</h3>
            <p className="mt-1 text-sm text-rose-800">{error.message}</p>
          </div>
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss error"
            className="rounded-lg p-1 text-rose-600 transition hover:bg-rose-200/50"
          >
            ✕
          </button>
        )}
      </div>
    </div>
  );
}
