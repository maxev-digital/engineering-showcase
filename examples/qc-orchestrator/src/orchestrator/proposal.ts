import { z } from "zod";
import { PARSER_NAMES } from "../engine/types.js";

/**
 * The only edits the agent can express. Both change engine config; there is no operation
 * that touches a return or a source document, so "edit only code, never data" is enforced
 * by the type, not by a prompt.
 */
export const PatchSchema = z.discriminatedUnion("op", [
  z.object({ op: z.literal("mapSourceLine"), sourceLine: z.string().min(1).max(200), field: z.string().min(1).max(100) }).strict(),
  z.object({ op: z.literal("setParser"), field: z.string().min(1).max(100), parser: z.enum(PARSER_NAMES) }).strict(),
]);

export const ProposalSchema = z
  .object({
    patches: z.array(PatchSchema).min(1).max(10),
    rationale: z.string().min(1).max(2000),
  })
  .strict();

export type Patch = z.infer<typeof PatchSchema>;
export type Proposal = z.infer<typeof ProposalSchema>;

/** The same contract as JSON Schema, for model structured output. Validated again with Zod on return. */
export const PROPOSAL_JSON_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["patches", "rationale"],
  properties: {
    rationale: { type: "string" },
    patches: {
      type: "array",
      items: {
        anyOf: [
          {
            type: "object",
            additionalProperties: false,
            required: ["op", "sourceLine", "field"],
            properties: { op: { type: "string", enum: ["mapSourceLine"] }, sourceLine: { type: "string" }, field: { type: "string" } },
          },
          {
            type: "object",
            additionalProperties: false,
            required: ["op", "field", "parser"],
            properties: { op: { type: "string", enum: ["setParser"] }, field: { type: "string" }, parser: { type: "string", enum: [...PARSER_NAMES] } },
          },
        ],
      },
    },
  },
} as const;
