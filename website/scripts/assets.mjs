// Copy canonical artwork and verified workspace screenshots at build time so the repo keeps one source of truth.
import { copyFileSync, mkdirSync } from 'node:fs';

const brandOut = new URL('../public/brand/', import.meta.url);
const screensOut = new URL('../public/screens/', import.meta.url);
mkdirSync(brandOut, { recursive: true });
mkdirSync(screensOut, { recursive: true });

for (const [from, to] of [
  ['brand/mark-compact.svg', 'favicon.svg'],
  ['../docs/engineering/karasu-readme-header.png', 'karasu-readme-header.png'],
  ['mascot/raven-large-idle.svg', 'raven.svg'],
  ['mascot/raven-large-idle.svg', 'raven-idle.svg'],
  ['mascot/raven-large-thinking.svg', 'raven-thinking.svg'],
  ['mascot/raven-large-working.svg', 'raven-working.svg'],
  ['mascot/raven-large-waiting.svg', 'raven-waiting.svg'],
  ['mascot/raven-large-completed.svg', 'raven-completed.svg'],
  ['mascot/raven-large-error.svg', 'raven-error.svg'],
  ['../docs/engineering/social-preview.png', 'social-preview.png'],
]) {
  copyFileSync(new URL(`../../assets/${from}`, import.meta.url), new URL(to, brandOut));
}

for (const [from, to] of [
  ['01-dual-new.png', 'dual-new.png'],
  ['05-authorize-gate.png', 'authorize-gate.png'],
  ['10-acceptance-gate.png', 'acceptance-gate.png'],
  ['12-quad.png', 'quad-layout.png'],
]) {
  copyFileSync(
    new URL(`../../docs/product/reviews/karusu-008/${from}`, import.meta.url),
    new URL(to, screensOut),
  );
}
