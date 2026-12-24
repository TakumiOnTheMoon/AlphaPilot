import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CsvImportPanel from "@/components/CsvImportPanel";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const preview = {
  total_rows: 5,
  valid_count: 3,
  duplicate_count: 1,
  error_count: 1,
  affected_security_count: 1,
  header_map: { trade_date: "trade_date", code: "code" },
  valid_rows: [
    {
      row_number: 2, trade_date: "2026-01-10", code: "600000", side: "BUY",
      quantity: 100, price: 10, commission: 5, stamp_tax: 0, transfer_fee: 0,
      note: "建仓", import_hash: "csv:abc", duplicate: false,
    },
    {
      row_number: 3, trade_date: "2026-01-12", code: "600000", side: "DIVIDEND",
      quantity: 100, price: 0.5, commission: 0, stamp_tax: 0, transfer_fee: 0,
      note: "现金分红", import_hash: "csv:div", duplicate: false,
    },
    {
      row_number: 4, trade_date: "2026-01-13", code: "600000", side: "SPLIT",
      quantity: 0.3, price: 0, commission: 0, stamp_tax: 0, transfer_fee: 0,
      note: "10送3", import_hash: "csv:spl", duplicate: false,
    },
  ],
  duplicate_rows: [
    {
      row_number: 5, trade_date: "2026-01-14", code: "600000", side: "SELL",
      quantity: 40, price: 15, commission: 2, stamp_tax: 3, transfer_fee: 1,
      note: null, import_hash: "csv:def", duplicate: true,
    },
  ],
  errors: [{ row_number: 6, reason: "非法买卖方向: 'HOLD'" }],
  account_id: 1,
};

const commit = {
  inserted_count: 3,
  skipped_duplicate_count: 1,
  skipped_error_count: 1,
  affected_security_count: 1,
  inserted_ids: [11, 12, 13],
  account_id: 1,
};

function stubFetch() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.includes("/api/v1/portfolio/import/preview")) return jsonResponse(preview);
      if (url.includes("/api/v1/portfolio/import/commit")) return jsonResponse(commit);
      return jsonResponse({});
    }),
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("CsvImportPanel", () => {
  it("previews a CSV then commits and shows inserted count", async () => {
    stubFetch();
    const onImported = vi.fn();
    render(<CsvImportPanel accountId={1} onImported={onImported} />);

    fireEvent.click(screen.getByRole("button", { name: /导入券商 CSV 流水/ }));
    const textarea = screen.getByLabelText("CSV 文本") as HTMLTextAreaElement;
    fireEvent.change(textarea, {
      target: { value: "trade_date,code,side,quantity,price\n2026-01-10,600000,BUY,100,10" },
    });

    const previewBtn = screen.getByTestId("csv-preview-btn");
    await waitFor(() => expect(previewBtn).not.toBeDisabled());
    fireEvent.click(previewBtn);

    await waitFor(() => expect(screen.getByTestId("csv-preview-result")).toBeInTheDocument());
    expect(screen.getByTestId("csv-valid-count")).toHaveTextContent("合法行: 3");
    expect(screen.getByTestId("csv-dup-count")).toHaveTextContent("重复行: 1");
    expect(screen.getByTestId("csv-error-count")).toHaveTextContent("错误行: 1");
    expect(screen.getByTestId("csv-side-BUY")).toHaveTextContent("买入");
    expect(screen.getByTestId("csv-side-DIVIDEND")).toHaveTextContent("分红");
    expect(screen.getByTestId("csv-side-SPLIT")).toHaveTextContent("送转");
    expect(screen.getByText(/非法买卖方向/)).toBeInTheDocument();

    const commitBtn = screen.getByTestId("csv-commit-btn");
    await waitFor(() => expect(commitBtn).not.toBeDisabled());
    fireEvent.click(commitBtn);

    await waitFor(() => expect(screen.getByTestId("csv-commit-result")).toBeInTheDocument());
    expect(screen.getByTestId("csv-commit-result")).toHaveTextContent("已写入 3 条流水");
    expect(onImported).toHaveBeenCalled();
  });

  it("disables commit until a valid preview exists", async () => {
    stubFetch();
    render(<CsvImportPanel accountId={1} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /导入券商 CSV 流水/ }));
    });
    expect(screen.getByTestId("csv-commit-btn")).toBeDisabled();
    expect(screen.getByTestId("csv-preview-btn")).toBeDisabled();
  });
});
