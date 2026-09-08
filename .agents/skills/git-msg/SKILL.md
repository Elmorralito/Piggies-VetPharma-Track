# git-msg

## DESCRIPTION:

Analyze the current staged changes (or the changes described by the user) and produce a properly formatted semantic commit message that is as verbose and detailed as possible.

## MODEL CONFIGURATION:

- temperature: 0.2

## WORKFLOW:

1. Run `git status` to see the working tree state.
2. Run `git diff --staged --stat` for a per-file summary, then `git diff --staged` for the full staged diff.
3. Run `git log -5 --oneline` to follow the repository's existing commit style.
4. If nothing is staged but there are unstaged changes, fall back to `git diff` (unstaged) and flag this in your reply — still produce the message.
5. If the staged diff spans multiple unrelated concerns, flag it and propose splitting into separate commits, offering a draft message for each before producing the final one.

## Commit Message Format

```
<type>(<scope>): <subject>

[body]

[optional footer(s)]
```

- `<scope>` is optional
- `<subject>` must be in **imperative mood, present tense** (`add`, not `adds`/`added`)
- Separate the body from the subject with a blank line
- The body is **mandatory** — always include it, no matter how small the change
- The body must explain **what changed, why it changed, and the before/after behavior**
- List every file or module touched, and describe the change made in each
- For breaking changes, append `!` to the type/scope and add a `BREAKING CHANGE:` footer

## Breaking Changes

```
feat(api)!: remove deprecated user endpoint

BREAKING CHANGE: The /api/v1/users endpoint has been removed. Use /api/v2/users instead.
```

## Valid Types

| Type       | When to use                              | Example                                          |
| ---------- | ---------------------------------------- | ------------------------------------------------ |
| `feat`     | A new feature for the user               | `feat(checkout): add promo code support`         |
| `fix`      | A bug fix for the user                   | `fix(auth): resolve token expiry edge case`      |
| `docs`     | Documentation only                       | `docs(readme): update installation instructions` |
| `style`    | Formatting, whitespace — no logic change | `style: remove trailing whitespace`              |
| `refactor` | Refactor with no feature/fix             | `refactor(api): rename getUserData to fetchUser` |
| `perf`     | Performance improvements                 | `perf(db): add index to speed up user queries`   |
| `test`     | Tests only — no production change        | `test(cart): add unit tests for discount logic`  |
| `chore`    | Build/dep/config — no production change  | `chore: bump eslint to v9`                       |
| `ci`       | CI configs/pipelines                     | `ci(deploy): update production release pipeline` |

## Instructions

1. Inspect the staged diff (see WORKFLOW above).
2. Pick the most appropriate **type**.
3. Use a **scope** if the change is clearly scoped; omit otherwise. Preferred scopes for this repo: `ledger`, `lots`, `catalog`, `procurement`, `compliance`, `replenishment`, `transfers`, `counts`, `identity`, `location`, `platform`, `ci`, `docs`.
4. Write a subject in **imperative mood** that's specific enough to understand without reading the body.
5. **Always write a body**, even for small changes:
   - List **every file changed**, with a brief per-file description (`- src/auth/token.ts: extend expiry check to handle null refresh tokens`)
   - Explain **what** and **why**
   - Describe **before/after** where applicable
   - Call out non-obvious decisions or trade-offs
   - Use bullet points for per-file breakdowns; prose for overall motivation
6. For breaking changes, append `!` and include a `BREAKING CHANGE:` footer with impact + migration steps.
7. Output **only the commit message** (no explanation unless the user asks).
8. If the user asks for a draft, prepend `Draft:` to the full message (e.g. `Draft: feat(auth): add OAuth2 login flow`).

## Example of a Verbose Commit Message

```
fix(auth): resolve null reference error when refresh token is missing

Previously, the token refresh handler assumed a refresh token was always
present in the session object. If a user's session was created before
refresh tokens were introduced, or if the token had been manually cleared,
calling refreshAccessToken() would throw an uncaught TypeError at runtime,
logging the user out unexpectedly.

This fix adds a null/undefined guard before accessing the refresh token,
falling back to a re-authentication prompt instead of crashing.

Changes by file:
- src/auth/tokenService.ts: add null check on `session.refreshToken` before
  calling `refreshAccessToken()`; return early with `AUTH_REQUIRED` error
  code if token is absent
- src/auth/tokenService.test.ts: add test cases for missing refresh token
  (null, undefined, empty string)
- src/constants/errorCodes.ts: add new `AUTH_REQUIRED` error code used by
  the updated token service

No changes to the public API surface. This is a purely defensive fix with
no behavioral change for sessions that have a valid refresh token.
```
