"""Stateless public demo; no provider credentials, database or agent execution."""
import os
import gradio as gr
from company_brain import compile_skill_locally, build_skill_markdown

SAMPLE = """1. Confirm the new client's project scope and named primary contact.
2. Create an onboarding checklist and assign an owner to each task.
3. Always require account-owner approval before inviting external users.
4. Never include passwords or payment details in the welcome email.
5. Record the completion date and escalate any unresolved blocking issues."""
TYPES = ["sop-doc", "meeting-notes", "chat-thread", "email-thread", "notes"]
MAX_INPUT = 24000

def compile_demo(title, content, source_type):
    title, content = (title or "").strip(), (content or "").strip()
    if not content:
        return "Enter source notes to compile a draft.", ""
    if len(content) > MAX_INPUT or len(title) > 200:
        return "Use at most 24,000 source characters and 200 title characters.", ""
    if source_type not in TYPES:
        return "Select a supported source type.", ""
    skill = compile_skill_locally(title, content, source_type)
    return "Draft generated. Review every instruction before installing it.", build_skill_markdown(**skill)

with gr.Blocks(title="Company Brain | Skill Compiler") as demo:
    gr.Markdown("# Company Brain\nTurn operational notes into portable **Agent Skills**.")
    gr.Markdown("Public rule-based demo. Use fictional or non-confidential inputs only. "
                "No LLM calls, no agent execution, and no application-level storage of your notes.")
    with gr.Row():
        with gr.Column():
            gr.Markdown("### Source")
            title_in = gr.Textbox(label="Workflow title", value="Client Onboarding")
            kind_in = gr.Dropdown(label="Source type", choices=TYPES, value="sop-doc")
            content_in = gr.Textbox(label="Source notes", value=SAMPLE, lines=12)
            run = gr.Button("Compile draft", variant="primary")
        with gr.Column():
            gr.Markdown("### Skill draft")
            status = gr.Textbox(label="Status", interactive=False)
            result = gr.Textbox(label="SKILL.md", lines=18, interactive=True)
            gr.Markdown("Copy the reviewed draft into a matching skill folder. "
                        "[Installation and local approval inbox](https://github.com/MuhammadAsim8528/company-brain) · "
                        "[Agent Skills specification](https://agentskills.io/)")
    run.click(compile_demo, [title_in, content_in, kind_in], [status, result], api_name="compile")

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")), show_error=False)
