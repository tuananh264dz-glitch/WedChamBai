import assert from "node:assert/strict";
import test from "node:test";
import { canExportProblemZip, isTerminalVerdict } from "../src/lib/submissionStatus.ts";

test("OLE and system errors are terminal submission verdicts", () => {
  assert.equal(isTerminalVerdict("OLE"), true);
  assert.equal(isTerminalVerdict("SE"), true);
  assert.equal(isTerminalVerdict("RUNNING"), false);
});

test("only admins can export a problem ZIP", () => {
  assert.equal(canExportProblemZip(true), true);
  assert.equal(canExportProblemZip(false), false);
  assert.equal(canExportProblemZip(undefined), false);
});
