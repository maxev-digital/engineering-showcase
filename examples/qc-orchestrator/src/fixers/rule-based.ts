import type { FixRequest, Fixer } from "../orchestrator/orchestrator.js";
import type { Patch } from "../orchestrator/proposal.js";

/**
 * A deterministic stand-in for the model, used in tests and the offline demo. It knows a
 * short synonym table and one parser rule, which is enough to show the loop end to end.
 */
export class RuleBasedFixer implements Fixer {
  constructor(private readonly synonyms: Readonly<Record<string, string>>) {}

  async propose({ telemetry, config }: FixRequest): Promise<unknown> {
    const patches: Patch[] = [];
    const seen = new Set<string>();
    for (const e of telemetry) {
      const key = `${e.code}:${e.sourceLine}:${e.field ?? ""}`;
      if (seen.has(key)) continue;
      seen.add(key);
      if (e.code === "UNMAPPED_SOURCE_LINE") {
        const field = this.synonyms[e.sourceLine.toLowerCase()];
        if (field !== undefined) patches.push({ op: "mapSourceLine", sourceLine: e.sourceLine, field });
      } else if ((e.code === "PARSE_ERROR" || e.code === "TYPE_MISMATCH") && e.field !== undefined && /^\(?\$?[\d,]+(\.\d{1,2})?\)?$/.test(e.raw.trim())) {
        if (config.parsers[e.field] !== "currency") patches.push({ op: "setParser", field: e.field, parser: "currency" });
      }
    }
    return { patches, rationale: `rule-based fixes for ${telemetry.length} engine errors` };
  }
}
