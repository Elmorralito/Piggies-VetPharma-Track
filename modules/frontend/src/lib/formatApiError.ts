import { getActiveMessages } from "../i18n/activeLocale.ts";
import {
  ApiClientError,
  guidanceForError,
  hasMappedErrorGuidance,
} from "./errors.ts";

const OPERATOR_MESSAGE_MAX = 400;

function sanitizeOperatorMessage(raw: string): string {
  const text = raw.replace(/\s+/g, " ").trim();
  if (!text) return "";
  if (/^<!DOCTYPE html/i.test(text) || /^<html[\s>]/i.test(text)) return "";
  if (/traceback \(most recent call last\)/i.test(text) || /\bfile "[^"]+", line \d+/i.test(text)) {
    return "";
  }
  return text.length > OPERATOR_MESSAGE_MAX ? `${text.slice(0, OPERATOR_MESSAGE_MAX - 1)}…` : text;
}

function validationDetail(details: Record<string, unknown>): string {
  const errors = details.errors;
  if (!Array.isArray(errors) || errors.length === 0) return "";
  const parts: string[] = [];
  for (const item of errors.slice(0, 4)) {
    if (!item || typeof item !== "object") continue;
    const row = item as { loc?: unknown; msg?: unknown };
    const msg = typeof row.msg === "string" ? sanitizeOperatorMessage(row.msg) : "";
    if (!msg) continue;
    const loc = Array.isArray(row.loc)
      ? row.loc.filter((part) => part !== "body" && part !== "query").join(".")
      : "";
    parts.push(loc ? `${loc}: ${msg}` : msg);
  }
  return parts.join("; ");
}

function detailSuffix(details: Record<string, unknown>): string {
  const parts: string[] = [];
  const path = details.path;
  if (typeof path === "string" && path) {
    parts.push(path);
  }
  const retry = details.retry_after_seconds;
  if (typeof retry === "number" && Number.isFinite(retry)) {
    parts.push(`retry in ~${retry}s`);
  }
  const validation = validationDetail(details);
  if (validation) parts.push(validation);
  return parts.length ? ` (${parts.join("; ")})` : "";
}

function correlationSuffix(correlationId: string): string {
  if (!correlationId) return "";
  return ` ${getActiveMessages().errors.correlationLabel.replace("{id}", correlationId)}`;
}

function joinGuidance(parts: Array<string | undefined>): string {
  return parts
    .map((part) => (part ?? "").trim())
    .filter(Boolean)
    .join(" ");
}

export function formatApiError(
  err: unknown,
  opts?: { asAdmin?: boolean; viewerIsTenantAdmin?: boolean },
): { title: string; guidance: string } {
  const messages = getActiveMessages();
  if (
    (typeof DOMException !== "undefined" && err instanceof DOMException) ||
    err instanceof Error
  ) {
    if (err.name === "TimeoutError" || err.name === "AbortError") {
      return {
        title: messages.errors.actionFailedTitle,
        guidance: joinGuidance([
          messages.errors.requestTimeoutGuidance,
          messages.common.retryGuidance,
        ]),
      };
    }
  }
  if (err instanceof ApiClientError) {
    const code =
      err.errorCode === "CLIENT_ERROR" && err.message === "local_rate_limited"
        ? "LOCAL_RATE_LIMITED"
        : err.errorCode;
    const serverMessage = sanitizeOperatorMessage(err.message);
    const extras = `${detailSuffix(err.details)}${correlationSuffix(err.correlationId)}`;

    if (code === "LOCAL_RATE_LIMITED" || code === "RATE_LIMITED") {
      const e = messages.errors;
      return {
        title: e.localRateLimitedTitle,
        guidance: joinGuidance([e.localRateLimitedGuidance, extras]),
      };
    }

    if (code === "MODULE_DISABLED") {
      const asAdmin = opts?.asAdmin ?? opts?.viewerIsTenantAdmin ?? false;
      if (!asAdmin) {
        return { title: "", guidance: "" };
      }
      const e = messages.errors;
      const moduleKey = typeof err.details.module === "string" ? err.details.module.trim() : "";
      const label = (moduleKey && e.moduleLabels[moduleKey]) || moduleKey || e.moduleDisabledFallback;
      return {
        title: e.moduleDisabledTitleNamed.replace("{module}", label),
        guidance: e.moduleDisabledAdminNamed.replaceAll("{module}", label),
      };
    }

    if (hasMappedErrorGuidance(code)) {
      const mapped = guidanceForError(code);
      const extraDetail =
        serverMessage && !mapped.includes(serverMessage) && serverMessage !== code
          ? serverMessage
          : "";
      return {
        title: messages.errors.actionFailedTitle,
        guidance: joinGuidance([mapped, extraDetail, extras]),
      };
    }

    const detail =
      serverMessage || messages.common.requestFailed.replace("{status}", String(err.status));
    return {
      title: messages.errors.actionFailedTitle,
      guidance: joinGuidance([
        code ? `${code}: ${detail}` : detail,
        extras,
        messages.common.retryGuidance,
      ]),
    };
  }
  const detail =
    err instanceof Error
      ? sanitizeOperatorMessage(err.message) || messages.common.unexpectedError
      : messages.common.unexpectedError;
  return {
    title: messages.errors.actionFailedTitle,
    guidance: joinGuidance([detail, messages.common.retryGuidance]),
  };
}
