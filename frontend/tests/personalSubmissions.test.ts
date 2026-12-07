import assert from "node:assert/strict";
import test from "node:test";
import { loadOwnSubmissions } from "../src/lib/personalSubmissions.ts";

test("personal stats query only the signed-in user and fetches every page", async () => {
  const calls: string[] = [];
  const loadPage = async (params: string) => {
    calls.push(params);
    const cursor = Number(new URLSearchParams(params.slice(1)).get("cursor") ?? 0);
    return Array.from({ length: cursor === 0 ? 100 : 2 }, (_, index) => ({
      id: cursor + index + 1,
      username: "alice",
    }));
  };

  const rows = await loadOwnSubmissions("alice smith", loadPage as never);

  assert.equal(rows.length, 102);
  assert.match(calls[0], /username=alice%20smith/);
  assert.match(calls[1], /cursor=100/);
  assert.ok(calls.every(call => call.includes("limit=100")));
});
