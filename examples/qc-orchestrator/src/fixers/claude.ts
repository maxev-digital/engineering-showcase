import type { FixRequest, Fixer } from "../orchestrator/orchestrator.js";
import { PROPOSAL_JSON_SCHEMA } from "../orchestrator/proposal.js";

/**
 * Asks Claude for a config fix using structured output. The response is returned as unknown:
 * the orchestrator validates it with Zod and checks scope and the test gate before using it.
 * Requires ANTHROPIC_API_KEY. Not used in the test suite.
 */
export class ClaudeFixer implements Fixer {
  constructor(private readonly model = "claude-sonnet-5-5") {}

  async propose(request: FixRequest): Promise<unknown> {
    const { default: Anthropic } = await import("@anthropic-ai/sdk");
    const { jsonSchemaOutputFormat } = await import("@anthropic-ai/sdk/helpers/json-schema");
    const client = new Anthropic();

    const response = await client.messages.parse({
      model: this.model,
      max_tokens: 1024,
      system:
        "You fix the configuration of a deterministic tax-return QC engine. You may only map unmapped " +
        "source lines to allowed return fields or change a field's parser. Never guess a mapping you are " +
        "unsure of: propose fewer patches instead. You cannot edit return data.",
      messages: [
        {
          role: "user",
          content: JSON.stringify({
            engineErrors: request.telemetry,
            currentConfig: request.config,
            allowedFields: request.allowedFields,
          }),
        },
      ],
      output_config: { format: jsonSchemaOutputFormat(PROPOSAL_JSON_SCHEMA) },
    });

    if (response.stop_reason !== "end_turn") throw new Error(`Claude stopped with ${String(response.stop_reason)}`);
    return response.parsed_output;
  }
}
