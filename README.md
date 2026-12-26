# Company Brain

## Project status

**Early preview — maintenance paused.** The existing local knowledge-to-skill compiler and demonstration are preserved as a learning project. Active feature development is paused; no new release, hosted-service uptime, enterprise readiness, or support commitment is implied. Existing documentation and links remain for reproducibility; their current availability has not been reverified in this change.

Use the project locally as documented. Draft skills require human review; the local approval inbox is not an authenticated multi-user service. This status update does not change any application code, published artifacts, hosting configuration or license.

---

**Turn operational knowledge into reviewable Agent Skills.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/MuhammadAsim8528/company-brain)](https://github.com/MuhammadAsim8528/company-brain/releases)
[![Demo](https://img.shields.io/badge/Demo-Hugging%20Face-yellow)](https://huggingface.co/spaces/Asimhassan/company-brain)

Company Brain turns SOPs, meeting notes, chat exports and similar documents into reusable `SKILL.md` drafts. Review the procedure, resolve ambiguities, and export it to an agent that supports the open [Agent Skills format](https://agentskills.io/). It is an independent project, not tied to any model provider or agent vendor.

## What is included

| Component | Purpose |
| --- | --- |
| Local web app | Ingest, review, edit, approve, reject and export skills on your computer |
| Python package / CLI | Deterministic draft compiler; no external runtime dependencies |
| Hugging Face demo | Free browser-only rule-based compiler; no provider calls |
| Provider integration | Optional Groq or OpenAI-compatible compilation in the local app |
| Private webhook | Optional ingestion via your own automation tools and a configured secret |

The public static demo runs its rule-based compiler entirely client-side. The application does not execute generated skills. Outputs require knowledgeable human review. This is an early preview, not an enterprise multi-tenant platform.

## Quick start

Requires Python 3.10 or later. From the repository root:

```bash
python backend/server.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). On Windows, `powershell -File start.ps1` also launches the browser.

1. Select **Ingest Knowledge** and paste a source or upload a text file.
2. Compile a draft, review all source instructions, and make corrections.
3. Select **Approve & Export**. The skill is written to the configured output directory.

### Install the compiler package

Download the wheel from the [latest release](https://github.com/MuhammadAsim8528/company-brain/releases) when available, or install from a local clone:

```bash
python -m pip install .
company-brain examples/client-onboarding.txt --title "Client Onboarding" > SKILL.md
```

The CLI creates a **draft** only. Review it and put it in a folder matching the frontmatter name before installing it in your agent. Use your agent's documented skill directory. Hermes is one supported target; other Agent Skills-compatible clients may require their own installation steps. Cross-client execution is not yet independently validated.

### Providers and exports

Copy `.env.example` to `.env` and populate a provider key only if you want LLM-assisted compilation. Choose a model in Settings. Offline mode requires no key.

Set `COMPANY_BRAIN_SKILLS_DIR` to an output folder; otherwise the app uses an existing legacy Hermes integration directory when present, or `exported-skills/`. The historical `HERMES_SKILLS_DIR` variable remains supported.

### Docker (local only)

```bash
docker compose up --build
```

The compose port is bound to localhost. The legacy Render template is not supported for public deployment. The approval inbox has no multi-user authentication or isolation. Do not expose it directly to the internet. Use a trusted private network, a properly authenticated reverse proxy and a separate instance per team if integrating with external tools.

### Webhook

Set a random `WEBHOOK_SECRET` before using `POST /api/webhook/ingest` with the `X-Webhook-Secret` header. Send JSON containing `title`, `source_type` and `content`. The endpoint creates a pending draft, not an approved or executable skill. Never connect confidential business systems to the public demo.

## Development

```bash
python -m unittest discover -s tests -v
python -m compileall -q company_brain backend app.py
```

See [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [CHANGELOG.md](CHANGELOG.md).

## License

MIT, copyright Muhammad Asim. See [LICENSE](LICENSE). This project is independent and retains the existing Hermes attribution. No third-party OAuth credentials are included.
