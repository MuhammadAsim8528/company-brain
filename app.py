"""
Hugging Face Spaces (Gradio) entrypoint for Company Brain (SkillForge).
Reuses the exact compiler logic from backend/server.py (Groq + local fallback).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import gradio as gr

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

import server  # noqa: E402

server.load_env_file()
server.init_db()

SAMPLE_SOP = """1. Check the customer's invoice ID and purchase date in billing logs.
2. Verify whether the request is within the 30-day refund window.
3. If the refund amount is under $250, approve it and issue a confirmation email.
4. Always require manager approval before issuing any refund over $250.
5. Never share internal billing notes or other customer data in the reply.
6. Log the ticket ID, amount, and final decision in the weekly ops digest."""


def compile_sop(title: str, source_type: str, content: str) -> tuple[str, str]:
    title = (title or "").strip()
    content = (content or "").strip()
    if not content:
        return "⚠️ Please paste some meeting notes, a Slack thread, or an SOP first.", ""
    if not title:
        title = content.splitlines()[0][:60]

    llm_result, llm_error = server.compile_skill_with_llm(title, content, source_type)
    compiled = llm_result or server.compile_skill_locally(title, content, source_type)
    cfg = server.get_llm_config()
    if llm_result and cfg:
        status = f"✅ Compiled with **{cfg[0]}** (`{cfg[3]}`)"
    elif llm_error:
        status = f"⚠️ Used local fallback ({llm_error})"
    else:
        status = "ℹ️ Compiled with **local rule engine** (add `GROQ_API_KEY` in Space Secrets to enable Groq)"

    skill_md = server.build_skill_markdown(compiled["name"], compiled["description"], compiled["body"])
    return status, skill_md


with gr.Blocks(title="Company Brain — SkillForge for Hermes") as demo:
    gr.Markdown(
        "# ☤ Company Brain (SkillForge)\n"
        "Turn messy meeting notes, Slack threads, and SOPs into clean, human-approved "
        "**`SKILL.md`** skills for **Hermes Agent**."
    )
    with gr.Row():
        title_in = gr.Textbox(label="Workflow Title", value="Refund Request Escalation SOP")
        source_in = gr.Dropdown(
            label="Source Type",
            choices=["slack-thread", "meeting-notes", "sop-doc", "email-thread"],
            value="slack-thread",
        )
    content_in = gr.Textbox(label="Raw Knowledge", lines=8, value=SAMPLE_SOP)
    compile_btn = gr.Button("Compile Draft SKILL.md", variant="primary")
    status_out = gr.Markdown()
    skill_out = gr.Code(label="Generated SKILL.md", language="markdown")

    compile_btn.click(fn=compile_sop, inputs=[title_in, source_in, content_in], outputs=[status_out, skill_out])


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")))
