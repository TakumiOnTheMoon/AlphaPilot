import type { Metadata } from "next";
import AuthGate from "@/components/AuthGate";
import CommandPalette from "@/components/CommandPalette";
import { Nav } from "@/components/Nav";
import StatusIsland from "@/components/StatusIsland";
import { ThemeProvider } from "@/components/ThemeProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "AlphaPilot — 量化投研终端",
  description: "AlphaPilot 离线级量化投研、多账户账本与决策闭环终端",
};

// Prevent dark-mode flash before React hydrates: resolve stored/system theme first.
const THEME_BOOTSTRAP_SCRIPT = `(function(){try{var k='alphapilot-theme';var m=localStorage.getItem(k)||'system';var d=m==='dark'||(m==='system'&&window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches);var r=d?'dark':'light';var e=document.documentElement;e.classList.toggle('dark',d);e.dataset.theme=r;e.style.colorScheme=r;}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP_SCRIPT }} />
      </head>
      <body className="min-h-screen bg-[var(--ap-bg)] text-[var(--ap-fg)] antialiased">
        <ThemeProvider>
          <Nav />
          <StatusIsland />
          <CommandPalette />
          <div className="min-h-[calc(100vh-3.5rem)] lg:pl-60">
            <AuthGate>{children}</AuthGate>
          </div>
        </ThemeProvider>
      </body>
    </html>
  );
}


