"""Generate locked Vietnamese Neural TTS voiceovers (vi-VN-NamMinhNeural) with caching & retries."""
import argparse
import asyncio
import json
import subprocess
from pathlib import Path
import edge_tts

ROOT = Path(__file__).resolve().parent.parent
BRAND_CFG = ROOT / "brand" / "channel_config.json"


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe", "-hide_banner", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


async def synth_one(text: str, out_mp3: Path, voice: str, retries: int = 6) -> bool:
    for attempt in range(1, retries + 1):
        try:
            comm = edge_tts.Communicate(text, voice)
            buf = bytearray()
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    buf.extend(chunk["data"])
            if len(buf) > 1500:
                out_mp3.write_bytes(buf)
                return True
        except Exception as exc:
            print(f"    [retry {attempt}/{retries}] {exc}", flush=True)
            await asyncio.sleep(1.0 * attempt)
    return False


async def run_tts(project_dir: Path, force: bool = False):
    cfg = json.loads(BRAND_CFG.read_text(encoding="utf-8"))
    sb_path = project_dir / "storyboard.json"
    sb = json.loads(sb_path.read_text(encoding="utf-8"))

    voice = cfg["audio"]["voice"]
    brand_name = cfg.get("channel_name", "COLAI Finance")
    brand_vi = cfg.get("channel_pronunciation_vi", "Cô Lai Finance")

    audio_dir = project_dir / "01_audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    manifest = []
    total_speech_s = 0.0

    for scene in sb["scenes"]:
        sid = scene["id"]
        mp3_path = audio_dir / f"{sid}.mp3"
        raw_text = scene.get("tts_override") or scene["narration"]
        spoken_text = raw_text.replace(brand_name, brand_vi)

        if not force and mp3_path.exists() and mp3_path.stat().st_size > 1500:
            dur = probe_duration(mp3_path)
            print(f"  {sid}: cached ({dur:.2f}s)", flush=True)
        else:
            print(f"  {sid}: synthesizing...", flush=True)
            ok = await synth_one(spoken_text, mp3_path, voice)
            if not ok:
                raise RuntimeError(f"TTS failed for {sid} after retries.")
            dur = probe_duration(mp3_path)
            print(f"  {sid}: OK ({dur:.2f}s)", flush=True)
            await asyncio.sleep(0.4)

        total_speech_s += dur
        manifest.append({
            "id": sid,
            "audio_file": f"01_audio/{sid}.mp3",
            "duration_s": round(dur, 3),
            "spoken_text": spoken_text,
        })

    manifest_path = audio_dir / "audio_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] Synthesized {len(manifest)} scenes. Pure speech duration: {total_speech_s:.2f}s")


def main():
    parser = argparse.ArgumentParser(description="Generate Vietnamese TTS audio for a project.")
    parser.add_argument("project", help="Project folder name under projects/ or full path")
    parser.add_argument("--force", action="store_true", help="Regenerate even if cached MP3 exists")
    args = parser.parse_args()

    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project
    if not (p / "storyboard.json").exists():
        raise FileNotFoundError(f"storyboard.json not found in {p}")
    asyncio.run(run_tts(p, force=args.force))


if __name__ == "__main__":
    main()
