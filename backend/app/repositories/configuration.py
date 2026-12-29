import sqlite3
from uuid import uuid4

from app.core.errors import ProjectError
from app.repositories.database import Database
from app.repositories.project import now
from app.schemas.configuration import ConfigurationCreate, ConfigurationUpdate


class ConfigurationRepository(Database):
    @staticmethod
    def project(connection, project_id, *, ready=False):
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise ProjectError(404, "project_not_found", "项目不存在")
        if ready and row["state"] != "ready":
            raise ProjectError(409, "project_pending", "项目创建未完成，请先重试创建")
        return row

    @staticmethod
    def configuration(connection, project_id, configuration_id):
        row = connection.execute(
            "SELECT * FROM test_configurations WHERE project_id = ? AND id = ?",
            (project_id, configuration_id)).fetchone()
        if row is None:
            raise ProjectError(404, "configuration_not_found", "测试配置不存在")
        return row

    def list(self, project_id):
        with self.connection() as connection:
            self.project(connection, project_id)
            return list(connection.execute(
                "SELECT * FROM test_configurations WHERE project_id = ? ORDER BY created_at, id", (project_id,)))

    def get(self, project_id, configuration_id):
        with self.connection() as connection:
            return self.configuration(connection, project_id, configuration_id)

    def create(self, project_id, data: ConfigurationCreate):
        identifier = str(uuid4())
        timestamp = now()
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            self.project(connection, project_id, ready=True)
            try:
                connection.execute(
                    "INSERT INTO test_configurations (id, project_id, name, url, browser_channel, auth_mode, "
                    "description, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (identifier, project_id, data.name, data.url, data.browser_channel, data.auth_mode,
                     data.description, timestamp, timestamp))
            except sqlite3.IntegrityError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                    raise
                raise ProjectError(409, "configuration_exists", "测试配置名称已存在", "name") from error
            return self.configuration(connection, project_id, identifier)

    def update(self, project_id, configuration_id, data: ConfigurationUpdate):
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            current = self.configuration(connection, project_id, configuration_id)
            self.project(connection, project_id, ready=True)
            values = dict(current) | data.model_dump(exclude_unset=True)
            try:
                connection.execute(
                    "UPDATE test_configurations SET name=?, url=?, browser_channel=?, auth_mode=?, description=?, "
                    "updated_at=? WHERE project_id=? AND id=?",
                    (values["name"], values["url"], values["browser_channel"], values["auth_mode"],
                     values["description"], now(), project_id, configuration_id))
            except sqlite3.IntegrityError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                    raise
                raise ProjectError(409, "configuration_exists", "测试配置名称已存在", "name") from error
            return self.configuration(connection, project_id, configuration_id)
