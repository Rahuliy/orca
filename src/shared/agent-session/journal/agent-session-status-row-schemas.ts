import * as z from 'zod'
import { lazyZodSchema } from '../../schema/lazy-zod-schema'

export function automationEvidenceFields() {
  return {
    automationCloseout: z.unknown().optional(),
    automationCloseoutSha256: z.string().optional(),
    automationReceipt: z.unknown().optional(),
    automationReceiptSha256: z.string().optional()
  }
}

export const AgentJournalHarnessSwitchSchema = lazyZodSchema(() =>
  z.object({
    fromAgent: z.string().min(1),
    toAgent: z.string().min(1),
    toModel: z.string().min(1).optional()
  })
)

/** The context sizes a compaction row reports, when its provider reported them. */
export const AgentJournalCompactionTokensSchema = lazyZodSchema(() =>
  z.object({
    tokensBefore: z.number().int().positive().optional(),
    tokensAfter: z.number().int().positive().optional(),
    idle: z.literal(true).optional()
  })
)
