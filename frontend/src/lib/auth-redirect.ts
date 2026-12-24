// Phase U Stage 1: safe internal redirect targets (prevent open redirects).

export function isSafeNextPath(value: string | null | undefined): boolean {
  if (!value) return false;
  if (!value.startsWith("/")) return false;
  if (value.startsWith("//")) return false;
  if (value.startsWith("/\\")) return false;
  if (value.includes("\n") || value.includes("\r")) return false;
  return true;
}

export function sanitizeNextPath(value: string | null | undefined, fallback = "/"): string {
  return isSafeNextPath(value) ? (value as string) : fallback;
}

export function buildLoginHref(nextPath: string): string {
  const safe = sanitizeNextPath(nextPath, "/");
  if (safe === "/") return "/login";
  return `/login?next=${encodeURIComponent(safe)}`;
}
