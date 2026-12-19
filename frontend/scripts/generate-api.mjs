// Generates typed API definitions from the committed OpenAPI document.
import { execFileSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const bin = resolve(root, 'node_modules', '.bin', 'openapi-typescript');

execFileSync(bin, ['../openapi/openapi.json', '-o', 'src/app/core/api/schema.d.ts'], {
  cwd: root,
  stdio: 'inherit',
});
