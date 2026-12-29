from contextlib import contextmanager
from pathlib import Path
import sqlite3


SCHEMA_VERSION = 9

PROJECT_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY NOT NULL,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('provisioning', 'ready')),
    provisioning_root_key TEXT
)
"""


CONFIGURATION_SCHEMA = """
CREATE TABLE test_configurations (
    id TEXT PRIMARY KEY NOT NULL,
    project_id TEXT NOT NULL REFERENCES projects(id),
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    browser_channel TEXT NOT NULL CHECK (browser_channel IN ('default','chromium','chrome','msedge')),
    auth_mode TEXT NOT NULL CHECK (auth_mode IN ('anonymous','storage_state')),
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, name)
)
"""


TASK_SCHEMA = """
CREATE TABLE test_tasks (
    id TEXT PRIMARY KEY NOT NULL,
    project_id TEXT NOT NULL REFERENCES projects(id),
    configuration_id TEXT NOT NULL REFERENCES test_configurations(id),
    request_id TEXT NOT NULL,
    rerun_of TEXT REFERENCES test_tasks(id),
    name TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode = 'explore'),
    page_limit INTEGER NOT NULL CHECK(page_limit BETWEEN 1 AND 30),
    project_code TEXT NOT NULL,
    project_name TEXT NOT NULL,
    configuration_name TEXT NOT NULL,
    url TEXT NOT NULL,
    browser_channel TEXT NOT NULL,
    auth_mode TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued','running','cancelling','completed','failed','cancelled','interrupted')),
    result TEXT,
    diagnostic_code TEXT,
    diagnostic_message TEXT,
    exit_code INTEGER,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    updated_at TEXT NOT NULL,
    cancel_requested_at TEXT,
    actual_browser_channel TEXT,
    workspace_key TEXT,
    runs_key TEXT,
    reports_key TEXT,
    run_path TEXT,
    process_identity TEXT,
    report_path TEXT,
    report_completeness TEXT,
    pages INTEGER,
    issue_count INTEGER,
    UNIQUE(project_id, request_id)
)
"""


CASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS case_candidates (
    project_id TEXT NOT NULL REFERENCES projects(id),
    id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    scenario TEXT,
    source TEXT NOT NULL,
    draft TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','returned','rejected','approved','linked')),
    version INTEGER NOT NULL DEFAULT 1,
    related_id TEXT,
    PRIMARY KEY(project_id,id),
    UNIQUE(project_id,fingerprint),
    FOREIGN KEY(project_id,related_id) REFERENCES case_candidates(project_id,id)
);
CREATE TABLE IF NOT EXISTS case_observations (
    project_id TEXT NOT NULL,
    task_id TEXT NOT NULL REFERENCES test_tasks(id),
    position INTEGER NOT NULL,
    candidate_id TEXT NOT NULL,
    original TEXT NOT NULL,
    PRIMARY KEY(project_id,task_id,position),
    FOREIGN KEY(project_id,candidate_id) REFERENCES case_candidates(project_id,id)
);
CREATE TABLE IF NOT EXISTS case_reviews (
    project_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(project_id,candidate_id,version),
    FOREIGN KEY(project_id,candidate_id) REFERENCES case_candidates(project_id,id)
);
CREATE TABLE IF NOT EXISTS formal_cases (
    project_id TEXT NOT NULL,
    id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    version INTEGER NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY(project_id,id),
    UNIQUE(project_id,candidate_id),
    FOREIGN KEY(project_id,candidate_id) REFERENCES case_candidates(project_id,id)
);
CREATE TABLE IF NOT EXISTS case_types (
    project_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    label TEXT NOT NULL,
    PRIMARY KEY(project_id,candidate_id,label),
    FOREIGN KEY(project_id,candidate_id) REFERENCES case_candidates(project_id,id)
);
CREATE TABLE IF NOT EXISTS case_bindings (
    project_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    node TEXT NOT NULL,
    verification TEXT NOT NULL,
    PRIMARY KEY(project_id,case_id),
    UNIQUE(project_id,node),
    FOREIGN KEY(project_id,case_id) REFERENCES formal_cases(project_id,id)
)
"""


REGRESSION_TASK_SCHEMA = TASK_SCHEMA.replace(
    "CREATE TABLE test_tasks", "CREATE TABLE migrated_tasks"
).replace("CHECK(mode = 'explore')", "CHECK(mode IN ('explore','regression'))").replace(
    "page_limit INTEGER NOT NULL CHECK(page_limit BETWEEN 1 AND 30)",
    """page_limit INTEGER CHECK((mode='explore' AND page_limit IS NOT NULL AND page_limit BETWEEN 1 AND 30)
                              OR (mode='regression' AND page_limit IS NULL)),
    headed INTEGER NOT NULL DEFAULT 0 CHECK(headed IN (0,1)),
    request_digest TEXT,
    confirmation TEXT,
    selection_digest TEXT,
    counts TEXT"""
)


