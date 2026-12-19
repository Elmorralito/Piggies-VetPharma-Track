/** Dead sessions. Callers must clear the browser cookie so /login can render. */
export const SESSION_END_CODES = new Set([
  "TOKEN_EXPIRED",
  "SESSION_IDLE_TIMEOUT",
  "MEMBERSHIP_INACTIVE",
  "INVALID_TOKEN",
]);
