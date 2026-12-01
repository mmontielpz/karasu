// Copy the canonical artwork at build time, so the repository keeps a single copy.
import { copyFileSync, mkdirSync } from 'node:fs';

const out = new URL('../public/brand/', import.meta.url);
mkdirSync(out, { recursive: true });
for (const [from, to] of [
  ['brand/mark-compact.svg', 'favicon.svg'],
  ['mascot/raven-large-idle.svg', 'raven.svg'],
  ['../docs/engineering/social-preview.png', 'social-preview.png'],
]) {
  copyFileSync(new URL(`../../assets/${from}`, import.meta.url), new URL(to, out));
}
