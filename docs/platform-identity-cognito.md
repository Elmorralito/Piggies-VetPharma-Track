# Platform identity (Cognito) vs Piggies login (PR #131)

Status: **proposal** (2026-10-22)
Related: [PR #131](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/131), lab edge
`papita-terraform-proxmox-lab` (`stacks/aws-edge`, Envoy `SecurityPolicy` OIDC).

## 1. Recommendation

**Do not scrap PR #131.** Treat it as the app-side half of a centralized identity
model.

| Layer                | Owner                                 | Job                                                                                                                                                                   |
| -------------------- | ------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Platform IdP**     | Amazon Cognito (agroinversiones edge) | One interactive login + MFA for every public `*.agroinversionesrbsas.com` app. Optional: federate Google/GitHub **into Cognito** so the Hosted UI is the only portal. |
| **App RP (Piggies)** | This repo (PR #131 pattern)           | Prove identity → tenant-selection ticket → owned JWT. IdP never creates users/roles/tenants.                                                                          |

**Preferred shape (option C):** Cognito Hosted UI is the sole public login UI.
Google/GitHub become **Cognito identity providers**, not separate buttons that
bypass Cognito. Piggies adds `cognito` as one more `external_identity` provider
(same ports/use cases as Google/GitHub in #131). Envoy keeps requiring a Cognito
OIDC session at the edge (perimeter), or is relaxed later once app-level Cognito
proof is mandatory on public origins.

That is a **unified auth module independent of Piggies**: Cognito (+ lab Terraform)
owns the portal; Piggies (and later apps) are relying parties that only map
`issuer+subject` / verified email → pre-provisioned `app_user`.

## 2. Why #131 is not the enemy

PR #131 already encodes the right app contract:

1. **Identity proof first** (password across tenants, or OAuth code+PKCE).
2. **Tenant selection second** (5-minute ticket, no `tid` in the ticket).
3. **Session JWT only after choice**.
4. **IdP is never a source of users, roles, or tenants** — admin creates
   `app_user`; social link happens at selection time (`external_identity`).
5. Provider-agnostic ports: `oauth_client`, `complete_external_login`,
   `select_external_tenant`.

Cognito fits that contract as `provider=cognito` with issuer
`https://cognito-idp.us-east-2.amazonaws.com/<poolId>`. Direct Google/GitHub
clients in the API remain useful for **local/dev** and non-edge deploys where
Cognito is off.

## 3. Where the conflict actually is

| If we ship both naively                                      | Result                                                                           |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------- |
| Envoy Cognito OIDC **and** Piggies Google/GitHub/password UI | **Two (or three) portals** on every public visit — what we want to avoid.        |
| Drop #131 and only keep Envoy Cognito                        | Loses tenant-selection UX, passwordless admin users, and provider linking model. |
| Drop Cognito edge and only keep #131                         | Loses shared MFA perimeter for every agroinversiones app.                        |

So the conflict is **product sequencing / UX**, not an irreconcilable data model.

## 4. Target login sequence (public edge)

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
  Envoy->>Cognito: OIDC (MFA) if no session cookie
  Cognito-->>Browser: login / MFA / redirect callback
  Envoy-->>Browser: app HTML (authenticated at edge)
  Browser->>PiggiesBFF: enter app (no password form on public)
  Note over PiggiesBFF,PiggiesAPI: Silent or one-click: exchange Cognito identity<br/>for tenant-selection ticket (same as #131)
  Browser->>PiggiesBFF: select tenant
  PiggiesAPI-->>Browser: vp_session JWT (owned)
```

- **Public:** user sees Cognito once (Google/GitHub only if enabled **inside** Cognito).
- **Piggies:** tenant chooser only when multiple tenants match (same page as #131).
- **LAN / compose:** Cognito optional; password + direct Google/GitHub from #131 stay.

## 5. Module boundaries (platform vs app)

**Platform (lab / Cognito — not Piggies business logic)**

- User pool, MFA, admin-create-only (or invites).
- Hosted UI domain, app clients, callback URLs per public hostname.
- Optional Google/GitHub federation **on the Cognito client**.
- Envoy `SecurityPolicy` OIDC (cookie `SameSite=None`, redirect URL, secret).

**Piggies (this repo — extend #131)**

- `external_identity` rows for `cognito` (and keep `google` / `github` for non-edge).
- Map verified email / subject → existing `app_user`; never auto-create tenants/roles.
- Tenant-selection ticket + owned JWT unchanged.
- BFF: on public origin, prefer “continue with edge identity” over showing password
  - Google/GitHub buttons (feature flag / `PUBLIC_APP_ORIGIN` + edge header or
    forwarded access token).

**Third-party / other owned apps**

- Register as Cognito app clients (or Envoy routes) + implement the same RP
  contract: proof → app session; no shared Piggies JWT.

## 6. Phased rollout (Piggies-first)

1. **Merge #131** as the identity-proof / tenant-selection foundation.
2. **Lab:** keep Envoy Cognito gate; document “create Cognito user + matching
   `app_user` email” runbook (already admin-create on both sides).
3. **Add Cognito adapter** in Piggies (`COGNITO_OAUTH_*` or validate Envoy-forwarded
   ID token) → same ticket flow as Google.
4. **UX flag on public origin:** hide password/Google/GitHub buttons when a valid
   Cognito edge session exists; show tenant chooser only.
5. **Optional:** move Google/GitHub IdP config from Piggies env into Cognito
   federation so public users never see a second IdP UI.
6. **Later apps:** copy the RP contract; do not fork Piggies auth UI.

## 7. Explicit non-goals (for now)

- Replacing owned JWT with Cognito access tokens inside handlers.
- Putting site roles / RLS grants in Cognito groups.
- Self-service Cognito sign-up (pool stays admin-create-only unless ownership
  changes that policy).
- Reworking catalog/ledger/procurement.

## 8. Open questions for the owner

1. On public edge, should Google/GitHub appear **only** via Cognito Hosted UI, or
   also as Piggies buttons for a transition period?
2. After Cognito MFA, is **tenant chooser** still required when exactly one tenant
   matches, or auto-select (today #131 always chooser)?
3. Should Envoy keep OIDC long-term, or become origin-verify-only once Piggies
   always requires Cognito proof on public origins?
4. One Cognito app client per public hostname, or one confidential client shared
   by Envoy + Piggies BFF?
5. LAN/Tailscale access to piggies: password-only, or same Cognito?

## 9. Edge / Terraform touchpoints (lab repo)

- `@stacks/aws-edge/infra/cognito.tf` — optional Google/GitHub IdPs on the pool;
  callback URLs already include `https://piggies.../oauth2/callback` for Envoy.
- `@stacks/k8s-ha/addons/edge/policies/security-oidc.yaml` — keep `SameSite=None`;
  do not reintroduce parent `cookieDomain` without CHIPS/`Partitioned` review.
- Piggies Helm: new Cognito settings alongside `GOOGLE_OAUTH_*` / `GITHUB_OAUTH_*`
  from #131; public overlay documents “edge session → tenant select”.
