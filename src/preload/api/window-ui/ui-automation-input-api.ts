import { ipcRenderer } from 'electron'
import type {
  AutomationInputLeaseRequest,
  AutomationInputLeaseReply
} from '../../../shared/automations/automation-input-lease'

export type AutomationInputUiApi = {
  onAutomationInputLease(callback: (request: AutomationInputLeaseRequest) => void): () => void
  replyAutomationInputLease(reply: AutomationInputLeaseReply): void
  reconcileAutomationInput(): Promise<void>
  cancelAutomationInputLease(sessionId: string, token: string): Promise<void>
}

export const automationInputUiApi: AutomationInputUiApi = {
  onAutomationInputLease: (callback) => {
    const listener = (_event: Electron.IpcRendererEvent, request: AutomationInputLeaseRequest) =>
      callback(request)
    ipcRenderer.on('ui:automationInputLease', listener)
    return () => ipcRenderer.removeListener('ui:automationInputLease', listener)
  },
  replyAutomationInputLease: (reply) => ipcRenderer.send('ui:automationInputLeaseReply', reply),
  reconcileAutomationInput: () => ipcRenderer.invoke('automation:inputIntent', { ready: true }),
  cancelAutomationInputLease: (sessionId, token) =>
    ipcRenderer.invoke('automation:inputIntent', { sessionId, token })
}
