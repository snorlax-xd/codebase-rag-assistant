// CM-041 (decision D4): chat history in localStorage keeps answers and source references
// (path, score, language) but never retrieved code; sizes are capped.
// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  MAX_ANSWER_CHARS, MAX_MESSAGES, MAX_SESSIONS, MAX_TOTAL_CHARS, capHistory, parseHistory,
} from "../src/lib/chatHistory.ts";

const block = (i) => ({ filename: `src/f${i}.py`, badge: "Retrieved", dep: "Score: 0.912", language: "python",
  code: "SECRET_CODE = 'retrieved source'\n".repeat(20) });
const session = (id, extra = {}) => ({
  id, title: `q ${id}`, repo: "owner__repo", timestamp: 1, messageCount: 2, preview: "p",
  messages: [{ role: "user", text: "what?" }, { role: "ai", text: "answer", codeBlocks: [block(1), block(2)] }],
  ...extra,
});

test("retrieved code is never stored; old codeBlocks become source references", () => {
  const [s] = capHistory([session("a")]);
  const stored = JSON.stringify(s);
  assert.equal(stored.includes("SECRET_CODE"), false);
  assert.equal(stored.includes("codeBlocks"), false);
  assert.deepEqual(s.messages[1].sources[0], { path: "src/f1.py", language: "python", score: 0.912, code: "" });
});

test("sources keep path, line range, score, language and name, never code", () => {
  const src = { path: "src/app.py", language: "Python", score: 0.8123, startLine: 40, endLine: 75,
    name: "App.run", code: "SECRET_CODE = 1" };
  const [s] = capHistory([session("n", { messages: [{ role: "user", text: "q" },
    { role: "ai", text: "a", sources: [src] }] })]);
  assert.deepEqual(s.messages[1].sources[0], { ...src, code: "" });
  assert.equal(JSON.stringify(s).includes("SECRET_CODE"), false);
});

test("answers are capped", () => {
  const long = session("b");
  long.messages[1].text = "x".repeat(MAX_ANSWER_CHARS + 500);
  const [s] = capHistory([long]);
  assert.ok(s.messages[1].text.length <= MAX_ANSWER_CHARS + 1);
});

test("sessions and messages are capped", () => {
  const many = Array.from({ length: MAX_SESSIONS + 10 }, (_, i) => session(`s${i}`));
  assert.equal(capHistory(many).length, MAX_SESSIONS);
  const chatty = session("c", {
    messages: Array.from({ length: MAX_MESSAGES + 20 }, (_, i) => ({ role: i % 2 ? "ai" : "user", text: `m${i}` })),
  });
  const [s] = capHistory([chatty]);
  assert.equal(s.messages.length, MAX_MESSAGES);
  assert.equal(s.messages.at(-1).text, `m${MAX_MESSAGES + 19}`, "keeps the most recent messages");
});

test("total size is capped by dropping the oldest sessions", () => {
  const big = Array.from({ length: MAX_SESSIONS }, (_, i) => {
    const s = session(`big${i}`);
    s.messages[1].text = "y".repeat(MAX_ANSWER_CHARS);
    s.messages = Array.from({ length: 10 }, () => s.messages[1]);
    return s;
  });
  const kept = capHistory(big);
  assert.ok(JSON.stringify(kept).length <= MAX_TOTAL_CHARS);
  assert.equal(kept[0].id, "big0", "newest sessions are first and kept");
});

test("parseHistory strips code from sessions stored by older versions and rejects junk", () => {
  const old = JSON.stringify([session("old"), { nope: true }, "x"]);
  const parsed = parseHistory(old);
  assert.equal(parsed.length, 1);
  assert.equal(JSON.stringify(parsed).includes("SECRET_CODE"), false);
  assert.deepEqual(parseHistory("{not json"), []);
  assert.deepEqual(parseHistory(null), []);
});
