import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
const pushSpy = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushSpy }),
  usePathname: () => "/",
}));

import CommandPalette from "@/components/CommandPalette";
import RuntimeConfigCard from "@/components/RuntimeConfigCard";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U04 shortcut help modal", () => {
  it("opens with ? outside inputs, ignores ? inside inputs, closes with Esc", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).includes("/api/v1/auth/me")) {
          return jsonResponse({ auth_required: false, authenticated: false });
        }
        return jsonResponse({});
      }),
    );
    render(<CommandPalette />);

    fireEvent.keyDown(window, { key: "?" });
    await waitFor(() => expect(screen.getByTestId("shortcut-help-modal")).toBeInTheDocument());
    expect(screen.getByText("⌘K / Ctrl+K")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("shortcut-help-modal")).toBeNull());

    // Open palette then type ? in input -> help must NOT open
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }));
    });
    await waitFor(() => expect(screen.getByTestId("command-input")).toBeInTheDocument());
    fireEvent.change(screen.getByTestId("command-input"), { target: { value: "?" } });
    expect(screen.queryByTestId("shortcut-help-modal")).toBeNull();
  });
});

describe("U04 runtime config badges", () => {
  it("renders whitelisted runtime switches", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({
          app_version: "0.13.0",
          auth_required: false,
          auto_sync_enabled: false,
          auto_sync_quality_audit_enabled: false,
          realtime_quotes_mode: "disabled",
          alert_cooldown_backend: "memory",
          request_log_slow_ms: 0,
          rate_limit_enabled: false,
        }),
      ),
    );
    render(<RuntimeConfigCard />);
    await waitFor(() => expect(screen.getByTestId("runtime-config-card")).toHaveTextContent("memory"));
    expect(screen.getByTestId("runtime-config-card")).toHaveTextContent("v0.13.0");
    expect(screen.getByTestId("runtime-config-card")).toHaveTextContent("0ms");
  });
});
