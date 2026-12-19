import { applyCorrections, runBatch } from "./engine/engine.js";
import { ClaudeFixer } from "./fixers/claude.js";
import { RuleBasedFixer } from "./fixers/rule-based.js";
import { ALLOWED_FIELDS, BATCH, GOLDEN, INITIAL_CONFIG, SYNONYMS } from "./fixtures.js";
import { orchestrate } from "./orchestrator/orchestrator.js";

const useClaude = process.argv.includes("--claude");
const fixer = useClaude ? new ClaudeFixer() : new RuleBasedFixer(SYNONYMS);

const outcome = await orchestrate(INITIAL_CONFIG, BATCH, {
  fixer,
  golden: GOLDEN,
  maxAttempts: 3,
  allowedFields: ALLOWED_FIELDS,
});

console.log(`fixer: ${useClaude ? "Claude" : "rule-based"}\n`);
for (const h of outcome.history) {
  const patches = h.patches?.map((p) => JSON.stringify(p)).join(", ") ?? "-";
  console.log(`attempt ${h.attempt}  config v${h.configVersion}  engine errors ${h.engineErrors}  patches ${patches}${h.note ? `  (${h.note})` : ""}`);
}
console.log(`\norchestrator: ${outcome.status}${outcome.status === "HALTED" ? ` (${outcome.reason}: ${outcome.detail})` : ""}`);

const final = runBatch(outcome.config, BATCH);
for (const r of final.results) {
  console.log(`\n${r.returnId}  ${r.status}`);
  for (const c of r.corrections) console.log(`  correct ${c.field}: ${String(c.from)} -> ${String(c.to)}`);
  for (const reason of r.reviewReasons) console.log(`  review: ${reason}`);
  const item = BATCH.find((b) => b.current.id === r.returnId);
  if (item && r.status === "CORRECTED") console.log(`  written back: ${JSON.stringify(applyCorrections(item.current, r.corrections).fields)}`);
}
