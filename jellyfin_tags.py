#!/usr/bin/env python3
"""Export, search, and merge Jellyfin tags."""
import argparse
import sys

from jellyfin_client import JellyfinClient


def export_tags(args):
    client = JellyfinClient(url=args.url, api_key=args.api_key)
    items = client.get_items(item_types=args.types, fields="Tags")

    unique_tags = {
        tag
        for item in items
        for tag in (item.get("Tags") or [])
    }
    sorted_tags = sorted(unique_tags, key=str.lower)

    with open(args.output, "w", encoding="utf-8") as f:
        for tag in sorted_tags:
            f.write(f"{tag}\n")

    print(f"Exported {len(sorted_tags)} unique tags from {len(items)} items to {args.output}")


def find_by_tag(args):
    client = JellyfinClient(url=args.url, api_key=args.api_key)
    items = client.get_items(item_types=args.types, fields="Tags,Path")

    query = args.tag_part if args.case_sensitive else args.tag_part.lower()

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
    client = JellyfinClient(url=args.url, api_key=args.api_key)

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
    print(
        "Mode: REPLACE (old matched tags will be removed)"
        if args.remove_old
        else "Mode: ADD (old matched tags will be kept)"
    )
    if args.dry_run:
        print("DRY RUN enabled — no changes will be saved to Jellyfin.\n")

    items = client.get_items(item_types=args.types, fields="Tags")
    matched_items = [
        item for item in items
        if set(item.get("Tags") or []).intersection(match_tags)
    ]

    print(f"Found {len(matched_items)} matching item(s).\n")

    updated = 0
    for summary in matched_items:
        item_id = summary["Id"]
        name = summary.get("Name", item_id)

        item_dto = client.get_item_dto(item_id)
        current_tags = item_dto.get("Tags") or []
        new_tags_list = (
            [t for t in current_tags if t not in match_tags]
            if args.remove_old
            else list(current_tags)
        )

        if args.new_tag not in new_tags_list:
            new_tags_list.append(args.new_tag)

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
            client.update_item_dto(item_id, item_dto)
            print(f"Updated: {name}")

        updated += 1

    action = "Would update" if args.dry_run else "Updated"
    print(f"\nDone. {action} {updated} item(s).")


def main():
    parser = argparse.ArgumentParser(description="Export, search, and merge Jellyfin tags.")
    parser.add_argument("--url", help="Jellyfin base URL (or set JELLYFIN_URL)")
    parser.add_argument("--api-key", help="Jellyfin API key (or set JELLYFIN_API_KEY)")

    subparsers = parser.add_subparsers(dest="command", required=True)

    p_export = subparsers.add_parser(
        "export", help="List all unique tags and save to a text file."
    )
    p_export.add_argument("-o", "--output", default="tags.txt", help="Output file path (default: tags.txt)")
    p_export.add_argument("--types", default="Movie,Series", help="Comma-separated Jellyfin item types (default: Movie,Series)")
    p_export.set_defaults(func=export_tags)

    p_find = subparsers.add_parser(
        "find", help="Find full file paths for items with a tag matching a substring."
    )
    p_find.add_argument("tag_part", help="Partial tag text to match")
    p_find.add_argument("-v", "--show-tags", action="store_true", help="Print the matched tag(s) alongside each path")
    p_find.add_argument("--case-sensitive", action="store_true", help="Make the substring match case-sensitive")
    p_find.add_argument("--types", default="Movie,Series", help="Comma-separated Jellyfin item types (default: Movie,Series)")
    p_find.set_defaults(func=find_by_tag)

    p_apply = subparsers.add_parser(
        "apply", help="Apply a new tag to all items matching tags in an input file."
    )
    p_apply.add_argument("-i", "--input", required=True, help="Input file containing tags to match (one per line)")
    p_apply.add_argument("-t", "--new-tag", required=True, help="New canonical tag name to apply")
    p_apply.add_argument("--remove-old", action="store_true", help="Remove the matched source tags after adding the new tag")
    p_apply.add_argument("--lock", action="store_true", help="Lock the Tags field on updated items")
    p_apply.add_argument("--dry-run", action="store_true", help="Preview changes without modifying anything in Jellyfin")
    p_apply.add_argument("--types", default="Movie,Series", help="Comma-separated Jellyfin item types (default: Movie,Series)")
    p_apply.set_defaults(func=apply_tag)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()