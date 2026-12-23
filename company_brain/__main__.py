"""CLI: create draft SKILL.md text from a local source."""
import argparse
from pathlib import Path
from .compiler import compile_skill_locally, build_skill_markdown

def main():
    parser = argparse.ArgumentParser(description="Compile source notes into a portable draft SKILL.md.")
    parser.add_argument("source", type=Path)
    parser.add_argument("--title", default="")
    parser.add_argument("--source-type", default="notes")
    args = parser.parse_args()
    try:
        item = compile_skill_locally(args.title or args.source.stem, args.source.read_text(encoding="utf-8-sig"), args.source_type)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.error(str(exc))
    print(build_skill_markdown(**item), end="")

if __name__ == "__main__":
    main()
