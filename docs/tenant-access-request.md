# Tenant access request (security design)

Complement to **orchestrated invite** (option B in
[platform-identity-cognito.md](./platform-identity-cognito.md)): a person who
already authenticated at Cognito may ask to join a tenant by slug; a
`tenant_admin` approves or rejects. Approval is the only path that creates
`app_user` + grants for that request. This is **not** self-service sign-up into
a tenant.

Status: **implemented (v1)** — users who already have ≥1 tenant on their
selection ticket may request another by exact slug; admins approve/reject with
mandatory site roles (no `tenant_admin` via this path). Tenant flag
`allow_access_requests` (DB default true; Admin Settings toggle via
`GET`/`PATCH /v1/tenant/settings`). Migrations: `0057_tenant_access_request`.

## 1. Why this is dangerous if naive

| Naive behavior                                    | Exploit                                        |
| ------------------------------------------------- | ---------------------------------------------- |
| `404` if slug unknown, `200` if known             | Tenant enumeration / reconnaissance            |
| Autocomplete of tenant names                      | Full tenant directory leak                     |
| Client sends `email` on the request               | Email spoofing / request for someone else      |
| Approve creates admin/default broad roles         | Privilege escalation on first join             |
| Same user can approve their own request           | Self-join                                      |
| Request succeeds without Cognito proof            | Unauthenticated spam / account linking attacks |
| Distinct errors for “already member” vs “pending” | Membership oracle                              |
| Unlimited attempts                                | Slug brute-force / DoS on admins               |

## 2. Preconditions (hard gates)

1. **Platform authentication first.** Requester must hold a valid Cognito proof
   (selection ticket or equivalent short-lived “access-request” ticket) with
   verified email + Cognito `sub`. No anonymous requests.
2. **Piggies remains SoT for authorization.** Approval creates `app_user` +
   explicit grants; Cognito never invents roles.
3. **Invite remains the preferred path** for known hires. Access request is for
   “I know the slug / was told the slug” cases, not discovery.
4. **Empty-tenant Cognito login must be allowed** for this feature: today
   `complete_cognito_login` rejects `unknown_user` when no `app_user` matches.
   That must change to issue a ticket with `tenants=[]` (or a dedicated
   request-only ticket) so the select UI can show “Request access”.

## 3. Recommended UX

**Select-tenant screen** (after Cognito / exchange):

1. List eligible tenants (existing ticket choices) — unchanged.
2. Collapsed section: “Request access to another tenant”.
3. Fields: **tenant slug** (exact, no search API), optional **message** (short,
   length-capped, sanitized), no email field (server binds email from ticket).
4. Submit → uniform success copy: _“If that tenant exists and accepts requests,
   admins will be notified.”_ Never confirm existence.

**Admin console** (authenticated `tenant_admin` session):

1. Inbox: pending access requests for **this** tenant only.
2. Show: requester email (from bound Cognito proof), requested at, message,
   Cognito `sub` (for support), duplicate/pending indicators for admins only.
3. Actions: **Approve** (choose initial role(s) / site — required, no silent
   default admin) or **Reject** (optional reason, audit only).
4. No self-approve if the admin’s email/`sub` matches the requester.

## 4. Data model (proposed)

```text
tenant_access_request
  id              UUID PK
  tenant_id       UUID NOT NULL  -- target tenant (server-resolved from slug)
  requester_email CITEXT NOT NULL
  requester_sub   TEXT NOT NULL  -- Cognito sub at request time
  requester_iss   TEXT NOT NULL
  message         TEXT NULL      -- capped, e.g. 500 chars
  status          TEXT NOT NULL  -- pending | approved | rejected | expired | cancelled
  created_at      timestamptz
  expires_at      timestamptz    -- e.g. 7 days
  decided_at      timestamptz NULL
  decided_by      UUID NULL      -- app_user.id of admin
  decision_note   TEXT NULL
  UNIQUE (tenant_id, requester_sub) WHERE status = 'pending'  -- one open request
```

- Do **not** store client-supplied email; copy from verified ticket claims.
- RLS: requester never reads other tenants’ rows; admins only see their
  `tenant_id`. Prefer admin queries under tenant session RLS as today.

## 5. API surface (sketch)

| Endpoint                                     | Auth                       | Notes                                                                       |
| -------------------------------------------- | -------------------------- | --------------------------------------------------------------------------- |
| `POST /v1/auth/tenant-access-requests`       | Selection / request ticket | Body: `{ selection_token, tenant_slug, message? }`. Constant-time response. |
| `GET /v1/admin/access-requests`              | `tenant_admin` JWT         | List pending for caller’s tenant.                                           |
| `POST /v1/admin/access-requests/{id}/decide` | `tenant_admin` JWT         | Body: `{ decision: approve\|reject, role_grants?, note? }`. Idempotent.     |

Response to create (always the same shape on “accepted for processing”):

```json
{ "accepted": true }
```

