import { isAbsolute } from 'node:path'

/** Part of the same native founding receipt as the first message; never an IPC parameter. */
export function foundingLaunchDirectoryAuthority(
  request: { launchDirectory?: string },
  fresh: boolean
): { fresh: boolean; pinLaunchDirectory: (directory: string) => void } {
  return {
    fresh,
    pinLaunchDirectory: (directory) => {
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
}
