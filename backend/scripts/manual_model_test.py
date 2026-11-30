"""Temporary manual test script for TaskFlow SQLAlchemy models using in-memory SQLite."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import traceback
from typing import Any

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.models import (  # noqa: E402
    Project,
    ProjectMember,
    Task,
    TaskPriority,
    TaskStatus,
    User,
)


def main() -> int:
    """Run manual checks against TaskFlow SQLAlchemy models in SQLite."""
    print("=== TASKFLOW MANUAL DATABASE TEST ===")

    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    try:
        # Step 1: Database setup
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("[PASS] SQLite connection")

        Base.metadata.create_all(bind=engine)
        print("[PASS] Tables created")

        session_factory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
            class_=Session,
        )

        # Step 2: Insert records
        with session_factory() as session:
            user = User(
                name="Utsav Kashyap",
                email="utsav.test@example.com",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$dummy_salt$dummy_test_hash",
            )
            session.add(user)
            session.flush()
            print("[PASS] User inserted")

            project = Project(
                name="TaskFlow Demo",
                description="Testing SQLAlchemy relationships.",
                owner_id=user.id,
            )
            session.add(project)
            session.flush()
            print("[PASS] Project inserted")

            membership = ProjectMember(
                project_id=project.id,
                user_id=user.id,
            )
            session.add(membership)
            session.flush()
            print("[PASS] ProjectMember inserted")

            task = Task(
                title="Test Database Relationships",
                description="Verify TaskFlow database models.",
                project_id=project.id,
                creator_id=user.id,
                assignee_id=user.id,
                status=TaskStatus.TODO,
                priority=TaskPriority.HIGH,
                due_date=datetime.now(timezone.utc) + timedelta(days=7),
            )
            session.add(task)
            session.commit()
            print("[PASS] Task inserted")

            # Step 3: Retrieve records independently
            users = session.execute(select(User)).scalars().all()
            projects = session.execute(select(Project)).scalars().all()
            memberships = session.execute(select(ProjectMember)).scalars().all()
            tasks = session.execute(select(Task)).scalars().all()

            assert len(users) == 1
            assert len(projects) == 1
            assert len(memberships) == 1
            assert len(tasks) == 1

            # Step 4: Verify relationships
            queried_user = users[0]
            queried_project = projects[0]
            queried_task = tasks[0]

            assert queried_project.owner.name == "Utsav Kashyap"
            assert len(queried_user.owned_projects) == 1
            assert len(queried_project.members) == 1
            assert len(queried_user.project_memberships) == 1
            assert len(queried_project.tasks) == 1
            assert queried_task.project.name == "TaskFlow Demo"
            assert queried_task.creator.name == "Utsav Kashyap"
            assert queried_task.assignee is not None
            assert queried_task.assignee.name == "Utsav Kashyap"
            print("[PASS] Relationships verified")

        # Step 5: Test persistence in a new session
        with session_factory() as new_session:
            persisted_users = new_session.execute(select(User)).scalars().all()
            persisted_projects = new_session.execute(select(Project)).scalars().all()
            persisted_memberships = (
                new_session.execute(select(ProjectMember)).scalars().all()
            )
            persisted_tasks = new_session.execute(select(Task)).scalars().all()

            assert len(persisted_users) == 1
            assert len(persisted_projects) == 1
            assert len(persisted_memberships) == 1
            assert len(persisted_tasks) == 1
            print("[PASS] Data retrieved in a new session")

            u = persisted_users[0]
            p = persisted_projects[0]
            m = persisted_memberships[0]
            t = persisted_tasks[0]

            print("\n=== DATABASE RECORDS ===")
            print(
                f"User:\n"
                f"  id={u.id}\n"
                f"  name={u.name}\n"
                f"  email={u.email}\n"
                f"  created_at={u.created_at}"
            )
            print(
                f"Project:\n"
                f"  id={p.id}\n"
                f"  name={p.name}\n"
                f"  description={p.description}\n"
                f"  owner_id={p.owner_id}\n"
                f"  owner.name={p.owner.name}"
            )
            print(
                f"Membership:\n"
                f"  id={m.id}\n"
                f"  project_id={m.project_id}\n"
                f"  user_id={m.user_id}\n"
                f"  joined_at={m.joined_at}"
            )
            print(
                f"Task:\n"
                f"  id={t.id}\n"
                f"  title={t.title}\n"
                f"  description={t.description}\n"
                f"  status={t.status.value}\n"
                f"  priority={t.priority.value}\n"
                f"  due_date={t.due_date}\n"
                f"  project.name={t.project.name}\n"
                f"  creator.name={t.creator.name}\n"
                f"  assignee.name={t.assignee.name if t.assignee else None}"
            )

            print("\n=== RELATIONSHIP CHECKS ===")
            print(f"project.owner.name: {p.owner.name}")
            print(f"user.owned_projects: {[proj.name for proj in u.owned_projects]}")
            print(f"project.members: {[mem.user.name for mem in p.members]}")
            print(
                f"user.project_memberships: {[mem.project.name for mem in u.project_memberships]}"
            )
            print(f"project.tasks: {[tsk.title for tsk in p.tasks]}")
            print(f"task.project.name: {t.project.name}")
            print(f"task.creator.name: {t.creator.name}")
            print(f"task.assignee.name: {t.assignee.name if t.assignee else None}")

        print("\nFINAL RESULT: ALL MANUAL CHECKS PASSED")
        return 0
    except Exception as exc:
        print(f"\n[FAIL] {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
