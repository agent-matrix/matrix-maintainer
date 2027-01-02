import { execFile } from 'node:child_process';
import { once } from 'node:events';
import type { Express } from 'express';
import { promisify } from 'node:util';
import { hello } from './hello-http.js';

async function listen(app: Express) {
  const instance = app.listen(0, '127.0.0.1');
  await once(instance, 'listening');
  const addr = instance.address();
  if (!addr || typeof addr === 'string') throw Error('missing fixture address');
  return {
    url: 'http://127.0.0.1:' + addr.port + '/mcp',
    async close() {
      const closed = once(instance, 'close');
      instance.close();
      instance.closeAllConnections();
      await closed;
    },
  };
}

const mode = process.argv[2];
if (!['wrong', 'normal'].includes(mode)) throw new Error('unknown fixture');
const { app, stats } = hello(mode);
const target = await listen(app);
try {
  Object.assign(process.env, {
    NODE_ENV: 'test',
    MCP_AUTH_TOKEN: 'fixture-only',
    INSPECTOR_ALLOWED_TARGETS: target.url,
    INSPECTOR_TIMEOUT_MS: '2000',
    LOG_LEVEL: 'silent',
  });
  const { createHttpApp } = await import('../src/server.js');
  const inspector = await listen(createHttpApp());
  try {
    const { stdout } = await promisify(execFile)(
      process.env.MATRIXLAB_PYTHON!,
      ['tests/inspect_from_matrixlab.py', inspector.url, target.url],
      { timeout: 12000 },
    );
    if (stats.calls !== 1 || stats.leaked) throw new Error('fixture accounting failure');
    process.stdout.write(JSON.stringify(JSON.parse(stdout)));
  } finally {
    await inspector.close();
  }
} finally {
  await target.close();
}
