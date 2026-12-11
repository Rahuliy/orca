const fs = require('node:fs')
const { dirname, resolve } = require('node:path')

function readPrivateJsonFile(root, file, io = fs, limit = 16384) {
  if (dirname(file) !== root || resolve(file) !== file || io.realpathSync(root) !== root) {
    throw new Error('Private descriptor outside owned root')
  }
  const parent = io.lstatSync(root)
  const before = io.lstatSync(file)
  const owned = (s) => (!process.getuid || s.uid === process.getuid()) && !(s.mode & 0o077)
  if (
    !parent.isDirectory() ||
    !owned(parent) ||
    !before.isFile() ||
    !owned(before) ||
    before.nlink !== 1 ||
    before.size < 1 ||
    before.size > limit
  ) {
    throw new Error('Invalid private descriptor metadata')
  }
  const same = (a, b) =>
    a.ino === b.ino &&
    a.dev === b.dev &&
    a.size === b.size &&
    a.mtimeMs === b.mtimeMs &&
    a.ctimeMs === b.ctimeMs
  const fd = io.openSync(file, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW ?? 0))
  try {
    const opened = io.fstatSync(fd)
    if (!same(before, opened) || !opened.isFile() || !owned(opened)) {
      throw new Error('Private descriptor identity changed before read')
    }
    const buffer = Buffer.alloc(limit + 1)
    let offset = 0
    while (offset < buffer.length) {
      const n = io.readSync(fd, buffer, offset, buffer.length - offset, offset)
      if (!n) {
        break
      }
      offset += n
    }
    if (
      offset > limit ||
      offset !== opened.size ||
      !same(opened, io.fstatSync(fd)) ||
      !same(opened, io.lstatSync(file))
    ) {
      throw new Error('Private descriptor changed during read')
    }
    return JSON.parse(buffer.subarray(0, offset).toString('utf8'))
  } finally {
    io.closeSync(fd)
  }
}
module.exports = { readPrivateJsonFile }