def migrate_regression(db):
    # Preserve references from old reruns and case observations when replacing test_tasks.
    db.execute(REGRESSION_TASK_SCHEMA)
    columns = ",".join(row[1] for row in db.execute("PRAGMA table_info(test_tasks)"))
    db.execute(f"INSERT INTO migrated_tasks({columns}) SELECT {columns} FROM test_tasks")
    if db.execute("SELECT count(*) FROM test_tasks").fetchone()[0] != db.execute(
            "SELECT count(*) FROM migrated_tasks").fetchone()[0]:
        raise sqlite3.DatabaseError("测试任务数量校验失败")
    db.execute("DROP TABLE test_tasks")
    db.execute("ALTER TABLE migrated_tasks RENAME TO test_tasks")
    db.execute("CREATE INDEX task_queue ON test_tasks(state,created_at,id)")
    db.execute("CREATE INDEX task_project ON test_tasks(project_id,created_at,id)")
    db.execute("""CREATE TABLE IF NOT EXISTS regression_items (
        task_id TEXT NOT NULL REFERENCES test_tasks(id),
        position INTEGER NOT NULL,
        case_id TEXT NOT NULL,
        snapshot TEXT NOT NULL,
        PRIMARY KEY(task_id,position),
        UNIQUE(task_id,case_id)
    )""")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise sqlite3.DatabaseError("任务外键校验失败")


def migrate_goals(db):
    schema = REGRESSION_TASK_SCHEMA.replace(
        "'explore','regression'", "'explore','regression','goal_explore'"
    ).replace("mode='regression' AND", "mode IN ('regression','goal_explore') AND").replace(
        "state IN ('queued'", "state IN ('awaiting_claim','queued'")
    db.execute(schema)
    db.execute("INSERT INTO migrated_tasks SELECT * FROM test_tasks")
    db.execute("DROP TABLE test_tasks")
    db.execute("ALTER TABLE migrated_tasks RENAME TO test_tasks")
    db.execute("CREATE INDEX task_queue ON test_tasks(state,created_at,id)")
    db.execute("CREATE INDEX task_project ON test_tasks(project_id,created_at,id)")
    db.execute("""CREATE TABLE IF NOT EXISTS goal_sessions(
        task_id TEXT PRIMARY KEY REFERENCES test_tasks(id), snapshot TEXT NOT NULL,
        version TEXT NOT NULL, owner TEXT, queued_at TEXT, heartbeat REAL,
        observation TEXT, proof TEXT, next_seq INTEGER NOT NULL DEFAULT 1
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS goal_events(
        task_id TEXT REFERENCES goal_sessions(task_id), seq INTEGER,
        payload TEXT NOT NULL, response TEXT, dispatched INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(task_id,seq)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS goal_scenarios(
        task_id TEXT REFERENCES goal_sessions(task_id), id TEXT, content TEXT NOT NULL,
        PRIMARY KEY(task_id,id)
    )""")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise sqlite3.DatabaseError("目标任务外键校验失败")


class Database:
    def __init__(self, database_path: Path):
        self.database_path = database_path

    @contextmanager
    def connection(self):
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                connection.execute("PRAGMA foreign_keys = OFF")
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    version = connection.execute("PRAGMA user_version").fetchone()[0]
                    if version == 0:
                        connection.execute(PROJECT_SCHEMA)
                        version = 1
                    if version == 1:
                        connection.execute(CONFIGURATION_SCHEMA)
                        version = 2
                    if version == 2:
                        connection.execute(TASK_SCHEMA)
                        connection.execute("CREATE INDEX task_queue ON test_tasks(state, created_at, id)")
                        connection.execute("CREATE INDEX task_project ON test_tasks(project_id, created_at, id)")
                        version = 3
                    if version == 3:
                        connection.execute(
                            "ALTER TABLE test_tasks ADD COLUMN headed INTEGER NOT NULL DEFAULT 0 CHECK(headed IN (0,1))"
                        )
                        version = 4
                    if version == 4:
                        for statement in CASE_SCHEMA.split(";"):
                            connection.execute(statement)
                        version = 5
                    if version == 5:
                        migrate_regression(connection)
                        version = 6
                    if version == 6:
                        connection.execute("""CREATE TABLE IF NOT EXISTS regression_proofs(
                            task_id TEXT PRIMARY KEY REFERENCES test_tasks(id), digest TEXT NOT NULL
                        )""")
                        version = 7
                    if version == 7:
                        from app.repositories.requirements import migrate
                        migrate(connection)
                        version = 8
                    if version == 8:
                        migrate_goals(connection)
                        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                    elif version != SCHEMA_VERSION:
                        raise sqlite3.DatabaseError("unsupported project database schema")
                connection.execute("PRAGMA foreign_keys = ON")
            yield connection
        finally:
            connection.close()
