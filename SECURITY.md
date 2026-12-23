# Security policy

Company Brain is currently a single-user local application and early public compiler preview.

- **Do not publish the approval inbox to an untrusted network.** Its APIs do not provide tenant isolation or user authentication.
- The public static demo compiles in the browser; it does not send source notes to a backend, call an LLM, execute generated instructions, or install files in agents. A Gradio alternative remains available in the source tree for self-hosting. Use synthetic/non-confidential information only.
- Never commit API keys, databases, processed inbox data or exported skills. Use local environment variables or a protected secret store.
- Set a strong, unique `WEBHOOK_SECRET` before enabling webhook ingestion. The webhook rejects unauthenticated requests, but this does not secure the rest of the API.
- Inputs and model output are untrusted. Review each draft against the original source; approval is not a sandbox or a guarantee of safety. Do not grant skills unrestricted tools.
- Groq/OpenAI-assisted compilation sends source text to the selected provider.

Report suspected vulnerabilities through a private GitHub security advisory if available. Do not post credentials or confidential documents in a public issue.

Editing or recompiling marks a draft pending again. Previously exported files remain on disk until explicitly replaced or removed; manage installed skills in the target agent.
