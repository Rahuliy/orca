# Receipt-gated automation closure — native contract v2 and result-file v1

This review candidate targets source commit `5349bf3dcba79cefa8b6edea4e8f5501b5971310`.
The downstream business adapter is separate. Policy defaults off until explicitly selected.

## Supported scope and opt-in

Policy defaults off. Only future **actually founded local structured conversations** acquire
ownership. Supported origins are bot runs in a new conversation returning to their existing bot
Home, and non-bot automations in an existing workspace with an explicitly selected existing return
target, or explicit result-file-only mode. `runsIn: new` or `reuseSession: false` alone grants nothing: the host's unreplayed founding
branch proves no prior conversation existed. Workspace reuse preference may stay enabled; an
actual reused conversation never gets ownership, while a genuinely fresh fallback may qualify.
Home/caller/chosen-chat/thread-owner/reused/worker/personal histories remain protected. A continuing
Task Management conversation is protected just like any other existing conversation.
Teammate-scoped bot Homes and nonowner tab lists retain in the first compatible candidate; the maintained per-person ownership and handover contracts are preserved.
Terminal/SSH/WSL/paired/mobile/unknown or older input clients retain. Missing workspaces are an
existing launch-availability failure; this policy neither repairs nor re-enables them.

| Native origin                                                          | Existing return target                                                      | Closure support                                          |
| ---------------------------------------------------------------------- | --------------------------------------------------------------------------- | -------------------------------------------------------- |
| Fresh local structured bot conversation                                | Its unchanged existing structured bot Home                                  | Supported                                                |
| Fresh local structured existing-workspace automation child             | Explicit local structured session                                           | Supported                                                |
| Same workspace child                                                   | Explicit durable local `run:<id>` mailbox with current terminal coordinator | Supported                                                |
| Fresh local structured existing-workspace automation child             | Original run-bound result receipt file under its pinned launch root         | Supported with result-file v1 capability; no Home return |
| Actual reused session, bot `runsIn: chat`, existing Home/worker/person | Any                                                                         | Protected; never acquire ownership                       |
| Terminal fallback, missing workspace, remote/WSL/mobile/unknown client | Any                                                                         | Retain with marker/reason; no closure parity             |

Home modes require the execution host to advertise `automations.receipt-close.local-structured.v2` in `status.get`.
Do not infer support from a package version. The updated CLI checks this capability before either
new command; absent support is an error, never a fallback to user-close or raw storage edits.

```sh
orca automations close-policy --id AUTOMATION_ID --enabled --return-run EXISTING_HOME_RUN_ID
# Or --return-session EXISTING_STRUCTURED_HOME_SESSION_ID; bot origins omit both.
orca automations close-policy --id AUTOMATION_ID --disabled
```

These are explicit configuration writes, not commands to run during adapter installation. The API
is `automation.closeout.configure` with strict params
`{id: string, enabled: boolean, expectedOwner: {selector: <automation.show owner selector>},
returnTo?: {kind: "receipt-file"} | {kind: "structured", sessionId: UUID} | {kind: "run-mailbox", runId: string}}`.
Workspace origins require an explicit target or `{kind: "receipt-file"}` on enable; bot origins use only their existing bot
Home and refuse an override. The host persists a versioned target snapshot (`schemaVersion: 1`),
validating it at configuration, native birth, return readback and close boundaries. A structured
target binds session/workspace/context generation. A Run-mailbox target binds orchestration run ID, consumer generation,
local runtime ID, PTY ID, terminal handle, pane, process incarnation and workspace. It requires a
nonlegacy local durable Run and its current local open terminal coordinator; stale, remote, unknown,
raw terminal-only handles and changed topology retain/refuse. There is no title-based Home lookup,
new Home creation or customer registry in this feature.
The CLI echoes `automation.show.result.owner`. Owner admission is rechecked in the automation lane.
Only local owner CLI/desktop callers can configure it. Enabling mints a native activation UUID and
wall-clock floor; jobs cannot supply either. Disabled policy is latched immediately and checked
again at Stop/hide/commit boundaries; pending leases release. Receipts, Home notes and history remain.
A binary downgrade is not the supported off switch.

## Original result-file mode

