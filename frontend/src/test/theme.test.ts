import { describe, expect, it } from "vitest";
import {
  applyThemeToDocument,
  resolveTheme,
  systemPrefersDark,
  THEME_STORAGE_KEY,
} from "@/components/ThemeProvider";

describe("theme system helpers", () => {
  it("resolves system/light/dark modes deterministically", () => {
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(THEME_STORAGE_KEY).toBe("alphapilot-theme");
  });

  it("applies theme classes and data-theme to the document root", () => {
    applyThemeToDocument("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(document.documentElement.dataset.theme).toBe("dark");
    applyThemeToDocument("light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(typeof systemPrefersDark()).toBe("boolean");
  });
});
