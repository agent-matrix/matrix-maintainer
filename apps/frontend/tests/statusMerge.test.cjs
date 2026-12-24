// Run with: node tests/statusMerge.test.cjs (after npm ci; uses the pinned typescript)
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const ts = require("typescript");

const src = fs.readFileSync(path.join(__dirname, "..", "lib", "statusMerge.ts"), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const m = { exports: {} };
new Function("module", "exports", "require", js)(m, m.exports, require);
const { mergeRepos, mergeActions, parseEvent, parseSnapshot } = m.exports;

// A live event newer than a snapshot survives the snapshot arriving late.
let repos = mergeRepos({}, { a: { status: "failed", updated: 200 } });
repos = mergeRepos(repos, { a: { status: "success", updated: 100 }, b: { status: "running", updated: 150 } });
assert.deepStrictEqual(repos.a, { status: "failed", updated: 200 });
assert.strictEqual(repos.b.status, "running");
repos = mergeRepos(repos, { a: { status: "success", updated: 300 } });
assert.strictEqual(repos.a.status, "success");

// Actions: no duplicates, newest first, capped.
const acts = mergeActions([{ repo: "a", status: "failed", updated: 200 }],
  [{ repo: "a", status: "failed", updated: 200 }, { repo: "b", status: "ok", updated: 250 }]);
assert.deepStrictEqual(acts.map((e) => e.repo), ["b", "a"]);
assert.strictEqual(mergeActions([], Array.from({ length: 80 }, (_, i) => ({ repo: "r", status: "s", updated: i }))).length, 50);

// Malformed input is ignored, not thrown.
assert.strictEqual(parseEvent("{not json"), null);
assert.strictEqual(parseEvent('{"repo":1}'), null);
assert.deepStrictEqual(parseEvent('{"repo":"r","status":"ok","updated":5}'), { repo: "r", status: "ok", updated: 5 });
assert.strictEqual(parseSnapshot(null), null);
assert.deepStrictEqual(parseSnapshot({ repos: { x: { status: "ok" } }, actions: [{ bad: 1 }] }), { repos: {}, actions: [] });

// Non-finite or missing timestamps are rejected, so they can't outrank later updates.
assert.deepStrictEqual(parseSnapshot(JSON.parse('{"repos":{"x":{"status":"bad","updated":1e309}},"actions":[]}')).repos, {});
assert.strictEqual(parseEvent('{"repo":"r","status":"ok"}'), null);
assert.strictEqual(parseEvent('{"repo":"r","status":"ok","updated":1e309}'), null);
let r2 = mergeRepos({}, parseSnapshot({ repos: { x: { status: "ok", updated: 10 } } }).repos);
r2 = mergeRepos(r2, { x: { status: "later", updated: 11 } });
assert.strictEqual(r2.x.status, "later");

console.log("statusMerge: all checks passed");
