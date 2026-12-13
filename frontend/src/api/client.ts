import { ApiErrorPayload, AskDbApiError, QueryResponse } from "../types/api";

const rawBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();
const API_BASE_URL = (rawBaseUrl || "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function warmUpBackend(): Promise<void> {
  try {
    await fetch(`${API_BASE_URL}/health`, { method: "GET" });
  } catch {
    // Non-blocking background wake-up ping for Render free-tier cold starts.
  }
}

export async function runNaturalLanguageQuery(question: string): Promise<QueryResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/query`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ question }),
    });
  } catch {
    throw new AskDbApiError(
      "Could not reach the AskDB backend. Make sure the FastAPI server is running.",
      0
    );
  }

  let payload: ApiErrorPayload | QueryResponse | null = null;
  try {
    payload = (await response.json()) as ApiErrorPayload | QueryResponse;
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const errPayload = (payload ?? {}) as ApiErrorPayload;
    const message = errPayload.detail || `Request failed with status ${response.status}.`;
    const reasons = Array.isArray(errPayload.reasons) ? errPayload.reasons : [];
    throw new AskDbApiError(message, response.status, reasons);
  }

  return payload as QueryResponse;
}
