import {
  mkdtempSync,
  writeFileSync,
  readFileSync,
  existsSync,
  rmSync,
  appendFileSync
} from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import * as z from 'zod'
import { expect, test, type Page } from '@stablyai/playwright-test'
import {
  attachRepoAndOpenTerminal,
  createRestartSession
} from '../desktop/electron-fixtures/orca-restart'
import { waitForActiveWorktree, waitForSessionReady } from '../desktop/renderer-probes/store'
import { createSeededTestRepo } from '../workspaces/repository-fixtures/seeded-test-repo'
import { cleanupTestRepository } from '../global-teardown'

test.skip(process.platform === 'win32', 'The existing stream-json fixture executes POSIX commands')
const quote = (value: string) => `'${value.replaceAll("'", "'\\''")}'`
const runShape = z
  .object({
    id: z.string(),
    chatSessionId: z.string().nullable().optional(),
    closeout: z.object({ state: z.string() }).passthrough().optional()
  })
  .passthrough()

async function call(page: Page, method: string, params: unknown) {
  return page.evaluate(
    async ({ method, params }) => {
      const result = await window.api.runtime.call({ method, params })
      if (!result.ok) {
        throw new Error(`${method}: ${result.error.message}`)
      }
      return result.result
    },
    { method, params }
  )
}

