// Decision D3: the two browser preferences (editor font size, chat history on/off) are
// validated and stored immediately. Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { DEFAULT_PREFERENCES, PREFERENCES_KEY, parsePreferences, readPreferences, updatePreferences }
  from "../src/lib/preferences.ts";

const memory = () => {
  const data = new Map();
  return { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)) };
};

test("defaults, and invalid stored values fall back per field", () => {
  assert.deepEqual(parsePreferences(null), DEFAULT_PREFERENCES);
  assert.deepEqual(parsePreferences("{oops"), DEFAULT_PREFERENCES);
  assert.deepEqual(parsePreferences('{"editorFontSize": 99, "chatHistory": "no"}'), DEFAULT_PREFERENCES);
  assert.deepEqual(parsePreferences('{"editorFontSize": 16, "chatHistory": false}'), { editorFontSize: 16, chatHistory: false });
});

test("updates are merged, validated and stored", () => {
  const storage = memory();
  assert.deepEqual(updatePreferences({ chatHistory: false }, storage), { editorFontSize: 13, chatHistory: false });
  assert.deepEqual(updatePreferences({ editorFontSize: 18 }, storage), { editorFontSize: 18, chatHistory: false });
  assert.deepEqual(updatePreferences({ editorFontSize: 7 }, storage), { editorFontSize: 13, chatHistory: false });
  assert.deepEqual(JSON.parse(storage.getItem(PREFERENCES_KEY)), { editorFontSize: 13, chatHistory: false });
  assert.deepEqual(readPreferences(storage), { editorFontSize: 13, chatHistory: false });
});
