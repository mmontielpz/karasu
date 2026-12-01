# ADR-008: Verified Mission Attempt

- Date: 2026-11-30
- Mission: KARUSU-010, slice 1
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  result is a separate decision

## Context

A finished provider run says nothing about scope or checks. AI-SDLC Lite already compares a
repository with a recorded baseline. KARUSU should use that command, not rebuild it.

## Decision

`karusu.app.governed.run_governed` makes one attempt at an authorized mission:

1. Check the approved check program and the verifier installation, then capture
   `ai-sdlc baseline` in a new evidence directory outside the repository.
2. Dispatch through the existing dispatcher.
3. Revalidate and run the approved check: one argument vector, no shell, bounded.
4. Fill the verifier's `result-template` with the approved paths and the check evidence.
5. Run `ai-sdlc verify` and map exit 0, 1 and 2 to `PASS`, `PARTIAL` and `BLOCKED`.
6. Record evidence digests, verifier facts and the mission report in one transaction.

| Question | Answer |
| --- | --- |
| Outcome | The worse of the verifier's and the host's. A failed or undeclared check blocks, as the verifier also does; cut check output is at most partial |
| Anything else | Missing tool, timeout, interruption, cancellation, unexpected exit, malformed or mismatched report, or an attempt that cannot be recorded: blocked |
| Result revision | `HEAD` plus a SHA-256 over `HEAD`, the whole index and the content of each changed path |
| Ambiguous state | Blocked: a staged path matching neither `HEAD` nor the working tree, unmerged entries, or `assume-unchanged` or `skip-worktree` flags |
| Storage | No migration. Optional scope fields; digests in a check event |

### Gate 1

The scope holds the check's argument vector and the SHA-256 of its program. The program must
be named by its resolved path, with no step through the repository, and is rechecked before
it runs. The workspace shows every field, escaped, and separates the restriction (protected
paths) from the permissions (sensitive and ignorable paths). Approval names a scope revision;
any scope change makes a new unapproved revision.

### Gate 2

- Only a `PASS` report can be accepted, for **every** mission (owner decision, 2026-11-30).
  Simulated runs are always partial, so they can only be rejected or cancelled. This amends
  the workflow of [ADR-007](ADR-007-WORKSPACE.md).
- A mission with a check command is accepted only through `accept_governed`. It requires a
  person, intact and consistent evidence, a second `verify` of the stored contract and an
  unchanged result revision. The workspace cannot run it, so it offers no acceptance for such
  a mission. The store refuses the ordinary call; code in the same process could still claim
  the recheck.

### Verifier identity

`Verifier` names the installed executable and the accepted wheel. Before every use the wheel's
SHA-256 must equal the pinned value, the installed `ai_sdlc` files must equal the wheel's, and
the executable must be the expected entry point. KARUSU does not run that script: its own
base interpreter runs the checked package without site hooks, user packages or cached
bytecode. The version string alone is never trusted. Moving to another distribution needs a
code change and an update of the [reuse manifest](REUSE_MANIFEST.md).

### Process boundary (amendment)

The set of modules that start processes is unchanged. `app` uses
`providers/process.ProcessTree` for two host commands, the verifier and the approved check.
This is not a command interface: the verifier comes from the host, the check from the
human-approved scope, and nothing a provider returns is executed. `repository.py` gained a
read-only index query. A later mission may move `ProcessTree` to a neutral module.

## Limitations

These block live-provider execution:

- **Detection, not confinement.** Provider and check run with the user's rights. Writes
  outside the repository, changes inside `.git` such as hooks, and detached descendants are
  not detected or stopped.
- **Substitution races remain.** The same user can replace the verifier, interpreter, check
  program, Git or evidence between validation and use, or edit the evidence and the database.
- **Only the check program's content is bound.** Files named in its arguments, libraries it
  loads and anything it reads, including content the provider changed, are not. Protect or
  keep outside the repository whatever defines the check.
- A change between the acceptance recheck and the stored decision is not detected.
- Ignored files are compared by name; their content is outside the result revision.
- Git may miss a same-size rewrite that restores file times.

Other limits:

- **Recovery is incomplete.** If the process dies during a run, a person can abandon the run,
  but the mission stays running and this function will not resume it. If it dies after the
  run completed, there is no run to abandon. In both cases only cancelling or revising the
  mission leads onward.
- **No downgrade.** Earlier code cannot read a mission written by this version
  (`ExecutionScope` rejects the new keys), although the schema version is unchanged. Newer
  code reads earlier missions.
- Cancellation is acted on between steps, so a running check or verifier finishes or times
  out first.
- A check program reached only through a link, such as a virtual environment's `python`, must
  be named by its target, which may behave differently.
- The workspace shows these missions but cannot run or accept them. Linux only.
