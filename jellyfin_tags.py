#!/usr/bin/env python3
import argparse
import os
import sys
import requests


def get_config(args):
    url = (args.url or os.getenv("JELLYFIN_URL", "")).strip().rstrip("/")
    api_key = (args.api_key or os.getenv("JELLYFIN_API_KEY", "")).strip()
    if not url or not api_key:
        print(
            "Error: Set JELLYFIN_URL and JELLYFIN_API_KEY (or pass --url and --api-key).",
            file=sys.stderr,
        )
        sys.exit(1)
    headers = {
        "Authorization": f'MediaBrowser Token="{api_key}"',
        "X-Emby-Token": api_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    return url, headers


def get_admin_user_id(url, headers):
    resp = requests.get(f"{url}/Users", headers=headers, timeout=30)
    resp.raise_for_status()
    users = resp.json()
    for user in users:
        if user.get("Policy", {}).get("IsAdministrator"):
            return user["Id"]
    if users:
        return users[0]["Id"]
    raise RuntimeError("No users found in Jellyfin.")


def export_tags(args):
    url, headers = get_config(args)
    user_id = get_admin_user_id(url, headers)

    params = {
        "Recursive": "true",
        "Fields": "Tags",
        "IncludeItemTypes": args.types,
    }
    resp = requests.get(
        f"{url}/Users/{user_id}/Items", headers=headers, params=params, timeout=60
    )
    resp.raise_for_status()
    items = resp.json().get("Items", [])

    unique_tags = set()
    for item in items:
        for tag in item.get("Tags") or []:
            unique_tags.add(tag)

    sorted_tags = sorted(unique_tags, key=str.lower)

    with open(args.output, "w", encoding="utf-8") as f:
        for tag in sorted_tags:
            f.write(f"{tag}\n")

    print(f"Exported {len(sorted_tags)} unique tags from {len(items)} items to {args.output}")


def find_by_tag(args):
    url, headers = get_config(args)
    user_id = get_admin_user_id(url, headers)

    query = args.tag_part if args.case_sensitive else args.tag_part.lower()

    params = {
        "Recursive": "true",
        "Fields": "Tags,Path",
        "IncludeItemTypes": args.types,
    }
    resp = requests.get(
        f"{url}/Users/{user_id}/Items", headers=headers, params=params, timeout=60
    )
    resp.raise_for_status()
    items = resp.json().get("Items", [])

    matches = []
    for item in items:
        tags = item.get("Tags") or []
        matched_tags = [
            t for t in tags
            if query in (t if args.case_sensitive else t.lower())
        ]
        if matched_tags:
            path = item.get("Path") or f"<no path> ({item.get('Name', item['Id'])})"
            matches.append((path, matched_tags))

    matches.sort(key=lambda pair: pair[0].lower())

    for path, matched_tags in matches:
        if args.show_tags:
            print(f"{path}\t[{', '.join(matched_tags)}]")
        else:
            print(path)

    if not matches:
        print(f"No items found with a tag containing '{args.tag_part}'.", file=sys.stderr)
    elif args.show_tags:
        print(f"\nFound {len(matches)} matching item(s).", file=sys.stderr)


def apply_tag(args):
    url, headers = get_config(args)
    user_id = get_admin_user_id(url, headers)

    # Read target tags to match (ignore blank lines and # comments)
    with open(args.input, "r", encoding="utf-8") as f:
        match_tags = {
            line.strip()
            for line in f
            if line.strip() and not line.strip().startswith("#")
        }

    if not match_tags:
        print(f"No tags found in {args.input}. Nothing to do.")
        return

    print(f"Loaded {len(match_tags)} source tag(s) from {args.input}")
    print(f"New tag to apply: '{args.new_tag}'")
    if args.remove_old:
        print("Mode: REPLACE (old matched tags will be removed)")
    else:
        print("Mode: ADD (old matched tags will be kept)")
    if args.dry_run:
        print("DRY RUN enabled — no changes will be saved to Jellyfin.\n")

    params = {
        "Recursive": "true",
        "Fields": "Tags",
        "IncludeItemTypes": args.types,
    }
    resp = requests.get(
        f"{url}/Users/{user_id}/Items", headers=headers, params=params, timeout=60
    )
    resp.raise_for_status()
    items = resp.json().get("Items", [])

    matched_items = []
    for item in items:
        item_tags = set(item.get("Tags") or [])
        if item_tags.intersection(match_tags):
            matched_items.append(item)

    print(f"Found {len(matched_items)} matching item(s).\n")

    updated = 0
    for summary in matched_items:
        item_id = summary["Id"]
        name = summary.get("Name", item_id)

        # Fetch full item DTO before POSTing back (required by Jellyfin's update endpoint)
        detail_resp = requests.get(
            f"{url}/Users/{user_id}/Items/{item_id}", headers=headers, timeout=30
        )
        detail_resp.raise_for_status()
        item_dto = detail_resp.json()

        current_tags = item_dto.get("Tags") or []
        new_tags_list = list(current_tags)

        if args.remove_old:
            new_tags_list = [t for t in new_tags_list if t not in match_tags]

        if args.new_tag not in new_tags_list:
            new_tags_list.append(args.new_tag)

        # Skip if nothing actually changed
        if set(new_tags_list) == set(current_tags) and not args.lock:
            continue

        item_dto["Tags"] = sorted(new_tags_list, key=str.lower)

        if args.lock:
            locked = set(item_dto.get("LockedFields") or [])
            locked.add("Tags")
            item_dto["LockedFields"] = list(locked)

        if args.dry_run:
            removed = [t for t in current_tags if t not in item_dto["Tags"]]
            print(f"[DRY RUN] {name}")
            if removed:
                print(f"  - Remove: {removed}")
            if args.new_tag not in current_tags:
                print(f"  + Add:    ['{args.new_tag}']")
        else:
            post_resp = requests.post(
                f"{url}/Items/{item_id}",
                headers=headers,
                json=item_dto,
                timeout=30,
            )
            post_resp.raise_for_status()
            print(f"Updated: {name}")

        updated += 1

    action = "Would update" if args.dry_run else "Updated"
    print(f"\nDone. {action} {updated} item(s).")


def main():
    parser = argparse.ArgumentParser(description="Export, search, and merge Jellyfin tags.")
    parser.add_argument("--url", help="Jellyfin base URL (or set JELLYFIN_URL)")
    parser.add_argument("--api-key", help="Jellyfin API key (or set JELLYFIN_API_KEY)")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Export subcommand
    p_export = subparsers.add_parser(
        "export", help="List all unique tags and save to a text file."
    )
    p_export.add_argument(
        "-o", "--output", default="tags.txt", help="Output file path (default: tags.txt)"
    )
    p_export.add_argument(
        "--types",
        default="Movie,Series",
        help="Comma-separated Jellyfin item types (default: Movie,Series)",
    )
    p_export.set_defaults(func=export_tags)

    # Find subcommand
    p_find = subparsers.add_parser(
        "find", help="Find full file paths for items with a tag matching a substring."
    )
    p_find.add_argument("tag_part", help="Partial tag text to match")
    p_find.add_argument(
        "-v",
        "--show-tags",
        action="store_true",
        help="Print the matched tag(s) alongside each path",
    )
    p_find.add_argument(
        "--case-sensitive",
        action="store_true",
        help="Make the substring match case-sensitive",
    )
    p_find.add_argument(
        "--types",
        default="Movie,Series",
        help="Comma-separated Jellyfin item types (default: Movie,Series)",
    )
    p_find.set_defaults(func=find_by_tag)

    # Apply subcommand
    p_apply = subparsers.add_parser(
        "apply", help="Apply a new tag to all items matching tags in an input file."
    )
    p_apply.add_argument(
        "-i", "--input", required=True, help="Input file containing tags to match (one per line)"
    )
    p_apply.add_argument("-t", "--new-tag", required=True, help="New canonical tag name to apply")
    p_apply.add_argument(
        "--remove-old",
        action="store_true",
        help="Remove the matched source tags after adding the new tag",
    )
    p_apply.add_argument(
        "--lock",
        action="store_true",
        help="Lock the Tags field on updated items so future metadata refreshes won't overwrite them",
    )
    p_apply.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying anything in Jellyfin",
    )
    p_apply.add_argument(
        "--types",
        default="Movie,Series",
        help="Comma-separated Jellyfin item types (default: Movie,Series)",
    )
    p_apply.set_defaults(func=apply_tag)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()