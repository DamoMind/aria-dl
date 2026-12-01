# aria-dl for agents

Single-file download queue for torrents, magnets, HTTP(S), HLS/DASH, video (yt-dlp), and Instagram/X/Pinterest galleries (gallery-dl). Same binary humans use. Parse **stdout only**. Progress and errors are on stderr.

Human-facing usage (Chinese) is in [README.md](README.md). `aria-dl help` prints where that file lives. `aria-dl --help` is the command list.

```bash
aria-dl add 'https://example.com/file.zip' --json --non-interactive
aria-dl status JOBID --wait --timeout 600 --json
aria-dl ps --json
aria-dl tools --json
aria-dl schema
```

`ARIA_DL_JSON=1` is the same as `--json`. `--yes` and `--non-interactive` are accepted. The CLI never prompts; a non-TTY stdin does not prompt either. macOS Keychain or TCC dialogs are the operating system. Import cookies with `aria-dl cookies import FILE --site SITE`, or run `aria-dl cookies refresh` in a terminal for YouTube.

## JSON

One pretty-printed JSON value per command (indent 1). Not JSON Lines. `json.loads` the whole stdout. jq is optional.

`list` is always an array (`[]` when empty). One id from `status`, `add`, `pause`, `resume`, or `remove` is an object. Several ids, `--file`, or several sources are an array. `ps` (and `status` with no ids) is always an array of running or retrying downloads, including orphan aria2c processes.

A job object always has: `id`, `url`, `source`, `kind`, `state`, `progress`, `bytes`, `output_paths`, `dir`, `last_error`, `hint`. `progress` repeats the legacy top-level `percent`, `done`, `total`, `speed`, `eta`, `connections`, and `seeds`. `ps` rows may also include `engine`, `retry_count`, `next_retry_at`, `run_state`, and `orphan`. Ignore unknown keys. Secrets (`rpc_secret`, cookie values, proxy userinfo) are never present.

`add` also sets `existed`, `action` (`created`, `requeued`, `exists`), and `ok`. The id is `sha1(source)[:8]`. Adding the same URL again returns that id. A running or complete job is left as it is (`action` `exists`). Any other existing job is queued again (`requeued`).

`status --wait` adds `timed_out`. `config get` of a proxy returns `host:port` or `null`.

`aria-dl schema` is the authoritative shape if this file and the command ever disagree.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success. `status` without `--wait` exits 0 when the id exists, even if the job failed. |
| 1 | Bad source, partial batch, or `--wait` ended in `failed`. |
| 2 | Usage error (bad flags, missing args, unknown config key). |
| 3 | No unique job for that id. |
| 4 | `--wait` ended with `last_error` `youtube_bot_check` or `network`. |
| 5 | A required tool (`aria2c`, `yt-dlp`, `gallery-dl`, `rqbit`, …) is missing. The job is kept. Install the tool and `resume` the id. |
| 6 | `--wait` timed out. The job is still in progress. |
| 130 | Interrupted. |

Check the exit code and the JSON. Use `--wait` when the download result is what you need.

```bash
aria-dl status "$id" --wait --timeout 600 --json
# 0 complete, 4 bot-check or network, 5 missing tool, 6 still running, 1 other failure
```

`--timeout 0` checks once. Omit `--timeout` to wait until a terminal state. Retries and the night window are not terminal; pass a timeout so you do not block overnight.

On code 4 with `youtube_bot_check`, tell the user to run `aria-dl cookies refresh` or `cookies import` in a terminal, or set `youtube_proxy`. Do not invent cookies.

## Tools

`aria-dl tools --json` prints definitions you can register. Copy `name`, `description`, and `parameters` for OpenAI-style function calling. `input_schema` is the same object for Anthropic. `aria_dl` is only for wrappers that build argv.

`examples/mcp_server.py` is a stdlib MCP stdio server. It is optional and is not installed by `install.sh`.

```bash
python3 examples/mcp_server.py
```

## Routing and engines

- `magnet:` / `.torrent` → aria2c, with a per-job DHT file and a short tracker list. If metadata does not arrive within `bt_metadata_timeout` seconds (default 600), the same job is retried with `rqbit` in the same `dir`. BitTorrent never uses a proxy.
- Instagram, X/Twitter, Pinterest → `gallery-dl` unless `--media` forces yt-dlp.
- YouTube, Bilibili, and other video hosts → yt-dlp.
- URLs whose path ends in `.m3u8` or `.mpd` → yt-dlp/ffmpeg (`kind` `hls`). `--referer` and repeated `--header` are stored on the job.

## Safety

- Cookie values are never printed. `cookies status` reports counts and whether a login cookie exists. Imported files are mode `0600`.
- Proxy output is `host:port` only. Usernames and passwords stay in the mode `0600` config file and are not echoed.
- Only YouTube media jobs may use `127.0.0.1:2081`. The proxy is an argument to yt-dlp only. It does not change `HTTP_PROXY`, `HTTPS_PROXY`, or the system proxy. BitTorrent, rqbit, gallery-dl, and non-YouTube HLS never get that hop. If the port is closed, the attempt goes direct.
- URL userinfo is stripped in JSON. Query strings are kept, so do not put tokens in the URL.
- `remove` deletes the job record only. Files in `dir` stay.
- Download only URLs the user asked for.
- `ARIA_DL_HOME` isolates state. The default is `~/.local/share/aria-dl`. Leave the LaunchAgent on `aria-dl tick` without `ARIA_DL_JSON`. The optional nightly subscription agent is `com.damomind.aria-dl-sub` (`aria-dl sub fetch` at 03:00) and must not replace `com.damomind.aria-dl`.

## Auto-resume after network recovery

