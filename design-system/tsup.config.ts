import { defineConfig } from "tsup";

export default defineConfig({
  entry: ["src/index.ts"],
  format: ["esm", "cjs"],
  dts: true,
  clean: true,
  external: ["react", "react-dom"],
  // CSS is copied separately by scripts/copy-css.mjs so styles.css stays a
  // single hand-authored stylesheet (design tokens + component classes).
  outExtension({ format }) {
    return { js: format === "esm" ? ".js" : ".cjs" };
  },
});