This additional capability is `automations.receipt-close.result-file.v1`. It is source-only until an
updated execution host **and** every participating local desktop implement the protocols. Version
numbers alone are insufficient. Enable only the selected automation with
`orca automations close-policy --id AUTOMATION_ID --enabled --result-file-only`; disable with the
same command and `--disabled`. No other automation or historical chat is opted in. Bot Home modes
keep their existing behavior; the new mode is for fresh non-bot workspace children.

Fresh bot and workspace Home-return modes may also register this bound original-file envelope
using the file capability. Bots enable their normal close policy without a return override; their
unchanged existing Home must still accept the durable result. The original file is reverified at
retirement and its proof is included in the Home context. No bot conversion or duplicate Home is
needed. Legacy raw Home receipts remain supported; `--result-file-only` remains workspace-only.

The host pins the actual workspace directory in the native first-message founding transaction,
before provider delivery. Receipt reads and the provider then use that same directory. No existing
record is granted ownership or moved. An unavailable directory or older founding seam cannot grant
this mode.

From the fresh run's own native credential environment, read its host-generated binding first:

```sh
orca automations receipt --context --json
```

This calls the existing `automation.closeout.receipt` route with strict params
`{context: true, spawnToken: string}`. Native caller authentication and the current provider spawn
credential are mandatory, just as for registration. It returns `{binding, launchDirectory}` and neither writes a
result nor claims completion. The binding includes automation/run/session, native launch operation,
opening prompt, runtime fence, context generation, workspace, origin and destination. Caller IDs
are never accepted as routing authority.

The CLI's normal JSON envelope is `{ok: true, result: {binding, launchDirectory}, _meta: {...}}`; use
`result.binding` when creating the original file. `result.launchDirectory` is the authenticated host-pinned absolute launch root; producers must use this value and retain if absent, never infer a root from their caller's working directory or a workspace ID. The context CLI checks both execution-host capabilities before returning it. This wrapper is separate from the raw API result.

Save the **original result receipt** atomically under the pinned launch directory, flush its bytes,
then register that same path. The stored file is this strict envelope:

```json
{
  "schemaVersion": 1,
  "binding": "<the entire native binding object returned above>",
  "receipt": "<the business receipt object documented below>"
}
```

The two quoted placeholders represent JSON objects, not strings in an actual file. `completedAt`
must be at or after native run creation. The host independently reopens the bounded regular file,
parses it, compares its complete binding to the authenticated native run and its body to the supplied
receipt, and calculates the actual original byte count/SHA-256. A prior run's file, a bare pointer,
caller-provided hash/verified flag or inferred `NO_REPLY` does not qualify. Identical retries use the
same original path/bytes; changed bytes or another original conflict, even if the business receipt
parses identically. The original envelope is limited to 2 MiB; existing artifact limits still apply.

The canonical source journal durably stores/readbacks that file proof, full receipt and native
binding; the actual exclusive successful final turn adds its item ID and journal cursor. Before
provider admission and before hide, the finalizer rereads the original bytes and final-turn/tool
state. Missing, changed, unreadable, failed or pending evidence retains/reopens visibly. Active child
dispatches and native tool work also hold; tool work arriving after the final-turn join revokes the
candidate through the existing commit observer. All desktop freeze, queue, question, approval,
ownership, exact-retirement and restart guards below remain mandatory. No Home note, mail return,
notification-consumer ACK or recipient delivery is required by this explicit mode. The original file,
canonical receipt, transcript and recovery remain; there is no file/history deletion.

First release supports **only this bounded local file readback** for storage-only completion. It
cannot verify a remote item comment or a log/receipt outside the launch root. Such URIs can be honest
source pointers, but cannot authorize this mode by themselves. Do not copy an external result into a
manifest and call the external original native-verified, broaden the root to home, infer success from
a message marker, or rewrite business delivery as local completion. An existing workflow whose only
original is outside this boundary needs a separately reviewed storage integration before adoption.

## Receipt ingress for an adapter

Run the updated CLI **inside the native run's own provider/tool environment**, before its successful
final turn ends:

```sh
orca automations receipt --file /absolute/path/completion-receipt.json --json
```

The business receipt object uses this strict schema (all fields required). Legacy Home modes may use this object directly as their file; result-file mode requires the envelope above:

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
Outputs in `~/.orca`, Shared Drive or another out-of-root directory must be represented honestly:
put their durable URIs/pointers in `sources` or `evidence`, and describe any adapter verification in
the summary/completion manifest. The adapter may write a bounded manifest inside the native launch
root and register that manifest's own hash/size in `artifacts`. Native verification then covers only
the manifest bytes, not the out-of-root output. An adapter can copy an authorized non-secret output
into the launch root if appropriate; never symlink outside it, broaden the root to home, or claim
native-verified external bytes. Empty `artifacts` is allowed with explicit honest completion evidence,
not as a false delivered/verified-output claim.

