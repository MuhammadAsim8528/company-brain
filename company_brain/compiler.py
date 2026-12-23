"""Rule-based draft compiler. No network requests or persistent storage."""
from __future__ import annotations

import json
import re
import unicodedata

def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:64].rstrip("-") or "company-skill"

def clean_line(text: str) -> str:
    return " ".join(text.split())

def build_skill_markdown(name: str, description: str, body: str) -> str:
    description = clean_line(description)[:1024] or f"Use when performing the {slugify(name)} workflow."
    # JSON double-quoted strings are valid YAML scalars and escape quotes/control characters.
    return f"---\nname: {slugify(name)}\ndescription: {json.dumps(description, ensure_ascii=False)}\n---\n\n{body.strip()}\n"

def compile_skill_locally(title: str, content: str, source_type: str = "notes") -> dict[str, str]:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Provide non-empty source notes.")
    name = clean_line(title) or clean_line(lines[0])[:60]
    kind = clean_line(source_type) or "notes"
    steps = [re.sub(r"^(?:[-*•]\s+|\d+[.)]\s+)", "", line) for line in lines]
    rules = [step for step in steps if re.search(r"\b(never|always|only|require[sd]?|approval|must|avoid|do not|don't)\b", step, re.I)]
    procedure = "\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1))
    requirements = "\n".join(f"- {step}" for step in rules) if rules else "- No explicit constraints extracted; confirm missing rules with the workflow owner."
    body = (
        f"# {name}\n\n"
        f"## When to Use\nUse when a task matches the {name} workflow.\n\n"
        "## Procedure\n" + procedure + "\n\n"
        "## Guardrails & Rules\n" + requirements + "\n"
        "- Obtain explicit permission before external messages, consequential changes, or irreversible actions.\n"
        "- Stop and ask the workflow owner when instructions conflict, context is missing, or an exception is not covered.\n\n"
        f"## Source Reference\n- Source type: {kind}\n"
        "- Review this draft against the original source before installing or running it.\n"
    )
    return {"name": name, "description": f"Use when carrying out the {name} workflow. Draft extracted from {kind}; verify against the original source.", "body": body}
