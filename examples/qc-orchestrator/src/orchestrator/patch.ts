import { own, type EngineConfig } from "../engine/types.js";
import type { Patch } from "./proposal.js";

export interface ScopeRules {
  /** Return fields the agent may map to or set parsers for. */
  readonly allowedFields: readonly string[];
}

/** Returns the reasons a proposal is out of scope; empty means it may be tried. */
export function scopeViolations(patches: readonly Patch[], config: EngineConfig, rules: ScopeRules): string[] {
  const violations: string[] = [];
  const fedFields = new Set(Object.values(config.fieldMap));
  for (const p of patches) {
    if (!rules.allowedFields.includes(p.field)) violations.push(`${p.op} targets field "${p.field}", which is not allowed`);
    if (p.op === "setParser" && config.computedFields.includes(p.field)) {
      violations.push(`setParser on computed field "${p.field}" is not allowed`);
    }
    if (p.op === "mapSourceLine") {
      if (own(config.fieldMap, p.sourceLine) !== undefined) violations.push(`"${p.sourceLine}" is already mapped; remapping needs a person`);
      if (fedFields.has(p.field)) violations.push(`${p.field} already has a source line; a second one needs a person`);
      if (config.computedFields.includes(p.field)) violations.push(`mapping onto computed field "${p.field}" is not allowed`);
      fedFields.add(p.field);
    }
  }
  return violations;
}

/** Produces the next config version. The input config is never mutated. */
export function applyPatches(config: EngineConfig, patches: readonly Patch[]): EngineConfig {
  const fieldMap = { ...config.fieldMap };
  const parsers = { ...config.parsers };
  for (const p of patches) {
    if (p.op === "mapSourceLine") fieldMap[p.sourceLine] = p.field;
    else parsers[p.field] = p.parser;
  }
  return { version: config.version + 1, fieldMap, parsers, computedFields: config.computedFields };
}
