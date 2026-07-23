# Git 작업 방식 (경량)

## 브랜치 이름

- `feat/<short-topic>`: 새 기능
- `fix/<short-topic>`: 버그 수정
- `chore/<short-topic>`: 도구·문서·리팩터

예시:
- `feat/postgres-search`
- `fix/query-understanding-korean`

## 일상 흐름

1. `main`에서 브랜치 생성
2. 작은 범위만 구현
3. 로컬 검사 실행
4. 템플릿으로 PR 작성
5. 리뷰 후 머지

## 커밋 규칙

형식:

`<type>: <what-and-why>`

타입:
- `feat` 새 동작
- `fix` 버그·회귀 수정
- `refactor` 동작 변경 없는 내부 개선
- `docs` 문서만
- `chore` 도구·설정·스크립트
- `test` 테스트만

예시:
- `feat: add postgres full-text search endpoint`
- `fix: split trigger SQL for asyncpg compatibility`
- `docs: add lightweight git workflow`

## PR 체크리스트

- 범위가 작고 리뷰 가능함
- 시크릿(`.env`, 토큰, 자격 증명) 미포함
- API 동작 변경은 PR 본문에 문서화
- 수동 테스트 단계 포함
- DB 관련 변경은 migration/init 영향 메모 포함

## 안전 규칙

- `main`에 직접 push하지 않음
- 공유 브랜치에서 force-push 피하기
- 리뷰 시작 후 커밋 amend하지 않음 (후속 커밋 생성)
- 커밋을 집중적으로 유지하고 관련 없는 변경을 섞지 않음
