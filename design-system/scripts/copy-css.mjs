// Copies the hand-authored stylesheet into dist/ so consumers can
// `import "@lingan/ui/styles.css"`. Kept out of tsup's JS pipeline on purpose:
// styles.css is the single source of truth for tokens + component classes.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = resolve(here, "../src/styles.css");
const out = resolve(here, "../dist/styles.css");
mkdirSync(dirname(out), { recursive: true });
copyFileSync(src, out);
console.log("copied styles.css -> dist/styles.css");
