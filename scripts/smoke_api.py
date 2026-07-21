"""Verify the demo API response semantics using only the Python standard library."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class SearchExpectation:
    query: str
    card_type: str | None
    match_status: str | None = None


EXPECTATIONS = (
    SearchExpectation("손흥민", "player_card"),
    SearchExpectation("토트넘 지금 스코어", "match_card", "live"),
    SearchExpectation("토트넘 최근 경기", "match_card", "finished"),
    SearchExpectation("asdfqwerzxcv", None),
)


def _request_json(
    url: str,
    *,
    payload: dict[str, Any] | None = None,
    timeout: float,
) -> dict[str, Any]:
    data = None
    headers: dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urlopen(request, timeout=timeout) as response:
        body = json.load(response)
    if not isinstance(body, dict):
        raise AssertionError(f"{url} returned a non-object JSON response")
    return body


def run(base_url: str, *, timeout: float) -> None:
    health = _request_json(f"{base_url}/health", timeout=timeout)
    assert health.get("status") == "ok", health
    assert health.get("database") == "ok", health
    print("[PASS] health: application=ok database=ok")

    for case in EXPECTATIONS:
        response = _request_json(
            f"{base_url}/search",
            payload={"query": case.query},
            timeout=timeout,
        )
        cards = response.get("cards")
        if not isinstance(cards, list):
            raise AssertionError(f"{case.query!r}: cards is not a list")

        top_card = cards[0] if cards else None
        actual_type = top_card.get("type") if isinstance(top_card, dict) else None
        if actual_type != case.card_type:
            raise AssertionError(
                f"{case.query!r}: expected top card {case.card_type!r}, "
                f"got {actual_type!r}"
            )

        if case.match_status is not None:
            fields = top_card.get("fields") if isinstance(top_card, dict) else None
            actual_status = fields.get("status") if isinstance(fields, dict) else None
            if actual_status != case.match_status:
                raise AssertionError(
                    f"{case.query!r}: expected match status "
                    f"{case.match_status!r}, got {actual_status!r}"
                )

        print(
            f"[PASS] query={case.query!r} "
            f"top_card={actual_type or 'none'}"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke-test the Sports Search API")
    parser.add_argument("base_url", help="API base URL, e.g. http://localhost:8000")
    parser.add_argument("--timeout", type=float, default=10.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run(args.base_url.rstrip("/"), timeout=args.timeout)
    except (AssertionError, HTTPError, URLError, TimeoutError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print("Smoke tests passed.")


if __name__ == "__main__":
    main()
