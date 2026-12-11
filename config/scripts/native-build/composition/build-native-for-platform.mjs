#!/usr/bin/env node

import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { resolvePnpmCliInvocation } from '../../tool-invocation/pnpm-cli-invocation.mjs'
import { forwardSynchronousChildFailure } from '../../synchronous-child-process-result.mjs'
import { isDirectInvocation } from '../../tool-invocation/script-entry-detection.mjs'
import privateBuilder from '../../desktop-distribution/macos/private-builder-environment.cjs'

export const MAC_NATIVE_SCRIPTS = {
  'build:computer-macos': 'config/scripts/native-build/macos/build-computer-macos.mjs',
  'build:keyboard-layout-macos':
    'config/scripts/native-build/macos/build-keyboard-layout-macos.mjs',
  'build:notification-status-macos':
    'config/scripts/native-build/macos/build-notification-status-macos.mjs',
  'build:process-footprint-macos':
    'config/scripts/native-build/macos/build-process-footprint-macos.mjs',
  'build:menu-bar-macos': 'config/scripts/native-build/macos/build-menu-bar-macos.mjs',
  'build:socket-owner-macos': 'config/scripts/native-build/macos/build-socket-owner-macos.mjs'
}

export function nativeMacBuildInvocation(
  scriptName,
  environment,
  pnpmInvocation = resolvePnpmCliInvocation
) {
  const selection = privateBuilder.readPrivateBuilderSelection(environment)
  const leaf = MAC_NATIVE_SCRIPTS[scriptName]
  if (!leaf) {
    throw new Error('Unknown Mac native build leaf')
  }
  if (selection) {
    return { command: process.execPath, args: [leaf], shell: false, env: selection.environment }
  }
  const { command, prefixArgs, shell } = pnpmInvocation()
  return { command, args: [...prefixArgs, 'run', scriptName], shell }
}

