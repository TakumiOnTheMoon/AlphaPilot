// Formatting helpers for the research workbench (pure functions, unit-tested).

export function formatPrice(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return value.toFixed(2);
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

export function formatVolume(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  if (value >= 1e8) return `${(value / 1e8).toFixed(2)}亿`;
  if (value >= 1e4) return `${(value / 1e4).toFixed(2)}万`;
  return value.toFixed(0);
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "--";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  // ISO date (no time) -> show date only
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  return d.toISOString().slice(0, 19).replace("T", " ");
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "--";
  return value.slice(0, 10);
}

// 中国市场习惯：红涨绿跌（可扩展为配置）
export function changeColorClass(changePct: number | null | undefined): string {
  if (changePct === null || changePct === undefined) return "text-slate-500";
  if (changePct > 0) return "text-red-600 dark:text-red-400";
  if (changePct < 0) return "text-green-600 dark:text-green-400";
  return "text-slate-500";
}

export interface QualityMeta {
  label: string;
  className: string;
}

export function qualityStatusMeta(status: string | null | undefined): QualityMeta {
  switch (status) {
    case "ok":
      return {
        label: "正常",
        className: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
      };
    case "partial":
      return {
        label: "部分",
        className: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
      };
    case "suspicious":
      return {
        label: "可疑",
        className: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
      };
    case "conflict":
      return {
        label: "冲突",
        className: "bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-200",
      };
    case "missing":
      return {
        label: "缺失",
        className: "bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200",
      };
    case "stale":
      return {
        label: "过期",
        className: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
      };
    default:
      return { label: status ?? "未知", className: "bg-slate-200 text-slate-700" };
  }
}

// ---- Phase C: ledger amounts / PnL formatting ----

export function formatMoney(value: number | null | undefined, withSign = false): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  const sign = value > 0 && withSign ? "+" : value < 0 ? "-" : "";
  const abs = Math.abs(value).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${sign}${abs}`;
}

export function formatQuantity(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 4 });
}

export function pnlColorClass(value: number | null | undefined): string {
  return changeColorClass(value);
}
