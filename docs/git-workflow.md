# Git Workflow (Lightweight)

## Branch naming

- `feat/<short-topic>`: new features
- `fix/<short-topic>`: bug fixes
- `chore/<short-topic>`: tooling/docs/refactor

Examples:
- `feat/postgres-search`
- `fix/query-understanding-korean`

## Daily flow

1. Create branch from `main`
2. Implement one small scope
3. Run local checks
4. Open PR with template
5. Merge after review

## Commit convention

Use this format:

`<type>: <what-and-why>`

Types:
- `feat` new behavior
- `fix` bug/regression fix
- `refactor` internal code improvements without behavior change
- `docs` documentation only
- `chore` tooling/config/script updates
- `test` tests only

Examples:
- `feat: add postgres full-text search endpoint`
- `fix: split trigger SQL for asyncpg compatibility`
- `docs: add lightweight git workflow`

## PR checklist

- Scope is small and reviewable
- No secrets (`.env`, tokens, credentials) included
- API behavior changes are documented in PR body
- Manual test steps are listed
- DB-related changes include migration/init impact note

## Safety rules

- Do not push directly to `main`
- Avoid force-push on shared branches
- Do not amend commits after review starts (create follow-up commit)
- Keep commits focused; avoid mixing unrelated changes
