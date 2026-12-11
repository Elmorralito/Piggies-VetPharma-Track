import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import {
  isPlaceholderReleaseTag,
  normalizeReleaseTag,
  resetReleaseTagCacheForTest,
  resolveLatestGithubReleaseTag,
} from "./releaseTag.ts";

afterEach(() => {
  resetReleaseTagCacheForTest();
});

describe("isPlaceholderReleaseTag", () => {
  it("treats empty and latest as placeholders", () => {
    assert.equal(isPlaceholderReleaseTag(""), true);
    assert.equal(isPlaceholderReleaseTag("  "), true);
    assert.equal(isPlaceholderReleaseTag("latest"), true);
    assert.equal(isPlaceholderReleaseTag("LATEST"), true);
    assert.equal(isPlaceholderReleaseTag(null), true);
  });

  it("keeps concrete release tags", () => {
    assert.equal(isPlaceholderReleaseTag("v1.46.1"), false);
    assert.equal(isPlaceholderReleaseTag("1.46.1"), false);
  });
});

describe("normalizeReleaseTag", () => {
  it("prefixes bare semver with v and drops placeholders", () => {
    assert.equal(normalizeReleaseTag("1.46.1"), "v1.46.1");
    assert.equal(normalizeReleaseTag("v1.46.1"), "v1.46.1");
    assert.equal(normalizeReleaseTag("latest"), "");
    assert.equal(normalizeReleaseTag(""), "");
  });
});

describe("resolveLatestGithubReleaseTag", () => {
  it("reads tag_name from GitHub latest release and caches it", async () => {
    let calls = 0;
    const fakeFetch: typeof fetch = async () => {
      calls += 1;
      return new Response(JSON.stringify({ tag_name: "v1.46.1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    const first = await resolveLatestGithubReleaseTag(fakeFetch, "Elmorralito/Piggies-VetPharma-Track");
    const second = await resolveLatestGithubReleaseTag(fakeFetch, "Elmorralito/Piggies-VetPharma-Track");
    assert.equal(first, "v1.46.1");
    assert.equal(second, "v1.46.1");
    assert.equal(calls, 1);
  });

  it("returns empty string on network or HTTP failure", async () => {
    const failingFetch: typeof fetch = async () => new Response(null, { status: 404 });
    const tag = await resolveLatestGithubReleaseTag(failingFetch, "Elmorralito/Piggies-VetPharma-Track");
    assert.equal(tag, "");
  });
});
