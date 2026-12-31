# Assigning tracker fields

Treat the scales below as conventions. Preserve the user's explicit
priority, estimate and wording. Omit unknown optional fields on create.
On edit, omission preserves the value. An explicit empty string clears
an optional text field. For flags use hyphens, e.g. `--feature-id` for
`feature_id`. Read command-specific `--help` when needed.

## Task brief

| Field | How to choose the value |
| --- | --- |
| `title` | Required. One recognizable action and outcome, with a platform if it narrows the issue. Positional on `create`, `--title` on `edit`. Keep a supplied title verbatim when requested. |
| `description` | Explain who is affected, current vs expected behavior and boundaries. For a bug include known reproduction steps. Separate observed facts from hypotheses. |
| `criteria` | Observable pass conditions. State starting condition, action and expected result, including relevant failure or restart cases. Leave gaps visible when the user has not decided. |
| `plan` | Proposed approach, trade-offs and verification. Use `propose` to request review. Saving text with `edit` cannot approve it. |
| `kind` | Free text for the nature of the work, e.g. defect, feature, investigation, verification, documentation. Reuse an existing local label when possible. |
| `domain` | Owning area from the project routing guide, e.g. Library, Reader, Search, Storage, Tracker. Use the board's vocabulary. |
| `platforms` | One text value describing affected targets. Use Android, iOS, both, shared or macOS only when supported by the scope. Implementation in shared code does not prove a platform was tested. |
| `feature_id` | Link one confirmed function from `./tracker features` under `features`. A pending `drafts` ID cannot be linked. Omit this field when there is no confirmed match. |
| `dependencies` | Existing prerequisite task IDs, separated by spaces. Use only actual prerequisites. Related tasks belong in `links`. A replacement must include every retained ID. Bare `--dependencies` clears the list. |
| `links` | One text value containing relevant paths, issue URLs, IDs or commits. Keep existing useful references when adding more. Avoid secrets and private book contents. |

Example for a confirmed defect. The title is "Restore the last reading
position on iOS". The description records that after reopening a previously
imported EPUB the reader starts at the beginning. A criterion could read
"Move to chapter 3, close and reopen the same book, verify chapter 3 is
visible." If exact paragraph restoration is undecided, ask during design.

## Priority and size

Choose `priority` by impact and urgency. A new task can stay unrated if
impact is unknown. Use P2 for ordinary confirmed work when a default is
appropriate. Explain suggested escalations. Changing an existing priority
requires authorization. Size and priority are independent.

| Priority | Typical evidence |
| --- | --- |
| P0 | Immediate action required, such as ongoing data loss or a blocked release with no workaround. |
| P1 | Important workflow broken or near-term milestone at risk, with a costly workaround. |
| P2 | Normal planned improvement or defect with a practical workaround. |
| P3 | Optional polish or low-impact convenience that can wait. |

Estimate `size` from breadth, uncertainty, integration and verification
effort. Include tests and migration work. Avoid fixed time conversions.

| Size | Typical scope |
| --- | --- |
| XS | Isolated text or configuration fix with one simple check. |
| S | Local change to one component with focused tests. |
| M | Several related changes in one area or one complete flow with tests. |
| L | Multiple domains, platform coordination or a risky migration with wider checks. |
| XL | Several independent outcomes or major uncertainty. Propose a split in chat and ask before creating any extra tasks. |

A small fix can be P0/XS. A broad optional redesign can be P3/XL. Leave
size empty on an early idea if the scope is unclear. Investigate before
choosing the required estimate for `propose` and disclose assumptions.

## Ownership and lifecycle

| Field | Writer and meaning |
| --- | --- |
| `id`, `version` | Service-generated stable key and current revision. Use the ID from the response. Every subsequent edit uses the observed revision, never an inferred increment. |
| `status`, `stage` | Service-managed. `backlog` is unassigned. `active` has a stage of `design`, `approval`, `implementation` or `revision`. `review` awaits the developer. `done` is accepted and read-only. |
| `assignee`, `actor` | `claim` sets ownership to the assigned chat. `actor` identifies the writer of an event. Use `CODEX_THREAD_ID` or a unique stable `--actor` before the command when absent. Never impersonate the developer or another chat. |
| `approval_required` | Service flag for design review. Read the actual stage after claim. Incomplete or ambiguous requirements need a proposal even if the CLI allows implementation. |
| `open_dependencies` | Derived by `show` from unfinished prerequisites. Check what actually blocks this work. |
| `progress`, `blocker` | Assigned agent uses `progress` for the latest meaningful step and the concrete obstacle, impact and action needed. Clear a resolved obstacle with `--blocker ""`. |
| `comment` | Developer feedback on a returned plan or result. Read the history and address it under the same ID. |
| `result`, `checks`, `skipped` | On `submit` describe the outcome against the criteria, actual commands or checks and results, plus omitted checks and reasons. Result and checks are required. If nothing ran, say so plainly. |
| `proposal` | Optional UTF-8 JSON file via `submit --proposal`. For a confirmed function send its own current ID and version plus the changed fields only. For a new function include title, description, android, ios and source. Mark unverified platforms honestly. |
| `history`, `created_at`, `updated_at`, `closed_at` | Service-maintained audit trail and timestamps. Do not write these manually. |
| `request_id` | Unique operation key, independent of the card ID and version. Retain the same key only for an exact retry. |
