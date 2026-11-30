"""SQLite schema. Released migrations are never edited; changes append a new one."""

APPLICATION_ID = 0x4B525355  # "KRSU"

_APPEND_ONLY = ("workspace", "documents", "mission_scopes", "messages", "events", "transfers")

_V1 = (
    """CREATE TABLE workspace (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
        id TEXT NOT NULL,
        name TEXT NOT NULL,
        root TEXT NOT NULL,
        remote_url TEXT,
        created_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE documents (
        id TEXT PRIMARY KEY,
        path TEXT NOT NULL,
        title TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        created_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE records (
        id TEXT PRIMARY KEY,
        statement TEXT NOT NULL,
        rationale TEXT,
        status TEXT NOT NULL,
        superseded_by TEXT REFERENCES records (id),
        document_id TEXT REFERENCES documents (id),
        created_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE missions (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        status TEXT NOT NULL,
        scope_revision INTEGER NOT NULL,
        approval TEXT,
        report TEXT,
        acceptance TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (id, scope_revision) REFERENCES mission_scopes (mission_id, revision)
            DEFERRABLE INITIALLY DEFERRED
    ) STRICT""",
    """CREATE TABLE mission_scopes (
        mission_id TEXT NOT NULL REFERENCES missions (id),
        revision INTEGER NOT NULL,
        scope TEXT NOT NULL,
        PRIMARY KEY (mission_id, revision)
    ) STRICT""",
    """CREATE TABLE sessions (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        mission_id TEXT REFERENCES missions (id),
        provider TEXT,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        closed_at TEXT
    ) STRICT""",
    """CREATE TABLE conversations (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE messages (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        conversation_id TEXT NOT NULL REFERENCES conversations (id),
        session_id TEXT NOT NULL REFERENCES sessions (id),
        author TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE events (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL,
        summary TEXT NOT NULL,
        session_id TEXT REFERENCES sessions (id),
        mission_id TEXT REFERENCES missions (id),
        attributes TEXT NOT NULL,
        occurred_at TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE transfers (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        source_session_id TEXT NOT NULL REFERENCES sessions (id),
        target_session_id TEXT NOT NULL REFERENCES sessions (id),
        actor TEXT NOT NULL,
        items TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        brief TEXT NOT NULL,
        created_at TEXT NOT NULL
    ) STRICT""",
    "CREATE INDEX events_by_mission ON events (mission_id, sequence)",
    "CREATE INDEX events_by_session ON events (session_id, sequence)",
    "CREATE INDEX messages_by_conversation ON messages (conversation_id, sequence)",
    "CREATE INDEX transfers_by_target ON transfers (target_session_id, sequence)",
    *(
        f"""CREATE TRIGGER {table}_no_{verb.lower()} BEFORE {verb} ON {table}
            BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END"""
        for table in _APPEND_ONLY
        for verb in ("UPDATE", "DELETE")
    ),
)

_V2 = (
    """CREATE TABLE runs (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        session_id TEXT NOT NULL REFERENCES sessions (id),
        mission_id TEXT,
        scope_revision INTEGER,
        provider TEXT NOT NULL,
        status TEXT NOT NULL,
        error TEXT,
        external_session_id TEXT,
        usage TEXT,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        FOREIGN KEY (mission_id, scope_revision) REFERENCES mission_scopes (mission_id, revision)
    ) STRICT""",
    "CREATE UNIQUE INDEX runs_open_session ON runs (session_id) WHERE finished_at IS NULL",
    """CREATE UNIQUE INDEX runs_open_mission ON runs (mission_id)
        WHERE finished_at IS NULL AND mission_id IS NOT NULL""",
    "CREATE INDEX runs_by_attempt ON runs (mission_id, scope_revision)",
    """CREATE TRIGGER runs_finished_no_update BEFORE UPDATE ON runs
        WHEN OLD.finished_at IS NOT NULL
        BEGIN SELECT RAISE(ABORT, 'finished runs are immutable'); END""",
    """CREATE TRIGGER runs_no_delete BEFORE DELETE ON runs
        BEGIN SELECT RAISE(ABORT, 'runs is append-only'); END""",
)

# Existing runs default to counting against the attempt budget.
_V3 = ("ALTER TABLE runs ADD COLUMN follow_up INTEGER NOT NULL DEFAULT 0",)

MIGRATIONS: tuple[tuple[str, ...], ...] = (_V1, _V2, _V3)
