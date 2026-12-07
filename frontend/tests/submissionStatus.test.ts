import assert from "node:assert/strict";
import test from "node:test";
import { isTerminalVerdict } from "../src/lib/submissionStatus.ts";

test("OLE and system errors are terminal submission verdicts", () => {
  assert.equal(isTerminalVerdict("OLE"), true);
  assert.equal(isTerminalVerdict("SE"), true);
  assert.equal(isTerminalVerdict("RUNNING"), false);
});
