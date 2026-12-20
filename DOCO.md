# media_utilities

A small suite of Python CLI utilities for managing and auditing a Jellyfin server via its REST API.

## Layout

```text
media_utilities/
├── jellyfin_client.py     # Shared API helper (config, auth headers, item queries/updates)
├── jellyfin_ping.py       # Verify env vars, server reachability, and auth
├── jellyfin_tags.py       # Export, search, and merge Jellyfin tags
├── jellyfin_missing.py    # Compare media files on disk against Jellyfin's index
├── requirements.txt       # Python dependencies (requests)
└── USAGE.md

```

## Setup

Create a repo-local virtual environment and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

```

*(If running from cron or without activating the venv, call `.venv/bin/python` directly.)*

## Configuration

All scripts read connection details from environment variables or CLI flags (`--url`, `--api-key`).

```bash
export JELLYFIN_URL="http://localhost:8096"
export JELLYFIN_API_KEY="your_admin_api_key"

```

* Generate an API key in Jellyfin under **Dashboard → API Keys**.
* If Jellyfin uses a base URL (e.g., `/jellyfin`), include it in `JELLYFIN_URL`.
* CLI flags override environment variables when both are set.

---

## Commands

### 1. `jellyfin_ping.py` — Verify Connection & Auth

Tests that `JELLYFIN_URL` and `JELLYFIN_API_KEY` are set, checks `/System/Info/Public`, and confirms admin authentication against `/Users`.

```bash
python3 jellyfin_ping.py

```

With explicit flags:

```bash
python3 jellyfin_ping.py --url "http://localhost:8096" --api-key "your_key"

```

Exits `0` on success and `1` on failure, so it can be chained in shell scripts:

```bash
python3 jellyfin_ping.py && python3 jellyfin_missing.py /srv/media/movies -v

```

---

### 2. `jellyfin_tags.py` — Export, Find, and Merge Tags

Supports three subcommands: `export`, `find`, and `apply`.

#### `export` — Dump all unique tags to a text file

```bash
python3 jellyfin_tags.py export -o all_tags.txt

```

* Defaults: `-o tags.txt`, `--types Movie,Series`.
* Edit the output file to keep only the tags you want to group together; blank lines and `#` comments are ignored by `apply`.

#### `find` — List file paths for items matching a partial tag

Case-insensitive substring search across item tags:

```bash
# Paths only (pipe-friendly)
python3 jellyfin_tags.py find sci

# Include matched tags next to each path
python3 jellyfin_tags.py find sci -v

# Case-sensitive match, including episodes and videos
python3 jellyfin_tags.py find Sci-Fi --case-sensitive --types "Movie,Series,Episode,Video"

```

#### `apply` — Apply a canonical tag to items matching tags in a file

Always preview with `--dry-run` first:

```bash
python3 jellyfin_tags.py apply -i scifi_group.txt -t "Sci-Fi" --remove-old --dry-run

```

Apply changes for real and lock the `Tags` field so future metadata refreshes don't overwrite them:

```bash
python3 jellyfin_tags.py apply -i scifi_group.txt -t "Sci-Fi" --remove-old --lock

```

* Omit `--remove-old` to keep the original source tags alongside the new tag.
* Omit `--lock` if you don't want to lock the `Tags` metadata field.
* Use `--types` to override the default `Movie,Series`.

---

### 3. `jellyfin_missing.py` — Find Files Missing from Jellyfin

Walks one or more local directories for video files and compares them against every `Path` indexed in Jellyfin via the API.

```bash
# Basic scan
python3 jellyfin_missing.py /srv/media/movies /srv/media/tv -v

# Save results to a file
python3 jellyfin_missing.py /srv/media/movies /srv/media/tv > missing_files.txt

```

If Jellyfin runs in Docker or sees a different mount prefix than the host running the script, use `--map-prefix LOCAL:REMOTE` (repeatable):

```bash
python3 jellyfin_missing.py /srv/media/movies --map-prefix /srv/media:/media -v

```

Filter by item types or custom file extensions:

```bash
python3 jellyfin_missing.py /srv/media/movies --types "Movie,Video" --ext mkv,mp4,avi -v

```

* Outputs one full path per line to `stdout`; warnings and `-v` summary counts go to `stderr`.


