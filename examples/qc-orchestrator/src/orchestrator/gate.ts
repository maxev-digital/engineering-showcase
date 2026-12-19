import { runBatch } from "../engine/engine.js";
import type { BatchItem, EngineConfig, ReturnStatus } from "../engine/types.js";

/** A case whose right answer a person has confirmed. Any candidate config must still get it right. */
export interface GoldenCase {
  readonly name: string;
  readonly item: BatchItem;
  readonly expectedStatus: ReturnStatus;
  readonly expectedCorrections: Readonly<Record<string, number | string>>;
}

export interface GateResult {
  readonly passed: boolean;
  readonly failures: readonly string[];
}

export function runGate(config: EngineConfig, cases: readonly GoldenCase[]): GateResult {
  const failures: string[] = [];
  for (const c of cases) {
    const [result] = runBatch(config, [c.item]).results;
    if (result === undefined) {
      failures.push(`${c.name}: no result`);
      continue;
    }
    if (result.status !== c.expectedStatus) failures.push(`${c.name}: status ${result.status}, expected ${c.expectedStatus}`);
    const got = Object.fromEntries(result.corrections.map((x) => [x.field, x.to]));
    if (JSON.stringify(sortKeys(got)) !== JSON.stringify(sortKeys(c.expectedCorrections))) {
      failures.push(`${c.name}: corrections ${JSON.stringify(got)}, expected ${JSON.stringify(c.expectedCorrections)}`);
    }
  }
  return { passed: failures.length === 0, failures };
}

function sortKeys(o: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(o).sort(([a], [b]) => a.localeCompare(b)));
}
