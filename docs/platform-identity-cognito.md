# Platform identity (Cognito) vs Piggies login (PR #131)

Status: **decision recorded** (2026-10-22)
Related: [PR #131](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/131), lab edge
`papita-terraform-proxmox-lab` (`stacks/aws-edge`, Envoy `SecurityPolicy` OIDC).

## 1. Decision (locked)

| Concern                       | Owner                                                  |
| ----------------------------- | ------------------------------------------------------ |
| Manual (email/password) login | **Cognito** Hosted UI (+ MFA)                          |
| Google / GitHub               | **Cognito** federated IdPs (not Piggies OAuth buttons) |
| Tenant selection → owned JWT  | **Piggies** — **unchanged** from PR #131               |
| Roles / sites / tenants       | **Piggies** only (`app_user`, `user_role`)             |
| Who may authenticate publicly | Cognito user (native invite and/or allowed federation) |
| Who may enter a tenant        | Pre-provisioned `app_user` matching verified email/sub |

**Login sequencing (unchanged shape):**

```text
identity proof (now Cognito) → tenant-selection ticket → choose tenant → vp_session JWT
```

Piggies stops owning the public portal UI. It keeps the RP half: exchange a Cognito
identity proof for the same ticket flow #131 already builds for Google/GitHub.

**LAN / compose:** Cognito optional; keep local password (and optional direct social)
only where there is no Envoy Cognito gate — not as a second public portal.

## 2. Why #131 still lands

PR #131 already encodes the right app contract:

1. Identity proof first → short-lived choice ticket (no session).
2. Tenant selection second.
3. Session JWT only after choice.
4. IdP never creates tenants, users, or role grants — admin creates `app_user`;
   provider subject links at selection (`external_identity`).
5. Provider-agnostic ports (`complete_external_login`, `select_external_tenant`).

Cognito is `provider=cognito` (issuer
`https://cognito-idp.us-east-2.amazonaws.com/<poolId>`). Public Google/GitHub
subjects appear as Cognito federated identities; Piggies still links
`issuer+subject` (or verified email) to existing `app_user` rows.

## 3. Target public sequence

```mermaid
sequenceDiagram
  participant Browser
  participant CloudFront
  participant Envoy
  participant Cognito
  participant PiggiesBFF
  participant PiggiesAPI

  Browser->>CloudFront: GET piggies.../
  CloudFront->>Envoy: + X-Origin-Verify
  Envoy->>Cognito: OIDC if no session (password / Google / GitHub)
  Cognito-->>Browser: MFA + callback
  Envoy-->>Browser: app HTML
  Browser->>PiggiesBFF: exchange Cognito identity
  PiggiesAPI-->>Browser: tenant-selection ticket
  Browser->>PiggiesBFF: select tenant
  PiggiesAPI-->>Browser: vp_session JWT
```

No Piggies password/social form on public origins — only tenant chooser when needed.

## 4. Invitation / user creation — evaluation

Two directories must stay aligned or users bounce at the wrong layer:

| Directory                       | Answers                                                   |
| ------------------------------- | --------------------------------------------------------- |
| **Cognito**                     | May this person complete platform login (+ MFA / social)? |
| **Piggies `app_user` + grants** | May they pick this tenant and hold these site roles?      |

Today Piggies `POST /admin/users` creates `app_user` with optional password
(`password` nullable). Cognito is separate admin-create. That dual write is the
gap this section closes.

### Alternatives

| Option                             | Flow                                                                                                                                                                                                                                        | Pros                                                                      | Cons                                                                                        | Verdict                            |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ---------------------------------- |
| **A. Dual manual create**          | Operator creates Cognito user (console/`AdminCreateUser`) **and** Piggies `app_user` with same email                                                                                                                                        | Zero new code; matches current pools                                      | Drift; two UIs; easy to forget one side                                                     | **Bridge only**                    |
| **B. Piggies-orchestrated invite** | Tenant admin creates `app_user` + roles as today; same command (or outbox job) calls Cognito `AdminCreateUser` (invite email / temp password). Social: federate via Cognito; **PreSignUp** (or equivalent allowlist) rejects unknown emails | One admin UX; keeps “IdP ≠ source of roles”; works for password + socials | Needs IAM from API/worker → Cognito; email delivery; multi-tenant same email across tenants | **Recommended**                    |
| **C. Cognito-first invite**        | Invite only in Cognito; first login auto-creates `app_user`                                                                                                                                                                                 | Fast for ops who live in AWS                                              | Breaks #131 rule (IdP creates users); roles/sites undefined                                 | **Reject**                         |
| **D. Allowlist-only socials**      | No Cognito native users; PreSignUp allows Google/GitHub only if email ∈ allowlist synced from `app_user`                                                                                                                                    | No temp passwords                                                         | No Cognito password path; sync lag; noreply emails                                          | **Optional add-on**, not sole path |
| **E. Full self-service sign-up**   | Cognito public sign-up + auto provision                                                                                                                                                                                                     | Low friction                                                              | Violates admin-create / compliance posture                                                  | **Reject** for now                 |

### Recommended model (B)

```text
tenant_admin → Create user in Piggies (email, display name, site roles)
            → persist app_user (password_hash null for public users)
            → AdminCreateUser(email) in Cognito [invite / FORCE_CHANGE_PASSWORD]
            → user opens Cognito Hosted UI (password invite OR Google/GitHub)
            → edge session → Piggies ticket → tenant select → JWT
            → external_identity(provider=cognito, subject=sub) linked at select
```

**Rules that keep both sides honest:**

1. **Piggies remains SoT for authorization** — no Cognito groups for site roles.
2. **Cognito remains SoT for authentication** — no public Piggies password UI.
3. **Email is the join key until `sub` is linked** — verified email must match an
   existing `app_user` in at least one tenant (same as #131 social rules).
4. **Federation without prior Cognito user:** Hosted UI + Google can create a
   Cognito federated user on first login. Guard with **PreSignUp** (deny unless
   email is already invited / in allowlist derived from known `app_user` emails)
   so random Google accounts cannot mint platform sessions.
5. **Same person, many tenants:** one Cognito user; many `app_user` rows (per
   tenant) sharing email — ticket lists all eligible tenants (already #131).
6. **Disable / offboard:** deactivate or delete Cognito user (blocks login) **and**
   revoke Piggies grants (blocks JWT usefulness). Prefer automate both from the
   same admin action later.
7. **Local/dev:** skip Cognito; keep optional Argon2 password on `app_user`.

### What changes in admin UX

| Field / action                      | Public-oriented product                        | Local/dev                        |
| ----------------------------------- | ---------------------------------------------- | -------------------------------- |
| Create user email + display + roles | Required (unchanged)                           | Same                             |
| Set Piggies password                | **Remove / ignore** on public                  | Optional                         |
| “Send platform invite”              | Default on → Cognito `AdminCreateUser`         | N/A                              |
| “Allow Google/GitHub”               | Implicit if federated IdPs enabled + allowlist | Direct OAuth only if Cognito off |

### Failure modes to design for

- Cognito invite sent, `app_user` missing → user logs in, ticket empty / 403 — bad UX; **create app_user first**, Cognito second (or transactional outbox).
- `app_user` created, Cognito invite fails → retry from admin; user cannot reach portal.
- Google email ≠ invited email → PreSignUp or ticket eligibility fails closed (good).
- GitHub `noreply` — reject (same as #131).

## 5. Module boundaries

**Platform (lab / Cognito)**

- User pool, MFA, admin-create / invite emails.
- Hosted UI; Google + GitHub as Cognito IdPs.
- PreSignUp (or allowlist) to block unknown federated sign-ups.
- Envoy `SecurityPolicy` OIDC (`SameSite=None`).

**Piggies**

- Tenant admin user + grant APIs (extend create to trigger Cognito invite).
- Cognito identity → same ticket → tenant select → JWT.
- `external_identity` for `cognito`.
- Public UI: no password/social buttons; tenant chooser only.

## 6. Phased rollout

1. Merge #131 (ticket + tenant select + `external_identity`).
2. Lab: federate Google/GitHub into Cognito; keep Envoy OIDC.
3. Piggies: Cognito proof → existing ticket flow; hide public password/social UI.
4. Wire **orchestrated invite** (option B) from `CreateTenantUser` (+ retry/admin “resend invite”).
5. PreSignUp allowlist for federated-first logins.
6. Deprecate public use of Piggies `GOOGLE_OAUTH_*` / `GITHUB_OAUTH_*` / password forms.
7. Other agroinversiones apps: same Cognito portal + their own RP ticket/session.

## 7. Non-goals

- Replacing owned JWT with Cognito access tokens in handlers.
- Cognito groups as site RBAC.
- Self-service Cognito sign-up.
- Auto-creating `app_user` / tenants from Cognito.

## 8. Remaining open questions

1. Single-tenant match: keep mandatory chooser (#131) or auto-select?
2. Envoy OIDC long-term vs origin-verify-only once app always requires Cognito proof?
3. One Cognito app client per hostname vs shared Envoy + BFF client?
4. Who may call `AdminCreateUser` — Piggies API role, or a small platform invite service used by all apps?
5. Offboard: soft-disable Cognito + revoke grants in one admin action in v1?

## 9. Edge / Terraform touchpoints (lab)

- `stacks/aws-edge/infra/cognito.tf` — Google/GitHub IdPs; invite email config; PreSignUp Lambda hook.
- Envoy OIDC policy — keep `SameSite=None`.
- IAM for invite principal (API/worker) with least privilege: `AdminCreateUser`,
  `AdminDisableUser`, `AdminResetUserPassword` (resend), not broad user-pool `*`.
