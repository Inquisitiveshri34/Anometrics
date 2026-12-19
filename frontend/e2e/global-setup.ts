import { execSync } from 'node:child_process';
import { resolve } from 'node:path';

export default async function globalSetup(): Promise<void> {
  if (process.env['E2E_SKIP_SEED'] === '1') return;
  const repoRoot = resolve(__dirname, '..', '..');
  // Start from an empty inbox so the seed's emails are the only ones Mailpit holds.
  await fetch('http://localhost:8025/api/v1/messages', { method: 'DELETE' }).catch(() => undefined);
  execSync('make seed-e2e', { cwd: repoRoot, stdio: 'inherit' });
}
