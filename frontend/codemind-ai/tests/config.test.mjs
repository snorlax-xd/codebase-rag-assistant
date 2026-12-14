// CM-050 / CM-055: the API base URL is read in one module, normalised, with the local
// backend as the default. Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { DEFAULT_API_BASE_URL, normalizeApiBaseUrl } from "../src/lib/config.ts";

test("unset or blank uses the local backend; trailing slashes and spaces are removed", () => {
  assert.equal(normalizeApiBaseUrl(undefined), DEFAULT_API_BASE_URL);
  assert.equal(normalizeApiBaseUrl("   "), DEFAULT_API_BASE_URL);
  assert.equal(normalizeApiBaseUrl(" http://127.0.0.1:8001/ "), "http://127.0.0.1:8001");
  assert.equal(normalizeApiBaseUrl("http://api.localhost:8000//"), "http://api.localhost:8000");
});

test("no other module reads NEXT_PUBLIC_API_URL or declares its own BASE_URL", () => {
  const src = new URL("../src", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
  const offenders = [];
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else if (/\.(ts|tsx)$/.test(name)) {
        const rel = relative(src, path).replace(/\\/g, "/");
        const text = readFileSync(path, "utf8");
        if (rel !== "lib/config.ts" && (/NEXT_PUBLIC_API_URL/.test(text) || /\bBASE_URL\s*=/.test(text))) offenders.push(rel);
      }
    }
  };
  walk(src);
  assert.deepEqual(offenders, []);
});
