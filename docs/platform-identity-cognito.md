# Platform identity (Cognito) vs Piggies login (PR #131)

Status: **decision recorded** (2026-10-22; audit corrections 2026-10-22)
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

## 4. Implementation prerequisites (blocking)

Ship these **before** treating Cognito as a first-class `external_identity` provider
or enabling federated IdPs on the shared pool:

1. **Schema / API widen for `cognito`.** Today #131 constrains
   `external_identity.provider` to `google`|`github` (Alembic `0052`, SQLAlchemy
   CHECK, request schemas `^(google|github)$`). Add a migration + schema/API
   update for `cognito` **before** any code path inserts
   `provider=cognito`. Prefer storing Cognito `sub` (not the Google/GitHub
   federated subject) so one row covers password and federated Hosted UI logins.
2. **PreSignUp (or equivalent allowlist) in the same change as Google/GitHub
   IdPs.** Do not enable federated IdPs on the pool alone: uninvited Google/GitHub
   accounts would still receive an Envoy OIDC platform session. Lab Terraform
   currently has `supported_identity_providers = ["COGNITO"]` only — keep it that
   way until PreSignUp ships with the IdP resources.
3. **Public cutover is atomic with Cognito-only proof.** Set
   `PUBLIC_DIRECT_AUTH=false` (plus Cognito issuer/client id) on the public
   deployment: API returns `direct_portal=false`, forces Google/GitHub off in
   `/oauth/providers`, and 404s `/auth/token` + `/auth/oauth/*`. UI then shows
   only the Cognito exchange path. Prefer also denying those routes at
   Ingress/Gateway. Until cutover, Envoy OIDC alone does **not** stop parallel
   Piggies password / direct OAuth from minting `vp_session`.
4. **Invite IAM is not on the app Deployment role.** Lab keys:
   Secrets Manager `papita/cognito-invite` (`papita-cognito-invite` IAM user).
   See §8 — orchestration job/outbox reads SM; Deployment role must not.

## 5. Invitation / user creation — evaluation

Two directories must stay aligned or users bounce at the wrong layer:

| Directory                       | Answers                                                   |
| ------------------------------- | --------------------------------------------------------- |
| **Cognito**                     | May this person complete platform login (+ MFA / social)? |
| **Piggies `app_user` + grants** | May they pick this tenant and hold these site roles?      |

Today Piggies `POST /admin/users` creates `app_user` with optional password
(`password` nullable). Cognito is separate admin-create. That dual write is the
gap this section closes.

### Alternatives

| Option                           | Flow                                                                                                                                                                                                                       | Pros                                                                      | Cons                                                                               | Verdict                            |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- | ---------------------------------- |
| **A. Dual manual create**        | Operator creates Cognito user (console/`AdminCreateUser`) **and** Piggies `app_user` with same email                                                                                                                       | Zero new code; matches current pools                                      | Drift; two UIs; easy to forget one side                                            | **Bridge only**                    |
| **B. Orchestrated invite**       | Tenant admin creates `app_user` + roles as today; an invite job (via **platform invite principal**, not broad app IAM) calls Cognito `AdminCreateUser`. Social: federate via Cognito; **PreSignUp** rejects unknown emails | One admin UX; keeps “IdP ≠ source of roles”; works for password + socials | Needs platform invite path; email delivery; multi-tenant same email across tenants | **Recommended**                    |
| **C. Cognito-first invite**      | Invite only in Cognito; first login auto-creates `app_user`                                                                                                                                                                | Fast for ops who live in AWS                                              | Breaks #131 rule (IdP creates users); roles/sites undefined                        | **Reject**                         |
| **D. Allowlist-only socials**    | No Cognito native users; PreSignUp allows Google/GitHub only if email ∈ allowlist synced from `app_user`                                                                                                                   | No temp passwords                                                         | No Cognito password path; sync lag; noreply emails                                 | **Optional add-on**, not sole path |
| **E. Full self-service sign-up** | Cognito public sign-up + auto provision                                                                                                                                                                                    | Low friction                                                              | Violates admin-create / compliance posture                                         | **Reject** for now                 |

### Recommended model (B)

```text
tenant_admin → Invite user in Piggies (email, admin label, site roles)
            → persist app_user (no usable public password; hash null or unusable)
            → enqueue invite → platform invite principal AdminCreateUser(email)
            → user opens Cognito Hosted UI (password invite OR Google/GitHub)
            → edge session → Piggies ticket → tenant select → JWT
            → external_identity(provider=cognito, subject=sub) linked at select
```

**Rules that keep both sides honest:**

