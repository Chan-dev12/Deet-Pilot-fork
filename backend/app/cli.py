"""Command line: ``python -m app.cli <command>`` (run from backend/)."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from sqlalchemy import select

from app.settings import BACKEND_DIR, get_settings


def _alembic_upgrade() -> None:
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    command.upgrade(cfg, "head")


_RULE_AUDIT_FIELDS = [
    "kind",
    "name",
    "description",
    "severity",
    "approval_status",
    "reference",
    "enabled",
    "definition",
]


def seed_rules() -> int:
    """Mirror config rules into engineering_rules (read-only catalogue for the UI and audit).

    Every inserted or changed catalogue row gets a system audit row in the same transaction
    (P7); re-seeding an unchanged config writes nothing."""
    from app import audit, domain
    from app.db import get_sessionmaker
    from app.models import EngineeringRule

    count = 0
    with get_sessionmaker()() as db:
        for kind, rel in (
            ("validation", "rules/validation.yaml"),
            ("derivation", "rules/derivation.yaml"),
            ("compliance", "compliance/items.yaml"),
            ("clarification", "clarifications/templates.yaml"),
        ):
            data = domain.load_yaml(rel)
            entries = []
            if isinstance(data, dict):
                for key in ("rules", "items", "templates"):
                    if isinstance(data.get(key), list):
                        entries = data[key]
            for e in entries:
                rid = e.get("id") or e.get("rule_id") or e.get("key")
                if not rid:
                    continue
                version = int(e.get("version", 1))
                row = db.scalar(
                    select(EngineeringRule).where(
                        EngineeringRule.rule_id == str(rid), EngineeringRule.version == version
                    )
                )
                before = None
                if row is None:
                    row = EngineeringRule(
                        rule_id=str(rid), version=version, kind=kind, name="", approval_status=""
                    )
                    db.add(row)
                else:
                    before = audit.snapshot(row, _RULE_AUDIT_FIELDS)
                row.kind = kind
                row.name = str(e.get("name") or e.get("title") or rid)
                row.description = str(e.get("description") or "")
                row.severity = e.get("severity") if isinstance(e.get("severity"), str) else None
                row.approval_status = str(e.get("approval_status") or "system_check")
                row.reference = e.get("reference") or e.get("assumption")
                row.enabled = bool(e.get("enabled", True))
                row.definition = e
                db.flush()
                after = audit.snapshot(row, _RULE_AUDIT_FIELDS)
                if before != after:
                    changed = (
                        sorted(k for k in after if before[k] != after[k]) if before else None
                    )
                    audit.record(
                        db,
                        None,
                        "rule.catalogued" if before is None else "rule.updated",
                        "engineering_rule",
                        row.id,
                        before=before,
                        after={
                            "rule_id": row.rule_id,
                            "version": row.version,
                            "source": rel,
                            "changed": changed,
                            **after,
                        },
                        reason=f"init-db: catalogue mirrored from config/{rel}",
                    )
                count += 1
        db.commit()
    return count


def cmd_init_db(_: argparse.Namespace) -> None:
    _alembic_upgrade()
    n = seed_rules()
    print(f"Database ready ({get_settings().database_url.split('://')[0]}); {n} rules catalogued.")


def _read_password(given: str | None) -> str:
    password = given or os.environ.get("DSP_NEW_PASSWORD")
    if not password:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            sys.exit("Passwords do not match.")
    if len(password) < 8:
        sys.exit("Password must have at least 8 characters.")
    return password


def _create_user(username: str, role: str, password: str, display_name: str | None = None) -> bool:
    """Create a local user; False (nothing changed) if the username exists."""
    from app import audit
    from app.db import get_sessionmaker
    from app.models import User
    from app.security import hash_password

    with get_sessionmaker()() as db:
        if db.scalar(select(User).where(User.username == username)):
            return False
        user = User(
            username=username,
            display_name=display_name or username,
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.flush()
        audit.record(
            db,
            None,
            "user.create",
            "user",
            user.id,
            after={"username": user.username, "role": user.role},
        )
        db.commit()
    return True


def cmd_create_user(args: argparse.Namespace) -> None:
    password = _read_password(args.password)
    if not _create_user(args.username, args.role, password, args.display_name):
        sys.exit(f"User {args.username} already exists.")
    print(f"Created {args.role} '{args.username}'.")


DEMO_USERS = (("eng1", "engineer"), ("appr1", "approver"))


def cmd_setup_demo(args: argparse.Namespace) -> None:
    """Everything the 10-minute demo needs, in one step: database, the two demo users (engineer
    and a different approver, P6) and the empty DSP-DEMO project. Safe to re-run: existing users
    keep their password. No documents or results are created; the demo runs through the UI (P11)."""
    password = _read_password(args.password)
    cmd_init_db(args)
    for username, role in DEMO_USERS:
        if _create_user(username, role, password):
            print(f"Created {role} '{username}'.")
        else:
            print(f"User '{username}' already exists (password unchanged).")
    cmd_create_demo_project(args)
    print("Setup complete. Start the app and sign in as eng1 (engineer) or appr1 (approver).")


def cmd_gen_demo_data(args: argparse.Namespace) -> None:
    from devtools.demo_data.generate import generate

    out = Path(args.out) if args.out else Path(get_settings().datasets_dir)
    files = generate(out)
    print(f"Generated {len(files)} files in {out}")


def cmd_create_demo_project(_: argparse.Namespace) -> None:
    """Create the empty DSP-DEMO project with tag P-101 (hp_means: mechanical, DA-015).
    No documents, values or results are created: the demo is run through the UI/API."""
    from app.db import get_sessionmaker
    from app.models import Equipment, Project

    with get_sessionmaker()() as db:
        p = db.scalar(select(Project).where(Project.code == "DSP-DEMO"))
        if p is None:
            p = Project(
                code="DSP-DEMO",
                name="DataSheet Pilot demonstration (synthetic)",
                client="Synthetic",
                description="Synthetic P-101 worked example",
                settings={"hp_means": "mechanical"},
            )
            db.add(p)
            db.flush()
        if not db.scalar(
            select(Equipment).where(Equipment.project_id == p.id, Equipment.tag == "P-101")
        ):
            db.add(Equipment(project_id=p.id, tag="P-101", service="Crude transfer pump"))
        from app import audit

        audit.record(db, None, "project.create_demo", "project", p.id, project_id=p.id)
        db.commit()
    print("Demo project DSP-DEMO with tag P-101 is ready.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="apply migrations and catalogue rules").set_defaults(
        fn=cmd_init_db
    )
    cu = sub.add_parser("create-user", help="create a local user")
    cu.add_argument("--username", required=True)
    cu.add_argument("--role", required=True, choices=["viewer", "engineer", "approver", "admin"])
    cu.add_argument("--display-name")
    cu.add_argument("--password", help="omit to be prompted (or set DSP_NEW_PASSWORD)")
    cu.set_defaults(fn=cmd_create_user)
    gd = sub.add_parser("gen-demo-data", help="regenerate datasets/synthetic/v1")
    gd.add_argument("--out")
    gd.set_defaults(fn=cmd_gen_demo_data)
    sub.add_parser(
        "create-demo-project", help="empty DSP-DEMO project with tag P-101"
    ).set_defaults(fn=cmd_create_demo_project)
    sd = sub.add_parser(
        "setup-demo", help="init-db + users eng1/appr1 + empty demo project (re-runnable)"
    )
    sd.add_argument(
        "--password", help="for both demo users; omit to be prompted (or DSP_NEW_PASSWORD)"
    )
    sd.set_defaults(fn=cmd_setup_demo)
    args = parser.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
