import { BrowserWindow, ipcMain } from 'electron'
import type { OrcaRuntimeService } from '../runtime/orca-runtime'

export function registerAutomationInputHandler(runtime: OrcaRuntimeService): void {
  ipcMain.removeHandler('automation:inputIntent')
  ipcMain.handle(
    'automation:inputIntent',
    (event, args: { sessionId?: string; token?: string; ready?: true }) => {
      const window = BrowserWindow.fromWebContents(event.sender)
      if (
        !window ||
        event.senderFrame !== event.sender.mainFrame ||
        (args?.ready !== true &&
          (typeof args?.sessionId !== 'string' || typeof args.token !== 'string'))
      ) {
        throw new Error('Automation input intent requires the current desktop document.')
      }
      const frame = event.senderFrame
      if (args.ready === true) {
        return runtime.automationCloseout?.reconcileDesktop(
          window.id,
          `${event.sender.id}:${frame.processId}:${frame.routingId}`
        )
      }
      if (typeof args.sessionId !== 'string' || typeof args.token !== 'string') {
        throw new Error('Malformed input intent.')
      }
      return runtime.automationCloseout?.cancelInput(
        args.sessionId,
        args.token,
        window.id,
        `${event.sender.id}:${frame.processId}:${frame.routingId}`
      )
    }
  )
}