1. **Piggies remains SoT for authorization** — no Cognito groups for site roles.
2. **Cognito remains SoT for authentication** — no public Piggies password UI.
3. **Email is the join key until `sub` is linked** — verified email must match an
   existing `app_user` in at least one tenant (same as #131 social rules). Admin UI
   must warn that a mistyped email is an operational account-takeover risk until
   `sub` is bound.
4. **Federation without prior Cognito user:** Hosted UI + Google can create a
   Cognito federated user on first login. Guard with **PreSignUp** (deny unless
   email is already invited / in allowlist derived from known `app_user` emails)
   so random Google accounts cannot mint platform sessions. Ship PreSignUp **with**
   IdP enablement (§4.2).
5. **Same person, many tenants:** one Cognito user; many `app_user` rows (per
   tenant) sharing email — ticket lists all eligible tenants (already #131).
6. **Disable / offboard:** deactivate Cognito user (blocks login) **and** revoke
   Piggies grants; clear Envoy OIDC cookie and `vp_session` on logout (dual
   session — see open Q5).
7. **Local/dev:** skip Cognito; keep optional Argon2 password on `app_user`.

### What changes in admin UX

| Field / action                         | Public-oriented product                                                    | Local/dev                        |
| -------------------------------------- | -------------------------------------------------------------------------- | -------------------------------- |
| Invite email + **admin label** + roles | Required — admin label is directory-only                                   | Same                             |
| User-facing `display_name`             | **Not set by admin**; provisional until Cognito/IdP profile on first login | Same                             |
| Set Piggies password                   | **Remove / ignore** on public                                              | Optional                         |
| “Send platform invite”                 | Default on → enqueue Cognito invite (`identity.user_created` outbox)       | N/A                              |
| “Allow Google/GitHub”                  | Implicit if federated IdPs enabled + allowlist                             | Direct OAuth only if Cognito off |

### Failure modes to design for

- Cognito invite sent, `app_user` missing → user logs in, ticket empty / 403 — bad UX; **create app_user first**, Cognito second (outbox).
- `app_user` created, Cognito invite fails → retry from admin; user cannot reach portal.
- Google email ≠ invited email → PreSignUp or ticket eligibility fails closed (good).
- GitHub `noreply` — reject (same as #131).

## 6. Module boundaries

**Platform (lab / Cognito)**

- User pool, MFA, admin-create / invite emails.
- Hosted UI; Google + GitHub as Cognito IdPs **only with** PreSignUp.
- PreSignUp (or allowlist) to block unknown federated sign-ups.
- Envoy `SecurityPolicy` OIDC (`SameSite=None`).
- **Platform invite principal** (worker/Lambda/small service): least-privilege
  Cognito admin APIs; rate limits + audit. Not the Piggies pod role.

**Piggies**

- Tenant admin user + grant APIs (create enqueues invite; does not hold
  `cognito-idp:*`).
- Cognito identity → same ticket → tenant select → JWT.
- `external_identity` for `cognito` (after §4.1 migration).
- Public UI: no password/social buttons; tenant chooser only.
- Public ingress: Cognito exchange + select only (§4.3).

## 7. Phased rollout

Order is intentional — do not skip or invert steps 2–4.

1. **Merge #131** (ticket + tenant select + `external_identity` for google/github).
2. **Schema prerequisite (§4.1):** migration + API allow `provider=cognito`.
3. **Lab — federation + PreSignUp together:** add Google/GitHub IdPs **and**
   PreSignUp/allowlist in one change; keep Envoy OIDC. Do not enable IdPs first.
4. **Piggies Cognito adapter + public cutover (§4.3):** Cognito proof → ticket
   flow; hide public password/social UI; ingress deny parallel auth paths on
   public hosts.
5. **Orchestrated invite (option B):** `CreateTenantUser` → outbox → platform
   invite principal `AdminCreateUser` when the tenant slug is in
   `COGNITO_INVITE_TENANT_SLUGS` (public: admin tenant only; empty = never
   invite). Other tenants keep `app_user` + grants without Cognito create.
6. **Deprecate** public use of Piggies `GOOGLE_OAUTH_*` / `GITHUB_OAUTH_*` /
   password forms (env may remain for LAN/compose).
7. **Other agroinversiones apps:** same Cognito portal + their own RP
   ticket/session; share the invite principal where possible.

Bridge until step 5: option A (manual Cognito + matching `app_user` email).

## 8. Non-goals

- Replacing owned JWT with Cognito access tokens in handlers.
- Cognito groups as site RBAC.
- Self-service Cognito sign-up.
- Auto-creating `app_user` / tenants from Cognito.
- Attaching broad `cognito-idp:*` to the Piggies Deployment role.

## 9. Open questions and decisions

| #   | Topic                                                                              | Status                                                                                                                                                                                                                                                                                                                         |
| --- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | Single-tenant match: keep mandatory chooser (#131) or auto-select?                 | **Open**                                                                                                                                                                                                                                                                                                                       |
| 2   | Envoy OIDC long-term vs origin-verify-only once app always requires Cognito proof? | **Open**                                                                                                                                                                                                                                                                                                                       |
| 3   | One Cognito app client per hostname vs shared Envoy + BFF client?                  | **Open**                                                                                                                                                                                                                                                                                                                       |
| 4   | Who may call `AdminCreateUser`?                                                    | **Decided:** a **platform invite principal** (shared worker/service with least-privilege IAM, rate limits, audit). Tenant admins create `app_user` + enqueue invite; they do **not** receive Cognito admin credentials on the app role. Platform operators may still use console/`AdminCreateUser` during the option-A bridge. |
| 5   | Offboard: soft-disable Cognito + revoke grants in one admin action in v1?          | **Open** — until then document dual logout (Envoy + `vp_session`)                                                                                                                                                                                                                                                              |

## 10. Edge / Terraform touchpoints (lab)

- `stacks/aws-edge/infra/cognito.tf` + `cognito_federation.tf` +
  `cognito_github_oidc.tf` — Google IdP and/or GitHub via OIDC shim **with**
  PreSignUp Lambda (opt-in via `enable_cognito_federation`); keep
  `allow_admin_create_user_only`. App still links `provider=cognito` (Cognito
  `sub`), not raw Google/GitHub subjects.
- Envoy OIDC policy — keep `SameSite=None`.
- IAM for **platform invite principal** only:
  `cognito-idp:AdminCreateUser`, `AdminDisableUser`,
  `AdminResetUserPassword` (resend), scoped to the edge user pool ARN — not
  `cognito-idp:*` on the app Deployment.
- Gateway/HTTPRoute or Envoy policy for public cutover denylists (§4.3).
