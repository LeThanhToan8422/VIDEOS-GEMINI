"""Lint a storyboard.json against brand/production_rules.md (pacing, variety, no repeats)."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_SCENE_S = 10.0
WORDS_PER_SEC = 2.7  # Vietnamese edge-tts NamMinh ~ 160 wpm
MAX_VEO = 16


def scene_duration(project: Path, sc: dict) -> float:
    mp3 = project / "01_audio" / f"{sc['id']}.mp3"
    if mp3.exists():
        import subprocess
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(mp3)], text=True)
        return float(out.strip())
    return len(sc["narration"].split()) / WORDS_PER_SEC


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    args = ap.parse_args()
    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project
    sb = json.loads((p / "storyboard.json").read_text(encoding="utf-8"))
    scenes = sb["scenes"]
    warns = []

    total = 0.0
    prev_cam = None
    prev_trans = None
    seen_prompts = {}
    veo_n = 0
    last_part = None
    for sc in scenes:
        d = scene_duration(p, sc)
        total += d
        sid = sc["id"]
        if d > MAX_SCENE_S:
            warns.append(f"{sid}: {d:.1f}s > {MAX_SCENE_S:.0f}s — tách thành nhiều cảnh (mỗi cảnh 1 ảnh khớp thoại)")
        cam = sc.get("camera", "zoom_in")
        if sc.get("mode") != "veo" and cam == prev_cam:
            warns.append(f"{sid}: camera '{cam}' trùng cảnh liền trước — đổi preset")
        prev_cam = cam if sc.get("mode") != "veo" else None
        tr = sc.get("transition")
        if tr is not None and tr == prev_trans == "crossfade":
            pass
        prev_trans = tr
        ip = (sc.get("image_prompt") or "").strip().lower()
        if ip:
            if ip in seen_prompts:
                warns.append(f"{sid}: image_prompt trùng {seen_prompts[ip]} — cần ảnh riêng")
            seen_prompts[ip] = sid
        else:
            warns.append(f"{sid}: thiếu image_prompt")
        if sc.get("mode") == "veo":
            veo_n += 1
        part = sc.get("part_id")
        if part != last_part and not sc.get("banner"):
            warns.append(f"{sid}: cảnh đầu {part} chưa có 'banner'")
        last_part = part

    kinds = {sc.get("transition") for sc in scenes if sc.get("transition")}
    if len(kinds) < 3:
        warns.append(f"Chỉ dùng {len(kinds)} kiểu transition — nên xen kẽ ≥3 kiểu (crossfade/slide_left/dip_black/cut)")
    if veo_n > MAX_VEO:
        warns.append(f"{veo_n} clip Veo > {MAX_VEO} — tốn tín dụng, chuyển bớt sang ảnh + camera")

    print(f"[LINT] {len(scenes)} cảnh | tổng ~{total/60:.1f} phút | TB {total/len(scenes):.1f}s/cảnh | Veo: {veo_n}")
    if warns:
        print(f"[WARN] {len(warns)} vấn đề:")
        for w in warns:
            print("  -", w)
        raise SystemExit(1)
    print("[OK] Storyboard đạt chuẩn production_rules.md")


if __name__ == "__main__":
    main()
