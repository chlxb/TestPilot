from concurrent.futures import ThreadPoolExecutor
import sqlite3
from app.repositories.database import SCHEMA_VERSION

import pytest

from app.repositories.database import Database, PROJECT_SCHEMA
from app.repositories.project import ProjectRepository


def test_migrate_v1(tmp_path):
    path = tmp_path / "old.db"
    records = [
        ("p", "sample", "Sample", "", "time", "time", "ready", None),
        ("q", "pending", "Pending", "", "time", "time", "provisioning", "root"),
    ]
    with sqlite3.connect(path) as connection:
        connection.execute(PROJECT_SCHEMA)
        connection.executemany("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?)", records)
        connection.execute("PRAGMA user_version=1")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: [tuple(row) for row in ProjectRepository(path).list()], range(4)))
    assert all(set(result) == set(records) for result in results)
    with Database(path).connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert not connection.execute("SELECT * FROM test_configurations").fetchall()
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_migration_rolls_back(tmp_path, monkeypatch):
    path = tmp_path / "fresh.db"
    with monkeypatch.context() as patch:
        patch.setattr("app.repositories.database.CONFIGURATION_SCHEMA", "invalid sql")
        with pytest.raises(sqlite3.OperationalError):
            with Database(path).connection():
                pass
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
        assert not connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    with Database(path).connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_upgrade_project_cases_rolls_back_and_preserves_v4(tmp_path, monkeypatch):
    from app.repositories import database
    path = tmp_path / "copy.db"
    with sqlite3.connect(path) as db:
        db.execute(database.PROJECT_SCHEMA)
        db.execute(database.CONFIGURATION_SCHEMA)
        db.execute(database.TASK_SCHEMA)
        db.execute("ALTER TABLE test_tasks ADD COLUMN headed INTEGER NOT NULL DEFAULT 0")
        db.execute("INSERT INTO projects VALUES('p','demo','Demo','','t','t','ready',NULL)")
        db.execute("INSERT INTO test_configurations VALUES('c','p','Chrome','http://localhost','chrome','anonymous','','t','t')")
        db.execute("PRAGMA user_version=4")
    with monkeypatch.context() as m:
        m.setattr(database, "CASE_SCHEMA", database.CASE_SCHEMA + ";INVALID")
        with pytest.raises(sqlite3.DatabaseError), Database(path).connection():
            pass
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='case_reviews'").fetchall()
    for _ in range(2):
        with Database(path).connection() as db:
            assert db.execute("SELECT code,name FROM projects").fetchone()[0] == "demo"
            assert db.execute("SELECT name FROM test_configurations").fetchone()[0] == "Chrome"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("INSERT INTO case_types VALUES ('p','other','功能')")
