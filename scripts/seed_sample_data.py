"""Seed sample sports documents for local prototyping."""

import asyncio

from sqlalchemy import select

from sports_search.db.models import Document
from sports_search.db.session import async_session, init_db

SAMPLE_DOCUMENTS = [
    {
        "title": "손흥민",
        "body": (
            "손흥민은 대한민국의 축구 선수이다. 프리미어리그 토트넘 홋스퍼 FC에서 "
            "공격수로 활약하고 있다. 대한민국 대표팀의 주장을 맡고 있으며, "
            "아시아 선수로는 프리미어리그 최다 득점 기록을 보유하고 있다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/손흥민",
        "doc_type": "player",
    },
    {
        "title": "토트넘 홋스퍼 FC",
        "body": (
            "토트넘 홋스퍼 FC는 잉글랜드 런던을 연고로 하는 프로 축구 클럽이다. "
            "프리미어리그에 소속되어 있으며 홈 구장은 토트넘 홋스퍼 스타디움이다. "
            "손흥민, 이강인 등 다수의 스타 선수가 소속되어 있다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/토트넘_홋스퍼_FC",
        "doc_type": "team",
    },
    {
        "title": "프리미어리그",
        "body": (
            "프리미어리그는 잉글랜드 축구 리그 시스템의 최상위 리그이다. "
            "맨체스터 시티, 리버풀, 아스널, 토트넘 홋스퍼 등이 참가한다. "
            "세계에서 가장 많은 팬과 높은 상금을 자랑하는 축구 리그 중 하나이다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/프리미어리그",
        "doc_type": "league",
    },
    {
        "title": "이강인",
        "body": (
            "이강인은 대한민국의 축구 선수이다. 스페인 프로축구 1부 리그 "
            "파리 생제르맹 FC에서 활약하고 있다. 세계 청소년 축구 선수권 대회 "
            "골든볼 수상 경력이 있다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/이강인",
        "doc_type": "player",
    },
]


async def main() -> None:
    await init_db()
    async with async_session() as session:
        existing = await session.scalar(select(Document.id).limit(1))
        if existing:
            print("Sample data already exists, skipping.")
            return

        for item in SAMPLE_DOCUMENTS:
            session.add(Document(**item))
        await session.commit()
        print(f"Inserted {len(SAMPLE_DOCUMENTS)} sample documents.")


if __name__ == "__main__":
    asyncio.run(main())
