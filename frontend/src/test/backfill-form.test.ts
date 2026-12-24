import { describe, expect, it } from "vitest";
import {
  MAX_BACKFILL_SPAN_DAYS,
  buildBackfillPayload,
  daysAgoIso,
  formatDurationMs,
  initialBackfillForm,
  todayIso,
  validateBackfillForm,
  type BackfillFormValues,
} from "@/lib/backfill-form";

describe("Phase L backfill form", () => {
  const today = "2026-12-24";

  it("initializes a 90-day window ending today", () => {
    const now = new Date(2026, 11, 24, 10, 0, 0);
    expect(todayIso(now)).toBe(today);
    expect(daysAgoIso(90, now)).toBe("2026-09-25");
    const form = initialBackfillForm(now);
    expect(form.end_date).toBe(today);
    expect(form.start_date).toBe("2026-09-25");
    expect(form.security_codes).toEqual([]);
    expect(validateBackfillForm(form, today)).toEqual({});
  });

  it("validates required dates, ordering, future end and 365-day span", () => {
    const base = initialBackfillForm(new Date(2026, 11, 24));
    expect(validateBackfillForm({ ...base, start_date: "" }, today).start_date).toBeTruthy();
    expect(validateBackfillForm({ ...base, end_date: "" }, today).end_date).toBeTruthy();
    expect(
      validateBackfillForm({ ...base, start_date: "2026-12-20", end_date: "2026-12-19" }, today)
        .end_date,
    ).toContain("不能早于");
    expect(
      validateBackfillForm({ ...base, start_date: "2026-12-20", end_date: "2026-12-25" }, today)
        .end_date,
    ).toContain("不能晚于今天");
    expect(
      validateBackfillForm({ ...base, start_date: "2025-12-23", end_date: today }, today).end_date,
    ).toContain(String(MAX_BACKFILL_SPAN_DAYS));
    expect(
      validateBackfillForm({ ...base, start_date: "2025-12-24", end_date: today }, today),
    ).toEqual({});
    expect(
      validateBackfillForm(
        { ...base, security_codes: Array.from({ length: 51 }, (_, i) => `${600000 + i}.SH`) },
        today,
      ).security_codes,
    ).toBeTruthy();
  });

  it("builds payload and formats durations", () => {
    const empty: BackfillFormValues = { start_date: "2026-09-25", end_date: today, security_codes: [] };
    expect(buildBackfillPayload(empty)).toEqual({
      start_date: "2026-09-25",
      end_date: today,
      security_codes: undefined,
    });
    expect(buildBackfillPayload({ ...empty, security_codes: ["600519.SH"] })).toEqual({
      start_date: "2026-09-25",
      end_date: today,
      security_codes: ["600519.SH"],
    });
    expect(formatDurationMs(null)).toBe("--");
    expect(formatDurationMs(850)).toBe("850 ms");
    expect(formatDurationMs(4657)).toBe("4.7 s");
  });
});
