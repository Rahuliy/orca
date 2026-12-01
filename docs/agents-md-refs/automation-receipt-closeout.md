# Receipt-gated automation closure — native contract v1

Implemented on `Rahuliy/orca`, branch `Rahuliy/automation-receipt-close`. This is review code,
not an installed or activated feature. The downstream business adapter is not included.

## Supported scope and opt-in

Policy defaults off. Only future **actually founded local structured bot conversations**, returning
notes to their already existing Home, can acquire ownership. Configuring `runsIn: new` alone is
insufficient: the native unreplayed founding branch also verifies that no prior record existed.
Home/caller/chosen-chat/thread-owner/reused/worker/personal histories never acquire this ownership.
Terminal, SSH, WSL, paired/mobile and unknown/older input clients retain for this release.

The execution host must advertise `automations.receipt-close.local-structured.v1` in `status.get`.
Do not infer support from a package version. The updated CLI checks this capability before either
new command; absent support is an error, never a fallback to user-close or raw storage edits.

```sh
orca automations close-policy --id AUTOMATION_ID --enabled
orca automations close-policy --id AUTOMATION_ID --disabled
```

These are explicit configuration writes, not commands to run during adapter installation. The API
is `automation.closeout.configure` with strict params
`{id: string, enabled: boolean, expectedOwner: {selector: <automation.show owner selector>}}`.
The CLI echoes `automation.show.result.owner`. Owner admission is rechecked in the automation lane.
Only local owner CLI/desktop callers can configure it. Enabling mints a native activation UUID and
wall-clock floor; jobs cannot supply either. Disabled policy is latched immediately and checked
again at Stop/hide/commit boundaries; pending leases release. Receipts, Home notes and history remain.
A binary downgrade is not the supported off switch.

## Receipt ingress for an adapter

Run the updated CLI **inside the native run's own provider/tool environment**, before its successful
final turn ends:

```sh
orca automations receipt --file /absolute/path/completion-receipt.json --json
```

The business file contains only this strict schema (all fields required):

```json
{
  "schemaVersion": 1,
  "receiptId": "unique-business-attempt-receipt",
  "jobKey": "local-inventory",
  "kind": "completion",
  "outcome": "no-work",
  "completedAt": 1796140800000,
  "summary": "No pending work.",
  "openWork": [],
  "sources": ["file:///approved/source.json"],
  "evidence": [{ "uri": "file:///approved/completion.json" }],
  "artifacts": [],
  "recovery": "durable recovery pointer"
}
```

`kind` is `completion | delivered`; `outcome` is `success | no-work | failed`.
`openWork` entries are `{summary, owner}`. Evidence entries are `{uri, messageId?}` and at least one
is required. A delivering receipt requires an actual delivered message ID. The adapter must verify
the business service's delivery acknowledgement before declaring delivery; storage acceptance,
a draft, a guard skip or a held send is not delivery. Non-delivering local jobs require explicit
completion evidence, allow empty artifacts and `NO_REPLY`/empty output, and need no customer or Slack
execution. A failed business outcome stays a failure and retains its conversation.

Artifact entries are `{uri, sha256, size}`. SHA-256 is lowercase hexadecimal; size is bytes.
The host verifies actual regular-file bytes through bounded local `file:` reads under the native
launch directory, resolving symlinks and rejecting paths outside it. Total declared artifact bytes
are limited to 64 MiB. There is no network fetch or connector credential use. Receipt text fields
are bounded to 8,000 characters and collections to 100 entries. Keep private drafts and credentials
out of business receipts and artifacts.

The typed API is `automation.closeout.receipt`, strict params
`{receipt: <business schema above>, spawnToken: string}`. **Do not put the credential in the business
file or logs.** The CLI reads the host-injected `ORCA_AGENT_SESSION_SPAWN_TOKEN`; its ordinary native
caller envelope carries `ORCA_AGENT_SESSION_ID`. The host verifies the local acting session, its
current native provider spawn credential, fence, context and unique run. A bare session ID or
`local-cli` claim is insufficient. There are no run/session/Home/fence parameters to self-attest.
Missing credentials, shared tool environments that do not preserve this native child credential,
SSH/WSL/paired callers, stale owners and unknown peers fail closed. Never copy another session's
environment or synthesize IDs to make a receipt pass.

Success returns `{receiptId, sha256, binding}` **after** native journal commit and matching readback.
An identical retry is idempotent; a changed receipt conflicts, including after a crash between
journal commit and profile projection. Registration schedules reconciliation outside the tool call;
it never terminates the provider from inside its last tool invocation.

