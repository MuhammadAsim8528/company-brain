---
title: Company Brain
emoji: ⚡
colorFrom: gray
colorTo: zinc
sdk: docker
app_port: 7860
pinned: false
---

# Company Brain (SkillForge) for Hermes Agent

Turn messy company knowledge (meeting notes, Slack exports, SOPs) into **human-approved, executable `SKILL.md` skills** for [Hermes Agent](https://github.com/NousResearch/hermes-agent).

## Quick Start (Windows / PowerShell)

```powershell
.\company-brain\start.ps1
```

Then open **http://127.0.0.1:8765** in your browser.

## Optional: Enable Groq / OpenAI Compiler

1. Copy `company-brain\.env.example` to `company-brain\.env`.
2. Add your `GROQ_API_KEY` (or `OPENAI_API_KEY`).
3. Click **Settings** in the top bar — the app automatically fetches your live chat-capable models from the API.

## Live Folder Ingestion

Drop any `.md`, `.txt`, or `.json` file into `company-brain\inbox\` and click **Scan Inbox** in the top bar.

## Where Approved Skills Go

Clicking **Approve & Export** writes a valid `agentskills.io` skill directly to:

```text
hermes-agent-main\skills\company-brain\<skill-slug>\SKILL.md
```

## License Note

MIT-licensed companion app. Does **not** reuse Nous Research's Google Cloud OAuth Client ID (per `hermes-agent-main\LICENSE`).
