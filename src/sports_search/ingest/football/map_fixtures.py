"""Map API-Football fixture payloads into our match upsert dicts."""

from __future__ import annotations

from typing import Any

# Extra Korean aliases for common EPL teams so wiki entities resolve when present.
TEAM_ALIAS_HINTS: dict[int, list[str]] = {
    33: ["맨체스터 유나이티드", "맨유", "Manchester United"],
    34: ["뉴캐슬", "Newcastle United"],
    40: ["리버풀", "Liverpool"],
    42: ["아스널", "Arsenal", "아스널 FC"],
    47: ["토트넘", "토트넘 홋스퍼", "토트넘 홋스퍼 FC", "Tottenham", "Tottenham Hotspur"],
    49: ["첼시", "Chelsea"],
    50: ["맨체스터 시티", "맨시티", "맨체스터 시티 FC", "Manchester City"],
    66: ["애스턴 빌라", "Aston Villa"],
}

LEAGUE_ALIAS_HINTS: dict[int, list[str]] = {
    39: ["프리미어리그", "Premier League", "EPL"],
    140: ["라리가", "La Liga"],
    135: ["세리에 A", "Serie A"],
    78: ["분데스리가", "Bundesliga"],
    61: ["리그 1", "Ligue 1"],
    2: ["UEFA 챔피언스리그", "Champions League", "UCL"],
}

# API-Football short status → our match.status
LIVE_STATUSES = frozenset({"1H", "2H", "ET", "BT", "P", "LIVE", "HT", "INT", "BREAK"})
FINISHED_STATUSES = frozenset({"FT", "AET", "PEN"})
SCHEDULED_STATUSES = frozenset({"NS", "TBD", "PST", "SUSP"})
CANCELLED_STATUSES = frozenset({"CANC", "ABD", "AWD", "WO"})


def map_status(short: str | None) -> str:
    code = (short or "").upper()
    if code in LIVE_STATUSES:
        return "live"
    if code in FINISHED_STATUSES:
        return "finished"
    if code in CANCELLED_STATUSES:
        return "cancelled"
    if code in SCHEDULED_STATUSES:
        return "scheduled"
    # Fallback: treat unknown in-play-ish as live only if elapsed exists later
    return "scheduled"


def _team_aliases(team_id: int | None, name: str) -> list[str]:
    aliases = [name]
    if team_id is not None and team_id in TEAM_ALIAS_HINTS:
        aliases.extend(TEAM_ALIAS_HINTS[team_id])
    return aliases


def _league_aliases(league_id: int | None, name: str) -> list[str]:
    aliases = [name]
    if league_id is not None and league_id in LEAGUE_ALIAS_HINTS:
        aliases.extend(LEAGUE_ALIAS_HINTS[league_id])
    return aliases


def fixture_to_match_row(item: dict[str, Any]) -> dict[str, Any] | None:
    fixture = item.get("fixture") or {}
    teams = item.get("teams") or {}
    goals = item.get("goals") or {}
    league = item.get("league") or {}
    score = item.get("score") or {}

    fixture_id = fixture.get("id")
    home = teams.get("home") or {}
    away = teams.get("away") or {}
    home_name = home.get("name")
    away_name = away.get("name")
    if fixture_id is None or not home_name or not away_name:
        return None

    status_short = (fixture.get("status") or {}).get("short")
    elapsed = (fixture.get("status") or {}).get("elapsed")
    status = map_status(status_short if isinstance(status_short, str) else None)

    home_id = home.get("id") if isinstance(home.get("id"), int) else None
    away_id = away.get("id") if isinstance(away.get("id"), int) else None
    league_id = league.get("id") if isinstance(league.get("id"), int) else None
    league_name = league.get("name") if isinstance(league.get("name"), str) else None

    fields: dict[str, Any] = {
        "provider": "api-football",
        "fixture_id": fixture_id,
        "status_short": status_short,
        "round": league.get("round"),
        "league_id": league_id,
        "season": league.get("season"),
        "home_team_id": home_id,
        "away_team_id": away_id,
        "venue": (fixture.get("venue") or {}).get("name"),
        "score": score,
    }

    row: dict[str, Any] = {
        "external_id": f"api-football:{fixture_id}",
        "home_team": str(home_name).strip(),
        "away_team": str(away_name).strip(),
        "home_aliases": _team_aliases(home_id, str(home_name)),
        "away_aliases": _team_aliases(away_id, str(away_name)),
        "status": status,
        "minute": elapsed if isinstance(elapsed, int) else None,
        "home_score": goals.get("home") if isinstance(goals.get("home"), int) else None,
        "away_score": goals.get("away") if isinstance(goals.get("away"), int) else None,
        "kickoff_at": fixture.get("date"),
        "fields": fields,
        "home_fields": {
            "doc_type": "team",
            "provider": "api-football",
            "api_football_team_id": home_id,
        },
        "away_fields": {
            "doc_type": "team",
            "provider": "api-football",
            "api_football_team_id": away_id,
        },
    }

    if league_name:
        row["competition"] = league_name.strip()
        row["competition_aliases"] = _league_aliases(league_id, league_name.strip())
        row["competition_fields"] = {
            "doc_type": "league",
            "provider": "api-football",
            "api_football_league_id": league_id,
        }

    return row


def fixtures_response_to_rows(body: dict[str, Any]) -> list[dict[str, Any]]:
    response = body.get("response") or []
    if not isinstance(response, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in response:
        if not isinstance(item, dict):
            continue
        row = fixture_to_match_row(item)
        if row:
            rows.append(row)
    return rows
