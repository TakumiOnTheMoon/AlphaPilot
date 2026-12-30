/**
 * U23: Bézier easing kernel (inspired by gre/bezier-easing) + terminal motion tokens.
 *
 * Uses Newton-Raphson with bisection fallback to project x∈[0,1] onto the
 * cubic Bézier curve defined by P1=(x1,y1), P2=(x2,y2), matching CSS
 * `transition-timing-function: cubic-bezier(...)`.
 *
 * Tuning rationale for a dense financial terminal:
 * - micro  160ms / snap   : immediate feedback, never blocks reading
 * - layout 240ms / layout : Motion-style shared-element glide, decelerating without overshoot
 * - tick   420ms / tick   : NumberFlow-style digit roll, fast start + long settle
 * - reveal 280ms / reveal : React Bits-style subtle entrance, low amplitude
 */
export type EasingFn = (progress: number) => number;

export function clamp01(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return value < 0 ? 0 : value > 1 ? 1 : value;
}

const NEWTON_ITERATIONS = 4;
const NEWTON_MIN_SLOPE = 0.001;
const SUBDIVISION_PRECISION = 1e-7;

function sampleCurveX(t: number, x1: number, x2: number): number {
  const c = 3 * x1;
  const b = 3 * (x2 - x1) - c;
  const a = 1 - c - b;
  return ((a * t + b) * t + c) * t;
}

function sampleCurveY(t: number, y1: number, y2: number): number {
  const c = 3 * y1;
  const b = 3 * (y2 - y1) - c;
  const a = 1 - c - b;
  return ((a * t + b) * t + c) * t;
}

function sampleCurveDerivativeX(t: number, x1: number, x2: number): number {
  const c = 3 * x1;
  const b = 3 * (x2 - x1) - c;
  const a = 1 - c - b;
  return (3 * a * t + 2 * b) * t + c;
}

function solveCurveX(x: number, x1: number, x2: number): number {
  let t = x;
  for (let i = 0; i < NEWTON_ITERATIONS; i += 1) {
    const slope = sampleCurveDerivativeX(t, x1, x2);
    if (Math.abs(slope) < NEWTON_MIN_SLOPE) break;
    const currentX = sampleCurveX(t, x1, x2) - x;
    if (Math.abs(currentX) < SUBDIVISION_PRECISION) return t;
    t -= currentX / slope;
  }
  // Only fall back to bisection if Newton did not converge (or slope was flat).
  if (Math.abs(sampleCurveX(t, x1, x2) - x) < SUBDIVISION_PRECISION) return t;
  let lo = 0;
  let hi = 1;
  t = x;
  for (let i = 0; i < 24; i += 1) {
    const currentX = sampleCurveX(t, x1, x2);
    if (Math.abs(currentX - x) < SUBDIVISION_PRECISION) return t;
    if (currentX < x) lo = t;
    else hi = t;
    t = (lo + hi) / 2;
  }
  return t;
}

export function cubicBezier(x1: number, y1: number, x2: number, y2: number): EasingFn {
  if (x1 < 0 || x1 > 1 || x2 < 0 || x2 > 1) {
    throw new RangeError("Bézier x control points must be within [0, 1]");
  }
  return (progress: number) => {
    const x = clamp01(progress);
    if (x === 0 || x === 1) return x;
    return sampleCurveY(solveCurveX(x, x1, x2), y1, y2);
  };
}

export const EASINGS = {
  snap: cubicBezier(0.2, 0, 0, 1),
  layout: cubicBezier(0.22, 1, 0.36, 1),
  tick: cubicBezier(0.16, 1, 0.3, 1),
  reveal: cubicBezier(0.22, 1, 0.36, 1),
  spring: cubicBezier(0.22, 1.2, 0.36, 1),
} as const;

export const EASING_CSS = {
  snap: "cubic-bezier(0.2, 0, 0, 1)",
  layout: "cubic-bezier(0.22, 1, 0.36, 1)",
  tick: "cubic-bezier(0.16, 1, 0.3, 1)",
  reveal: "cubic-bezier(0.22, 1, 0.36, 1)",
  spring: "cubic-bezier(0.22, 1.2, 0.36, 1)",
} as const;

export const DURATIONS_MS = {
  micro: 160,
  layout: 240,
  tick: 420,
  reveal: 280,
  success: 900,
} as const;

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
