# Security Policy

## Secret Management
- Never commit `.env` or API keys (`GROQ_API_KEY`, `OPENAI_API_KEY`, `WEBHOOK_SECRET`).
- `.env`, `data/`, `inbox/processed/`, and `exported-skills/` are ignored via `.gitignore`.
- Set `WEBHOOK_SECRET` in production so `POST /api/webhook/ingest` requires the `X-Webhook-Secret` header.

## Human-in-the-Loop Safety
- No compiled skill is exported to Hermes Agent without explicit human approval in the Approval Inbox.
