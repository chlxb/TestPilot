"""Project scoped persistence for requirements and their source manifests."""
import json
from contextlib import contextmanager

from app.core.errors import ProjectError
from app.repositories.database import Database


SOURCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS requirement_uploads(
 project_id TEXT NOT NULL REFERENCES projects(id), request_id TEXT NOT NULL, signature TEXT NOT NULL,
 batch TEXT NOT NULL, base INTEGER NOT NULL, plan TEXT NOT NULL, published INTEGER,
 PRIMARY KEY(project_id,request_id)
);
CREATE TABLE IF NOT EXISTS requirement_manifests(
 project_id TEXT NOT NULL, batch TEXT NOT NULL, version INTEGER NOT NULL,
 request_id TEXT NOT NULL, content TEXT NOT NULL, updated TEXT NOT NULL,
 PRIMARY KEY(project_id,batch,version),
 FOREIGN KEY(project_id,request_id) REFERENCES requirement_uploads(project_id,request_id)
);
CREATE TABLE IF NOT EXISTS requirement_assets(
 project_id TEXT NOT NULL, id TEXT NOT NULL, request_id TEXT NOT NULL, reference TEXT NOT NULL,
 size INTEGER NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(project_id,id),
 FOREIGN KEY(project_id,request_id) REFERENCES requirement_uploads(project_id,request_id)
);
"""


REVIEW_SCHEMA = """
CREATE TABLE IF NOT EXISTS requirements(
 project_id TEXT NOT NULL REFERENCES projects(id), id TEXT NOT NULL, number INTEGER NOT NULL,
 current_version INTEGER NOT NULL DEFAULT 0, stage TEXT NOT NULL, edit INTEGER NOT NULL,
 draft TEXT, updated TEXT NOT NULL, PRIMARY KEY(project_id,id), UNIQUE(project_id,number)
);
CREATE TABLE IF NOT EXISTS requirement_versions(
 project_id TEXT NOT NULL, rid TEXT NOT NULL, version INTEGER NOT NULL, content TEXT NOT NULL, created TEXT NOT NULL,
 PRIMARY KEY(project_id,rid,version), FOREIGN KEY(project_id,rid) REFERENCES requirements(project_id,id)
);
CREATE TABLE IF NOT EXISTS requirement_events(
 project_id TEXT NOT NULL, rid TEXT NOT NULL, edit INTEGER NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL,
 version INTEGER NOT NULL, recorded TEXT NOT NULL, PRIMARY KEY(project_id,rid,edit),
 FOREIGN KEY(project_id,rid) REFERENCES requirements(project_id,id)
);
CREATE TABLE IF NOT EXISTS requirement_refs(
 project_id TEXT NOT NULL, rid TEXT NOT NULL, version INTEGER NOT NULL, batch TEXT NOT NULL,
 manifest INTEGER NOT NULL, asset_id TEXT NOT NULL,
 PRIMARY KEY(project_id,rid,version,asset_id),
 FOREIGN KEY(project_id,rid) REFERENCES requirements(project_id,id),
 FOREIGN KEY(project_id,batch,manifest) REFERENCES requirement_manifests(project_id,batch,version),
 FOREIGN KEY(project_id,asset_id) REFERENCES requirement_assets(project_id,id)
);
"""


SUGGESTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS requirement_submissions(
 project_id TEXT NOT NULL, batch TEXT NOT NULL, manifest INTEGER NOT NULL,
 submission TEXT NOT NULL, digest TEXT NOT NULL, diagnostics TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL,
 PRIMARY KEY(project_id,batch,submission),
 FOREIGN KEY(project_id,batch,manifest) REFERENCES requirement_manifests(project_id,batch,version)
);
CREATE TABLE IF NOT EXISTS requirement_suggestions(
 project_id TEXT NOT NULL, batch TEXT NOT NULL, key TEXT NOT NULL, id TEXT NOT NULL,
 submission TEXT NOT NULL, content TEXT NOT NULL, rid TEXT, state TEXT NOT NULL,
 decided TEXT, PRIMARY KEY(project_id,id), UNIQUE(project_id,batch,key,content),
 FOREIGN KEY(project_id,batch,submission) REFERENCES requirement_submissions(project_id,batch,submission),
 FOREIGN KEY(project_id,rid) REFERENCES requirements(project_id,id)
);
"""


COVERAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS requirement_links(
 project_id TEXT NOT NULL, rid TEXT NOT NULL, version INTEGER NOT NULL, criterion TEXT NOT NULL,
 case_id TEXT NOT NULL, basis TEXT NOT NULL, changed TEXT NOT NULL,
 PRIMARY KEY(project_id,rid,version,criterion,case_id),
 FOREIGN KEY(project_id,rid,version) REFERENCES requirement_versions(project_id,rid,version),
 FOREIGN KEY(project_id,case_id) REFERENCES formal_cases(project_id,id)
);
CREATE TABLE IF NOT EXISTS requirement_link_events(
 project_id TEXT NOT NULL, rid TEXT NOT NULL, version INTEGER NOT NULL, criterion TEXT NOT NULL,
 case_id TEXT NOT NULL, action TEXT NOT NULL, basis TEXT NOT NULL, recorded TEXT NOT NULL,
 FOREIGN KEY(project_id,rid,version) REFERENCES requirement_versions(project_id,rid,version),
 FOREIGN KEY(project_id,case_id) REFERENCES formal_cases(project_id,id)
);
"""


def migrate(db):
    for statement in (SOURCE_SCHEMA + REVIEW_SCHEMA + SUGGESTION_SCHEMA + COVERAGE_SCHEMA).split(";"):
        if statement.strip():
            db.execute(statement)
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("需求资料外键不完整")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def require(condition, message="数据已变化，请刷新核对", status=409):
    if not condition:
        raise ProjectError(status, "requirement_error", message)


def found(row):
    require(row is not None, "记录不存在或不属于所选项目", 404)
    return row


class Requirements(Database):
    @contextmanager
    def transaction(self, pid, write=False):
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            project = found(db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())
            require(project["state"] == "ready", "请先完成项目初始化")
            yield db

    @staticmethod
    def manifest(db, pid, batch, version=None):
        row = db.execute("""SELECT content FROM requirement_manifests
            WHERE project_id=? AND batch=? AND (? IS NULL OR version=?) ORDER BY version DESC LIMIT 1""",
                         (pid, batch, version, version)).fetchone()
        return json.loads(found(row)["content"])

    @staticmethod
    def operation(db, pid, key):
        return found(db.execute("SELECT * FROM requirement_uploads WHERE project_id=? AND request_id=?",
                                (pid, key)).fetchone())

    @staticmethod
    def asset(db, pid, aid):
        return found(db.execute("""SELECT a.* FROM requirement_assets a JOIN requirement_uploads u
            USING(project_id,request_id) WHERE a.project_id=? AND a.id=? AND u.published IS NOT NULL""",
                                (pid, aid)).fetchone())