for (const mode of ['passive', 'draft'] as const) {
  test(`fresh automation receipt closes only passive input and preserves recovery: ${mode}`, async (// oxlint-disable-next-line no-empty-pattern -- Restart fixture owns the disposable app and profile.
  {}, testInfo) => {
    // Two isolated Electron launches include a physical persistence/reopen check.
    test.setTimeout(180_000)
    const dir = mkdtempSync(path.join(os.tmpdir(), 'orca-close-rendered-'))
    const repo = createSeededTestRepo({ publishPath: false })
    const gate = path.join(dir, 'release-final-turn')
    const wrapper = path.join(dir, 'claude-fixture')
    const stub = path.join(process.cwd(), 'tests/e2e/fixtures/structured-claude-stub.cjs')
    writeFileSync(
      wrapper,
      `#!/bin/sh\nexec ${quote(process.execPath)} ${quote(stub)} ${quote(path.join(dir, 'launch.jsonl'))} "$@"\n`,
      { mode: 0o755 }
    )
    const session = createRestartSession(testInfo)
    let currentApp: Awaited<ReturnType<typeof session.launch>>['app'] | undefined
    try {
      const first = await session.launch()
      currentApp = first.app
      const page = first.page
      page.on('console', (message) => {
        if (message.text().startsWith('orca-close-fixture-lease:')) {
          appendFileSync(testInfo.outputPath('lease-phases.txt'), `${message.text()}\n`)
        }
      })
      await page.setViewportSize({ width: 1280, height: 900 })
      await waitForSessionReady(page)
      const custodyApi = await page.evaluate(() => {
        window.api.ui.onAutomationInputLease((request) =>
          console.info(`orca-close-fixture-lease:${request.phase}`)
        )
        return {
          request: typeof window.api.ui.onAutomationInputLease,
          reply: typeof window.api.ui.replyAutomationInputLease,
          cancel: typeof window.api.ui.cancelAutomationInputLease
        }
      })
      writeFileSync(testInfo.outputPath('custody-api.json'), JSON.stringify(custodyApi))
      await attachRepoAndOpenTerminal(page, repo)
      await waitForActiveWorktree(page)
      const workspace = await page.evaluate(async (wrapper) => {
        await window.__store!.getState().updateSettings({
          nativeChatProviders: { claude: true, codex: true },
          agentWorkspaceTrustEnabled: false,
          agentCmdOverrides: { claude: `"${wrapper}"` }
        })
        return window.__store!.getState().activeWorktreeId
      }, wrapper)
      expect(workspace).toBeTruthy()
      const fixture = path.join(process.cwd(), 'tests/e2e/fixtures/automation-original-result.cjs')
      const cli = path.join(process.cwd(), 'out/cli/index.js')
      const made = z.object({ automation: z.object({ id: z.string() }) }).parse(
        await call(page, 'automation.create', {
          name: 'Isolated original result',
          prompt: `run: ${quote(process.execPath)} ${quote(fixture)} ${quote(cli)} ${quote(gate)}`,
          workspace: `id:${workspace}`,
          workspaceMode: 'existing',
          agentId: 'claude',
          launchSetupPatch: { surface: 'chat' },
          reuseSession: false,
          enabled: false,
          timezone: 'UTC',
          rrule: 'FREQ=DAILY;BYHOUR=9;BYMINUTE=0',
          dtstart: Date.parse('2099-01-01T09:00:00Z')
        })
      )
      const id = made.automation.id
      const shown = z
        .object({ owner: z.unknown() })
        .parse(await call(page, 'automation.show', { id }))
      await call(page, 'automation.closeout.configure', {
        id,
        enabled: true,
        expectedOwner: shown.owner,
        returnTo: { kind: 'receipt-file' }
      })
      const launched = z
        .object({ run: runShape })
        .parse(await call(page, 'automation.runNow', { id }))
      const readRun = async () => {
        const history = z
          .object({ runs: z.array(runShape) })
          .parse(await call(page, 'automation.runs', { automationId: id }))
        const run = history.runs.find((run) => run.id === launched.run.id)
        if (!run) {
          throw new Error('The exact fixture run disappeared')
        }
        return run
      }
      await expect.poll(() => existsSync(`${gate}.registered`), { timeout: 30_000 }).toBe(true)
      const acknowledged = z
        .object({ binding: z.object({ sessionId: z.string() }) })
        .parse(JSON.parse(readFileSync(`${gate}.registered`, 'utf8')))
      const sessionId = acknowledged.binding.sessionId
      const tab = page.locator(`[data-tab-id="structured-agent-session-${sessionId}"]`)
      await expect(tab).toBeVisible()
      expect((await readRun()).closeout?.state).not.toBe('closed')
      if (mode === 'draft') {
        await tab.click()
        const composer = page.locator('[data-native-chat-root="true"]').last().getByRole('textbox')
        await composer.fill('Private unsent continuation')
        await expect(composer).toHaveText('Private unsent continuation')
      }
      await page.screenshot({ path: testInfo.outputPath(`${mode}-before.png`) })
      writeFileSync(gate, 'release')
      await expect
        .poll(
          async () => {
            const history = z
              .object({
                page: z.object({
                  latestTurn: z.object({ turn: z.object({ state: z.string() }) }).nullable()
                })
              })
              .parse(
                await call(page, 'agentSession.history', {
                  sessionId,
                  direction: 'tail',
                  limit: 100
                })
              )
            return history.page.latestTurn?.turn.state
          },
          { timeout: 30_000 }
        )
        .toBe('completed')
      await expect
        .poll(
          async () => {
            const run = await readRun()
            writeFileSync(testInfo.outputPath('native-run.json'), JSON.stringify(run, null, 2))
            if (run.closeout?.state === 'retained') {
              const journal = await call(page, 'agentSession.history', {
                sessionId,
                direction: 'tail',
                limit: 100
              })
              writeFileSync(
                testInfo.outputPath('native-history.json'),
                JSON.stringify(journal, null, 2)
              )
            }
            return run.closeout?.state
          },
          { timeout: 30_000 }
        )
        .toBe(mode === 'passive' ? 'closed' : 'retained')
      await (mode === 'passive' ? expect(tab).toHaveCount(0) : expect(tab).toBeVisible())
      expect(
        await first.app.evaluate(({ BrowserWindow }) =>
          BrowserWindow.getAllWindows().some((window) => window.isVisible())
        )
      ).toBe(false)
      await page.screenshot({ path: testInfo.outputPath(`${mode}-after.png`) })
      await session.close(first.app)
      currentApp = undefined
      const second = await session.launch()
      currentApp = second.app
      await second.page.setViewportSize({ width: 1280, height: 900 })
      await waitForSessionReady(second.page)
      await waitForActiveWorktree(second.page)
      expect(await call(second.page, 'agentSession.reveal', { sessionId })).toMatchObject({
        ok: true,
        sessionId
      })
      await second.page.locator(`[data-tab-id="structured-agent-session-${sessionId}"]`).click()
      const restored = second.page.locator('[data-native-chat-root="true"]').last()
      await expect(restored).toContainText('Stub reply.', { timeout: 30_000 })
      if (mode === 'draft') {
        await expect(restored.getByRole('textbox')).toHaveText('Private unsent continuation')
      }
      await second.page.screenshot({ path: testInfo.outputPath(`${mode}-recovery.png`) })
    } finally {
      const launchLog = path.join(dir, 'launch.jsonl')
      if (existsSync(launchLog)) {
        const commands = readFileSync(launchLog, 'utf8')
          .split('\n')
          .filter(Boolean)
          .map((line) =>
            z.object({ ran: z.string(), output: z.string() }).safeParse(JSON.parse(line))
          )
          .flatMap((entry) => (entry.success ? [entry.data] : []))
        writeFileSync(
          testInfo.outputPath('fixture-commands.json'),
          JSON.stringify(commands, null, 2)
        )
      }
      await session.dispose(currentApp)
      cleanupTestRepository(repo)
      rmSync(dir, { recursive: true, force: true })
    }
  })
}