export async function buildNativeForPlatform({
  environment = process.env,
  platform = process.platform,
  spawnChild = spawn,
  pnpmInvocation = resolvePnpmCliInvocation
} = {}) {
  const selection = privateBuilder.readPrivateBuilderSelection(environment)
  if (selection && platform !== 'darwin') {
    throw new Error('Private native build requires the Mac host')
  }
  if (platform === 'win32') {
    runNodeScript('config/scripts/native-build/windows/build-windows-cli-launcher.mjs')
    runNodeScript('config/scripts/native-build/windows/build-windows-agent-hook.mjs')
    process.exit(0)
  }

  if (platform === 'linux') {
    runNodeScript('config/scripts/native-build/linux/build-wayland-clipboard.mjs')
    process.exit(0)
  }

  if (platform !== 'darwin') {
    console.log(`[native-build] no macOS native computer build required on ${platform}`)
    process.exit(0)
  }

  if (environment.ORCA_REUSE_MACOS_NATIVE_HELPERS === '1') {
    const repoRoot = path.resolve(import.meta.dirname, '../../../..')
    const cachedOutputs = [
      'native/computer-use-macos/.build/release/orca-computer-use-macos',
      'native/computer-use-macos/.build/release/Orca Computer Use.app/Contents/MacOS/orca-computer-use-macos',
      'native/keyboard-layout-macos/.build/release/orca-keyboard-layout',
      'native/menu-bar-macos/.build/release/Orca Menu Bar.app/Contents/MacOS/orca-menu-bar',
      'native/notification-status-macos/.build/release/orca-notification-status',
      'native/process-footprint-macos/.build/release/orca-process-footprint',
      'native/socket-owner-macos/.build/release/orca-socket-owner'
    ]
    if (cachedOutputs.every((rel) => existsSync(path.join(repoRoot, rel)))) {
      console.log('[native-build] reusing cached macOS native helpers')
      process.exit(0)
    }
  }

  // Each compiler tree needs its own group so cancellation reaches Swift descendants.
  const children = new Map()
  let externalSignal = null
  let stopping = false
  let outputFailed = false
  // Status of the child whose failure started cancellation; siblings we stop are not failures.
  let firstFailure = null
  let forceTimer
  const signalHandlers = new Map()

  process.on('SIGINT', handlerFor('SIGINT'))
  process.on('SIGTERM', handlerFor('SIGTERM'))
  // Own sessions do not see a terminal hangup; forward it so compilers do not outlive the shell.
  process.on('SIGHUP', handlerFor('SIGHUP'))
  for (const target of [process.stdout, process.stderr]) {
    target.on('error', () => {
      outputFailed = true
      process.exitCode = 1
      stopBuilds()
    })
  }

  const exitCodes = await Promise.all(
    Object.keys(MAC_NATIVE_SCRIPTS).map((scriptName) => runPnpmScript(scriptName))
  )
  clearTimeout(forceTimer)
  for (const [signal, handler] of signalHandlers) {
    process.removeListener(signal, handler)
  }
  if (externalSignal) {
    process.kill(process.pid, externalSignal)
  } else if (firstFailure?.signal) {
    // Node ignores some signals (SIGPIPE); the build still failed if the re-raise is a no-op.
    process.exitCode = 1
    process.kill(process.pid, firstFailure.signal)
  } else {
    process.exitCode = firstFailure?.code ?? Math.max(outputFailed ? 1 : 0, ...exitCodes)
  }

  function handlerFor(signal) {
    if (!signalHandlers.has(signal)) {
      signalHandlers.set(signal, () => {
        externalSignal ??= signal
        stopBuilds(signal)
      })
    }
    return signalHandlers.get(signal)
  }

  function stopBuilds(signal = 'SIGTERM') {
    if (stopping) {
      return
    }
    stopping = true
    terminateAll(signal)
    if (children.size > 0) {
      forceTimer ??= setTimeout(() => terminateAll('SIGKILL'), 2_000)
    }
  }

  function terminateAll(signal) {
    for (const [child, label] of children) {
      if (!child.pid) {
        continue
      }
      console.log(`[native-build] stopping ${label} (${signal})`)
      try {
        process.kill(-child.pid, signal)
      } catch {
        // group already gone
        try {
          child.kill(signal)
        } catch {}
      }
    }
  }

  function runPnpmScript(scriptName) {
    if (stopping) {
      return Promise.resolve(1)
    }
    const label = scriptName.replace(/^build:|-macos$/g, '')
    const invocation = nativeMacBuildInvocation(scriptName, environment, pnpmInvocation)
    const child = spawnChild(invocation.command, invocation.args, {
      detached: true,
      shell: invocation.shell,
      stdio: ['ignore', 'pipe', 'pipe'],
      ...(invocation.env ? { env: invocation.env } : {})
    })
    children.set(child, scriptName)
    pipePrefixed(child.stdout, label, process.stdout)
    pipePrefixed(child.stderr, label, process.stderr)

    return new Promise((resolve) => {
      let failed = false
      child.on('error', (error) => {
        failed = true
        console.error(`[${label}] ${error.message}`)
        if (!stopping) {
          firstFailure = { code: 1, signal: null }
        }
        stopBuilds()
      })
      let exited = false
      let closeTimer
      // A descendant that inherited the pipes must not hold the launcher open forever.
      const armReap = () => {
        clearTimeout(closeTimer)
        // A backpressure pause also delays 'close'; only count time spent actually draining.
        if (child.stdout.isPaused() || child.stderr.isPaused()) {
          return
        }
        closeTimer = setTimeout(() => {
          console.error(`[native-build] ${label} left descendants holding its output; reaping them`)
          try {
            process.kill(-child.pid, 'SIGKILL')
          } catch {}
          child.stdout.destroy()
          child.stderr.destroy()
        }, 2_000)
      }
      for (const stream of [child.stdout, child.stderr]) {
        stream.on('pause', () => clearTimeout(closeTimer))
        stream.on('resume', () => {
          if (exited) {
            armReap()
          }
        })
      }
      child.on('exit', (code, signal) => {
        if (code !== 0 || signal) {
          if (!stopping) {
            firstFailure = { code: code ?? 1, signal }
          }
          stopBuilds()
        }
        exited = true
        armReap()
      })
      // Re-raise the parent's signal only after every child and its output pipes close.
      child.on('close', (code, signal) => {
        clearTimeout(closeTimer)
        children.delete(child)
        resolve(failed || signal ? 1 : (code ?? 1))
      })
    })
  }

  function pipePrefixed(stream, label, target) {
    stream.setEncoding('utf8')
    let buffer = ''
    stream.on('data', (chunk) => {
      if (target.destroyed) {
        return
      }
      buffer += chunk
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        target.write(`[${label}] ${line}\n`)
      }
      if (target.writableNeedDrain) {
        stream.pause()
        const resume = () => {
          target.off('drain', resume)
          target.off('close', resume)
          stream.resume()
        }
        target.once('drain', resume)
        target.once('close', resume)
      }
    })
    stream.on('end', () => {
      if (buffer.length > 0 && !target.destroyed) {
        target.write(`[${label}] ${buffer}\n`)
      }
    })
  }

  function runNodeScript(scriptPath) {
    const result = spawnSync(process.execPath, [scriptPath], { stdio: 'inherit' })
    forwardSynchronousChildFailure(result)
  }
}

if (isDirectInvocation(import.meta.url, process.argv[1])) {
  await buildNativeForPlatform()
}