`tick` probes with direct TCP connects (no proxy) while jobs are active, at most every `net_probe_interval` seconds (default 30). On a down to up transition it queues `retrying` and `failed` jobs whose `stop_cause` is `network`. `failed` jobs get `retry_count` reset.

- `stop_cause` is `network` when the log shows a connection, DNS, or timeout error, when aria2 exits 2, 6, or 19, or when the probe saw the network down during the run. A stall counts only if the probe saw an outage during the stall window. A BT stall on a healthy network is `stalled` and is never auto-resumed.
- `pause` sets `paused_by: "user"`. `resume` clears it. Auto-resume never selects paused jobs.
- Limits: one recovery pass per `auto_resume_gap` seconds (default 60). Per job, the backoff is 1, 2, 4 minutes and so on, up to 1 hour, with at most `auto_resume_max_per_day` (default 12) auto-resumes in 24 hours.
- `config set auto_resume off`, or `ARIA_DL_AUTO_RESUME=off` when the config key is unset, disables it. `net_probe_hosts` (or `ARIA_DL_NET_PROBE_HOSTS`) is a comma list of `host:port`.
- `aria-dl net --json` returns `{enabled, state, since, checked, last_down, recoveries, pending, last_resumed, probe_targets, probe_interval, armed, held, log}`. `--check` adds `reachable_now` and changes nothing.
- Job objects and `ps` rows include `stop_cause` and `auto_resume` (`armed`, `backoff`, `daily_cap`, `off`, or null). Job objects also include `paused_by`. The log is `autoresume.log` in `ARIA_DL_HOME`.

## Same-file source fallback

- `add SOURCE --mirror URL… --alt FILE|URL… --sha256 HEX` attaches alternate sources for one file (one source per `add`; exit 2 otherwise; media jobs reject them). `sources ID [--mirror] [--alt] [--sha256] [--now] --json` adds them later and returns the job object plus `fallback_sources {mirrors, alt, sha256}`. `--now` triggers on the next tick and requeues a `retrying` or `failed` job, never a paused one.
- Only user-supplied sources are used: HTTP mirrors, same-infohash `.torrent` or magnet (their trackers are merged), metalink (`.metalink`, `.meta4`) urls, size, and sha-256, and the torrent's own `url-list` web seeds. No search, no title or resolution matching.
- Verification before use: a mirror's size (direct HEAD, then a 1-byte ranged GET, no proxy) must equal the job's size from the `.aria2` control file or the primary's headers. An unknown size is accepted only with a sha256, which aria2 checks with `--checksum`. Torrents and magnets must match the infohash. Mirrors become BEP 19 web seeds only for single-file torrents of the same length. Rejections are logged with a reason.
- Triggers: a `retrying` job whose `stop_cause` is not `network` (the original failed outright) switches at once and is requeued. While `running`: average speed under `fallback_min_speed` (default `10K` bytes/s; accepts `512`, `10K`, `1M`) over `max(fallback_after, 120)` seconds (default 300; aria2 reports progress once a minute), BT seeds below `fallback_min_seeds` (default 1) for that long, a magnet without metadata for that long, or `--now`. The job is stopped with SIGINT and requeued on aria2 with the original source plus mirrors (`--out` keeps the name) or `-T <same-infohash.torrent>` plus web seeds and trackers.
- Job objects and `ps` rows include `fallback`: `armed`, `active`, `exhausted` (re-verified after 30 minutes or when sources are added), `off`, or null. `config set fallback off` (or `ARIA_DL_FALLBACK=off` when unset) disables it. Details go to the job log; `fallback.log` in `ARIA_DL_HOME` holds ids and counts only.
- Privacy cleanup drops `mirrors`, `alt_sources`, `sha256`, `fallback`, and the copied alt files. Auto-resume restarts keep the active fallback sources.

## Privacy cleanup and BT ports

- `privacy_cleanup` (config key, or `ARIA_DL_PRIVACY_CLEANUP` when unset): `immediate` (default), a duration such as `30m`, `6h`, `1d` (a bare number is days), or `off`. After a job completes and the delay passes, `tick` deletes its log, job-dir files, `.aria2` / `.part` / `.ytdl` leftovers, aria2's `<infohash>.torrent`, and the stored source, name, trackers, headers, and RPC secret. Downloaded files stay. The record becomes a stub `{id, kind, state: "complete", output_paths, purged: true, purged_at}`, so `status --wait` still reports where the files are. Job objects carry `purged`.
- `aria-dl purge ID… | --all [--forget] [--dry-run] --json` returns `{purged, forgotten, skipped, dry_run}`. Only `complete` and `failed` jobs are eligible. Failed jobs and `--forget` delete the record entirely. A named id in any other state is listed in `skipped` and the exit code is 1.
- Tool output for active jobs is written through `aria-dl __logfilter`, which hides token, signature, key, and auth query values and Cookie or Authorization headers. `log` output is filtered again.
- BT listeners belong to the aria2c or rqbit process and close when it exits. aria2c uses `--seed-time=0` and has no UPnP. Because aria2 with RPC enabled does not exit by itself, `tick` calls `aria2.shutdown` over the localhost RPC once nothing is active or waiting, after saving the output paths. rqbit runs with `--exit-on-finish --disable-http-api --disable-upnp-port-forward --disable-dht-persistence`. `pause` and `remove` send SIGINT, then SIGKILL after 30 s, and sweep any aria2c or rqbit whose cwd is the job dir.

## State

`queued`, `running`, `waiting` (night window), `retrying`, `paused`, `complete`, `failed`.

Concurrency defaults: 2 media jobs (yt-dlp, gallery-dl, HLS), 3 aria2c/rqbit jobs (`ARIA_DL_MAX_MEDIA`, `ARIA_DL_MAX_ARIA`).

Tests: `python3 tests/test_agent_cli.py` and `aria-dl selftest`.
