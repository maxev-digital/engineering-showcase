/** Shared types for the QC engine. All data in this example is synthetic. */

export type FieldValue = number | string;

/** What the client's source documents say, as raw labelled lines (e.g. "W-2 box 1 wages" -> "$98,000.00"). */
export interface SourceDocument {
  readonly returnId: string;
  readonly lines: Readonly<Record<string, string>>;
}

/** The return as it currently sits in the tax system. */
export interface TaxReturn {
  readonly id: string;
  readonly fields: Readonly<Record<string, FieldValue>>;
}

export const PARSER_NAMES = ["currency", "integer", "text"] as const;
export type ParserName = (typeof PARSER_NAMES)[number];

/**
 * The engine's behaviour lives in this config, not in code paths. It is the only thing the
 * orchestrator is allowed to change: never the returns, never the source documents.
 */
export interface EngineConfig {
  readonly version: number;
  /** Source line label -> return field. */
  readonly fieldMap: Readonly<Record<string, string>>;
  /** Return field -> parser used to read its source value. Unlisted fields use "text". */
  readonly parsers: Readonly<Record<string, ParserName>>;
  /** Fields the tax system computes (AGI, total tax). Compared, never corrected. */
  readonly computedFields: readonly string[];
}

export type FindingKind = "MATCH" | "MISMATCH" | "COMPUTED_DIFF";

export interface Finding {
  readonly returnId: string;
  readonly field: string;
  readonly expected: FieldValue;
  readonly actual: FieldValue | undefined;
  readonly kind: FindingKind;
}

/** Errors in the engine itself (its config), as opposed to errors in a return. */
/** TYPE_MISMATCH: the source and the return hold different types, so the parser for that field is wrong. */
/** DUPLICATE_FIELD: two source lines feed one field, so the engine cannot know which value is right. */
export type TelemetryCode = "UNMAPPED_SOURCE_LINE" | "PARSE_ERROR" | "TYPE_MISMATCH" | "DUPLICATE_FIELD";

/** Own-property lookup, so keys like "constructor" never resolve to Object.prototype members. */
export function own<T>(record: Readonly<Record<string, T>>, key: string): T | undefined {
  return Object.hasOwn(record, key) ? record[key] : undefined;
}

export interface TelemetryEvent {
  readonly returnId: string;
  readonly code: TelemetryCode;
  readonly sourceLine: string;
  readonly field?: string;
  readonly raw: string;
}

export interface Correction {
  readonly returnId: string;
  readonly field: string;
  readonly from: FieldValue | undefined;
  readonly to: FieldValue;
}

export type ReturnStatus = "CLEAN" | "CORRECTED" | "NEEDS_REVIEW";

export interface ReturnResult {
  readonly returnId: string;
  readonly findings: readonly Finding[];
  readonly corrections: readonly Correction[];
  readonly status: ReturnStatus;
  readonly reviewReasons: readonly string[];
}

export interface BatchItem {
  readonly source: SourceDocument;
  readonly current: TaxReturn;
}

export interface BatchResult {
  readonly configVersion: number;
  readonly results: readonly ReturnResult[];
  readonly telemetry: readonly TelemetryEvent[];
}
