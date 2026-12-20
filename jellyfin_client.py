#!/usr/bin/env python3
"""Shared Jellyfin API helper module."""
import os
import sys
import requests


class JellyfinClient:
    def __init__(self, url=None, api_key=None, timeout=60):
        self.url = (url or os.getenv("JELLYFIN_URL", "")).strip().rstrip("/")
        self.api_key = (api_key or os.getenv("JELLYFIN_API_KEY", "")).strip()
        self.timeout = timeout

        if not self.url or not self.api_key:
            print(
                "Error: Set JELLYFIN_URL and JELLYFIN_API_KEY "
                "(or pass --url and --api-key).",
                file=sys.stderr,
            )
            sys.exit(1)

        self.headers = {
            "Authorization": f'MediaBrowser Token="{self.api_key}"',
            "X-Emby-Token": self.api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        self._admin_user_id = None

    @property
    def admin_user_id(self):
        if self._admin_user_id:
            return self._admin_user_id
        resp = requests.get(f"{self.url}/Users", headers=self.headers, timeout=30)
        resp.raise_for_status()
        users = resp.json()
        for user in users:
            if user.get("Policy", {}).get("IsAdministrator"):
                self._admin_user_id = user["Id"]
                return self._admin_user_id
        if users:
            self._admin_user_id = users[0]["Id"]
            return self._admin_user_id
        raise RuntimeError("No users found in Jellyfin.")

    def get_items(self, item_types="Movie,Series", fields="Tags,Path"):
        params = {
            "Recursive": "true",
            "Fields": fields,
            "IncludeItemTypes": item_types,
        }
        resp = requests.get(
            f"{self.url}/Users/{self.admin_user_id}/Items",
            headers=self.headers,
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json().get("Items", [])

    def get_item_dto(self, item_id):
        resp = requests.get(
            f"{self.url}/Users/{self.admin_user_id}/Items/{item_id}",
            headers=self.headers,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def update_item_dto(self, item_id, dto):
        resp = requests.post(
            f"{self.url}/Items/{item_id}",
            headers=self.headers,
            json=dto,
            timeout=30,
        )
        resp.raise_for_status()
        return resp