#!/usr/bin/env python3
"""Compare media files on disk against items indexed in Jellyfin."""
import argparse
import os
import sys
from pathlib import Path

from jellyfin_client import JellyfinClient

DEFAULT_EXTS = {
    ".mkv", ".mp4", ".avi", ".mov", ".m4v", ".wmv", ".ts", ".webm", ".flv"
}


def parse_prefix_map(raw_map):
    """Parse 'LOCAL_PREFIX:JELLYFIN_PREFIX' strings into (local, remote) tuples."""
    mappings = []
    for entry in raw_map or []:
        if ":" not in entry:
            print(f"Error: --map-prefix must be LOCAL:REMOTE, got '{entry}'", file=sys.stderr)
            sys.exit(1)
        local, remote = entry.split(":", 1)
        mappings.append((local.rstrip("/"), remote.rstrip("/")))
    return mappings


def to_jellyfin_path(local_path_str, mappings):
    norm = os.path.normpath(local_path_str)
    for local_prefix, remote_prefix in mappings:
        if norm.startswith(local_prefix):
            return remote_prefix + norm[len(local_prefix):]
    return norm


def to_local_path(jf_path_str, mappings):
    norm = os.path.normpath(jf_path_str)
    for local_prefix, remote_prefix in mappings:
        if norm.startswith(remote_prefix):
            return local_prefix + norm[len(remote_prefix):]
    return norm


def is_under_any(path_str, roots):
    norm = os.path.normpath(path_str)
    for root in roots:
        if norm == root or norm.startswith(root + os.sep):
            return True
    return False


def scan_disk(paths, extensions):
    found = set()
    resolved_roots = []
    for root in paths:
        root_path = Path(root).expanduser().resolve()
        if not root_path.exists():
            print(f"Warning: Path does not exist: {root_path}", file=sys.stderr)
            continue
        resolved_roots.append(os.path.normpath(str(root_path)))
        for dirpath, _, filenames in os.walk(root_path):
            for name in filenames:
                if Path(name).suffix.lower() in extensions:
                    found.add(os.path.normpath(os.path.join(dirpath, name)))
    return found, resolved_roots


def main():
    parser = argparse.ArgumentParser(
        description="Find video files on disk missing from Jellyfin (or vice versa with --reverse)."
    )
    parser.add_argument("paths", nargs="+", help="One or more directories containing media files")
    parser.add_argument("--url", help="Jellyfin base URL (or set JELLYFIN_URL)")
    parser.add_argument("--api-key", help="Jellyfin API key (or set JELLYFIN_API_KEY)")
    parser.add_argument(
        "--types",
        default="Movie,Episode,Video",
        help="Jellyfin item types to query (default: Movie,Episode,Video)",
    )
    parser.add_argument(
        "--ext",
        help="Comma-separated extensions to scan (default: common video formats)",
    )
    parser.add_argument(
        "--map-prefix",
        action="append",
        metavar="LOCAL:REMOTE",
        help="Map a local mount prefix to Jellyfin's internal path (repeatable)",
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="List Jellyfin entries whose files are missing from the scanned disk paths",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Print summary counts to stderr",
    )
    args = parser.parse_args()

    extensions = (
        {e.strip().lower() if e.strip().startswith(".") else f".{e.strip().lower()}"
         for e in args.ext.split(",")}
        if args.ext
        else DEFAULT_EXTS
    )
    mappings = parse_prefix_map(args.map_prefix)

    client = JellyfinClient(url=args.url, api_key=args.api_key)
    items = client.get_items(item_types=args.types, fields="Path")

    jf_paths = {
        os.path.normpath(item["Path"])
        for item in items
        if item.get("Path")
    }

    disk_paths, resolved_roots = scan_disk(args.paths, extensions)

    if args.reverse:
        ghosts = []
        scoped_count = 0
        for jf_path in sorted(jf_paths, key=str.lower):
            local_equiv = to_local_path(jf_path, mappings)
            if not is_under_any(local_equiv, resolved_roots):
                continue
            scoped_count += 1
            if local_equiv not in disk_paths:
                ghosts.append(jf_path)

        for path in ghosts:
            print(path)

        if args.verbose:
            print(
                f"\nDisk files: {len(disk_paths)} | "
                f"Jellyfin paths in scope: {scoped_count} (total: {len(jf_paths)}) | "
                f"Missing on disk: {len(ghosts)}",
                file=sys.stderr,
            )
    else:
        missing = []
        for local_path in sorted(disk_paths, key=str.lower):
            mapped = to_jellyfin_path(local_path, mappings)
            if mapped not in jf_paths:
                missing.append(local_path)

        for path in missing:
            print(path)

        if args.verbose:
            print(
                f"\nDisk files: {len(disk_paths)} | "
                f"Jellyfin paths: {len(jf_paths)} | "
                f"Missing in Jellyfin: {len(missing)}",
                file=sys.stderr,
            )


if __name__ == "__main__":
    main()