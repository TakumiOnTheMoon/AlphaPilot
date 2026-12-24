"use client";

import { useRef, useState } from "react";
import {
  ApiError,
  commitCsvImport,
  previewCsvImport,
  type CsvImportCommitResponse,
  type CsvImportPreviewResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

const SIDE_META: Record<string, { label: string; className: string }> = {
  BUY: {
    label: "买入",
    className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200",
  },
  SELL: {
    label: "卖出",
    className: "bg-rose-100 text-rose-800 dark:bg-rose-900 dark:text-rose-200",
  },
  DIVIDEND: {
    label: "分红",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
  },
  SPLIT: {
    label: "送转",
    className: "bg-sky-100 text-sky-800 dark:bg-sky-900 dark:text-sky-200",
  },
};

function SideBadge({ side }: { side: string }) {
  const meta = SIDE_META[side];
  const cls =
    meta?.className ?? "bg-slate-100 text-slate-700 dark:bg-white/[0.04] dark:text-slate-200";
  return (
    <span
      data-testid={`csv-side-${side}`}
      className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${cls}`}
    >
      {meta?.label ?? side}
    </span>
  );
}

interface CsvImportPanelProps {
  accountId?: number;
  onImported?: () => void;
}

/** Collapsible panel: pick/paste broker CSV -> preview validation -> confirm import. */
export default function CsvImportPanel({ accountId, onImported }: CsvImportPanelProps) {
  const [open, setOpen] = useState(false);
  const [csvText, setCsvText] = useState("");
  const [preview, setPreview] = useState<CsvImportPreviewResponse | null>(null);
  const [commitResult, setCommitResult] = useState<CsvImportCommitResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  async function onFileChange(file: File | null) {
    if (!file) return;
    try {
      const text = await file.text();
      setCsvText(text);
      setPreview(null);
      setCommitResult(null);
      setError(null);
    } catch {
      setError("读取文件失败");
    }
  }

  async function onPreview() {
    setBusy(true);
    setError(null);
    setCommitResult(null);
    try {
      const result = await previewCsvImport(csvText, accountId);
      setPreview(result);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onCommit() {
    setBusy(true);
    setError(null);
    try {
      const result = await commitCsvImport(csvText, accountId);
      setCommitResult(result);
      onImported?.();
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  const canPreview = csvText.trim().length > 0 && !busy;
  const canCommit = preview !== null && preview.valid_count > 0 && !busy;

  return (
    <section data-testid="csv-import-panel" className="mb-6 rounded-xl border border-slate-200 dark:border-white/10">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium"
      >
        <span>导入券商 CSV 流水（人工批量录入）</span>
        <span className="text-xs text-slate-500">{open ? "收起" : "展开"}</span>
      </button>

      {open && (
        <div className="border-t border-slate-200 p-4 dark:border-white/10">
          <p className="mb-3 text-xs text-slate-500">
            表头支持中英文别名（成交日期/证券代码/买卖方向/成交数量/成交均价/佣金/印花税/过户费）。
            除 BUY/SELL 成交流水外，还支持 分红（DIVIDEND，数量=股数、均价=每股分红）
            与 送转（SPLIT，数量=送转比例、单价须为 0，例 0.3 表示 10送3）。
            先「预览校验」，确认后「确认导入账本」；同一份 CSV 重复上传会按指纹自动去重，不会重复记账。
          </p>

          <div className="mb-3 flex flex-wrap items-center gap-2">
            <input
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              aria-label="选择 CSV 文件"
              onChange={(e) => void onFileChange(e.target.files?.[0] ?? null)}
              className="text-sm"
            />
          </div>

          <textarea
            aria-label="CSV 文本"
            value={csvText}
            onChange={(e) => {
              setCsvText(e.target.value);
              setPreview(null);
              setCommitResult(null);
            }}
            rows={6}
            placeholder="trade_date,code,side,quantity,price,commission,stamp_tax,transfer_fee,note"
            className="mb-3 w-full rounded border border-slate-300 p-2 font-mono text-xs dark:border-white/10 dark:bg-white/[0.04]"
          />

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              data-testid="csv-preview-btn"
              disabled={!canPreview}
              onClick={() => void onPreview()}
              className="rounded border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              预览校验
            </button>
            <button
              type="button"
              data-testid="csv-commit-btn"
              disabled={!canCommit}
              onClick={() => void onCommit()}
              className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
            >
              确认导入账本
            </button>
            {error && (
              <span data-testid="csv-error" className="text-sm text-red-600 dark:text-red-400">
                {error}
              </span>
            )}
          </div>

          {preview && (
            <div data-testid="csv-preview-result" className="mt-4 space-y-3 text-sm">
              <div className="flex flex-wrap gap-3 text-xs">
                <span data-testid="csv-valid-count">合法行: {preview.valid_count}</span>
                <span data-testid="csv-dup-count">重复行: {preview.duplicate_count}</span>
                <span data-testid="csv-error-count">错误行: {preview.error_count}</span>
                <span>影响标的: {preview.affected_security_count}</span>
              </div>

              {preview.valid_rows.length > 0 && (
                <div className="overflow-x-auto rounded border border-slate-200 dark:border-white/10">
                  <table className="w-full text-xs tabular-nums">
                    <thead className="bg-slate-50 text-left text-slate-500 dark:bg-white/[0.04]">
                      <tr>
                        <th className="px-2 py-1">行</th>
                        <th className="px-2 py-1">日期</th>
                        <th className="px-2 py-1">代码</th>
                        <th className="px-2 py-1">方向</th>
                        <th className="px-2 py-1 text-right">数量</th>
                        <th className="px-2 py-1 text-right">均价</th>
                        <th className="px-2 py-1 text-right">费用</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.valid_rows.map((r) => (
                        <tr key={`v-${r.row_number}`} className="border-t border-slate-100 dark:border-white/[0.06]">
                          <td className="px-2 py-1">{r.row_number}</td>
                          <td className="px-2 py-1">{r.trade_date}</td>
                          <td className="px-2 py-1">{r.code}</td>
                          <td className="px-2 py-1">
                            <SideBadge side={r.side} />
                          </td>
                          <td className="px-2 py-1 text-right">{r.quantity}</td>
                          <td className="px-2 py-1 text-right">{r.price}</td>
                          <td className="px-2 py-1 text-right">
                            {(r.commission + r.stamp_tax + r.transfer_fee).toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {preview.duplicate_rows.length > 0 && (
                <details data-testid="csv-duplicate-details">
                  <summary className="cursor-pointer text-xs text-amber-600 dark:text-amber-400">
                    重复行 {preview.duplicate_rows.length}（已存在，将跳过）
                  </summary>
                  <ul className="mt-1 list-inside list-disc text-xs text-slate-500">
                    {preview.duplicate_rows.map((r) => (
                      <li key={`d-${r.row_number}`}>
                        第 {r.row_number} 行: {r.trade_date} {r.code} {r.side} {r.quantity}@{r.price}
                      </li>
                    ))}
                  </ul>
                </details>
              )}

              {preview.errors.length > 0 && (
                <details data-testid="csv-error-details" open>
                  <summary className="cursor-pointer text-xs text-red-600 dark:text-red-400">
                    错误行 {preview.errors.length}（将被跳过）
                  </summary>
                  <ul className="mt-1 list-inside list-disc text-xs text-red-600 dark:text-red-400">
                    {preview.errors.map((e, i) => (
                      <li key={`e-${e.row_number}-${i}`}>
                        第 {e.row_number} 行: {e.reason}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}

          {commitResult && (
            <div
              data-testid="csv-commit-result"
              className="mt-3 rounded bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200"
            >
              已写入 {commitResult.inserted_count} 条流水，跳过重复 {commitResult.skipped_duplicate_count} 条、错误 {commitResult.skipped_error_count} 条。
            </div>
          )}
        </div>
      )}
    </section>
  );
}