The host verifies actual regular-file bytes through bounded local `file:` reads under the native
launch directory, resolving symlinks and rejecting paths outside it. Total declared artifact bytes
are limited to 64 MiB. There is no network fetch or connector credential use. Receipt text fields
are bounded to 8,000 characters and collections to 100 entries. Keep private drafts and credentials
out of business receipts and artifacts.

The typed API is `automation.closeout.receipt`, strict params
`{receipt: <business schema above>, spawnToken: string, resultFile?: string}`. The updated CLI supplies the original `file:` URI; result-file mode requires it. **Do not put the credential in the business
file or logs.** The CLI reads the host-injected `ORCA_AGENT_SESSION_SPAWN_TOKEN`; its ordinary native
caller envelope carries `ORCA_AGENT_SESSION_ID`. The host verifies the local acting session, its
current native provider spawn credential, fence, context and unique run. A bare session ID or
`local-cli` claim is insufficient. There are no run/session/Home/fence parameters to self-attest.
Missing credentials, shared tool environments that do not preserve this native child credential,
SSH/WSL/paired callers, stale owners and unknown peers fail closed. Never copy another session's
environment or synthesize IDs to make a receipt pass.

Registration success returns `{receiptId, sha256, binding, resultFile?}` **after** native journal commit and matching readback.
`sha256` hashes the canonical business receipt; a present `resultFile` is the host-computed
`{uri, size, sha256}` of the original envelope bytes. Neither field claims that an out-of-root
business artifact, recipient delivery or human reading was verified. The CLI wraps this in `result`.
An identical retry is idempotent; a changed receipt conflicts, including after a crash between
journal commit and profile projection. Registration schedules reconciliation outside the tool call;
it never terminates the provider from inside its last tool invocation.

The returned binding is host-generated:

| Fields                                 | Native authority                                                                                          |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `automationId`, `runId`                | Automation service's claimed native automation run                                                        |
| `origin`                               | `{kind: "bot", botId}` or `{kind: "workspace"}`, captured from the native launch                          |
| `destination`                          | Host-validated structured target, durable Run-mailbox target, or `{schemaVersion:1, kind:"receipt-file"}` |
| `workspaceId`, `sessionId`             | Actual fresh founding record                                                                              |
| `launchOperationId`, `promptMessageId` | Native create operation and admitted opening message                                                      |
| `runtimeFence`                         | Native reservation's first execution fence, checked against the submission                                |
| `contextGeneration`                    | Provider-context clear boundary (`afterFence`, zero before clear)                                         |

Native closeout journal schema is v2. The previous unshipped bot-only v1 binding is not accepted as
v2 closure evidence. Desktop custody replies require protocol v2 (strict successful private-store
hydration); v1 replies retain. Business receipt schema remains v1. Old execution hosts/CLI clients
without the new capability refuse; no old-peer close fallback is permitted.

The activation snapshot and true fresh ownership persist on the run. A requested run without a verified fresh
owner carries `receiptCloseRequested.retentionReason = fresh-local-ownership-unconfirmed-or-unsupported`;
when `closeout` exists, its state/reason is authoritative. Neither titles, model text,
result strings nor time-based joins grant ownership. Older records are never backfilled.

## Completion, desktop custody and retirement

Workspace children reconcile their host-owned final turn through the existing completion writer,
automation lane and committed-row observer. Both turn-before-dispatch and dispatch-before-turn
commits wake reconciliation; founding persists the real session/workspace identity before provider
delivery. Bot completion continues to wait for its existing result-delivery authority.
The finalizer joins the real exclusive opening turn, a known successful outcome and its journal
cursor. Failed/interrupted/unknown turns, unresolved questions/approvals, native queued/held input,
active child/dispatch/worker/coordinator ownership, changed identity/context/workspace, failed
receipt or completed-plus-delivery-error all retain with durable reason/detail.

