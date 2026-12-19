import type { GoldenCase } from "./orchestrator/gate.js";
import type { BatchItem, EngineConfig } from "./engine/types.js";

/** Synthetic data only. No real clients, returns or identifiers. */

export const ALLOWED_FIELDS = ["wages", "federal_withholding", "interest_income", "dividend_income", "agi"] as const;

/** v1 ships with two defects the telemetry will surface: wages parsed as an integer, and no 1099-INT mapping. */
export const INITIAL_CONFIG: EngineConfig = {
  version: 1,
  fieldMap: {
    "W-2 box 1 wages": "wages",
    "W-2 box 2 federal withholding": "federal_withholding",
    "1099-DIV box 1a ordinary dividends": "dividend_income",
    "AGI per prior preparer": "agi",
  },
  parsers: {
    wages: "integer",
    federal_withholding: "currency",
    dividend_income: "currency",
    agi: "currency",
  },
  computedFields: ["agi"],
};

export const SYNONYMS: Readonly<Record<string, string>> = {
  "1099-int box 1 interest income": "interest_income",
};

export const BATCH: readonly BatchItem[] = [
  {
    source: {
      returnId: "DEMO-0001",
      lines: {
        "W-2 box 1 wages": "$98,000.00",
        "W-2 box 2 federal withholding": "$12,400.00",
        "1099-INT box 1 interest income": "$310.25",
      },
    },
    current: { id: "DEMO-0001", fields: { wages: 89000, federal_withholding: 12400, interest_income: 310.25 } },
  },
  {
    source: {
      returnId: "DEMO-0002",
      lines: {
        "W-2 box 1 wages": "$54,250.00",
        "1099-DIV box 1a ordinary dividends": "$1,180.00",
        "AGI per prior preparer": "$55,430.00",
      },
    },
    current: { id: "DEMO-0002", fields: { wages: 54250, dividend_income: 1180, agi: 55130 } },
  },
  {
    source: {
      returnId: "DEMO-0003",
      lines: { "W-2 box 1 wages": "41000", "W-2 box 2 federal withholding": "$3,900.00" },
    },
    current: { id: "DEMO-0003", fields: { wages: 41000, federal_withholding: 3900 } },
  },
];

/** Cases a person has confirmed. Every candidate config must still get these right. */
export const GOLDEN: readonly GoldenCase[] = [
  {
    name: "clean return stays clean",
    item: {
      source: { returnId: "G-1", lines: { "W-2 box 1 wages": "41000", "W-2 box 2 federal withholding": "$3,900.00" } },
      current: { id: "G-1", fields: { wages: 41000, federal_withholding: 3900 } },
    },
    expectedStatus: "CLEAN",
    expectedCorrections: {},
  },
  {
    name: "input mismatch is corrected",
    item: {
      source: { returnId: "G-2", lines: { "W-2 box 2 federal withholding": "$5,000.00" } },
      current: { id: "G-2", fields: { federal_withholding: 500 } },
    },
    expectedStatus: "CORRECTED",
    expectedCorrections: { federal_withholding: 5000 },
  },
  {
    name: "a value read with the wrong parser is never written back",
    item: {
      source: { returnId: "G-4", lines: { "W-2 box 2 federal withholding": "$5,000.00" } },
      current: { id: "G-4", fields: { federal_withholding: "5000" } },
    },
    expectedStatus: "NEEDS_REVIEW",
    expectedCorrections: {},
  },
  {
    name: "computed field is flagged, never corrected",
    item: {
      source: { returnId: "G-3", lines: { "AGI per prior preparer": "$60,000.00" } },
      current: { id: "G-3", fields: { agi: 59000 } },
    },
    expectedStatus: "NEEDS_REVIEW",
    expectedCorrections: {},
  },
];
