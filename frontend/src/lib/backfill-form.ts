// Pure validation/helpers for Phase L controlled historical backfill form.
import type { BackfillPayload } from "@/lib/api";

export const MAX_BACKFILL_SPAN_DAYS = 365;
export const MAX_BACKFILL_TARGETS = 50;

export interface BackfillFormValues {
  start_date: string;
  end_date: string;
  security_codes: string[];
}

export type BackfillFormErrors = Partial<Record<keyof BackfillFormValues, string>>;

const MS_PER_DAY = 24 * 60 * 60 * 1000;

function localIso(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function todayIso(now: Date = new Date()): string {
  return localIso(now);
}

export function daysAgoIso(days: number, now: Date = new Date()): string {
  const d = new Date(now.getTime() - days * MS_PER_DAY);
  return localIso(d);
}

export function initialBackfillForm(now: Date = new Date()): BackfillFormValues {
  return {
    start_date: daysAgoIso(90, now),
    end_date: todayIso(now),
    security_codes: [],
  };
}

export function parseIsoDateMs(value: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const ms = Date.parse(`${value}T00:00:00Z`);
  return Number.isNaN(ms) ? null : ms;
}

export function validateBackfillForm(
  values: BackfillFormValues,
  today: string = todayIso(),
): BackfillFormErrors {
  const errors: BackfillFormErrors = {};
  const startMs = parseIsoDateMs(values.start_date);
  const endMs = parseIsoDateMs(values.end_date);
  const todayMs = parseIsoDateMs(today);
  if (!values.start_date || startMs === null) errors.start_date = "请选择有效的开始日期";
  if (!values.end_date || endMs === null) errors.end_date = "请选择有效的结束日期";
  if (startMs !== null && endMs !== null) {
    if (startMs > endMs) {
      errors.end_date = "结束日期不能早于开始日期";
    } else if (todayMs !== null && endMs > todayMs) {
      errors.end_date = "结束日期不能晚于今天";
    } else if ((endMs - startMs) / MS_PER_DAY > MAX_BACKFILL_SPAN_DAYS) {
      errors.end_date = `单次回填跨度不能超过 ${MAX_BACKFILL_SPAN_DAYS} 天`;
    }
  }
  if (values.security_codes.length > MAX_BACKFILL_TARGETS) {
    errors.security_codes = `最多选择 ${MAX_BACKFILL_TARGETS} 个标的`;
  }
  return errors;
}

export function buildBackfillPayload(values: BackfillFormValues): BackfillPayload {
  return {
    start_date: values.start_date,
    end_date: values.end_date,
    security_codes: values.security_codes.length > 0 ? values.security_codes : undefined,
  };
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "--";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}
