// Reads canonical metadata from repository files at build time so the website cannot drift from the repo.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const repoRoot = resolve(process.cwd(), '..');
const fail = (what) => {
  throw new Error(`canonical content not found: ${what}`);
};

export const read = (path) => readFileSync(resolve(repoRoot, path), 'utf8');

export const version = () =>
  read('pyproject.toml').match(/^version = "([^"]+)"/m)?.[1] ?? fail('pyproject version');

export const repositoryUrl = () =>
  read('pyproject.toml').match(/^Repository = "([^"]+)"/m)?.[1] ?? fail('pyproject Repository');

export const homepageUrl = () =>
  read('pyproject.toml').match(/^Homepage = "([^"]+)"/m)?.[1] ?? fail('pyproject Homepage');

export const cliScripts = () => {
  const block = read('pyproject.toml').match(/\[project\.scripts\]\n([\s\S]*?)(\n\[|$)/)?.[1] ?? fail('project.scripts');
  return [...block.matchAll(/^([a-z0-9_-]+)\s*=\s*"([^"]+)"/gm)].map(([, name, target]) => ({ name, target }));
};
