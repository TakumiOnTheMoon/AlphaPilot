import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SettingsCenter from "@/components/settings/SettingsCenter";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const overview = {
  user_id: 7,
  encryption_ready: true,
  enabled_channels: 1,
  configured_channels: 1,
  enabled_api_credentials: 1,
  preferences_completed: 2,
  preferences_total: 5,
  default_home: "/today",
};
const channels = [
  { channel: "telegram", label: "Telegram", enabled: false, configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
  { channel: "feishu", label: "飞书 Feishu", enabled: true, configured: true, masked_hint: "****a3f9", last_tested_at: "2026-12-27T08:00:00+00:00", last_test_ok: true, updated_at: null },
  { channel: "dingtalk", label: "钉钉 DingTalk", enabled: false, configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
  { channel: "wecom", label: "企业微信 WeCom", enabled: false, configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
  { channel: "discord", label: "Discord", enabled: false, configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
  { channel: "slack", label: "Slack", enabled: false, configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
  { channel: "webhook", label: "通用 Webhook", enabled: false, configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
];
const credentials = [
  { service_key: "market_data_primary", provider: "akshare", enabled: false, base_url: "", model_name: "", configured: false, masked_hint: "", last_tested_at: null, last_test_ok: null, updated_at: null },
  { service_key: "llm_assistant", provider: "openai", enabled: true, base_url: "https://api.example.invalid/v1", model_name: "gpt-test", configured: true, masked_hint: "****9876", last_tested_at: null, last_test_ok: null, updated_at: null },
];
const preferences = {
  trading_defaults: { initial_capital: 100000, fee_bps: 10, slippage_bps: 5, lot_size: 100, drift_threshold: 0.05, max_weight: 1, allocation_method: "equal_weight", benchmark_symbol: "000300.SH", lookback_days: 60 },
  alert_rules: { portfolio_drift_enabled: true, drift_threshold: 0.05, regime_shift_enabled: true, confluence_surge_enabled: true, confluence_min: 4, drawdown_breach_enabled: true, drawdown_threshold: 0.15, cooldown_minutes: 30 },
  digest_schedule: { digest_enabled: false, weekly_enabled: false, monthly_enabled: false, channels: [] },
  ui_preferences: { default_home: "/today", theme: "system", decimal_places: 2, table_density: "comfortable" },
  factor_presets: { weights: {}, normalization: "zscore" },
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U22 multi-user settings center", () => {
  it("renders overview header, 7 channels, and supports save/test", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/auth/me")) return jsonResponse({ auth_required: true, authenticated: true, username: "alice" });
      if (url.includes("/settings/overview")) return jsonResponse(overview);
      if (url.includes("/settings/channels/feishu/test")) return jsonResponse({ channel: "feishu", results: [{ ok: true, status_code: 200, error_code: null }], channel_state: channels[1] });
      if (url.includes("/settings/channels/")) return jsonResponse(channels[0]);
      if (url.includes("/settings/channels")) return jsonResponse({ channels, encryption_ready: true, notice: "" });
      if (url.includes("/settings/api-keys")) return jsonResponse({ credentials, encryption_ready: true, notice: "" });
      if (url.includes("/settings/preferences")) return jsonResponse({ preferences, available_keys: Object.keys(preferences) });
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SettingsCenter />);

    await waitFor(() => expect(screen.getByTestId("settings-overview-header")).toBeInTheDocument());
    expect(screen.getByTestId("settings-encryption-badge")).toHaveTextContent("加密存储已就绪");
    expect(screen.getByTestId("settings-overview-header")).toHaveTextContent("alice");
    expect(screen.getByTestId("settings-channel-feishu")).toHaveTextContent("****a3f9");
    expect(screen.getByTestId("settings-channel-input-feishu-webhook_url").getAttribute("placeholder")).toBe("留空保持不变");

    fireEvent.click(screen.getByTestId("settings-channel-test-feishu"));
    await waitFor(() => expect(screen.getByTestId("settings-channels-notice")).toHaveTextContent("测试成功"));
    fireEvent.change(screen.getByTestId("settings-channel-input-telegram-bot_token"), { target: { value: "secret-token" } });
    fireEvent.click(screen.getByTestId("settings-channel-save-telegram"));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/settings/channels/telegram") && c[1]?.method === "PUT")).toBe(true),
    );

    fireEvent.click(screen.getByTestId("settings-tab-trading"));
    await waitFor(() => expect(screen.getByTestId("settings-trading-tab")).toBeInTheDocument());
    expect(screen.getByTestId("settings-trading-fee_bps")).toHaveValue(10);
    fireEvent.change(screen.getByTestId("settings-trading-fee_bps"), { target: { value: "12" } });
    fireEvent.click(screen.getByTestId("settings-trading-save"));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/settings/preferences/trading_defaults") && c[1]?.method === "PUT")).toBe(true),
    );

    fireEvent.click(screen.getByTestId("settings-tab-api_keys"));
    await waitFor(() => expect(screen.getByTestId("settings-api-llm_assistant")).toHaveTextContent("****9876"));

    fireEvent.click(screen.getByTestId("settings-tab-alerts"));
    await waitFor(() => expect(screen.getByTestId("settings-alerts-tab")).toBeInTheDocument());
    expect(screen.getByTestId("settings-alert-confluence_min")).toHaveValue(4);

    fireEvent.click(screen.getByTestId("settings-tab-ui"));
    await waitFor(() => expect(screen.getByTestId("settings-ui-tab")).toBeInTheDocument());
  });

  it("shows amber encryption hint when master key is missing", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/settings/overview")) return jsonResponse({ ...overview, encryption_ready: false });
      if (url.includes("/settings/channels")) return jsonResponse({ channels: [], encryption_ready: false, notice: "" });
      if (url.includes("/settings/api-keys")) return jsonResponse({ credentials: [], encryption_ready: false, notice: "" });
      if (url.includes("/settings/preferences")) return jsonResponse({ preferences, available_keys: [] });
      return jsonResponse({});
    }));
    render(<SettingsCenter />);
    await waitFor(() => expect(screen.getByTestId("settings-encryption-badge")).toHaveTextContent("SETTINGS_ENCRYPTION_KEY 未配置"));
    expect(screen.getByTestId("settings-channels-tab")).toHaveTextContent("未配置 SETTINGS_ENCRYPTION_KEY");
  });
});
