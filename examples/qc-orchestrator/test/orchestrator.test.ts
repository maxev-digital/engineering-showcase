import { describe, expect, it } from "vitest";
import { runBatch } from "../src/engine/engine.js";
import { RuleBasedFixer } from "../src/fixers/rule-based.js";
import { ALLOWED_FIELDS, BATCH, GOLDEN, INITIAL_CONFIG, SYNONYMS } from "../src/fixtures.js";
import { changedCorrections, orchestrate, type Fixer } from "../src/orchestrator/orchestrator.js";
import { PARSER_NAMES } from "../src/engine/types.js";
import { PROPOSAL_JSON_SCHEMA, PatchSchema } from "../src/orchestrator/proposal.js";

const base = { golden: GOLDEN, maxAttempts: 3, allowedFields: ALLOWED_FIELDS };
const fixed = (value: unknown): Fixer => ({ propose: async () => value });

describe("orchestrate", () => {
  it("fixes the engine config until the batch runs with no engine errors", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, { ...base, fixer: new RuleBasedFixer(SYNONYMS) });
    expect(outcome.status).toBe("CLEAN");
    expect(outcome.config.version).toBe(3);
    expect(outcome.history.map((h) => h.engineErrors)).toEqual([3, 1, 0]);
    expect(outcome.config.parsers.interest_income).toBe("currency");
    expect(outcome.config.parsers.wages).toBe("currency");
    expect(outcome.config.fieldMap["1099-INT box 1 interest income"]).toBe("interest_income");

    const results = runBatch(outcome.config, BATCH).results;
    expect(results.map((r) => r.status)).toEqual(["CORRECTED", "NEEDS_REVIEW", "CLEAN"]);
  });

  it("never changes return data, only config", async () => {
    const before = JSON.stringify(BATCH);
    await orchestrate(INITIAL_CONFIG, BATCH, { ...base, fixer: new RuleBasedFixer(SYNONYMS) });
    expect(JSON.stringify(BATCH)).toBe(before);
  });

  it("halts on a proposal that fails schema validation", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({ patches: [{ op: "editReturn", returnId: "DEMO-0001", field: "wages", value: 1 }], rationale: "x" }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("INVALID_PROPOSAL");
    expect(outcome.config).toBe(INITIAL_CONFIG);
  });

  it("halts when a patch targets a field outside the allowed set", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({ patches: [{ op: "setParser", field: "ssn", parser: "text" }], rationale: "x" }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("OUT_OF_SCOPE");
  });

  it("halts when a patch would change how a computed field is read", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({ patches: [{ op: "setParser", field: "agi", parser: "text" }], rationale: "x" }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("OUT_OF_SCOPE");
  });

  it("discards a candidate that breaks a golden case", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({ patches: [{ op: "setParser", field: "federal_withholding", parser: "integer" }], rationale: "x" }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("GATE_FAILED");
    expect(outcome.config).toBe(INITIAL_CONFIG);
  });

  it("halts when a fix does not reduce engine errors", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({ patches: [{ op: "setParser", field: "dividend_income", parser: "currency" }], rationale: "no-op" }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("NO_PROGRESS");
  });

  it("stops at the attempt limit", async () => {
    let calls = 0;
    const oneAtATime: Fixer = {
      propose: async (req) => {
        calls++;
        const proposal = (await new RuleBasedFixer(SYNONYMS).propose(req)) as { patches: unknown[] };
        return { patches: proposal.patches.slice(0, 1), rationale: "one fix per attempt" };
      },
    };
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, { ...base, maxAttempts: 1, fixer: oneAtATime });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("ATTEMPT_LIMIT");
    expect(calls).toBe(1);
  });

  it("rejects a second source line onto a field that already has one (the review's corrupting probe)", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({
        patches: [
          { op: "setParser", field: "wages", parser: "currency" },
          { op: "mapSourceLine", sourceLine: "1099-INT box 1 interest income", field: "wages" },
        ],
        rationale: "x",
      }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("OUT_OF_SCOPE");
    expect(outcome.config).toBe(INITIAL_CONFIG);
  });

  it("rejects mapping a line onto a computed field", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: fixed({ patches: [{ op: "mapSourceLine", sourceLine: "1099-INT box 1 interest income", field: "agi" }], rationale: "x" }),
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("OUT_OF_SCOPE");
  });

  it("hands the batch to a person when the fixer throws", async () => {
    const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
      ...base,
      fixer: { propose: async () => { throw new Error("api down"); } },
    });
    expect(outcome.status === "HALTED" && outcome.reason).toBe("FIXER_ERROR");
    expect(outcome.status === "HALTED" && outcome.detail).toBe("api down");
  });
});

describe("changedCorrections", () => {
  const result = (to: number) => ({
    configVersion: 1,
    telemetry: [],
    results: [{ returnId: "R", findings: [], corrections: [{ returnId: "R", field: "wages", from: 1, to }], status: "CORRECTED" as const, reviewReasons: [] }],
  });
  const none = { configVersion: 2, telemetry: [], results: [{ returnId: "R", findings: [], corrections: [], status: "CLEAN" as const, reviewReasons: [] }] };

  it("allows new corrections but flags changed or dropped ones", () => {
    expect(changedCorrections(none, result(5))).toEqual([]);
    expect(changedCorrections(result(5), result(5))).toEqual([]);
    expect(changedCorrections(result(5), result(6))).toHaveLength(1);
    expect(changedCorrections(result(5), none)).toHaveLength(1);
  });
});

describe("proposal schemas", () => {
  it("keep the JSON Schema sent to the model in step with the Zod schema", () => {
    const [mapOp, parserOp] = PROPOSAL_JSON_SCHEMA.properties.patches.items.anyOf;
    expect([...parserOp.properties.parser.enum]).toEqual([...PARSER_NAMES]);
    expect([mapOp.properties.op.enum[0], parserOp.properties.op.enum[0]].sort()).toEqual(
      PatchSchema.options.map((o) => o.shape.op.value).sort(),
    );
    expect(Object.keys(mapOp.properties).sort()).toEqual(Object.keys(PatchSchema.options[0].shape).sort());
    expect(Object.keys(parserOp.properties).sort()).toEqual(Object.keys(PatchSchema.options[1].shape).sort());
  });
});
