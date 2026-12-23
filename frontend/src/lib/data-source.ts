// Pure helpers for Phase K data-source badges and sync cooldown state.

export interface DataSourceBadgeMeta {
  label: string;
  className: string;
  title: string;
}

const MOCK_BADGE_CLASS =
  "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200";
const AKSHARE_BADGE_CLASS =
  "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200";

export function dataSourceBadgeMeta(
  data: { is_mock?: boolean; provider?: string; last_sync?: { status?: string } | null } | null | undefined,
): DataSourceBadgeMeta {
  // Treat missing/unknown payloads as the safe Mock default.
  const isMock = !data || data.is_mock !== false;
  if (isMock) {
    return {
      label: "Mock 离线数据",
      className: MOCK_BADGE_CLASS,
      title: "演示数据，非真实行情；不访问外部数据源",
    };
  }
  const syncStatus = data?.last_sync?.status;
  const unhealthy = syncStatus === "failed" || syncStatus === "partial";
  return {
    label: "AKShare 实盘研究",
    className: unhealthy
      ? "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200"
      : AKSHARE_BADGE_CLASS,
    title: unhealthy
      ? `个人研究/非商用数据源；最近同步状态: ${syncStatus}`
      : "个人研究/非商用数据源，不构成投资建议",
  };
}

export function syncStatusLabel(status: string | null | undefined): string {
  switch (status) {
    case "success":
      return "成功";
    case "partial":
      return "部分失败";
    case "failed":
      return "失败";
    case "skipped":
      return "已跳过";
    default:
      return status ?? "--";
  }
}

export function syncRemainingSeconds(
  startedAt: string | null | undefined,
  cooldownSec: number,
  nowMs: number,
): number {
  if (!startedAt || cooldownSec <= 0) return 0;
  const started = new Date(startedAt).getTime();
  if (Number.isNaN(started)) return 0;
  const remainingMs = started + cooldownSec * 1000 - nowMs;
  return remainingMs > 0 ? Math.ceil(remainingMs / 1000) : 0;
}
