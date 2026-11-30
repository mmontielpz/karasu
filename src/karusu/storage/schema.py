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

MIGRATIONS: tuple[tuple[str, ...], ...] = (_V1,)
