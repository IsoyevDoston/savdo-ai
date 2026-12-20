# Data safety: inventory, backup, restore

Written Dec 20, 2026 (round 5, workstream C). Companion to
`docs/LAUNCH-PLAN.md`. Scripts: `scripts/backup_data.py`,
`scripts/restore_data.py`. Tests: `tests/test_backup_restore.py`.

## What production persists (from code)

| File | Written by | Contents | On volume? |
|---|---|---|---|
| `$SAVDO_DATA_DIR/stats.json` | `stats.py` (`bump`, `add_feedback`) | counters (searches, haggles, demo_runs, demo_payments, coins_issued), legacy waitlist rows, feedback rows | Yes, when `SAVDO_DATA_DIR` points at the volume (`/data` on Railway; `/api/waitlist` reports `durable: true`) |
| `$SAVDO_DATA_DIR/waitlist.jsonl` | `stats.py` (`add_waitlist_entry`) | one line per entry: contact (Telegram handle, email, or phone), kind, name, want, category, ts, real-estate details | Yes |
| `$SAVDO_DATA_DIR/proof_log.jsonl` (or `$SAVDO_PROOF_LOG`) | `bot/outreach.py` (`ProofLog.append`) | one record per outreach conversation: listing, request, outcome, masked contact, resolve state, transcript, prices, savings, commission, followup plan | Yes (default path joins `SAVDO_DATA_DIR`) |
| `tasks.json` (`$TASKS_FILE`, default `./tasks.json`) | `bot/store.py` (`TaskStore`) | buyer haggle tasks incl. seller handle and transcript | **No**, unless `TASKS_FILE` is set onto the volume. Excluded from backups (seller handles). Roadmap: Postgres via `DATABASE_URL` (hook exists, not wired) |
| `data/outreach_phones.local.json` | local prep scripts | full seller phone numbers | **Never**. Local-only, gitignored, 0600. Never backed up into git, never printed |
| In-memory only | `search/watcher.py`, `agent_run.py`, `engine/referral.py` | watcher status, recent agent runs, referral/coins state (pure logic; callers own persistence, only a `coins_issued` counter persists) | No. Lost on restart; acceptable, snapshots record point-in-time values |

Repo-side data (committed, rebuilt by scripts): `data/pipeline100.json`,
`data/outreach_queue.json` (masked phones only), `data/demo_snapshots.json`,
`proof.json`, `proof_listings.json`, rehearsal transcripts, channel posts
and calendar, reply playbooks. These are source-controlled already; the
backup copies them so a snapshot is self-contained.

## What can and cannot be pulled over HTTP today

**Token-gated export (shipped Dec 20, round 5):** `GET /api/export`
returns counters, waitlist entries, feedback, the full proof log
(phones already masked at write), and suppression hashes. It is
disabled (404) unless `SAVDO_EXPORT_TOKEN` is set on the server, and
requires that token in the `X-Savdo-Export-Token` header (constant-time
compare; wrong token gets 401). To enable: set `SAVDO_EXPORT_TOKEN`
in Railway Variables to a long random value, redeploy, then
`curl -H "X-Savdo-Export-Token: ..." .../api/export`. Treat the
response as secret-bearing (real contacts): store outside git, 0600.

Public reads (no token):

- `GET /api/waitlist` - stored count + by-category. Contacts are never
  returned (by design, `stats.waitlist_status`).
- `GET /api/activity` - recent agent runs + pipeline totals.
- `GET /api/watcher/status`, `GET /api/sources`, `GET /api/demo/snapshots`,
  `GET /health`.
- Homepage counters strip - searches / haggles simulated / waitlist count
  (rendered HTML; no JSON endpoint exposes counters).
- `/proof` - last 6 proof-log records with `dry_run=false`, phones masked,
  plus an honest empty state when none exist.

**Cannot be pulled without volume access:** waitlist contact rows,
feedback rows, the full `proof_log.jsonl` (only the last 6 live records
render, masked), counter history (only current totals render).

### How to get the full volume data

1. **Railway volume snapshot (preferred, full fidelity).** In the Railway
   dashboard: savdo-ai service -> Volumes -> the `/data` volume ->
   create a snapshot/backup before any redeploy that risks the volume.
   Railway GraphQL (our connector) can read project/service/volume
   metadata but has **no file-read API for volume contents**, so file
   access is dashboard snapshot, CLI, or an in-app endpoint.
2. **Railway CLI shell (verify against your CLI version).** With the
   Railway CLI linked to the savdo-ai service, open a shell on the
   running service (`railway ssh` in current CLI versions; check
   `railway --help` first) and archive the volume:
   `tar -czf /tmp/savdo-data.tgz -C /data .` then download it through the
   CLI/dashboard file route your version supports. Treat the archive as
   secret-bearing (it contains real contacts): store it outside git,
   0600, and feed it to `backup_data.py --data-dir` to produce the
   masked, committable snapshot.
