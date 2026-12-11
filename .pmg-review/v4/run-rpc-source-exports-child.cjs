const {spawn} = require('node:child_process');
const p = spawn('/usr/local/bin/node', ["/Users/rahuliyer/Library/pnpm/store/v11/links/@/vitest/5.1.0/babf2ee40d856cc055aaf395497477153cc5a27924d6d37ca8d4fd7a618c3581/node_modules/vitest/vitest.mjs", "run", "--config", "/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/v4/rpc-vitest-source-exports.config.mjs", "--no-color"], {cwd: process.cwd(), env: process.env, stdio: ['ignore','inherit','inherit']});
p.on('error', e => { console.error(e.code); process.exitCode = 70 });
p.on('exit', (code, signal) => { console.log(JSON.stringify({runnerExit:code,runnerSignal:signal})); process.exitCode = code ?? 71 });
