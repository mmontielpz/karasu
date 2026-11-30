# ADR-002: Domain Contracts and Local Persistence

- Date: 2026-11-29
- Mission: KARUSU-004
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  result is a separate decision
- Amended by [ADR-003](ADR-003-PROVIDER-FOUNDATION.md): rework after rejection, requirement
  retirement, configurable context limits and schema version 2

## Context

The planning and execution panes need shared, durable, provider-neutral contracts. State
must stay local, survive restarts and crashes, and never let an agent grant itself authority.

## Storage evaluation

| Criterion | SQLite (stdlib) | JSON files | Markdown files |
| --- | --- | --- | --- |
| Atomic multi-record writes | Built in | Hand-built | Hand-built |
| Crash recovery | Journal/WAL | Atomic rename, one file at a time | Same as JSON |
| Concurrent processes | Locking built in | Hand-built | Hand-built |
| References and integrity | Foreign keys, constraints | Application only | None |
| Paged, filtered reads | Indexed queries | Load and filter | Parse and filter |
| Schema versioning | `user_version`, transactional | Per file | Convention only |
| Human reading and Git diffs | Poor | Fair | Excellent |
| New dependencies | None | None | None to read text |

## Decision

- **SQLite** is canonical for structured state: workspace, references, requirements,
  decisions, conversations, missions, sessions, transfers and events.
- **Markdown** files in the repository are canonical for long-form engineering documents.
  KARUSU never writes them. The database holds only path, title, size and SHA-256.
- **JSON** is not a store. It encodes small value objects inside SQLite columns.

A requirement or decision record owns its short statement and status. A linked document owns
the narrative. Neither is generated from the other. Branch and revision stay owned by Git.

## Store design

- One database per workspace. A store cannot query another workspace, and writes carrying a
  foreign workspace identifier are refused.
- The database must be outside the repository, so that cloning or editing a repository does
  not supply authorization state. It is created with mode `0600` and never overwrites a file.
  The caller chooses the path; a default location is not yet defined.
- Writes run in explicit transactions (`BEGIN IMMEDIATE`, savepoints when nested), with WAL
  and `synchronous=FULL`. A state change and its audit event commit together.
- `application_id` identifies the file; `user_version` is the schema version. Older versions
  migrate in one transaction. Unknown versions are refused. Opening runs `quick_check`.
- Opening a store never resumes, closes or changes a mission or session.
- Events, messages, transfers, scope revisions, documents and the workspace row are
  append-only, enforced by triggers. Reads of events and messages are paged.
- Identifiers are typed, random UUIDs (`msn_…`). Timestamps are UTC, stored as ISO 8601.
  Ordering uses a database sequence, not clocks.

## Domain design

Frozen dataclasses validate themselves on construction, including when loaded from disk.
The domain imports only the standard library. The store is a concrete class: there is one
implementation and no second consumer, so no repository interface yet.

### Mission lifecycle

```text
draft -> proposed -> authorized -> running -> reported -> accepted
                     (Gate 1: human)                  \-> rejected   (Gate 2: human)
any non-final state --revise--> draft
any non-final state --cancel (human)--> cancelled
```

- `accepted` and `cancelled` are final. A rejected mission needs a revision and a new
  authorization before more work. This is stricter than AI-SDLC Lite requires.
- Revising increments the scope revision and removes approval, report and acceptance from
  current state. Earlier scopes and events remain.
- Approval names the scope revision. Acceptance names the scope and result revisions.
- A report outcome (`pass`, `partial`, `blocked`) is separate from acceptance.
- Execution sessions exist only while a mission is authorized or running, and close when it
  leaves those states. Activity is recorded only for a running mission.
- Lifecycle, session and transfer events are written by the store, never by callers.

### Sessions and context

Planning and execution sessions are separate records. Only planning sessions write messages;
only execution sessions report activity. Nothing crosses automatically. A transfer is an
explicit call between two open sessions of different kinds, naming requirements, decisions
or documents plus an optional brief: at most 32 items and 64 KiB, with document size counted.
It records its actor, size and an event. Conversations and messages are not transferable.

### Data limits

No model has a credential field. Free text and event attributes are length-bounded and
screened for common credential shapes; secret-like attribute names are refused. Events have
no raw-output field. Messages are stored only when a caller saves them, up to 16,000
characters each.

## Limitations

- **Actors are declared, not authenticated.** A caller must create a human actor only from
  real user input. The future UI and provider adapters carry that obligation.
- **No tamper resistance.** Any process running as the user can edit the database. Loading
  rejects inconsistent states, not consistent forgeries.
- **Scope is declarative.** Nothing here confines file access or commands.
- **Credential screening is best effort** and can miss secrets or flag harmless text.
- A transfer records document versions but does not check the file again; consumers use
  `document_is_current`. Requirement and decision status can change after a transfer or an
  approval, although their wording cannot.
- A store is single-threaded. A writer waits five seconds for a lock, then fails.
- Requires SQLite 3.37 or newer (`STRICT` tables). Verified on Linux only.
- No export, backup, deletion or retention policy yet.

## Consequences

New persisted fields require a migration. A second storage backend or consumer would justify
an interface at that point.
