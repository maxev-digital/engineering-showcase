import type { FieldValue, ParserName } from "./types.js";

export class ParseError extends Error {
  constructor(
    readonly parser: ParserName,
    readonly raw: string,
  ) {
    super(`"${raw}" is not a valid ${parser} value`);
    this.name = "ParseError";
  }
}

const CURRENCY = /^-?(\d{1,3}(,\d{3})+|\d+)(\.\d{1,2})?$/;
const INTEGER = /^-?\d+$/;

/** "$98,000.50" -> 98000.5, "(1,200)" -> -1200. Rejects anything ambiguous instead of guessing. */
function parseCurrency(raw: string): number {
  const trimmed = raw.trim();
  const negative = /^\(.*\)$/.test(trimmed);
  const inner = trimmed.replace(/^\((.*)\)$/, "$1").replace(/^\$|(?<=^-)\$/, "").trim();
  if (!CURRENCY.test(inner) || (negative && inner.startsWith("-"))) throw new ParseError("currency", raw);
  const value = Math.round(Number(inner.replace(/,/g, "")) * 100) / 100;
  return negative ? -value : value;
}

function parseInteger(raw: string): number {
  const cleaned = raw.trim();
  if (!INTEGER.test(cleaned)) throw new ParseError("integer", raw);
  return Number(cleaned);
}

export function parseValue(parser: ParserName, raw: string): FieldValue {
  switch (parser) {
    case "currency":
      return parseCurrency(raw);
    case "integer":
      return parseInteger(raw);
    case "text":
      return raw.trim();
  }
}

/** Numbers match to the cent; text matches case-insensitively after trimming. */
export function valuesMatch(a: FieldValue, b: FieldValue | undefined): boolean {
  if (b === undefined) return false;
  if (typeof a === "number" && typeof b === "number") return Math.abs(a - b) < 0.005;
  return String(a).trim().toLowerCase() === String(b).trim().toLowerCase();
}
