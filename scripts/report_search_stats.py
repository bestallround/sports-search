"""Report Phase G search analytics: volume, no-result rate, latency."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, select

from sports_search.db.models import SearchLog
from sports_search.db.session import async_session, init_db


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report search_logs stats")
    parser.add_argument(
        "--hours",
        type=int,
        default=24,
        help="Lookback window in hours (default: 24)",
    )
    parser.add_argument(
        "--limit-samples",
        type=int,
        default=10,
        help="How many recent no-result queries to show (default: 10)",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    since = datetime.now(timezone.utc) - timedelta(hours=args.hours)

    await init_db()
    async with async_session() as session:
        totals = await session.execute(
            select(
                func.count(SearchLog.id),
                func.coalesce(func.sum(case((SearchLog.no_result.is_(True), 1), else_=0)), 0),
                func.coalesce(func.avg(SearchLog.took_ms), 0),
                func.coalesce(func.max(SearchLog.took_ms), 0),
            ).where(SearchLog.created_at >= since)
        )
        total, no_result_count, avg_ms, max_ms = totals.one()
        total = int(total or 0)
        no_result_count = int(no_result_count or 0)
        rate = (no_result_count / total * 100.0) if total else 0.0

        print(f"window_hours={args.hours}")
        print(f"since={since.isoformat()}")
        print(f"total_searches={total}")
        print(f"no_result_count={no_result_count}")
        print(f"no_result_rate={rate:.2f}%")
        print(f"avg_took_ms={float(avg_ms):.1f}")
        print(f"max_took_ms={int(max_ms)}")

        by_intent = (
            await session.execute(
                select(
                    SearchLog.intent,
                    func.count(SearchLog.id),
                    func.coalesce(
                        func.sum(case((SearchLog.no_result.is_(True), 1), else_=0)), 0
                    ),
                )
                .where(SearchLog.created_at >= since)
                .group_by(SearchLog.intent)
                .order_by(func.count(SearchLog.id).desc())
            )
        ).all()

        if by_intent:
            print("by_intent:")
            for intent, count, nr in by_intent:
                print(f"  {intent or 'null'}: total={int(count)} no_result={int(nr)}")

        samples = (
            await session.scalars(
                select(SearchLog)
                .where(SearchLog.created_at >= since, SearchLog.no_result.is_(True))
                .order_by(SearchLog.created_at.desc())
                .limit(args.limit_samples)
            )
        ).all()

        if samples:
            print("recent_no_result_queries:")
            for row in samples:
                print(
                    f"  [{row.created_at.isoformat()}] intent={row.intent} "
                    f"route={row.route} query={row.query!r}"
                )
        elif total == 0:
            print("No search_logs in window. Hit POST /search a few times first.")


if __name__ == "__main__":
    asyncio.run(main())
