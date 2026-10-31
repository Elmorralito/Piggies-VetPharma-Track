#!/usr/bin/env python3
"""Create or refresh a tenant with minimum setup (roles + standard UoM).

Safe to re-run. When creating a new tenant, optionally provisions the first
admin user and an HQ site grant.

Usage (from repo root)::

    DATABASE_URL=postgresql+psycopg://piggies:piggies@localhost:5432/piggies \\
      python3 utils/bootstrap_tenant.py --slug demo --name Demo \\
      --admin-email admin@demo.test --admin-password local-dev-password

    # Existing tenant: only ensure roles + UoM
    DATABASE_URL=... python3 utils/bootstrap_tenant.py --slug demo
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

_BACKEND_SRC = Path(__file__).resolve().parents[1] / "modules" / "backend" / "src"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

# App imports require the backend src on sys.path (see above).
# pylint: disable=wrong-import-position
from piggies_vetpharma_track.application.use_cases.bootstrap_tenant import (  # noqa: E402
    EnsureTenantMinimumSetupCommand,
    EnsureTenantMinimumSetupHandler,
)
from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN  # noqa: E402
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import (  # noqa: E402
    Argon2PasswordHasher,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import (  # noqa: E402
    AppUser,
    Role,
    UserRole,
)
from piggies_vetpharma_track.infrastructure.persistence.models.location import Site  # noqa: E402
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant  # noqa: E402
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_bootstrap import (  # noqa: E402
    SqlAlchemyTenantBootstrapRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import (  # noqa: E402
    SqlAlchemyUnitOfWork,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bootstrap a tenant with minimum setup.")
    parser.add_argument("--slug", required=True, help="Tenant slug (unique).")
    parser.add_argument("--name", default=None, help="Tenant display name (defaults to slug).")
    parser.add_argument("--admin-email", default=None, help="Optional first admin email.")
    parser.add_argument("--admin-password", default=None, help="Optional first admin password.")
    parser.add_argument("--admin-name", default="Admin", help="Admin display name.")
    parser.add_argument("--site-code", default="HQ", help="Anchor site code for admin grant.")
    parser.add_argument("--site-name", default="HQ", help="Anchor site name.")
    return parser.parse_args()


def _ensure_admin(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    email: str,
    password: str,
    display_name: str,
    site_code: str,
    site_name: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    normalized_email = email.strip().lower()
    user = session.execute(
        select(AppUser).where(
            AppUser.tenant_id == tenant_id,
            func.lower(AppUser.email) == normalized_email,
        )
    ).scalar_one_or_none()
    if user is None:
        user = AppUser(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            email=normalized_email,
            admin_label=display_name,
            display_name=display_name,
            password_hash=hasher.hash(password),
        )
        session.add(user)
        session.flush()
        print(f"created admin user {user.email}")
    else:
        print(f"admin user already exists {user.email}")

    site = session.execute(select(Site).where(Site.tenant_id == tenant_id, Site.code == site_code)).scalar_one_or_none()
    if site is None:
        site = Site(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            code=site_code,
            name=site_name,
        )
        session.add(site)
        session.flush()
        print(f"created site {site.code}")
    else:
        print(f"site already exists {site.code}")

    role = session.execute(select(Role).where(Role.tenant_id == tenant_id, Role.code == ROLE_TENANT_ADMIN)).scalar_one()
    grant = session.get(UserRole, (tenant_id, user.id, role.id, site.id))
    if grant is None:
        session.add(
            UserRole(
                tenant_id=tenant_id,
                user_id=user.id,
                role_id=role.id,
                site_id=site.id,
            )
        )
        session.flush()
        print(f"granted {ROLE_TENANT_ADMIN} @ {site.code}")
    else:
        print(f"{ROLE_TENANT_ADMIN} grant already present @ {site.code}")
    return user.id, site.id


def main() -> int:
    args = _parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    if (args.admin_email is None) ^ (args.admin_password is None):
        print("--admin-email and --admin-password must be provided together", file=sys.stderr)
        return 2

    engine = create_engine(database_url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        slug = args.slug.strip().lower()
        tenant = session.execute(select(Tenant).where(Tenant.slug == slug)).scalar_one_or_none()
        created = False
        if tenant is None:
            tenant = Tenant(
                id=uuid.uuid4(),
                name=(args.name or slug).strip(),
                slug=slug,
                is_active=True,
            )
            session.add(tenant)
            session.flush()
            created = True
            print(f"created tenant {tenant.slug} ({tenant.id})")
        else:
            print(f"tenant exists {tenant.slug} ({tenant.id})")

        result = EnsureTenantMinimumSetupHandler(
            bootstrap=SqlAlchemyTenantBootstrapRepository(session),
            uow=SqlAlchemyUnitOfWork(session, commit_mode="flush"),
        ).handle(EnsureTenantMinimumSetupCommand(tenant_id=tenant.id))
        print(
            "minimum setup:"
            f" roles_created={list(result.roles_created)}"
            f" uom_types(+{result.uom_types_ensured})"
            f" uom_units(+{result.uom_units_ensured})"
        )

        if args.admin_email and args.admin_password:
            _ensure_admin(
                session,
                tenant_id=tenant.id,
                email=args.admin_email,
                password=args.admin_password,
                display_name=args.admin_name,
                site_code=args.site_code,
                site_name=args.site_name,
            )

        session.commit()
        action = "created" if created else "refreshed"
        print(f"tenant {action}: {slug}")
        return 0
    except Exception as exc:  # noqa: BLE001 — CLI surface
        session.rollback()
        print(f"bootstrap failed: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