Use HTTP `202` for both “queued” and “no-op / unknown slug / already member”
from the client’s perspective. Internally differentiate only in audit logs.

## 6. Security controls (must-haves)

### 6.1 Anti-enumeration

- Resolve slug server-side; if unknown / inactive / requests disabled → still
  return the same `202` + generic message.
- **No** public tenant search, suggest, or “did you mean”.
- Rate-limit by Cognito `sub` **and** by edge IP (Envoy / app): e.g. N
  requests / hour. Exceeding limit → same generic response + slower path
  (or `429` only after clear abuse threshold, still without existence hints).

### 6.2 Proof binding

- Require live selection/request ticket (`token_use` constrained).
- Bind request to `sub` + verified email from ticket; reject ticket reuse
  patterns that don’t match.
- Ticket TTL short (minutes); request row TTL longer (days).
- Selecting a tenant for a session remains a separate step: **pending request
  never mints a `vp_session` for that tenant**.

### 6.3 Approval integrity

- Approve/reject only with live `tenant_admin` grants (reload grants; don’t
  trust JWT role claims alone — already platform rule).
- `request.tenant_id` must equal admin’s `AuthContext.tenant_id` (IDOR guard).
- Reject self-approval (`requester_email` / `sub` vs admin).
- Approve **requires** explicit initial `site_role_grants` (at least one
  non-`tenant_admin` role unless a second confirmer — v1: forbid granting
  `tenant_admin` via access-request approve).
- Fulfilment = create `app_user` (admin_label from email local-part or admin
  input) + grants + optional Cognito allowlist enqueue — same as invite
  fulfilment path where possible.
- Idempotent decide: second decide on non-pending → `409` or no-op with audit.

### 6.4 Abuse & privacy

- Cap message length; strip control chars; store as plain text (no HTML).
- Notify admins via existing outbox/email channel; notification must not
  include secrets; deep link only into admin UI (auth required).
- Audit every create/decide with request id, actor, tenant, outcome.
- Cancel: requester may cancel own pending request with same ticket/`sub`.
- Expiry job marks `expired`; no silent approve.

### 6.5 Tenant policy flag

Per-tenant setting, default **off** or **on** by product choice:

- `allow_access_requests` (bool)
- When off: create API still returns generic `202` (no oracle).

### 6.6 Interaction with PreSignUp / Cognito

- Requester is already a Cognito user (they logged in). Approval creates
  Piggies `app_user` only.
- If email was not on PreSignUp allowlist but Cognito user exists (password
  invite path), fine. If product later allows “Cognito user with zero
  tenants”, PreSignUp policy must stay consistent (only invited emails OR
  explicitly allow “requesting” users — prefer keep PreSignUp invite-only and
  only enable access-request for users who already passed Cognito by invite
  to _some_ other tenant, **or** a controlled “platform applicant” Cognito
  group). **Open product decision** — see §8.

## 7. Threat model (summary)

| Threat                   | Mitigation                                                     |
| ------------------------ | -------------------------------------------------------------- |
| Enumerate tenant slugs   | Uniform responses; rate limits; no search                      |
| Join without approval    | No session until approve + select                              |
| Approve as wrong tenant  | Tenant-scoped admin auth + IDOR check                          |
| Self-approve             | Block matching sub/email                                       |
| Privilege escalation     | No `tenant_admin` via request approve in v1; admin picks roles |
| Spam admins              | Rate limit; one pending per (tenant, sub); expiry              |
| Spoof requester identity | Bind Cognito `sub` + verified email from ticket                |
| Replay old ticket        | Short TTL; status machine on request row                       |
| XSS via message          | Plain text, length cap, encode on render                       |

## 8. Open decisions

1. **Who may request when they have zero tenants?**
   - **A:** Allow Cognito login with empty ticket + access-request only (widens
     PreSignUp / who can reach Hosted UI).
   - **B:** Only users who already belong to ≥1 tenant may request another
     (safer; no change to PreSignUp). **Prefer B for v1.**
2. Default for `allow_access_requests`: off vs on.
3. Notification channel (email vs in-app only).
4. Whether approve reuses invite outbox (`send_platform_invite`) when the
   user already has Cognito (usually skip `AdminCreateUser`; only create
   `app_user` + grants).

## 9. Suggested rollout

1. Ship design + tenant flag (default off).
2. Change select UI + APIs behind flag; prefer **§8 option B** first.
3. Admin inbox + decide with mandatory grants.
4. Metrics: request rate, approve/reject, enumeration-looking 429s.
5. Pen-test focus: enumeration, IDOR decide, self-approve, role escalation.

## 10. Verdict

**Feasible and valuable** as a complement to admin invite, **if and only if**
anti-enumeration + Cognito-bound proof + admin-chosen grants + no
self-approve are non-negotiable. Do **not** add slug search or existence
confirmations. Prefer v1 = “already a member of some tenant, request another”
to avoid weakening PreSignUp.