Home return uses stable journal identity `automation-result:<native run id>`, the full receipt,
summary/open work/source/artifact/recovery pointers, native binding and final-turn evidence.
For a structured destination its canonical hash and saved item/cursor read back from the same Home.
For a terminal-backed destination the existing durable Run mailbox stores a deterministic status
message ID and full context/hash, read back under the exact coordinator binding. The source run's
pinned journal then stores the return message/sequence and destination snapshot independently of
mailbox retention. Closing the source does not close or replace the Home. This route guarantees
durable stored return/readback plus invocation of the existing notification kickoff. Only synchronous
kickoff exceptions veto return through this call. Downstream void/queued delivery failures or
deferrals are not acknowledged and do not automatically veto retirement. This is not recipient
delivery, actual terminal input, Home consumption or human-read evidence.
A raw terminal-only mailbox is explicitly unsupported because native routing warns its delivery
is not durable after the terminal closes. Normal retained/failure bot result notes remain available
regardless of receipt, policy or input admission; receipt enrichment revises their same stable ID.
Structured note storage creates no Home and invokes no model. Run-mailbox notification uses the
existing Home delivery path and may wake its reader. A transient commit/projection retry reads the same item;
it does not append duplicate returns. Storage acceptance is not evidence that a person or Home
agent read it.

Updated local desktop participation uses per-run protocol v2 over the existing native
window/document census, renderer request/reply transport and private draft lifecycle:

1. `prepare` hydrates private drafts and freezes only the candidate conversation's input boundary.
2. `confirm` checks the same token, document, absence of private input and permanent participation.
3. Native session/journal admission rechecks policy, exact identity, work and **all unsettled queue
   cards, including held cards** before Stop. The existing host performs the owned provider stop.
4. `retire` removes only captured candidate views after native hide. The window's existing session
   writer drains older in-flight writes, acknowledges its removal, then publishes the actual graph.
5. `release` restores input. A late target activation/edit/reopen revokes and reopens before the
   deferred action proceeds; private text/images stay in their current store. Unrelated chats work.

Requests carry the host-bound workspace through the maintained window-relay guard; teammate lists
and retirement targets in another workspace are refused. Replies require protocol v2, exact
token/session/request identity and the native current main frame. Empty draft subscriptions and
initialization are passive; actual focus, activation and private edits revoke eligibility.
Private-store read failure is unknown, never an empty draft map. The ordinary UI loader keeps its
best-effort behavior, while custody requires a separately successful read. Reconciliation is marked
complete only after a valid reply; successful hydration notifies the existing document lifecycle to
retry incomplete reconciliation without polling. Unknown reconciliation reopens conservatively.
Missing/late/replayed ACKs, census changes, disconnect/reload/reconnect, unknown subscribers and
unsupported clients retain. Passive tab-list observers do not count as takeover. Real target
activation, draft setters, foreign/personal sends and native queued-input commits permanently
revoke the run. New desktop documents reconcile private dirty metadata for already retired owned
runs; only metadata crosses IPC and a dirty result reopens the preserved conversation.

The native close helper keeps `stopped` as provider settlement and adds a distinct `retired`
acknowledgement. Automation requires native durable hide, exact live/saved tab absence, matching
provider death proof and unchanged selected destination (including Home identity in Home modes). It persists separate `intent`, `stopped`, `retired` and
`closed` evidence. A partial stop/hide stays visibly pending. Restart never blindly repeats Stop:
unsettled ownership/input is revoked and the tab retained/reopened. Recovery reads canonical journal evidence before trusting a closed profile projection; missing,
unreadable or newer revocation evidence cannot affirm closure. A closed canonical journal ahead of
a pending profile projection is retained and reopened; recovery never clears personal revocation
to accept closure. Only matching, unrevoked closed journal/profile records with coherent custody
remain retired; transcripts and recovery evidence remain readable/reopenable.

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

The hidden Electron golden journey is designed to exercise an isolated workspace child's original
file registration, successful final turn, real desktop custody replies, exact rendered tab absence,
and restart/reopen with its transcript. Its private unsent draft case retains and recovers text.
It uses the existing synthetic stream-json provider, a fresh disposable HOME/profile and a fixed
1280×900 viewport. The journey requires an exact-build run before claiming rendered qualification.
It uses no real models, connectors, customer sends, schedules, installed app launches or production
data. Real-provider and bot/Home qualification, Linux/Windows, remote/mobile parity, genuine
process-kill crashes and large pinned histories still require release validation.
