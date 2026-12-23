import { describe, expect, it } from "vitest";
import { dataSourceBadgeMeta, syncRemainingSeconds, syncStatusLabel } from "@/lib/data-source";

describe("data source helpers", () => {
  it("defaults unknown payloads to the Mock badge", () => {
    expect(dataSourceBadgeMeta(null).label).toBe("Mock 离线数据");
    expect(dataSourceBadgeMeta({}).label).toBe("Mock 离线数据");
    expect(dataSourceBadgeMeta({ is_mock: true }).label).toBe("Mock 离线数据");
  });

  it("marks AKShare and warns on failed/partial last sync", () => {
    const ok = dataSourceBadgeMeta({ is_mock: false, last_sync: { status: "success" } });
    expect(ok.label).toBe("AKShare 实盘研究");
    expect(ok.className).toContain("green");
    const bad = dataSourceBadgeMeta({ is_mock: false, last_sync: { status: "partial" } });
    expect(bad.className).toContain("amber");
    expect(bad.title).toContain("partial");
  });

  it("formats sync status labels", () => {
    expect(syncStatusLabel("success")).toBe("成功");
    expect(syncStatusLabel("partial")).toBe("部分失败");
    expect(syncStatusLabel("failed")).toBe("失败");
    expect(syncStatusLabel("skipped")).toBe("已跳过");
    expect(syncStatusLabel(null)).toBe("--");
  });

  it("computes cooldown remaining seconds", () => {
    const started = "2026-12-23T08:00:00Z";
    const startedMs = new Date(started).getTime();
    expect(syncRemainingSeconds(started, 60, startedMs + 10_000)).toBe(50);
    expect(syncRemainingSeconds(started, 60, startedMs + 60_000)).toBe(0);
    expect(syncRemainingSeconds(started, 0, startedMs)).toBe(0);
    expect(syncRemainingSeconds(null, 60, startedMs)).toBe(0);
  });
});
