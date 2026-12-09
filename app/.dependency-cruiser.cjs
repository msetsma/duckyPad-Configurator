// Import rules of the React app, checked by `pnpm depcruise` (app.yml, every PR).
// Parser: swc, because TypeScript 7.0 has no JS API that dependency-cruiser can use;
// the "missing-tsc-transpiler" notice it prints is expected until TypeScript 7.1.
const TEST = "(\\.test\\.tsx?|/test-setup\\.ts)$";

/** @type {import('dependency-cruiser').IConfiguration} */
module.exports = {
  forbidden: [
    {
      name: "no-circular",
      severity: "error",
      comment: "An import cycle makes module load order matter; split the shared part out.",
      from: {},
      to: { circular: true },
    },
    {
      name: "tauri-only-in-transport",
      severity: "error",
      comment: "Only src/transport/tauri.ts talks to Tauri; the rest of the app goes through the transport.",
      from: { path: "^src/", pathNot: ["^src/transport/tauri\\.ts$", TEST] },
      to: { path: "(^|/)@tauri-apps/api/" },
    },
    {
      name: "transport-through-index",
      severity: "error",
      comment: "The app picks a transport only through src/transport/index.ts, never the real or fake one directly.",
      from: { path: "^src/", pathNot: ["^src/transport/", TEST] },
      to: { path: "^src/transport/(tauri|fake)" },
    },
    {
      name: "no-test-imports",
      severity: "error",
      comment: "App code never imports a test file or the test setup.",
      from: { pathNot: TEST },
      to: { path: TEST },
    },
    {
      name: "no-dev-deps-in-app",
      severity: "error",
      comment: "App code never imports a devDependency (vitest, testing-library, ...); it would be missing from the build.",
      from: { path: "^src/", pathNot: TEST },
      to: { dependencyTypes: ["npm-dev"] },
    },
    {
      name: "no-unresolvable",
      severity: "error",
      comment:
        "Every import resolves. pnpm installs only listed packages at the top level, so an unlisted package, a typo or a missing file lands here; an unresolved import would also slip past every other rule.",
      from: {},
      to: { couldNotResolve: true },
    },
    {
      name: "no-orphans",
      severity: "error",
      comment: "A module nothing imports is dead code; delete it or import it.",
      from: { orphan: true, pathNot: ["\\.d\\.ts$", TEST] },
      to: {},
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    parser: "swc",
    tsPreCompilationDeps: true,
    tsConfig: { fileName: "tsconfig.json" },
    // Resolve through package.json "exports", as Node and Vite do; without it,
    // exports-only packages (@ui-sdk/react/*, vite) come back unresolved.
    enhancedResolveOptions: {
      exportsFields: ["exports"],
      conditionNames: ["import", "require", "node", "default", "types"],
    },
  },
};
