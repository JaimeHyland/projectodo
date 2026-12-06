/* eslint-disable @typescript-eslint/no-require-imports -- This Node-only runner installs a CommonJS TypeScript test loader. */
const fs = require("node:fs");
const ts = require("typescript");

// Transpile the helper suites and their TypeScript imports in memory only.
require.extensions[".ts"] = (module, filename) => {
  const { outputText } = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      esModuleInterop: true,
    },
  });
  module._compile(outputText, filename);
};

require("./guestbook-links.test.ts");
require("./guestbook-lists.test.ts");