3. **Authenticated export endpoint (built Dec 20, round 5):** see
   above. With the token set, backups no longer depend on dashboard
   access; keep the volume snapshot before risky deploys anyway.

## Backup procedure

```
python3 scripts/backup_data.py                 # live tier + repo tier
python3 scripts/backup_data.py --data-dir /data  # + masked volume tier
```

Output: `data/backups/<UTC timestamp>/` with `live/`, `repo/`, optional
`volume/`, and `manifest.json` (per-file sha256, bytes, record counts,
headline counts, limitations, leak-scan result).

Safety properties, enforced in code:

- Deny list: `*.local.json`, `outreach_phones*`, `.env`, `*.session*`,
  `tasks.json` are never copied.
- Masking: every full phone shape becomes `+998 ** *** ** NN` (last two
  digits kept). Waitlist contacts are masked by kind (phone as above,
  email `d***@domain`, Telegram `@ab***`) and a `contact_sha256` of the
  normalized contact is kept for dedupe verification.
- Leak scan: the finished snapshot is scanned for full phone numbers and
  secret patterns (bot tokens, API keys, bearer/session/password
  assignments, private keys). Any finding exits nonzero: do not commit.
- Cadence: after every outreach day, before every deploy, and before any
  Railway volume operation. Keep at least the last 7 snapshots in git;
  older ones can be pruned by hand (manifests keep the history honest).

First snapshot: `data/backups/20261220T031835Z` (Dec 20, 2026, pre-demo):
waitlist stored 0 (durable), counters 577 searches / 0 haggles simulated
at capture time, proof live records 0 (honest empty state), pipeline 100
analyzed / 79 simulated deals. Leak scan clean (script scan + independent
grep). Note: homepage//proof HTML reads were truncated by this VM's
egress proxy; counters and the live-transcript section were captured from
the partial body and cross-checked with curl. JSON endpoints were
complete. The script retries and keeps the longest partial body, and
records `page_complete` so truncation is never silent.

## Restore procedure

### Local / staging restore (masked tier)

```
python3 scripts/restore_data.py data/backups/<stamp> --target /tmp/savdo-restore-test
SAVDO_DATA_DIR=/tmp/savdo-restore-test PORT=8791 python3 -m bot   # or web.make_server
curl localhost:8791/api/waitlist
```

The restore script verifies every manifest sha256, writes `stats.json`,
`waitlist.jsonl`, `proof_log.jsonl` into the target, then verifies with
the app's own loaders (`stats.waitlist_status`, `stats.counters`,
`ProofLog.read_all`) against the manifest. Exit 0 only if all checks
pass. Verified Dec 20, 2026 against snapshot `20261220T031835Z`:
manifest OK (18 files), checks waitlist 0 / searches 577 / haggles 0 /
proof 0 all OK, app booted against the restored dir served
`/api/waitlist` stored 0 durable true, homepage counters 577/0, `/proof`
200 with the honest empty state.

Restore semantics by tier:

- **volume/ tier present:** files copied as-is. Counts, counters,
  feedback, and proof records restore exactly; waitlist contacts stay
  masked (that is the point of the git tier).
- **live/ tier only:** counters rebuild from the public homepage values;
  waitlist is empty when the live count was 0, otherwise the count is
  preserved with clearly labeled `RESTORE_PLACEHOLDER` rows (never
  invented people); proof log is empty when production showed the empty
  state. Placeholders must be replaced from the volume snapshot before
  any invite batch uses the restored list.

### Production restore (Railway volume)

1. Stop outreach first: set `SAVDO_OUTREACH_KILL=1` (or create
   `STOP_OUTREACH`) so no conversation writes during the restore.
2. Snapshot the current volume (dashboard) before touching anything,
   even if it looks broken. Never restore over the only copy.
3. Restore the volume snapshot in the dashboard, **or** shell into the
   service (see CLI note above) and unpack the archive into `/data`,
   keeping filenames `stats.json`, `waitlist.jsonl`, `proof_log.jsonl`.
   If only the masked git snapshot exists, restore with
   `restore_data.py --target /data --force` inside the service shell and
   accept masked contacts until real contacts are re-collected; say so
   in the channel post, do not pretend the list is intact.
4. Restart the service, then verify: `/health` ok, `/api/waitlist`
   stored equals the manifest count, homepage counters match, `/proof`
   renders. Run one dry-run outreach (`SAVDO_OUTREACH_DRY_RUN=1`) before
   lifting the kill switch.
5. Post a short channel note: what was restored, from which snapshot,
   and anything that could not be restored.

## Rules that never bend

- Full phone numbers and secrets never enter git, backups, logs, or
  reports. Masked form is `+998 ** *** ** NN`.
- The masked git backup is the audit/restore-count tier; the Railway
  volume snapshot is the only full-fidelity tier. Keep both.
- A backup that has not been restore-tested is a hope, not a backup:
  run the restore test after changing backup code, and once a month.
