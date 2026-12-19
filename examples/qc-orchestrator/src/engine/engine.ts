import { ParseError, parseValue, valuesMatch } from "./parse.js";
import type {
  BatchItem,
  BatchResult,
  Correction,
  EngineConfig,
  Finding,
  ReturnResult,
  ReturnStatus,
  TaxReturn,
  TelemetryEvent,
} from "./types.js";
import { own } from "./types.js";

interface CheckOutput {
  readonly result: ReturnResult;
  readonly telemetry: readonly TelemetryEvent[];
}

/** Checks one return against its source documents. Pure: reads its inputs, changes nothing. */
export function checkReturn(config: EngineConfig, item: BatchItem): CheckOutput {
  const { source, current } = item;
  const findings: Finding[] = [];
  const corrections: Correction[] = [];
  const telemetry: TelemetryEvent[] = [];
  const reviewReasons: string[] = [];
  const seenFields = new Map<string, string>();

  for (const [sourceLine, raw] of Object.entries(source.lines)) {
    const field = own(config.fieldMap, sourceLine);
    if (field === undefined) {
      telemetry.push({ returnId: source.returnId, code: "UNMAPPED_SOURCE_LINE", sourceLine, raw });
      reviewReasons.push(`source line "${sourceLine}" is not mapped, so it was not checked`);
      continue;
    }

    const firstLine = seenFields.get(field);
    if (firstLine !== undefined) {
      // Two lines feeding one field means a wrong mapping somewhere: never pick one silently.
      telemetry.push({ returnId: source.returnId, code: "DUPLICATE_FIELD", sourceLine, field, raw });
      reviewReasons.push(`"${sourceLine}" and "${firstLine}" both map to ${field}`);
      continue;
    }
    seenFields.set(field, sourceLine);

    const parser = own(config.parsers, field) ?? "text";
    let expected;
    try {
      expected = parseValue(parser, raw);
    } catch (error) {
      if (!(error instanceof ParseError)) throw error;
      telemetry.push({ returnId: source.returnId, code: "PARSE_ERROR", sourceLine, field, raw });
      reviewReasons.push(`could not read "${raw}" for ${field}`);
      continue;
    }

    const actual = own(current.fields, field);
    if (actual !== undefined && typeof actual !== typeof expected) {
      // Never "correct" a number into a string (or back): the config is wrong, not the return.
      telemetry.push({ returnId: source.returnId, code: "TYPE_MISMATCH", sourceLine, field, raw });
      reviewReasons.push(`${field} read as ${typeof expected} but the return holds a ${typeof actual}`);
      continue;
    }
    const computed = config.computedFields.includes(field);
    const kind = valuesMatch(expected, actual) ? "MATCH" : computed ? "COMPUTED_DIFF" : "MISMATCH";
    findings.push({ returnId: current.id, field, expected, actual, kind });

    if (kind === "MISMATCH") corrections.push({ returnId: current.id, field, from: actual, to: expected });
    if (kind === "COMPUTED_DIFF") {
      reviewReasons.push(`${field} is computed by the tax system: expected ${expected}, found ${String(actual)}`);
    }
  }

  const duplicated = new Set(telemetry.filter((t) => t.code === "DUPLICATE_FIELD").map((t) => t.field));
  const safeCorrections = corrections.filter((c) => !duplicated.has(c.field));
  corrections.length = 0;
  corrections.push(...safeCorrections);

  const status: ReturnStatus =
    reviewReasons.length > 0 ? "NEEDS_REVIEW" : corrections.length > 0 ? "CORRECTED" : "CLEAN";
  return { result: { returnId: current.id, findings, corrections, status, reviewReasons }, telemetry };
}

export function runBatch(config: EngineConfig, batch: readonly BatchItem[]): BatchResult {
  const outputs = batch.map((item) => checkReturn(config, item));
  return {
    configVersion: config.version,
    results: outputs.map((o) => o.result),
    telemetry: outputs.flatMap((o) => o.telemetry),
  };
}

/**
 * Writes corrections back. Only input fields ever reach this point: computed fields are
 * classified COMPUTED_DIFF and never become corrections. Returns a new object.
 */
export function applyCorrections(ret: TaxReturn, corrections: readonly Correction[]): TaxReturn {
  const fields = { ...ret.fields };
  for (const c of corrections) {
    if (c.returnId !== ret.id) throw new Error(`correction for ${c.returnId} applied to ${ret.id}`);
    fields[c.field] = c.to;
  }
  return { id: ret.id, fields };
}
