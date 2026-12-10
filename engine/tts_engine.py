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


async def synth_one(text: str, out_mp3: Path, voice: str, retries: int = 12) -> bool:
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
            await asyncio.sleep(min(2.5, 0.8 * attempt))
    return False


def split_sentences(text: str, max_len: int = 260):
    """Split long narration into sentence-aligned chunks (edge-tts is flaky on very long text)."""
    import re
    parts = re.split(r"(?<=[.?!:])\s+", text.strip())
    chunks, cur = [], ""
    for p in parts:
        if cur and len(cur) + 1 + len(p) > max_len:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        chunks.append(cur)
    return chunks


async def synth_long(text: str, out_mp3: Path, voice: str, max_len: int = 260) -> bool:
    """Chunked synthesis + ffmpeg concat with a short natural pause between chunks."""
    if len(text) <= max_len:
        return await synth_one(text, out_mp3, voice, retries=5)
    chunks = split_sentences(text, max_len)
    tmp_files = []
    for i, ch in enumerate(chunks):
        tmp = out_mp3.with_name(f"{out_mp3.stem}_part{i}.mp3")
        if not await synth_one(ch, tmp, voice, retries=5):
            for t in tmp_files:
                t.unlink(missing_ok=True)
            return False
        tmp_files.append(tmp)
        await asyncio.sleep(0.3)
    list_file = out_mp3.with_name(f"{out_mp3.stem}_concat.txt")
    list_file.write_text("".join(f"file '{t.name}'\n" for t in tmp_files), encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
           "-i", str(list_file), "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "96k", str(out_mp3)]
    ok = subprocess.run(cmd).returncode == 0
    for t in tmp_files:
        t.unlink(missing_ok=True)
    list_file.unlink(missing_ok=True)
    return ok and out_mp3.exists() and out_mp3.stat().st_size > 1500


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

    failed = []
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
            ok = False
            # Progressive chunk sizes: the free service is flaky on long strings
            for max_len in (260, 150, 90):
                ok = await synth_long(spoken_text, mp3_path, voice, max_len)
                if ok:
                    break
                print(f"    [fallback] retrying {sid} with smaller chunks (<{max_len})", flush=True)
            if not ok:
                print(f"  {sid}: FAILED (will be listed at the end; rerun to retry)", flush=True)
                failed.append(sid)
                continue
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
    if failed:
        print(f"[WARN] Still missing audio for: {', '.join(failed)} — rerun this command to retry.")
        raise SystemExit(2)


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
