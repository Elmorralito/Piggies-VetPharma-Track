import assert from "node:assert/strict";
import { test } from "node:test";

import { bindActiveLocale } from "../i18n/activeLocale.ts";
import { ApiClientError } from "./errors.ts";
import { formatApiError } from "./formatApiError.ts";

test("unmapped Spanish errors show the server message instead of generic guidance", () => {
  bindActiveLocale("es_LATAM");
  const formatted = formatApiError(
    new ApiClientError(500, {
      error: {
        error_code: "INTERNAL_ERROR",
        message: "Deep analysis ensemble could not be serialized",
        correlation_id: "corr-123",
      },
    }),
  );
  assert.match(formatted.guidance, /Deep analysis ensemble could not be serialized/);
  assert.match(formatted.guidance, /INTERNAL_ERROR/);
  assert.match(formatted.guidance, /corr-123/);
  assert.doesNotMatch(formatted.guidance, /mensaje anterior/);
  assert.doesNotMatch(formatted.guidance, /Si continúa, comparte la referencia/);
  bindActiveLocale("en_US");
});

test("mapped errors keep operator guidance and append extra server detail", () => {
  bindActiveLocale("en_US");
  const formatted = formatApiError(
    new ApiClientError(422, {
      error: {
        error_code: "INSIGHTS_INVALID_QUERY",
        message: "cover_basis must be one of trailing_days, tracking_window, stock_policy",
      },
    }),
  );
  assert.match(formatted.guidance, /Those Insights filters are not valid/);
  assert.match(formatted.guidance, /cover_basis must be one of/);
});

test("timeouts keep operator retry copy instead of the abort name", () => {
  bindActiveLocale("en_US");
  const timeout = new Error("The operation was aborted due to timeout");
  timeout.name = "TimeoutError";
  const formatted = formatApiError(timeout);
  assert.match(formatted.guidance, /took too long/);
  assert.doesNotMatch(formatted.guidance, /TimeoutError/);
});

test("HTML upstream bodies are not shown as the operator message", () => {
  bindActiveLocale("en_US");
  const formatted = formatApiError(
    new ApiClientError(502, {
      error: {
        error_code: "CLIENT_ERROR",
        message: "<html><body>Bad gateway</body></html>",
      },
    }),
  );
  assert.doesNotMatch(formatted.guidance, /<html>/);
  assert.match(formatted.guidance, /CLIENT_ERROR/);
});
