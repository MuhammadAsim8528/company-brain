# Changelog

## 0.4.0 — 2026-12-23

- Introduce an agent-agnostic, zero-dependency Python compiler and CLI.
- Preserve source order and all non-empty source lines in rule-based drafts; quote YAML metadata safely.
- Add portable export directory configuration while retaining legacy Hermes configuration.
- Provide a stateless, rule-based public demo with explicit draft status and input bounds.
- Document the local application's security boundaries; disable unauthenticated webhooks by default and bind Compose to localhost.
- Add regression tests, packaging metadata, and CI/release configuration.

This preview does not implement multi-tenant authentication, automated skill execution, or marketplace publishing.

### Public demo hosting follow-up

The live preview uses a browser-only static Space to avoid paid compute. The Python release package is unchanged.
