import assert from "node:assert/strict";
import { test } from "node:test";
import { bytes, label, modelName, ms, pct, usd } from "./format.ts";
import { matchingFragments } from "./highlight.ts";

test("finds a passage split across fragments with different spacing", () => {
  const page = ["The median rent", " payment  reported ", "in the survey was $1,100.", "Next sentence."];
  assert.deepEqual(matchingFragments(page, "rent payment reported in the\nsurvey was $1,100"), [0, 1, 2]);
});

test("matches ligatures and letter case", () => {
  assert.deepEqual(matchingFragments(["Arti\uFB01cial Intelligence"], "artificial intelligence"), [0]);
});

test("finds table rows, whose headings were added during extraction", () => {
  const page = ["Account", "Closing", "Cash", "25.00", "Bank", "1,300.50", "End"];
  assert.deepEqual(matchingFragments(page, "Table row: Account: Bank; Closing: 1,300.50\nEnd"), [4, 5, 6]);
});

test("returns nothing when the passage is absent or empty", () => {
  assert.deepEqual(matchingFragments(["something else"], "median rent"), []);
  assert.deepEqual(matchingFragments(["something else"], "  "), []);
});

test("missing measurements read as n/a, never as zero", () => {
  for (const format of [pct, ms, usd]) assert.equal(format(null), "n/a");
  assert.equal(pct(0), "0.0%");
  assert.equal(usd(0), "$0");
});

test("formats values", () => {
  assert.equal(pct(0.8378), "83.8%");
  assert.equal(ms(12_340), "12.3 s");
  assert.equal(usd(0.00012), "$0.00012");
  assert.equal(bytes(7 * 1024 * 1024), "7.0 MB");
  assert.equal(label("hybrid_rerank"), "Hybrid rerank");
  assert.equal(modelName("local:Xenova/ms-marco-MiniLM-L-6-v2"), "ms-marco-MiniLM-L-6-v2");
});
