export type CellValue = string | number | boolean | null;

export type ChartType = "kpi" | "line" | "bar" | "pie" | "scatter" | "table";

export interface ChartRecommendation {
  chart_type: ChartType;
  x_column: string | null;
  y_column: string | null;
  title: string | null;
  value: number | null;
}

export interface QueryResponse {
  question: string;
  sql: string;
  columns: string[];
  rows: Record<string, CellValue>[];
  row_count: number;
  execution_time_ms: number;
  chart: ChartRecommendation;
}

export interface ApiErrorPayload {
  detail?: string;
  reasons?: string[];
}

export class AskDbApiError extends Error {
  readonly status: number;
  readonly reasons: string[];
  readonly isSafetyBlocked: boolean;

  constructor(message: string, status: number, reasons: string[] = []) {
    super(message);
    this.name = "AskDbApiError";
    this.status = status;
    this.reasons = reasons;
    this.isSafetyBlocked = status === 400 && reasons.length > 0;
  }
}
