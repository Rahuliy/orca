import base from './rpc-vitest-no-cache.config.mjs';
import { createWorkspaceSourceResolver } from '../../config/scripts/workspace/source-exports/workspace-source-exports.mjs';
export default { ...base, resolve: { ...base.resolve, alias: [...createWorkspaceSourceResolver().aliases, {find: '@renderer', replacement: new URL('../../src/renderer/src', import.meta.url).pathname}, {find: '@', replacement: new URL('../../src/renderer/src', import.meta.url).pathname}] } };
