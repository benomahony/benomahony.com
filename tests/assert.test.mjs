// Tests for the browser assertion helper the search modules share.
import assert from "node:assert/strict";
import { test } from "node:test";

import { AssertionError, assert as check } from "../assets/assert.js";

test("a false condition throws an AssertionError carrying the message", () => {
  assert.throws(() => check(false, "index has no items"), { name: "AssertionError", message: "index has no items" });
  assert.throws(() => check(false, "index has no items"), AssertionError);
});

test("a true condition returns without throwing", () => {
  assert.equal(check(true, "never shown"), undefined);
});

test("a truthy value that is not true still throws, so callers compare explicitly", () => {
  assert.throws(() => check(1, "one is not true"), AssertionError);
});
