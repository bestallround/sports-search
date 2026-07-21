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
    {
        "title": "김민재",
        "body": (
            "김민재는 대한민국의 축구 선수이다. 수비수로 바이에른 뮌헨 FC에서 "
            "활약하고 있으며 대한민국 축구 국가대표팀에 소속되어 있다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/김민재_(축구_선수)",
        "doc_type": "player",
    },
    {
        "title": "리오넬 메시",
        "body": (
            "리오넬 메시는 아르헨티나의 축구 선수이다. 공격수로 인터 마이애미 CF에서 "
            "활약하고 있으며 아르헨티나 대표팀 선수이다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/리오넬_메시",
        "doc_type": "player",
    },
    {
        "title": "바이에른 뮌헨 FC",
        "body": (
            "바이에른 뮌헨 FC는 독일 뮌헨을 연고로 하는 프로 축구 클럽이다. "
            "분데스리가에 참가한다."
        ),
        "source_url": "https://ko.wikipedia.org/wiki/FC_바이에른_뮌헨",
        "doc_type": "team",
    },
    {
        "title": "KBO 리그",
        "body": "KBO 리그는 대한민국의 프로 야구 리그이다.",
        "source_url": "https://ko.wikipedia.org/wiki/KBO_리그",
        "doc_type": "league",
    },
    {
        "title": "올림픽",
        "body": "올림픽은 국제 올림픽 위원회가 주관하는 국제 종합 스포츠 대회이다.",
        "source_url": "https://ko.wikipedia.org/wiki/올림픽",
        "doc_type": "competition",
    },
    {
        "title": "UEFA 챔피언스리그",
        "body": "UEFA 챔피언스리그는 유럽 축구 연맹이 주관하는 클럽 축구 대회이다.",
        "source_url": "https://ko.wikipedia.org/wiki/UEFA_챔피언스리그",
        "doc_type": "competition",
    },
]


async def main() -> None:
    await init_db()
    async with async_session() as session:
        inserted = 0
        for item in SAMPLE_DOCUMENTS:
            existing = await session.scalar(
                select(Document.id).where(Document.title == item["title"]).limit(1)
            )
            if existing:
                continue
            session.add(Document(**item))
            inserted += 1
        await session.commit()
        print(f"Inserted {inserted} sample documents.")


if __name__ == "__main__":
    asyncio.run(main())
