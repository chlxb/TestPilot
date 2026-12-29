from datetime import datetime, timezone
import sqlite3
from uuid import uuid4

from app.core.errors import ProjectError
from app.repositories.database import Database
from app.schemas.project import ProjectCreate, ProjectUpdate


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ProjectRepository(Database):
    def list(self, query: str = "") -> list[sqlite3.Row]:
        with self.connection() as connection:
            return list(connection.execute(
                "SELECT * FROM projects WHERE instr(lower(name), lower(?)) > 0 "
                "OR instr(lower(code), lower(?)) > 0 ORDER BY created_at, id", (query, query)
            ))

    def get(self, project_id: str) -> sqlite3.Row | None:
        with self.connection() as connection:
            return connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()

    def find_code(self, code: str) -> sqlite3.Row | None:
        with self.connection() as connection:
            return connection.execute("SELECT * FROM projects WHERE code = ?", (code,)).fetchone()

    def reserve(self, data: ProjectCreate, root_key: str) -> sqlite3.Row:
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM projects WHERE code = ?", (data.code,)).fetchone()
            if row is not None:
                if row["state"] == "ready":
                    raise ProjectError(409, "project_exists", "项目标识已存在", "code")
                if (row["name"], row["description"]) != (data.name, data.description):
                    raise ProjectError(409, "project_pending", "项目创建未完成，请使用原项目名称和描述重试", "code")
                if row["provisioning_root_key"] != root_key:
                    raise ProjectError(409, "workspace_changed", "工作空间已改变，请恢复原配置后重试")
                return row
            project_id = str(uuid4())
            timestamp = now()
            connection.execute(
                "INSERT INTO projects (id, code, name, description, created_at, updated_at, state, provisioning_root_key) "
                "VALUES (?, ?, ?, ?, ?, ?, 'provisioning', ?)",
                (project_id, data.code, data.name, data.description, timestamp, timestamp, root_key)
            )
            return connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()

    def complete(self, project_id: str) -> sqlite3.Row:
        with self.connection() as connection, connection:
            cursor = connection.execute(
                "UPDATE projects SET state = 'ready', provisioning_root_key = NULL, updated_at = ? "
                "WHERE id = ? AND state = 'provisioning'", (now(), project_id)
            )
            if cursor.rowcount != 1:
                raise ProjectError(409, "project_exists", "项目已创建，请刷新项目列表", "code")
            return connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()

    def update(self, project_id: str, data: ProjectUpdate) -> sqlite3.Row:
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise ProjectError(404, "project_not_found", "项目不存在")
            if row["state"] != "ready":
                raise ProjectError(409, "project_pending", "项目创建未完成，请先重试创建")
            name = row["name"] if data.name is None else data.name
            description = row["description"] if data.description is None else data.description
            connection.execute("UPDATE projects SET name = ?, description = ?, updated_at = ? WHERE id = ?",
                               (name, description, now(), project_id))
            return connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
