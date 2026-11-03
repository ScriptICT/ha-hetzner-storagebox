"""Minimal client for the Hetzner Storage Box API (api.hetzner.com)."""

from __future__ import annotations

from typing import Any

import aiohttp

from .const import API_BASE_URL


class HetznerApiError(Exception):
    """Generic API failure (network, 5xx, unexpected response)."""


class HetznerAuthError(HetznerApiError):
    """Token missing, invalid or lacking permissions."""


class HetznerStorageBoxApi:
    """Talks to GET /v1/storage_boxes."""

    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self._token = token

    async def list_storage_boxes(self) -> list[dict[str, Any]]:
        """Return all storage boxes in the project, following pagination."""
        boxes: list[dict[str, Any]] = []
        page: int | None = 1
        while page:
            data = await self._get("/storage_boxes", {"page": page, "per_page": 50})
            boxes.extend(data.get("storage_boxes") or [])
            page = ((data.get("meta") or {}).get("pagination") or {}).get("next_page")
        return boxes

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            async with self._session.get(
                f"{API_BASE_URL}{path}",
                params=params,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (401, 403):
                    raise HetznerAuthError(f"HTTP {resp.status}")
                if resp.status >= 400:
                    body = await resp.text()
                    raise HetznerApiError(f"HTTP {resp.status}: {body[:200]}")
                return await resp.json()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise HetznerApiError(str(err)) from err
