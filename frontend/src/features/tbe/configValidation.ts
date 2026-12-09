// Live form validation for a TBE configuration. This mirrors the server's rules (weights sum to
// 100, non-negative; severity weights and completeness credits in [0, 1]) only to give immediate
// feedback; the backend validates again on save and computes every score itself (P2).
import type { TbeConfigBody } from "@/api/types";

const SCALE = 6;
const DECIMAL = /^\d+(\.\d+)?$/;

/** Non-negative decimal string -> integer micro-units (exact, no floating point), or null. */
function toUnits(text: string): number | null {
  const s = text.trim();
  if (!DECIMAL.test(s)) return null;
  const [int = "0", frac = ""] = s.split(".");
  if (frac.length > SCALE) return null;
  const n = Number(int + frac.padEnd(SCALE, "0"));
  return Number.isSafeInteger(n) ? n : null;
}

function fromUnits(n: number): string {
  const s = String(n).padStart(SCALE + 1, "0");
  const int = s.slice(0, -SCALE);
  const frac = s.slice(-SCALE).replace(/0+$/, "");
  return frac ? `${int}.${frac}` : int;
}

const ONE = 10 ** SCALE;
const HUNDRED = 100 * ONE;

export interface ConfigCheck {
  errors: Record<string, string>;
  weightSum: string | null;
  ok: boolean;
}

export function checkConfig(body: TbeConfigBody): ConfigCheck {
  const errors: Record<string, string> = {};
  if (!body.name.trim()) errors.name = "A name is required.";

  let sum = 0;
  let sumValid = true;
  for (const [key, value] of Object.entries(body.weights)) {
    const u = toUnits(value);
    if (u === null) {
      errors[`weights.${key}`] = "Enter a non-negative number.";
      sumValid = false;
    } else sum += u;
  }
  const weightSum = sumValid ? fromUnits(sum) : null;
  if (sumValid && sum !== HUNDRED) errors.weights = `Weights must sum to 100 (currently ${weightSum}).`;

  const unitRange = (group: "severity_weights" | "completeness_credit") => {
    for (const [key, value] of Object.entries(body[group])) {
      const u = toUnits(value);
      if (u === null || u > ONE) errors[`${group}.${key}`] = "Enter a number from 0 to 1.";
    }
  };
  unitRange("severity_weights");
  unitRange("completeness_credit");

  return { errors, weightSum, ok: Object.keys(errors).length === 0 };
}
