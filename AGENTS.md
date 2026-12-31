# Coding agent entrypoint

Before changing application code, read
[`docs/multi-model-vibe-coding-context.md`](docs/multi-model-vibe-coding-context.md)
for the architecture, trust boundaries, business flows, source map, safe test
rules, and known limitations.

Then inspect the relevant implementation and tests. Keep authorization and
tenant checks server-side, add migrations for schema changes, avoid secrets and
real user data, and verify changes with focused tests. Do not run destructive
test fixtures against a development or production database.

## Agent skills

### Issue tracker
Track specs and tickets in local Markdown under `.scratch/`.
See `docs/agents/issue-tracker.md`.

### Triage labels
Use the five default triage labels in `docs/agents/triage-labels.md`.

### Domain docs
Use a single context with `GLOSSARY.md` and `docs/adr/`.
See `docs/agents/domain.md`.
