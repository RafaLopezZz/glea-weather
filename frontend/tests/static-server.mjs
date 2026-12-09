// Builds the viewer and serves it as a static snapshot under a sub-path, as GitHub Pages does, reading the
// exported files of the repository in place. Used only by the static-mode E2E projects.
import { spawnSync } from 'node:child_process';
import { createReadStream, rmSync, statSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { BASE, PORT, SNAPSHOT } from './static-snapshot.mjs';

const frontend = fileURLToPath(new URL('..', import.meta.url));
const reports = resolve(frontend, '../analysis/reports');
// A fixed directory, emptied before each build: on Windows the server is killed without running exit handlers.
const output = join(tmpdir(), 'glea-weather-static-build');
rmSync(output, { recursive: true, force: true });
const ng = join(frontend, 'node_modules/@angular/cli/bin/ng.js');
const build = spawnSync(process.execPath, [ng, 'build', '--output-path', output], { cwd: frontend, stdio: 'inherit' });
if (build.status !== 0) process.exit(build.status ?? 1);

// The longest prefix wins; each root is resolved once and requests can never leave it.
const roots = [
  ['data/v1/', resolve(reports, 'viewer/v1')],
  ['data/figures/', resolve(reports, 'figures/story')],
  ['', resolve(output, 'browser')],
];
const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.txt': 'text/plain' };
const config = JSON.stringify({ mode: 'static', dataBaseUrl: 'data', snapshot: SNAPSHOT });

function file(path) {
  for (const [prefix, root] of roots) {
    if (!path.startsWith(prefix)) continue;
    const target = resolve(root, path.slice(prefix.length) || 'index.html');
    if (target !== root && !target.startsWith(root + sep)) return null;
    try {
      return statSync(target).isFile() ? target : null;
    } catch {
      return null;
    }
  }
  return null;
}

const server = createServer((request, response) => {
  let path;
  try {
    path = decodeURIComponent(new URL(request.url ?? '/', 'http://127.0.0.1').pathname);
  } catch {
    response.writeHead(400).end();
    return;
  }
  if (!path.startsWith(BASE) || request.method !== 'GET') {
    response.writeHead(404, { 'Content-Type': 'text/plain' }).end('Not found');
    return;
  }
  const relative = path.slice(BASE.length);
  if (relative === 'config.json') {
    response.writeHead(200, { 'Content-Type': 'application/json' }).end(config);
    return;
  }
  const target = file(relative);
  if (!target) {
    response.writeHead(404, { 'Content-Type': 'text/html' }).end('<!doctype html><title>404</title>');
    return;
  }
  response.writeHead(200, { 'Content-Type': types[extname(target)] ?? 'application/octet-stream' });
  createReadStream(target).pipe(response);
});

server.listen(PORT, '127.0.0.1', () => console.log(`Static snapshot at http://127.0.0.1:${PORT}${BASE}`));
