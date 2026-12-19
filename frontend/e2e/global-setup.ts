import { execSync } from 'node:child_process';
import { resolve } from 'node:path';

export default async function globalSetup(): Promise<void> {
  if (process.env['E2E_SKIP_SEED'] === '1') return;
  const repoRoot = resolve(__dirname, '..', '..');
  execSync('make seed-e2e', { cwd: repoRoot, stdio: 'inherit' });
}
