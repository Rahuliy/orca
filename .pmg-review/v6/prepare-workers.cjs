const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const zlib = require('node:zlib')
const scratch = __dirname
const inputs = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(scratch, 'bundle-inputs-final.json.gz'))))
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex')
const loaded = new Map()
const esbuildPath = fs.realpathSync('node_modules/esbuild/lib/main.js')
const expected = inputs.pins[esbuildPath]
if (!expected || sha(fs.readFileSync(esbuildPath)) !== expected) throw new Error('pinned esbuild JS changed')
if (sha(fs.readFileSync(inputs.esbuildBinary)) !== inputs.pins[inputs.esbuildBinary]) throw new Error('pinned esbuild binary changed')
process.env.ESBUILD_BINARY_PATH = inputs.esbuildBinary
const esbuild = require(esbuildPath)
const outputs = ['journal-sql-worker-entry.js', 'journal-sql-reader-entry.js'].map(name => path.join(scratch, 'bundles', name))
const plugin = {
  name: 'pmg-pinned-inputs',
  setup(build) {
    build.onLoad({ filter: /.*/ }, args => {
      const real = fs.realpathSync(args.path)
      const bytes = fs.readFileSync(real)
      const expected = inputs.pins[real]
      if (!expected || sha(bytes) !== expected) throw new Error('unqualified loaded input: ' + real)
      loaded.set(real, sha(bytes))
      const extension = path.extname(real)
      const loader = extension === '.json' ? 'json' : ['.ts', '.cts', '.mts'].includes(extension) ? 'ts' : extension === '.tsx' ? 'tsx' : 'js'
      return { contents: bytes, loader, resolveDir: path.dirname(real) }
    })
  }
}
;(async () => {
  try {
    const result = await esbuild.build({
      entryPoints: inputs.entryPoints,
      outdir: path.join(scratch, 'bundles'),
      bundle: true, platform: 'node', format: 'cjs', logLevel: 'silent',
      write: false, metafile: true, plugins: [plugin]
    })
    if (result.outputFiles.length !== 2) throw new Error('unexpected output count')
    for (const output of result.outputFiles) {
      if (!outputs.includes(output.path) || output.contents.byteLength > 2 * 1024 * 1024) throw new Error('bundle output identity or 2MiB bound failed')
    }
    const receipt = { preparation: 'checked-in-memory', node: { version: process.version, platform: process.platform, arch: process.arch },
      esbuildVersion: esbuild.version, write: false, loadedInputs: Object.fromEntries(loaded),
      outputs: result.outputFiles.map(output => ({ path: output.path, bytes: output.contents.byteLength, sha256: sha(output.contents) })),
      metafile: result.metafile }
    const encoded = JSON.stringify(receipt)
    if (Buffer.byteLength(encoded) > 192 * 1024) throw new Error('bounded preparation receipt exceeded')
    for (const output of result.outputFiles) {
      const fd = fs.openSync(output.path, 'wx', 0o600)
      try { fs.writeFileSync(fd, output.contents); fs.fsyncSync(fd) } finally { fs.closeSync(fd) }
    }
    console.log(encoded)
    esbuild.stop()
  } catch (error) {
    console.log(JSON.stringify({ preparation: 'hold', outputsQualified: false,
      message: String(error.message).slice(0, 512),
      errors: Array.isArray(error.errors) ? error.errors.slice(0, 8).map(e => ({ text: String(e.text).slice(0, 512),
        location: e.location ? { file: e.location.file, line: e.location.line, column: e.location.column } : null })) : [] }))
    esbuild.stop()
    process.exitCode = 1
  }
})()
