"""Compile storyboard.json + brand/style_prompts.json into ready-to-run Nano Banana 3 & Veo 3.1 Lite prompts."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STYLE_PROMPTS_PATH = ROOT / "brand" / "style_prompts.json"
BRAND_CFG_PATH = ROOT / "brand" / "channel_config.json"


def export_prompts(project_dir: Path):
    sb = json.loads((project_dir / "storyboard.json").read_text(encoding="utf-8"))
    sp = json.loads(STYLE_PROMPTS_PATH.read_text(encoding="utf-8"))
    cfg = json.loads(BRAND_CFG_PATH.read_text(encoding="utf-8"))

    out_dir = project_dir / "04_prompts"
    out_dir.mkdir(parents=True, exist_ok=True)

    img_lines = [
        f"# Image Prompts (Nano Banana 3 — 16:9, 2K, x1, 0 credits)",
        f"**Project:** `{sb['project_slug']}` — {sb['title']}",
        f"**Style & Host Reference:** `{cfg['default_character']}`\n",
    ]
    veo_lines = [
        f"# Veo Motion Prompts (Veo 3.1 - Lite — Khung hình, 16:9, 720p, 8s, x1, 10 credits/clip)",
        f"**Project:** `{sb['project_slug']}` — {sb['title']}",
        f"**Silent Mode:** ON (`Trả về video không có âm thanh`)\n",
    ]

    batch = {"project_slug": sb["project_slug"], "images": [], "veo_clips": []}
    veo_count = 0

    for sc in sb["scenes"]:
        sid = sc["id"]
        uses_host = sc.get("uses_host", False)
        host_part = f" {sp['host_character_desc']}" if uses_host else ""
        full_img_prompt = (
            f"{sp['image_style_prefix']}{host_part} "
            f"{sc.get('image_prompt', '').strip()} "
            f"{sp['image_style_suffix']}"
        ).strip()

        img_lines.append(f"## {sid} ({sc.get('section', '')})")
        img_lines.append(f"- **Host Ref Required:** {'YES (`minh_host.jpg`)' if uses_host else 'Style Ref only (`minh_host.jpg`)'}")
        img_lines.append(f"- **Save As:** `02_images/{sid}.jpg`")
        img_lines.append(f"```text\n{full_img_prompt}\n```\n")

        batch["images"].append({
            "id": sid,
            "uses_host": uses_host,
            "output_path": f"02_images/{sid}.jpg",
            "prompt": full_img_prompt,
        })

        if sc.get("mode") == "veo":
            veo_count += 1
            full_veo_prompt = (
                f"{sp['veo_motion_prefix']} "
                f"{sc.get('veo_prompt', '').strip()} "
                f"{sp['veo_motion_suffix']}"
            ).strip()

            veo_lines.append(f"## {sid} ({sc.get('section', '')})")
            veo_lines.append(f"- **Starting Frame:** `02_images/{sid}.jpg`")
            veo_lines.append(f"- **Save As:** `03_clips/{sid}.mp4`")
            veo_lines.append(f"```text\n{full_veo_prompt}\n```\n")

            batch["veo_clips"].append({
                "id": sid,
                "start_frame": f"02_images/{sid}.jpg",
                "output_path": f"03_clips/{sid}.mp4",
                "prompt": full_veo_prompt,
            })

    veo_lines.insert(3, f"**Estimated Flow Credits:** `{veo_count} clips × 10 = {veo_count * 10} credits`\n")

    (out_dir / "image_prompts.md").write_text("\n".join(img_lines), encoding="utf-8")
    (out_dir / "veo_prompts.md").write_text("\n".join(veo_lines), encoding="utf-8")
    (out_dir / "batch_manifest.json").write_text(
        json.dumps(batch, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[OK] Exported {len(batch['images'])} image prompts & {veo_count} Veo prompts (~{veo_count*10} credits) -> {out_dir}")


def main():
    parser = argparse.ArgumentParser(description="Export Nano Banana 3 & Veo prompts from storyboard.json.")
    parser.add_argument("project", help="Project folder name under projects/ or full path")
    args = parser.parse_args()

    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project
    export_prompts(p)


if __name__ == "__main__":
    main()
