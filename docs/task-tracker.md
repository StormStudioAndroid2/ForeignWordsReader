# Local task tracker

Run from the root of ForeignWordsReader with Python 3.9 or later. No pip
packages, frontend build or external hosting are required. The tracker lives
in `scripts/tracker`. It never uses the reader's book or frequency databases.

## Open the board

Double-click `Tracker.command` on macOS, or run `./tracker open`. This opens
[the board](http://127.0.0.1:8769/) and reuses the service if already running.

```sh
./tracker start
./tracker status
./tracker list
./tracker features
./tracker stop
```

Use `./tracker serve` to run in the foreground instead. Stop with Ctrl+C.
Starting it in the background does not install a login item. Restart after
updating the Python code. A second checkout can run the client commands
without starting another server. The first server supplies the web assets.

The default location is
`~/Library/Application Support/ForeignWordsReader/Tracker/board.sqlite3`.
Background startup diagnostics are in `tracker.log` in the same folder.
Stop the service before copying the file for backup. Keep the data private
and outside Git. To test with an independent, initially empty database:

```sh
exercise="$(mktemp -d)"
./tracker --port 18769 serve --db "$exercise/board.sqlite3" --empty
```

Pass the same `--port 18769` before each test client command. A client
fails if the service is unreachable. If Codex blocks loopback, use an
approved run of the same tracker command. If the sandbox only has file
access and the existing shared database is writable, use the direct client:

```sh
./tracker --direct "$HOME/Library/Application Support/ForeignWordsReader/Tracker/board.sqlite3" list
```

Direct commands still enforce the agent role and do not initialize a database.
When neither mode is accessible, report the permission problem. Do not fork
the data into a new local copy.

## Work with a task

Follow [tracker-triage](../.agents/skills/tracker-triage/SKILL.md) when
proposing, creating or editing tasks. A direct request to add a specific
idea authorizes that entry. For a discovery made by an agent, first check
for duplicates, propose the task in chat and wait for explicit consent.
See the [field guide](../.agents/skills/tracker-triage/references/fields.md)
and [conflict guide](../.agents/skills/tracker-triage/references/conflicts.md).

The board and CLI operate on the same IDs. The board polls for changes.
Search by text or ID with Cmd+K. The decision filter groups pending plans
and submitted results in separate queues, oldest first. An unsaved edit can be compared with a
newer version before saving. Only the developer can release an interrupted
assignment, approve a design, return work or accept a result on the board.
Releasing a task does not stop another running process. Check that the owner
has stopped first. Changing a status never launches a chat.

Use the [task-tracker skill](../.agents/skills/task-tracker/SKILL.md) for a
direct assignment. `CODEX_THREAD_ID` is the default actor. Outside Codex,
set a unique `--actor` before each command. For example, on a fresh board:

```sh
./tracker --actor editor create "Remember bookmarks" --priority P2 --request-id idea-001
./tracker show FWR-001
./tracker --actor chat-1 claim FWR-001
./tracker --actor chat-1 propose FWR-001 --version 2 --size M \
  --description "Reopen a saved position" --plan "Store a locator per book" \
  --criteria "Reopen the locator after restarting the reader"
```

The example assumes the first generated ID and no intervening edits. Read
the actual ID and version from JSON. A title alone starts a design discussion.
A complete brief contains a description and acceptance criteria. Propose a
design whenever requirements are unclear. Stop at `approval`. Only after the
developer approves, read the current card and continue with the same actor:

```sh
./tracker show FWR-001
./tracker --actor chat-1 progress FWR-001 --version 4 --progress "Checking restored position"
./tracker --actor chat-1 submit FWR-001 --version 5 \
  --result "Restored saved locator" --checks "Restore tests passed" \
  --skipped "No physical iPhone available"
```

Use real evidence for results. The card now waits in review. After a return,
read `comment` and `history`, then resubmit with the current version. A scope
change during implementation requires a new plan. Priority alone does not.
Dependencies are advisory. `show` includes `open_dependencies`. The client
never assigns a different task on its own.

Every write accepts `--request-id`. Replay the same payload, version, actor
and key after an uncertain write. Reuse an explicit `--version` for retries
of a claim with a fixed key. A stale version requires another read. The JSON
error goes to stderr and the process exits nonzero.

## Catalog and migration

The first standard launch proposes nine entries from `scripts/tracker/catalog.json`.
Their sources describe the working tree at drafting time. Confirm or reject
them in the Features tab. New independent drafts use `feature-propose`.
To correct a pending draft, use its ID and current version from `./tracker features`.
For example, `./tracker feature-edit FEAT-005 --version 0 --domain "Reading"`
changes only the draft. An old review can no longer publish it.
Submissions can attach `--proposal` with a UTF-8 JSON file. For an existing
function send its ID, current version and only the changed fields. For example:

```json
{"id":"FEAT-009","version":1,"ios":"Simulator fallback checked. Device verification pending."}
```

For a new function supply title, description, android, ios, source and
optionally domain. A developer reviews the difference, confirms the change
and accepts the task in one transaction. If the function changed in the
meantime, return the task for a new comparison. Accepted tasks appear in
History even without an associated function.

`./tracker import scripts/tracker/backlog.json` imports the 12 planned TRK
cards from a JSON array with explicit IDs. Existing IDs and decisions are
never overwritten. Agent imports can only create backlog entries. Imported
dependencies must exist in the database or in the same batch.

## Boundaries and verification

This is a local tool for one trusted Mac user. The service listens only on
IPv4 loopback. Browser writes require a matching Origin and the UI header.
The agent command set excludes developer decisions. These workflow checks
do not isolate mutually untrusted processes running as the same OS user.
Keep the port local. No browser approval is implied by a CLI action.

Run `python3 -m unittest discover -s scripts/tracker`. Integration tests bind
ephemeral loopback ports and use temporary SQLite files. For manual checks,
create an idea in one chat, change its priority on the board and view it in
a second chat. Race two claims, approve the winning design, return the first
report, and accept a corrected submission with a catalog change. Restart
the test service and verify the owner, history and per-platform details.
