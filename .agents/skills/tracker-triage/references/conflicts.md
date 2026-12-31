# Resolving tracker conflicts

Read the CLI error on stderr. Preserve the before-state, the intended
change and the request key. Refresh with `./tracker show FWR-042` using
the actual ID. Check `status`, `stage`, `assignee` and the latest history
before touching fields. Use `./tracker features` for catalog versions.
Never bypass a rejection by changing identity, creating a duplicate,
writing SQLite or using the developer's browser actions.

## Concurrent edits

Compare the **original**, **current** and **intended** values for each
field you wanted to write. Check whether the original authorization and
business meaning still hold.

1. If the intended result is already present, report that state. Skip a
   second write. Verify history if it matters who performed the action.
2. If only unrelated fields changed, preserve them. Reapply just the
   authorized change to the fresh version with a new request key. Re-read
   to verify. If it races again, report the contention and pause that edit.
3. If two edits disagree on the same field, intent is unclear, the original
   value is unknown or another field invalidates the plan, show the ID,
   relevant differences and proposed resolution. Ask the user which value
   to keep before overwriting. Continue unaffected work when possible.

Example. You read v4 with P2 and S. The user asks for M. Another chat
sets P1 in v5. After verifying ownership and requirements, send only
`--version 5 --size M` and keep P1. If v5 already says L, explain the
S to L change and ask about M versus L.

## Assignment, scope and review

- A competing claim belongs to the winner. Report ID, owner and last step.
  Stop work on that ID. A developer can release an interrupted assignment
  after checking the old agent stopped. Wait for explicit reassignment.
  For your own active card, resume from the current stage and history.
- If scope conflicts with a new instruction, identify the specific
  difference. Follow a clear user correction. Ask if ambiguous. Do not
  silently discard someone else's work. Changes to `description`,
  `criteria`, `plan`, `platforms` or `feature_id` on an active task return
  it to design. A priority-only edit preserves approval. Re-read the card
  before coding and submission.
- In `design`, use `propose` with description, plan, criteria and size.
  In `approval` wait for the developer's board decision. In `review` the
  agent cannot edit the task. For changes, explain what should be returned
  on the board. After return, read the comment and resubmit on the same ID.
  For accepted work, any new regression follows the creation rules.
- A different task may change the same feature. Compare the latest approved
  feature with the intended delta. Preserve unrelated platform evidence.
  Ask about conflicting evidence. Update a pending independent draft with
  `feature-edit` and its draft version. A stale proposal attached to a task
  in review needs a developer return and a new submission with the current
  feature version. Never publish changes yourself.

## Duplicates, dependencies and failed requests

- An unexpected duplicate after a race needs both IDs reported. Recommend
  one based on scope, history and ownership. Ask which to keep as primary.
  Do not auto-close, merge, delete or move work between cards.
- For a missing prerequisite or cycle, inspect the referenced IDs and
  chain. Correct only an unambiguous typo within the request. Otherwise
  explain the issue and ask which edge to change. Never invent prerequisite
  tasks or drop a real dependency. For an actual blocker record `progress`
  with `--blocker` on your assigned card and pause dependent work.
- Timeout or lost response means the write may have succeeded. Check the
  current state and history. If needed, replay the identical operation once
  with the same actor, explicit version where applicable, payload and
  `--request-id`. An idempotent replay may return an old snapshot, so read
  again. Without a known key or a clear result, reconcile with the user
  before a second create. A key reused with different content is an error.
  Establish what succeeded before issuing a new operation.
- On missing access, use the [local runbook](../../../../docs/task-tracker.md).
  Report unresolved failures, the last verified state and the next step.
