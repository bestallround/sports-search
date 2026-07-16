"""Minimal API-Football (api-sports.io) HTTP client.

Quota-conscious: every GET counts toward the free-tier daily limit.
Response headers usually include remaining request counts — print them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from sports_search.config import settings


@dataclass
class ApiFootballResponse:
    body: dict[str, Any]
    remaining: str | None
    limit: str | None


class ApiFootballClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.api_key = api_key or settings.api_football_key
        self.base_url = (base_url or settings.api_football_base_url).rstrip("/")
        self.timeout = timeout
        self.calls_made = 0
        if not self.api_key:
            raise ValueError(
                "API_FOOTBALL_KEY is not set. Add it to .env (never commit the key)."
            )

    def _headers(self) -> dict[str, str]:
        return {
            "x-apisports-key": self.api_key,
            "Accept": "application/json",
        }

    def get(self, path: str, params: dict[str, Any] | None = None) -> ApiFootballResponse:
        url = f"{self.base_url}/{path.lstrip('/')}"
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(url, headers=self._headers(), params=params or {})
            response.raise_for_status()
            self.calls_made += 1
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError("API-Football returned non-object JSON")
            errors = body.get("errors")
            if errors:
                # empty list/dict is fine; non-empty means a logical API error
                if isinstance(errors, dict) and errors:
                    raise RuntimeError(f"API-Football errors: {errors}")
                if isinstance(errors, list) and errors:
                    raise RuntimeError(f"API-Football errors: {errors}")
            return ApiFootballResponse(
                body=body,
                remaining=response.headers.get("x-ratelimit-requests-remaining")
                or response.headers.get("x-ratelimit-remaining"),
                limit=response.headers.get("x-ratelimit-requests-limit")
                or response.headers.get("x-ratelimit-limit"),
            )

    def status(self) -> ApiFootballResponse:
        return self.get("status")

    def fixtures_live(self, live: str = "all") -> ApiFootballResponse:
        return self.get("fixtures", {"live": live})

    def fixtures_by_team(
        self,
        team_id: int,
        *,
        season: int,
        next_n: int | None = None,
    ) -> ApiFootballResponse:
        """Fetch fixtures for a team in one season.

        Free tier typically cannot use ``last``; prefer ``season`` (often
        capped to older seasons like 2022–2024) and truncate locally.
        """
        params: dict[str, Any] = {"team": team_id, "season": season}
        if next_n is not None:
            params["next"] = next_n
        return self.get("fixtures", params)

    def fixture_by_id(self, fixture_id: int) -> ApiFootballResponse:
        return self.get("fixtures", {"id": fixture_id})
