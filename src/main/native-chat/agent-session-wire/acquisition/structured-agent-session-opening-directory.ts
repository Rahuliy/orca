import { isAbsolute } from 'node:path'

/** Part of the same native founding receipt as the first message; never an IPC parameter. */
export function foundingLaunchDirectoryPin(
  request: { launchDirectory?: string },
  fresh: boolean
): (directory: string) => void {
  return (directory) => {
    if (
      !fresh ||
      !isAbsolute(directory) ||
      (request.launchDirectory && request.launchDirectory !== directory)
    ) {
      throw new Error('The founding launch directory cannot be replaced.')
    }
    request.launchDirectory = directory
  }
}
