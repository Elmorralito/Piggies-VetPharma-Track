# Security policy

## Reporting a vulnerability

Report vulnerabilities privately through GitHub: **Security → Report a vulnerability** on this
repository. Do not open a public issue, and do not include real tenant data, credentials or
hostnames in the report.

You will get an acknowledgement within five working days. Fixes ship in the next release; the
advisory is published once a fixed version is deployed.

## Supported versions

Only the latest release on `main` (the version running in production) receives security fixes.

## Handling secrets

- Configuration and secrets come from environment variables; never commit `.env` files
  (`.env.example` lists names only).
- `papita doctor secrets` and gitleaks scan the repository; findings are fixed with
  placeholders, and any exposed credential is rotated.
