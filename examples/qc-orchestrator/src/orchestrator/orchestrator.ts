import { runBatch } from "../engine/engine.js";
import type { BatchItem, EngineConfig, TelemetryEvent } from "../engine/types.js";
import { runGate, type GoldenCase } from "./gate.js";
import { applyPatches, scopeViolations, type ScopeRules } from "./patch.js";
import { ProposalSchema, type Patch } from "./proposal.js";

export interface FixRequest {
  readonly telemetry: readonly TelemetryEvent[];
  readonly config: EngineConfig;
  readonly allowedFields: readonly string[];
}

/** The agent. Its output is untyped on purpose: the orchestrator validates it before using it. */
export interface Fixer {
  propose(request: FixRequest): Promise<unknown>;
}

export type HaltReason = "ATTEMPT_LIMIT" | "NO_PROGRESS" | "INVALID_PROPOSAL" | "OUT_OF_SCOPE" | "GATE_FAILED";

export interface AttemptRecord {
  readonly attempt: number;
  readonly configVersion: number;
  readonly engineErrors: number;
  readonly patches?: readonly Patch[];
  readonly note?: string;
}

export type Outcome =
  | { readonly status: "CLEAN"; readonly config: EngineConfig; readonly history: readonly AttemptRecord[] }
  | {
      readonly status: "HALTED";
      readonly reason: HaltReason;
      readonly detail: string;
      readonly config: EngineConfig;
      readonly history: readonly AttemptRecord[];
    };

export interface OrchestratorOptions extends ScopeRules {
  readonly fixer: Fixer;
  readonly golden: readonly GoldenCase[];
  /** Fix attempts before a person takes over. */
  readonly maxAttempts: number;
}

/**
 * Runs the batch, reads engine telemetry, asks the agent for a config fix, and reruns until
 * the engine reports no errors. Every exit that is not CLEAN hands the batch to a person, and
 * the last config that passed the gate is what gets returned, never an unverified candidate.
 */
export async function orchestrate(
  initial: EngineConfig,
  batch: readonly BatchItem[],
  options: OrchestratorOptions,
): Promise<Outcome> {
  const history: AttemptRecord[] = [];
  let config = initial;
  let previousErrors: number | undefined;

  const halt = (reason: HaltReason, detail: string): Outcome => ({ status: "HALTED", reason, detail, config, history });

  for (let attempt = 1; ; attempt++) {
    const { telemetry } = runBatch(config, batch);
    const record = { attempt, configVersion: config.version, engineErrors: telemetry.length };

    if (telemetry.length === 0) {
      history.push(record);
      return { status: "CLEAN", config, history };
    }
    if (previousErrors !== undefined && telemetry.length >= previousErrors) {
      history.push(record);
      return halt("NO_PROGRESS", `errors went from ${previousErrors} to ${telemetry.length}`);
    }
    if (attempt > options.maxAttempts) {
      history.push(record);
      return halt("ATTEMPT_LIMIT", `${telemetry.length} engine errors left after ${options.maxAttempts} attempts`);
    }
    previousErrors = telemetry.length;

    const raw = await options.fixer.propose({ telemetry, config, allowedFields: options.allowedFields });
    const parsed = ProposalSchema.safeParse(raw);
    if (!parsed.success) {
      history.push({ ...record, note: "proposal rejected by schema" });
      return halt("INVALID_PROPOSAL", parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`).join("; "));
    }

    const { patches } = parsed.data;
    const violations = scopeViolations(patches, config, options);
    if (violations.length > 0) {
      history.push({ ...record, patches, note: "proposal out of scope" });
      return halt("OUT_OF_SCOPE", violations.join("; "));
    }

    const candidate = applyPatches(config, patches);
    const gate = runGate(candidate, options.golden);
    if (!gate.passed) {
      history.push({ ...record, patches, note: "candidate failed the test gate and was discarded" });
      return halt("GATE_FAILED", gate.failures.join("; "));
    }

    history.push({ ...record, patches });
    config = candidate;
  }
}
