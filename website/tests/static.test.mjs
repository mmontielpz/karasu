// Static and semantic checks on the built KARASU site. Run after `npm run build`. No dependency beyond Node.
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
const base = '/karasu';

test('all expected public pages exist', () => {
  for (const page of [
    'index',
    'getting-started/index',
    'status/index',
    'providers/index',
    'architecture/index',
    'vision/index',
    'roadmap/index',
    'brand/index',
  ]) {
    assert.ok(pages.includes(`${page}.html`), page);
  }
});

test('nothing is loaded from another origin', () => {
  const external = [];
  for (const name of pages) {
    for (const [tag] of read(name).matchAll(
      /<(?:script|img|source|iframe|video|audio|embed|object|link)\b[^>]*>/gi,
    )) {
      if (/^<link rel="canonical" href="https:\/\/mmontielpz\.github\.io\/karasu\/[^"]*"\/?>$/.test(tag)) continue;
      if (/\b(?:src|href|data|srcset)\s*=\s*["']?\s*(?:https?:)?\/\//i.test(tag)) {
        external.push(`${name}: ${tag}`);
      }
    }
  }
  for (const name of files.filter((file) => file.endsWith('.css') || file.endsWith('.html'))) {
    if (/url\(\s*["']?(?:https?:)?\/\/|@import\s+["'](?:https?:)?\/\//i.test(read(name))) {
      external.push(name);
    }
  }
  assert.deepEqual(external, []);
});

test('internal links and assets resolve under /karasu', () => {
  const missing = [];
  for (const name of pages) {
    for (const [, target] of read(name).matchAll(/\b(?:href|src)="(\/[^"#?]*)/g)) {
      if (target !== base && !target.startsWith(`${base}/`)) {
        missing.push(`${name}: ${target} leaves the base path`);
        continue;
      }
      const local = target.slice(base.length) || '/';
      const path = join(dist, local.endsWith('/') ? `${local}index.html` : local);
      if (!existsSync(path)) missing.push(`${name}: ${target}`);
    }
  }
  assert.deepEqual(missing, []);
});

test('relative links resolve from their page', () => {
  const missing = [];
  for (const name of pages.filter((page) => page !== '404.html')) {
    for (const [, target] of read(name).matchAll(/\b(?:href|src)="((?![a-z]+:|\/|#)[^"#?]+)/gi)) {
      const path = join(dist, name, '..', target.endsWith('/') ? `${target}index.html` : target);
      if (!existsSync(path)) missing.push(`${name}: ${target}`);
    }
  }
  assert.deepEqual(missing, []);
});

test(
  'an unpublished build asks not to be indexed',
  { skip: process.env.KARASU_PUBLISH === 'true' || process.env.KARUSU_PUBLISH === 'true' },
  () => {
    for (const name of pages) assert.match(read(name), /name="robots" content="noindex, nofollow"/, name);
  },
);

test('theme colours are registered in docs/product/DESIGN_SYSTEM.md', () => {
  const tokens = new Set(
    [...readFileSync(join(root, '../docs/product/DESIGN_SYSTEM.md'), 'utf8').matchAll(/#[0-9a-f]{6}/gi)].map(
      ([value]) => value.toLowerCase(),
    ),
  );
  const used = readFileSync(join(root, 'src/styles/theme.css'), 'utf8').match(/#[0-9a-f]{6}/gi) ?? [];
  assert.deepEqual(
    used.filter((value) => !tokens.has(value.toLowerCase())),
    [],
  );
});

test('rendered HTML enforces canonical KARASU identity, CLI commands, and URLs', () => {
  const violations = [];
  const legacyUrl = /https:\/\/(?:github\.com\/mmontielpz\/karusu|mmontielpz\.github\.io\/karusu)\b/;
  const legacyTitle = /<title>[^<]*KARUSU[^<]*<\/title>/;
  const legacyCli = /\buv run karusu\b/;
  for (const name of pages) {
    const html = read(name);
    if (legacyUrl.test(html)) violations.push(`${name}: legacy karusu GitHub/Pages URL`);
    if (legacyTitle.test(html)) violations.push(`${name}: legacy KARUSU page title`);
    if (legacyCli.test(html)) violations.push(`${name}: legacy 'uv run karusu' primary CLI`);
  }
  assert.deepEqual(violations, []);
  const home = read('index.html');
  assert.match(home, /KARASU/);
  assert.match(home, /uv run karasu/);
  assert.match(home, /https:\/\/github\.com\/mmontielpz\/karasu/);
});
