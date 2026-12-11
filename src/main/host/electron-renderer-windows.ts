import { app, BrowserWindow } from 'electron'
import { requestRendererReply } from '../window/renderer-relays/renderer-reply-request'
import type {
  RendererReply,
  RendererRequest,
  RuntimeDesktopSurface
} from '../runtime/construction/runtime-desktop-surface'
import { rendererPublicationThrottle } from '../window/visibility/renderer-publication-throttle'

let inputEpoch = 0
let watchingInputWindows = false
const watchedInputWindows = new WeakSet<BrowserWindow>()
function watchInputWindow(window: BrowserWindow): void {
  if (watchedInputWindows.has(window)) {
    return
  }
  watchedInputWindows.add(window)
  inputEpoch++
  window.webContents.on('did-start-navigation', (_event, _url, isInPlace, isMainFrame) => {
    if (isMainFrame !== false && !isInPlace) {
      inputEpoch++
    }
  })
  window.webContents.on('render-process-gone', () => {
    inputEpoch++
  })
  window.once('closed', () => {
    inputEpoch++
  })
}
function watchInputWindows(): void {
  if (!watchingInputWindows) {
    watchingInputWindows = true
    app.on('browser-window-created', (_event, window) => watchInputWindow(window))
  }
  BrowserWindow.getAllWindows().forEach(watchInputWindow)
}

function liveRenderer(windowId: number): Electron.WebContents | null {
  const window = BrowserWindow.fromId(windowId)
  return window && !window.isDestroyed() && !window.webContents.isDestroyed?.()
    ? window.webContents
    : null
}

const requestRenderer = <T extends RendererReply>(
  windowId: number,
  request: RendererRequest
): Promise<T> => {
  const window = BrowserWindow.fromId(windowId)
  return window
    ? requestRendererReply<T>(window, {
        requestChannel: request.channel,
        replyChannel: request.replyChannel,
        payload: request.payload,
        timeoutMs: request.timeoutMs,
        timeoutError: request.timeoutMessage,
        signal: request.signal,
        abortError: request.abortMessage,
        mainFrameOnly: request.mainFrameOnly
      })
    : Promise.reject(new Error('renderer_unavailable'))
}

/** Window-addressed renderer access the runtime reaches through RuntimeDesktopSurface. */
export const electronRendererWindows: Pick<
  RuntimeDesktopSurface,
  | 'hasWindow'
  | 'hasLiveRenderer'
  | 'sendToWindow'
  | 'requestRenderer'
  | 'holdRendererPublication'
  | 'rendererIdOfWindow'
  | 'automationInputClients'
  | 'automationInputEpoch'
> = {
  automationInputEpoch: () => {
    watchInputWindows()
    return inputEpoch
  },
  automationInputClients: () =>
    BrowserWindow.getAllWindows()
      .map((window) => {
        const contents = liveRenderer(window.id)
        const frame = contents?.mainFrame
        return {
          windowId: window.id,
          documentId: frame ? `${contents.id}:${frame.processId}:${frame.routingId}` : 'unavailable'
        }
      })
      .sort((left, right) => left.windowId - right.windowId),
  hasWindow: (windowId) => {
    const window = BrowserWindow.fromId(windowId)
    return !!window && !window.isDestroyed()
  },
  hasLiveRenderer: (windowId) => liveRenderer(windowId) !== null,
  sendToWindow: (windowId, channel, payload) => {
    const renderer = liveRenderer(windowId)
    if (!renderer) {
      return false
    }
    renderer.send(channel, payload)
    return true
  },
  requestRenderer,
  holdRendererPublication: (windowId) => {
    const renderer = liveRenderer(windowId)
    return renderer ? rendererPublicationThrottle.acquire(renderer) : () => {}
  },
  rendererIdOfWindow: (windowId) => liveRenderer(windowId)?.id ?? null
}
