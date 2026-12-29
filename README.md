# Source Ledger

A tiny, offline research-provenance notebook. Record manually collected source URLs, when you observed them, your notes, and optionally the SHA-256 digest of an existing local copy. Later compare that copy with the recorded bytes, or export a concise Markdown/JSON report.

Designed for responsible research, source verification and personal archival workflows. It makes **no web requests**, downloads nothing, and never scrapes, identifies or monitors people.

## Quick start

**Requirements:** Python 3.11+ on Linux or another POSIX system with Unix permissions and advisory file locking; no third-party packages. Clone/download the repository and run `./source-ledger --help` (or `python3 source-ledger --help`).

Create a private user-owned directory and initialize an empty ledger explicitly:

```sh
mkdir -p -m 700 "$HOME/.local/state/source-ledger"
LEDGER="$HOME/.local/state/source-ledger/evidence.json"
./source-ledger --ledger "$LEDGER" init
```

Record an observation manually (example domain; replace it with a URL you have actually consulted):

```sh
./source-ledger --ledger "$LEDGER" record \
  --url 'https://example.org/report' \
  --observed-at '2026-12-20T14:05:00+02:00' \
  --note 'Compare the publication claim with the primary source.' \
  --file ./saved-report.pdf
```

The `--file` option hashes an existing regular file in bounded memory and never modifies it. Omitting it creates a source note with no file-integrity claim. `recorded_at` comes from the local clock; `observed_at` is your explicit assertion, normalized to UTC (defaults to the recording time if omitted). Times require a timezone. Use `--note-stdin` instead of `--note` to read a note through standard input (e.g. `< note.txt`) rather than exposing it directly in command history. The URL itself is still a command argument.

Check all recorded file hashes:

```sh
./source-ledger --ledger "$LEDGER" verify
```

The JSON report lists each record as `match`, `mismatch`, `missing_or_unreadable`, or `no_file_hash`. A matching file verifies only the recorded local bytes. If a file has moved, check a specific alternate copy without rewriting its recorded path:

```sh
./source-ledger --ledger "$LEDGER" verify --id 1 --file ./copies/saved-report.pdf
```

Exit status is **0** if at least one file hash was checked and all checked copies matched, **1** if any file failed to match or no hash was available to check, or **2** for an invalid command/ledger. URL-only records are listed separately, not verified by this tool. The report exposes counts so a successful file check cannot be mistaken for validation of every URL. Other commands exit 0 on success or 2 on error.

## Export

```sh
umask 077
./source-ledger --ledger "$LEDGER" export --format markdown > evidence-report.md
./source-ledger --ledger "$LEDGER" export --format json --id 1
```

Reports omit local absolute file paths by default. Use `--include-paths` only for a private export where you need them. Reports still include URLs and notes and can contain sensitive details. Review every field before sharing. Markdown embeds literal records in fenced JSON rather than generating executable HTML or active links from untrusted text. No web or cloud service is involved.

## Storage and privacy

* The ledger uses a versioned JSON schema, sequential entry IDs and an owner-only file (mode 0600); its directory must be owned by the current user and private. Explicit initialization will not overwrite an existing ledger.
* Records are appended through the CLI. A same-directory lock serializes concurrent writers, and each write is flushed and atomically replaces the previous file. Keep the companion `.lock` file in place while any processes use the ledger. Do not use a filesystem that lacks reliable Unix file permissions, atomic rename, or advisory locking.
* The tool stores the resolved path of optionally selected files, byte count and SHA-256, not file contents. This permits later checks. URLs, timestamps and notes are readable plaintext to the account owner: file permissions are **not encryption**. Back up the ledger in a trusted place. Keep it off public repositories and shared storage.
* It checks selected files for ordinary changes during hashing, but it is not resistant to a malicious local administrator or a tampered storage device. There is no automatic import of browser history, file discovery, network scanning or telemetry.
* Use clean URLs. Embedded username/password credentials are rejected, but query parameters or fragments can still include access tokens or sensitive data. Remove those when appropriate and avoid unnecessary personal details.

## What a hash does not prove

A matching hash helps detect changed local bytes; it **does not establish truth, authorship, publication time, authenticity, or chain of custody**. A false document can still match its hash. URL entries are user-provided records, not confirmation that a site exists or said what you observed. Local timestamps are not trusted third-party timestamps, and the editable ledger itself is not cryptographically signed or tamper-evident. Corroborate conclusions with independent primary sources and handle legal evidence with appropriate procedures.

## Tests and license

```sh
python3 -m unittest discover -s tests -v
```

The tests exercise the actual CLI using synthetic observations under reserved example domains and temporary local files. They cover integrity checks, timestamps, report safety, permissions, refusal of malformed records and concurrent appends. CI uses supported Python 3.11 and 3.12 on Ubuntu 24.04.

MIT licensed; see [LICENSE](LICENSE). This project was created with AI assistance; tests and limitations are disclosed rather than claims of human authorship.
