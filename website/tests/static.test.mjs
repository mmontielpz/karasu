// Checks on the built preview. Run after `npm run build`. No dependency beyond Node.
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('..', import.meta.url));
const dist = join(root, 'dist');
const files = readdirSync(dist, { recursive: true }).map(String);
const read = (name) => readFileSync(join(dist, name), 'utf8');
const pages = files.filter((name) => name.endsWith('.html'));

test('the pages exist', () => {
  for (const page of ['index', 'status/index', 'vision/index', 'architecture/index', 'getting-started/index'])
    assert.ok(pages.includes(`${page}.html`), page);
});

test('nothing is loaded from another origin', () => {
  const external = [];
  for (const name of pages)
    for (const [tag] of read(name).matchAll(/<(?:script|img|source|iframe|video|audio|embed|object|link)\b[^>]*>/gi))
      if (/\b(?:src|href|data|srcset)\s*=\s*["']?\s*(?:https?:)?\/\//i.test(tag)) external.push(`${name}: ${tag}`);
  for (const name of files.filter((file) => file.endsWith('.css') || file.endsWith('.html')))
    if (/url\(\s*["']?(?:https?:)?\/\/|@import\s+["'](?:https?:)?\/\//i.test(read(name))) external.push(name);
  assert.deepEqual(external, []);
});

test('internal links and assets resolve', () => {
  const missing = [];
  for (const name of pages)
    for (const [, target] of read(name).matchAll(/\b(?:href|src)="(\/[^"#?]*)/g)) {
      const path = join(dist, target.endsWith('/') ? `${target}index.html` : target);
      if (!existsSync(path)) missing.push(`${name}: ${target}`);
    }
  assert.deepEqual(missing, []);
});

test('every page asks not to be indexed', () => {
  for (const name of pages) assert.match(read(name), /name="robots" content="noindex, nofollow"/, name);
});

test('theme colours are the design system tokens', () => {
  const tokens = new Set(
    [...readFileSync(join(root, '../docs/product/DESIGN_SYSTEM.md'), 'utf8').matchAll(/#[0-9a-f]{6}/gi)]
      .map(([value]) => value.toLowerCase()),
  );
  const used = readFileSync(join(root, 'src/styles/theme.css'), 'utf8').match(/#[0-9a-f]{6}/gi);
  assert.deepEqual(used.filter((value) => !tokens.has(value.toLowerCase())), []);
});
