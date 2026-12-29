let active: (() => Promise<boolean>) | null = null

/** The document's existing session writer owns ordering and readback acknowledgement. */
export function bindWindowSessionWriteBarrier(flush: () => Promise<boolean>): () => void {
  active = flush
  return () => {
    if (active === flush) {
      active = null
    }
  }
}

export async function flushWindowSessionWrites(): Promise<boolean> {
  return (await active?.()) ?? false
}
