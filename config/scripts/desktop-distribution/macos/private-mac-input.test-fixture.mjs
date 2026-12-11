import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export function privateMacInputFixture(root) {
  const dist = join(root, 'node_modules/electron/dist')
  const executable = join(dist, 'Electron.app/Contents/MacOS/Electron')
  mkdirSync(join(dist, 'Electron.app/Contents/MacOS'), { recursive: true })
  mkdirSync(join(root, 'node_modules/electron-builder'), { recursive: true })
  writeFileSync(join(root, 'node_modules/electron/package.json'), '{"version":"45.4.1"}')
  writeFileSync(
    join(root, 'node_modules/electron-builder/package.json'),
    '{"bin":{"electron-builder":"./cli.js"}}'
  )
  writeFileSync(join(dist, 'version'), '45.4.1\n')
  const header = Buffer.alloc(32)
  header.writeUInt32LE(0xfeedfacf, 0)
  header.writeUInt32LE(0x0100000c, 4)
  writeFileSync(executable, header)
  return { dist, executable, macBuild: { target: 'dir', arch: 'arm64', electronDist: dist } }
}
