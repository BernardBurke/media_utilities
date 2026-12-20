#!/usr/bin/env python3
"""Quick smoke test for Jellyfin environment variables, auth, and connectivity."""
import argparse
import sys
import requests

from jellyfin_client import JellyfinClient


def main():
    parser = argparse.ArgumentParser(
        description="Verify Jellyfin URL, API key, and server connectivity."
    )
    parser.add_argument("--url", help="Jellyfin base URL (or set JELLYFIN_URL)")
    parser.add_argument("--api-key", help="Jellyfin API key (or set JELLYFIN_API_KEY)")
    args = parser.parse_args()

    client = JellyfinClient(url=args.url, api_key=args.api_key)
    print(f"URL: {client.url}")

    try:
        info_resp = requests.get(
            f"{client.url}/System/Info/Public",
            headers=client.headers,
            timeout=10,
        )
        info_resp.raise_for_status()
        info = info_resp.json()
        print(
            f"Server: {info.get('ServerName', 'unknown')} "
            f"(Jellyfin {info.get('Version', 'unknown')})"
        )

        user_id = client.admin_user_id
        print(f"Auth OK — admin user ID: {user_id}")
    except requests.RequestException as exc:
        print(f"Connection/Auth failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()