# Offline field diagnostics and receipt preparation

The sealed failed archive read remains unchanged and consumed. This separate inactive packet adds format/field diagnostics and bounded durable checkpoints without changing the old parser's acceptance rules. No network request, real archive, extraction, declaration import, installation, alias, compiler, schedule or live action occurred.

The final offline candidate passed **26 focused checks**:22 acceptance/receipt cases after the single-decompression seam correction, plus four additional single-pass/offset/identity/receipt-bound cases. The earlier22-case double-pass preparation result and sources remain separately retained. No publisher compatibility or actual declaration edge is inferred from synthetic fixtures.

## Exact interpretation and remaining unknown

The old controller admits the first six magic bytes `ustar-NUL` and `ustar-space`, then always reads bytes345–499 through its strict prefix text function. The installed reader's `nts` instead decodes text up to the first NUL. Its `TarInfo.frombuf` reads name at0–99, link-name at157–256 and prefix at345–499, and reconstructs a prefix only outside its GNU special-type set `L`, `K`, `S`; member handling separately processes GNU long names/sparse and PAX extensions. Full eight-byte POSIX/GNU markers differ. These exact installed source excerpts and source/binary hashes are retained.

Local ordinary USTAR and short GNU fixtures pass both old policy and candidate. The installed reader accepts GNU long-name and PAX fixtures that the old policy and candidate both refuse as extended/special entries. A synthetic name with nonzero bytes after its terminating NUL is accepted by the installed reader but refused by the unchanged strict policy. This demonstrates a parser-policy compatibility distinction; it does not prove anything about the lost publisher header. The exact six-byte/version behavior is also preserved, including a synthetic version that the old parser admits. No silent tightening or loosening is applied.

The format-discrimination hypothesis remains a hypothesis: no raw publisher bytes or exact failing field survived the prior read. It cannot identify whether that failure came from name, prefix-view or link-name, nor justify allowing a new archive variant. This packet does not diagnose that archive as malformed or safe.

## Fixed field diagnostics

The wrapper labels full markers as `posix-ustar`, `gnu`, `legacy-admitted-unknown-version` or `unsupported` for diagnostics only. Name failures identify `tar.name`, offset0/length100; link failures identify `tar.link-name`, offset157/length100. Prefix failures identify `ustar.name-prefix` for POSIX, `gnu-extension-in-legacy-prefix-view` for GNU-marker bytes consumed by the legacy prefix rule, or an explicitly unknown-format legacy view, all at offset345/length155. It also records header base, exact offending absolute byte offset, terminator/tail offsets and the eight marker bytes. Checks cover a second header's absolute offset, not just offset zero.

Acceptance still uses the exact original parser-function bytes. The inactive pipeline's single-pass seam invokes the exact copied parse tail only after its SRI/decompression checks; original full verification remains the test oracle. Pin files verify both unchanged segments. The added field classifier locates the first refusal and cannot approve an input the legacy policy refused.

## Durable checkpoints and failure behavior

An exclusive fsynced intent binds an attempt UUID and input hash before inspection. After the actual compressed length cap and SHA512 comparison, `verified-compressed.json` records measured byte count, SHA256 and SRI before decompression or parser entry. A separately fsynced `outer-length.json` records measured length/hash and the unchanged64KiB admission ceiling before parsing. The bounded terminal record then contains phase and fixed diagnostic identifiers. One candidate decompression is explicitly tested; the earlier double-pass preparation was corrected without changing parse policy.

Receipts are capped at4KiB, exclusive/no-follow and fsynced with the parent directory. If a required checkpoint cannot be persisted, the parser does not start. Terminal write failure, malformed/missing terminal evidence or checkpoint identity mismatch recovers to immutable unknown with relaunch prohibited. A recorded refusal is still a hold with no retry. Driver observations of failed persistence are labelled separately from durable terminal evidence. This is conservative recovery, not a promise that a failing filesystem can always persist a final allocation.

Checks include exact field/format identification, valid/invalid padding, USTAR/GNU/PAX, unsupported format, escape/link/duplicate refusal, both caps, bad SRI, digest/outer checkpoint order, each checkpoint's write failure, terminal failure/corruption, receipt ceiling and identity mismatch. Cap-overrun detection retains bounded observed counters without admitting over-cap content. No raw fixture archive or extracted entry was written.

The stage reserved256KiB inside the existing counted `.pmg-review` root, retaining the64MiB cumulative PMG budget,8MiB file limit, protected Home reserve plus margin and current native fixture reservation. Actual entry was11,791,134,720 bytes free and34,665,306 cumulative bytes. Final capacity, output counts, unchanged failed seal and source identity checks are recorded separately. No cleanup or budget change was used.

`INACTIVE-NEXT-PROPOSAL.json` is not authority to read. It proposes only a separately selected diagnostic replacement read of the same URL/SRI/32KiB compressed/64KiB outer limits, with durable checkpoints and unchanged acceptance. It separately proposes retaining at most32KiB of SRI-verified compressed bytes before parsing, so a future refusal can be studied offline; that output change is unselected and no such artifact exists here. Any padding/GNU/PAX/version acceptance change requires distinct review. Strict semantics and live PMG remain held.

Return route: `msg_273e3d1f0db5`. The native RPC worker's separate result is not changed by this packet.
