# Contributing to Piggies VetPharma Track

Thank you for contributing to **Piggies VetPharma Track**.

## Development Setup

- **Backend (Python 3.14 / Poetry):**
  ```bash
  poetry install --with dev
  poetry run pytest
  ```
- **Frontend (Next.js App Router):**
  ```bash
  cd modules/frontend
  npm install
  npm run lint && npm run typecheck
  ```
- **Pre-commit hooks:**
  ```bash
  pre-commit run --all-files
  ```

## Pull Request Guidelines

1. Branch from `main` using a descriptive prefix (`feat/`, `fix/`, `ops/`, `docs/`, `chore/`).
2. Keep commits focused and follow Conventional Commits (`feat:`, `fix:`, `ops:`, `docs:`, `chore:`).
3. Never commit secrets, `.env` files, private keys, database dumps, or hardcoded private LAN IPs (`10.x`, `172.16-31.x`, `192.168.x`).
4. Run the relevant backend/frontend tests and linters before opening a pull request.
5. Link related issues in the PR description (e.g., `Refs #N` or `Closes #N`).

## Security

Do **not** open public issues for security vulnerabilities. Follow the reporting process in [SECURITY.md](SECURITY.md).
