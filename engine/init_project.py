"""Scaffold a new isolated episode project under projects/<slug>/."""
import argparse
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT / "projects"
TEMPLATE_PATH = ROOT / "templates" / "storyboard.template.json"


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-")
    return s or f"episode-{datetime.now().strftime('%Y%m%d-%H%M')}"


def init_project(slug: str, title: str, part: str = "Full Video") -> Path:
    clean_slug = slugify(slug)
    proj_dir = PROJECTS_DIR / clean_slug
    if proj_dir.exists():
        print(f"[INFO] Project already exists: {proj_dir}")
    else:
        for sub in ["01_audio", "02_images", "03_clips", "04_prompts", "05_output"]:
            (proj_dir / sub).mkdir(parents=True, exist_ok=True)

        # Create script.md placeholder
        script_md = proj_dir / "script.md"
        script_md.write_text(
            f"# {title}\n\n"
            f"- **Project Slug:** `{clean_slug}`\n"
            f"- **Created:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
            f"---\n\n"
            f"<!-- Dán kịch bản gốc của tập này vào đây -->\n",
            encoding="utf-8",
        )

        # Create storyboard.json from template
        tpl = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        tpl["project_slug"] = clean_slug
        tpl["title"] = title
        tpl["part"] = part
        (proj_dir / "storyboard.json").write_text(
            json.dumps(tpl, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[OK] Created project: {proj_dir}")
    return proj_dir


def main():
    parser = argparse.ArgumentParser(description="Create a new COLAI Finance video project.")
    parser.add_argument("--slug", required=True, help="Short folder slug, e.g. ep02_mua-vang-hay-gui-tiet-kiem")
    parser.add_argument("--title", required=True, help="Full Vietnamese video title")
    parser.add_argument("--part", default="Full Video", help="Scope label (e.g. Full Video, Phần 1 Preview)")
    args = parser.parse_args()
    init_project(args.slug, args.title, args.part)


if __name__ == "__main__":
    main()