The returned binding is host-generated:

| Fields                                 | Native authority                                                                     |
| -------------------------------------- | ------------------------------------------------------------------------------------ |
| `automationId`, `runId`, `botId`       | Automation service's claimed run                                                     |
| `workspaceId`, `sessionId`             | Actual fresh founding record                                                         |
| `launchOperationId`, `promptMessageId` | Native create operation and admitted opening message                                 |
| `runtimeFence`                         | Native reservation's expected first execution fence, verified against the submission |
| `contextGeneration`                    | Actual provider-context clear boundary (`afterFence`, zero before clear)             |
| `homeSessionId`, `homeWorkspaceId`     | Existing bot Home at birth, revalidated before return/retirement                     |

The activation snapshot and true fresh ownership persist on the run. A requested run without a verified fresh
owner carries `receiptCloseRequested.retentionReason = fresh-local-ownership-unconfirmed-or-unsupported`;
when `closeout` exists, its state/reason is authoritative. Neither titles, model text,
result strings nor time-based joins grant ownership. Older records are never backfilled.

## Completion, desktop custody and retirement

The finalizer joins the real exclusive opening turn, a known successful outcome and its journal
cursor. Failed/interrupted/unknown turns, unresolved questions/approvals, native queued/held input,
active child/dispatch/worker/coordinator ownership, changed identity/context/workspace, failed
receipt or completed-plus-delivery-error all retain with durable reason/detail.

Home return uses stable journal identity `automation-result:<native run id>`, the full receipt,
summary/open work/source/artifact/recovery pointers, native binding and final-turn evidence.
Its canonical hash and saved item/cursor must read back from the same existing Home. It does not
create Home or invoke a model there. A transient Home commit/projection retry reads the same item;
it does not append duplicate returns. Storage acceptance is not evidence that a person or Home
agent read it.

Updated local desktop participation uses per-run protocol v1 over the existing native
window/document census, renderer request/reply transport and private draft lifecycle:

1. `prepare` hydrates private drafts and freezes only the candidate conversation's input boundary.
2. `confirm` checks the same token, document, absence of private input and permanent participation.
3. Native session/journal admission rechecks policy, exact identity, work and **all unsettled queue
   cards, including held cards** before Stop. The existing host performs the owned provider stop.
4. `retire` removes only captured candidate views after native hide. The window's existing session
   writer drains older in-flight writes, acknowledges its removal, then publishes the actual graph.
5. `release` restores input. A late target activation/edit/reopen revokes and reopens before the
   deferred action proceeds; private text/images stay in their current store. Unrelated chats work.

Replies require protocol v1, exact token/session/request identity and the native current main frame.
Missing/late/replayed ACKs, census changes, disconnect/reload/reconnect, unknown subscribers and
unsupported clients retain. Passive tab-list observers do not count as takeover. Real target
activation, draft setters, foreign/personal sends and native queued-input commits permanently
revoke the run. New desktop documents reconcile private dirty metadata for already retired owned
runs; only metadata crosses IPC and a dirty result reopens the preserved conversation.

The native close helper keeps `stopped` as provider settlement and adds a distinct `retired`
acknowledgement. Automation requires native durable hide, exact live/saved tab absence, matching
provider death proof and unchanged Home. It persists separate `intent`, `stopped`, `retired` and
`closed` evidence. A partial stop/hide stays visibly pending. Restart never blindly repeats Stop:
unsettled ownership/input is revoked and the tab retained/reopened. Consistent acknowledged closed
records remain retired; transcripts and recovery evidence remain readable/reopenable.

Marked runs (including opted-in unsupported/no-receipt/failed terminal fallbacks) remain excluded
from legacy receipt-blind cleanup and history pruning after policy rollback. History is pinned;
there is no archival policy or large-history performance claim in this release.

## Verification boundary

Isolated fixtures exercise the production native founding callback, authenticated RPC receipt
route, SQLite journal/readback, Home return, fake provider, acknowledged fake desktop, existing
window-owned saved-layout path, native queue admission, exact retirement and physical profile/host
reopen. Concurrency fixtures cover target input at each barrier, unrelated edits, rollback,
identity/fence/context replacement, queue/prompt guards and crash commit boundaries. The existing
24-historical-record fixture grants zero ownership/closures.

These are native/state/persistence checks, not rendered Electron UI success or a real-provider
canary. macOS is the local test platform. No real models, connectors, sends, schedules, installed
app launches or production data are used. Linux/Windows, remote/mobile parity, genuine process-kill
crashes, rendered desktop interaction and large pinned histories still require release validation.
