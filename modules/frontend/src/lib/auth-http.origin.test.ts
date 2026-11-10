import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { browserLoopbackOrigin, originsMatch } from "./origin-match.ts";

describe("originsMatch", () => {
  it("equates localhost and 127.0.0.1 on the same port", () => {
    assert.equal(originsMatch("http://localhost:3000", "http://127.0.0.1:3000"), true);
    assert.equal(originsMatch("http://127.0.0.1:3000", "http://localhost:3000"), true);
  });

  it("keeps a same-port loopback Host and rejects anything else", () => {
    assert.equal(browserLoopbackOrigin("http://127.0.0.1:3000", "localhost:3000"), "http://localhost:3000");
    assert.equal(browserLoopbackOrigin("http://127.0.0.1:3000", "127.0.0.1:3000"), "http://127.0.0.1:3000");
    assert.equal(browserLoopbackOrigin("http://127.0.0.1:3000", "localhost:3001"), null);
    assert.equal(browserLoopbackOrigin("http://127.0.0.1:3000", "example.com"), null);
    assert.equal(browserLoopbackOrigin("http://127.0.0.1:3000", "localhost:3000/login"), null);
  });

  it("rejects different ports or hosts", () => {
    assert.equal(originsMatch("http://localhost:3000", "http://127.0.0.1:3001"), false);
    assert.equal(originsMatch("http://localhost:3000", "https://localhost:3000"), false);
    assert.equal(originsMatch("http://localhost:3000", "http://example.com:3000"), false);
  });
});
