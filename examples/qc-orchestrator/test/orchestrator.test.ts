import { describe, expect, it } from "vitest";
import { runBatch } from "../src/engine/engine.js";
import { RuleBasedFixer } from "../src/fixers/rule-based.js";
import { ALLOWED_FIELDS, BATCH, GOLDEN, INITIAL_CONFIG, SYNONYMS } from "../src/fixtures.js";
import { orchestrate, type Fixer } from "../src/orchestrator/orchestrator.js";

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
});
