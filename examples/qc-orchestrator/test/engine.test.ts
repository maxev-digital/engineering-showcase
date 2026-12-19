import { describe, expect, it } from "vitest";
import { applyCorrections, checkReturn, runBatch } from "../src/engine/engine.js";
import { ParseError, parseValue } from "../src/engine/parse.js";
import { BATCH, INITIAL_CONFIG } from "../src/fixtures.js";
import type { EngineConfig } from "../src/engine/types.js";

describe("parseValue", () => {
  it("reads currency with symbols, commas and parentheses", () => {
    expect(parseValue("currency", "$98,000.50")).toBe(98000.5);
    expect(parseValue("currency", "(1,200)")).toBe(-1200);
    expect(parseValue("currency", " 310.25 ")).toBe(310.25);
  });

  it("rejects ambiguous values instead of guessing", () => {
    expect(() => parseValue("currency", "98k")).toThrow(ParseError);
    expect(() => parseValue("currency", "1.234,56")).toThrow(ParseError);
    expect(() => parseValue("integer", "$98,000")).toThrow(ParseError);
    expect(() => parseValue("currency", "1,2,3")).toThrow(ParseError);
    expect(() => parseValue("currency", "($-5)")).toThrow(ParseError);
    expect(parseValue("currency", "-$1,234.50")).toBe(-1234.5);
  });
});

describe("checkReturn", () => {
  const config: EngineConfig = { ...INITIAL_CONFIG, parsers: { ...INITIAL_CONFIG.parsers, wages: "currency" } };

  it("corrects an input field that disagrees with the source", () => {
    const { result } = checkReturn(config, {
      source: { returnId: "R", lines: { "W-2 box 1 wages": "$50,000.00" } },
      current: { id: "R", fields: { wages: 5000 } },
    });
    expect(result.status).toBe("CORRECTED");
    expect(result.corrections).toEqual([{ returnId: "R", field: "wages", from: 5000, to: 50000 }]);
  });

  it("never corrects a computed field and sends it to review", () => {
    const { result } = checkReturn(config, {
      source: { returnId: "R", lines: { "AGI per prior preparer": "$70,000.00" } },
      current: { id: "R", fields: { agi: 69000 } },
    });
    expect(result.corrections).toEqual([]);
    expect(result.status).toBe("NEEDS_REVIEW");
    expect(result.findings[0]?.kind).toBe("COMPUTED_DIFF");
  });

  it("reports unmapped lines as engine telemetry, not as a clean pass", () => {
    const { result, telemetry } = checkReturn(config, {
      source: { returnId: "R", lines: { "Mystery box": "$1.00" } },
      current: { id: "R", fields: {} },
    });
    expect(result.status).toBe("NEEDS_REVIEW");
    expect(telemetry).toEqual([{ returnId: "R", code: "UNMAPPED_SOURCE_LINE", sourceLine: "Mystery box", raw: "$1.00" }]);
  });

  it("reports a type disagreement instead of correcting a number into a string", () => {
    const { result, telemetry } = checkReturn(INITIAL_CONFIG, {
      source: { returnId: "R", lines: { "W-2 box 1 wages": "41000" } },
      current: { id: "R", fields: { wages: "41000" } },
    });
    expect(result.corrections).toEqual([]);
    expect(result.status).toBe("NEEDS_REVIEW");
    expect(telemetry.map((t) => t.code)).toEqual(["TYPE_MISMATCH"]);
  });
});

describe("checkReturn guards", () => {
  const config: EngineConfig = {
    ...INITIAL_CONFIG,
    fieldMap: { ...INITIAL_CONFIG.fieldMap, "1099-INT box 1 interest income": "wages" },
    parsers: { ...INITIAL_CONFIG.parsers, wages: "currency" },
  };

  it("never writes back when two source lines feed one field", () => {
    const { result, telemetry } = checkReturn(config, {
      source: { returnId: "R", lines: { "W-2 box 1 wages": "$98,000.00", "1099-INT box 1 interest income": "$310.25" } },
      current: { id: "R", fields: { wages: 89000 } },
    });
    expect(result.corrections).toEqual([]);
    expect(result.status).toBe("NEEDS_REVIEW");
    expect(telemetry.map((t) => t.code)).toEqual(["DUPLICATE_FIELD"]);
  });

  it("treats prototype names as unmapped lines, not as config", () => {
    const { telemetry } = checkReturn(INITIAL_CONFIG, {
      source: { returnId: "R", lines: { constructor: "$1.00", toString: "2" } },
      current: { id: "R", fields: {} },
    });
    expect(telemetry.map((t) => t.code)).toEqual(["UNMAPPED_SOURCE_LINE", "UNMAPPED_SOURCE_LINE"]);
  });
});

describe("runBatch", () => {
  it("surfaces both shipped defects of the initial config", () => {
    const codes = runBatch(INITIAL_CONFIG, BATCH).telemetry.map((t) => t.code).sort();
    expect(codes).toEqual(["PARSE_ERROR", "PARSE_ERROR", "UNMAPPED_SOURCE_LINE"]);
  });

  it("does not mutate its inputs", () => {
    const before = JSON.stringify(BATCH);
    runBatch(INITIAL_CONFIG, BATCH);
    expect(JSON.stringify(BATCH)).toBe(before);
  });
});

describe("applyCorrections", () => {
  it("returns a new return and refuses corrections for another return", () => {
    const ret = { id: "A", fields: { wages: 1 } };
    expect(applyCorrections(ret, [{ returnId: "A", field: "wages", from: 1, to: 2 }]).fields.wages).toBe(2);
    expect(ret.fields.wages).toBe(1);
    expect(() => applyCorrections(ret, [{ returnId: "B", field: "wages", from: 1, to: 2 }])).toThrow();
  });
});
