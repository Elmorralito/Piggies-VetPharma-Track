"""Production bootstrap: tenant + tenant_admin with a Cognito invite (run in backend pod).

Uses DATABASE_URL from the environment. Enqueues Cognito invite when
COGNITO_INVITE_TENANT_SLUGS includes this tenant slug on the outbox worker.

Usage::

    python utils/prod_bootstrap_tenant.py --slug <tenant-slug> --name "<Tenant Name>" \\
      --admin-email <admin-email>
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import uuid

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.bootstrap_tenant import (
    EnsureTenantMinimumSetupCommand,
    EnsureTenantMinimumSetupHandler,
)
from piggies_vetpharma_track.domain.identity.roles import ROLE_TENANT_ADMIN
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser, Role, UserRole
from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox
from piggies_vetpharma_track.infrastructure.persistence.repositories.tenant_bootstrap import (
    SqlAlchemyTenantBootstrapRepository,
)
from piggies_vetpharma_track.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork

ADMIN_LABEL = "Tenant Admin"
SITE_CODE = "HQ"
SITE_NAME = "HQ"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bootstrap a production tenant and its first admin.")
    parser.add_argument("--slug", required=True, help="Tenant slug (unique).")
    parser.add_argument("--name", required=True, help="Tenant display name.")
    parser.add_argument("--admin-email", required=True, help="First tenant admin email (receives the invite).")
    return parser.parse_args(argv)


def _ensure_admin(session: Session, *, tenant_id: uuid.UUID, password: str, admin_email: str) -> uuid.UUID:
    hasher = Argon2PasswordHasher()
    email = admin_email.strip().lower()
    user = session.execute(
        select(AppUser).where(
            AppUser.tenant_id == tenant_id,
            func.lower(AppUser.email) == email,
        )
    ).scalar_one_or_none()
    created_user = False
    if user is None:
        user = AppUser(
            tenant_id=tenant_id,
            id=uuid.uuid4(),
            email=email,
            admin_label=ADMIN_LABEL,
            display_name=ADMIN_LABEL,
            display_name_provisional=True,
            password_hash=hasher.hash(password),
        )
        session.add(user)
        session.flush()
        created_user = True
        print(f"created admin user {user.email} id={user.id}")
    else:
        print(f"admin user exists {user.email} id={user.id}")

    site = session.execute(select(Site).where(Site.tenant_id == tenant_id, Site.code == SITE_CODE)).scalar_one_or_none()
    if site is None:
        site = Site(tenant_id=tenant_id, id=uuid.uuid4(), code=SITE_CODE, name=SITE_NAME)
        session.add(site)
        session.flush()
        print(f"created site {site.code} id={site.id}")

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

    if created_user:
        emit_outbox(
            session,
            tenant_id=tenant_id,
            event_type="identity.user_created",
            aggregate_type="app_user",
            aggregate_id=user.id,
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "admin_label": user.admin_label,
                "send_platform_invite": True,
            },
        )
        print("enqueued identity.user_created (Cognito invite if slug allowlisted)")
    return user.id


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL missing", file=sys.stderr)
        return 2

    engine = create_engine(database_url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        tenant = session.execute(select(Tenant).where(Tenant.slug == args.slug)).scalar_one_or_none()
        created = False
        if tenant is None:
            tenant = Tenant(id=uuid.uuid4(), name=args.name, slug=args.slug, is_active=True)
            session.add(tenant)
            session.flush()
            created = True
            print(f"created tenant {tenant.slug} id={tenant.id}")
        else:
            print(f"tenant exists {tenant.slug} id={tenant.id}")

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

        invite_password = secrets.token_urlsafe(24)
        user_id = _ensure_admin(session, tenant_id=tenant.id, password=invite_password, admin_email=args.admin_email)
        session.commit()
        print(f"done tenant={'created' if created else 'refreshed'} slug={args.slug} admin_user_id={user_id}")
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
