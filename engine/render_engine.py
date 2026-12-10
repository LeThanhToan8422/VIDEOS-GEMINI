"""Universal 1080p 30fps COLAI Finance Video Render Engine (Veo 3.1 Lite + Ken Burns 2D + TTS + SRT + Chapters)."""
import argparse
import json
import math
import subprocess
import wave
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BRAND_CFG_PATH = ROOT / "brand" / "channel_config.json"
PARCHMENT_BGR = (201, 230, 242)


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t):
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def fmt_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h = ms // 3600000
    m = (ms % 3600000) // 60000
    s = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def fmt_yt_time(sec: float) -> str:
    tot = int(sec)
    m, s = divmod(tot, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def load_mp3_mono_float(mp3_path: Path, sr: int):
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-i", str(mp3_path),
        "-f", "f32le", "-ac", "1", "-ar", str(sr), "pipe:1",
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def synth_ambient_bed(total_samples: int, sr: int, preset: str, gain: float):
    if preset == "none" or gain <= 0.0:
        return np.zeros(total_samples, dtype=np.float32)

    if preset == "warm_uplifting":
        chords = [
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [196.00, 246.94, 293.66, 392.00],  # G6
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [130.81, 196.00, 261.63, 329.63],  # Cmaj7
        ]
    else:  # subtle_pensive
        chords = [
            [146.83, 220.00, 261.63, 329.63],  # Dm9
            [116.54, 174.61, 220.00, 293.66],  # Bbmaj7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [130.81, 196.00, 261.63, 293.66],  # Csus2
        ]

    chord_dur = 8.0
    pad = np.zeros(total_samples, dtype=np.float32)
    for idx in range(int(math.ceil((total_samples / sr) / chord_dur))):
        freqs = chords[idx % len(chords)]
        s0 = int(idx * chord_dur * sr)
        s1 = min(total_samples, int((idx + 1) * chord_dur * sr))
        if s1 <= s0:
            break
        lt = np.arange(s1 - s0, dtype=np.float32) / sr
        dur = (s1 - s0) / sr
        env = np.sin(np.pi * np.clip(lt / max(dur, 0.1), 0.0, 1.0)) ** 0.7
        sig = np.zeros_like(lt)
        for k, f in enumerate(freqs):
            detune = 1.0 + 0.002 * (k - 1.5)
            sig += 0.45 * np.sin(2 * np.pi * f * lt) + 0.15 * np.sin(2 * np.pi * f * detune * lt)
        pad[s0:s1] += (sig / len(freqs)) * env

    fade_in = min(int(2.0 * sr), total_samples)
    fade_out = min(int(2.5 * sr), total_samples)
    pad[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    pad[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
    return pad * gain


def find_image(img_dir: Path, sid: str):
    for ext in [".jpg", ".png", ".jpeg", ".webp"]:
        p = img_dir / f"{sid}{ext}"
        if p.exists():
            return p
    return None


def load_video_frames(mp4_path: Path):
    cap = cv2.VideoCapture(str(mp4_path))
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    return frames


def sample_blended_frame(frames, src_pos: float, w: int, h: int):
    n = len(frames)
    src_pos = clamp(src_pos, 0.0, n - 1.001)
    i0 = int(math.floor(src_pos))
    i1 = min(n - 1, i0 + 1)
    frac = src_pos - i0
    if frac < 0.02 or i0 == i1:
        f = frames[i0]
    elif frac > 0.98:
        f = frames[i1]
    else:
        f = cv2.addWeighted(frames[i0], 1.0 - frac, frames[i1], frac, 0)
    if f.shape[1] != w or f.shape[0] != h:
        f = cv2.resize(f, (w, h), interpolation=cv2.INTER_CUBIC)
    return f


def apply_camera(img, zoom: float, pan_x: float, pan_y: float, w: int, h: int):
    ih, iw = img.shape[:2]
    crop_w = iw / zoom
    crop_h = ih / zoom
    x0 = (iw - crop_w) * clamp(pan_x)
    y0 = (ih - crop_h) * clamp(pan_y)
    M = np.array([
        [w / crop_w, 0.0, -x0 * (w / crop_w)],
        [0.0, h / crop_h, -y0 * (h / crop_h)],
    ], dtype=np.float32)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def render_ken_burns_frame(base, preset: str, u: float, t: float, dur: float, w: int, h: int):
    eu = ease_in_out(u)
    if preset == "zoom_out":
        frame = apply_camera(base, 1.08 - 0.07 * eu, 0.50, 0.50, w, h)
    elif preset == "pan_lr":
        frame = apply_camera(base, 1.08, 0.15 + 0.70 * eu, 0.50, w, h)
    elif preset == "pan_rl":
        frame = apply_camera(base, 1.08, 0.85 - 0.70 * eu, 0.50, w, h)
    elif preset == "passbook_sweep":
        frame = apply_camera(base, 1.08 - 0.06 * eu, 0.38 + 0.22 * eu, 0.62 - 0.18 * eu, w, h)
    elif preset == "skyline_glide":
        frame = apply_camera(base, 1.10 - 0.08 * eu, 0.25 + 0.35 * eu, 0.25 + 0.45 * eu, w, h)
    elif preset == "infographic_2col":
        if u < 0.18:
            k = ease_in_out(u / 0.18)
            z, px, py = 1.02 + 0.30 * k, 0.50 - 0.45 * k, 0.50
        elif u < 0.52:
            k = ease_in_out((u - 0.18) / 0.34)
            z, px, py = 1.32, 0.05 + 0.05 * k, 0.48 + 0.06 * k
        elif u < 0.84:
            k = ease_in_out((u - 0.52) / 0.32)
            z, px, py = 1.32, 0.10 + 0.85 * k, 0.54 - 0.04 * k
        else:
            k = ease_in_out((u - 0.84) / 0.16)
            z, px, py = 1.32 - 0.30 * k, 0.95 - 0.45 * k, 0.50
        frame = apply_camera(base, z, px, py, w, h)
    elif preset == "title_outro":
        frame = apply_camera(base, 1.00 + 0.08 * eu, 0.50, 0.48, w, h)
        rem = dur - t
        if rem < 0.7:
            a = ease_in_out(rem / 0.7)
            frame = cv2.addWeighted(frame, a, np.full_like(frame, (24, 22, 20)), 1.0 - a, 0)
    else:  # default zoom_in
        frame = apply_camera(base, 1.01 + 0.07 * eu, 0.50, 0.48, w, h)
    return frame


def render_project(project_dir: Path, output_name: str | None = None, check_only: bool = False):
    cfg = json.loads(BRAND_CFG_PATH.read_text(encoding="utf-8"))
    sb = json.loads((project_dir / "storyboard.json").read_text(encoding="utf-8"))

    w = cfg["video"]["width"]
    h = cfg["video"]["height"]
    fps = cfg["video"]["fps"]
    sr = cfg["audio"]["sample_rate"]

    audio_dir = project_dir / "01_audio"
    img_dir = project_dir / "02_images"
    clip_dir = project_dir / "03_clips"
    out_dir = project_dir / "05_output"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Validate assets & assemble timeline
    errors = []
    timeline = []
    narration_parts = []
    srt_blocks = []
    chapter_map = {c["scene_id"]: c["label"] for c in sb.get("chapters", [])}
    chapter_lines = []
    cursor_s = 0.0

    for idx, sc in enumerate(sb["scenes"], start=1):
        sid = sc["id"]
        mp3_path = audio_dir / f"{sid}.mp3"
        mode = sc.get("mode", "ken_burns")
        clip_path = clip_dir / f"{sid}.mp4"
        img_path = find_image(img_dir, sid)

        if not mp3_path.exists():
            errors.append(f"Missing audio: {mp3_path}")
            continue
        if mode == "veo" and not clip_path.exists():
            if img_path:
                print(f"[WARN] {sid}: Veo clip missing, will fall back to Ken Burns image.")
                mode = "ken_burns"
            else:
                errors.append(f"Missing Veo clip AND fallback image for {sid}")
                continue
        if mode != "veo" and not img_path:
            errors.append(f"Missing image for {sid} in {img_dir}")
            continue

        lead = float(sc.get("lead_in_s", cfg["audio"]["default_lead_in_s"]))
        tail = float(sc.get("tail_pause_s", cfg["audio"]["default_tail_pause_s"]))
        samples = load_mp3_mono_float(mp3_path, sr)
        speech_dur = len(samples) / sr
        full_seg = np.concatenate([
            np.zeros(int(lead * sr), dtype=np.float32),
            samples,
            np.zeros(int(tail * sr), dtype=np.float32),
        ])
        dur = len(full_seg) / sr
        nf = int(round(dur * fps))

        if sid in chapter_map:
            chapter_lines.append(f"{fmt_yt_time(cursor_s)} {chapter_map[sid]}")

        srt_blocks.append(
            f"{idx}\n{fmt_srt_time(cursor_s + lead)} --> {fmt_srt_time(cursor_s + lead + speech_dur)}\n"
            f"{sc['narration'].strip()}\n"
        )

        timeline.append({
            "id": sid,
            "mode": mode,
            "clip_path": clip_path,
            "img_path": img_path,
            "camera": sc.get("camera", "zoom_in"),
            "veo_window": sc.get("veo_window", [0.0, 0.98]),
            "fade_in": idx == 1,
            "dur": dur,
            "nf": nf,
        })
        narration_parts.append(full_seg)
        cursor_s += dur
        tag = "Veo 3.1 Lite" if mode == "veo" else f"2D ({sc.get('camera', 'zoom_in')})"
        print(f"  {sid:<10} [{tag:<22}] {dur:5.2f}s ({nf} frames)")

    if errors:
        print("\n[ERROR] Missing required assets:")
        for e in errors:
            print("  -", e)
        raise SystemExit(1)

    print(f"\n[SUMMARY] {len(timeline)} scenes verified | Total duration: {cursor_s:.2f}s ({fmt_yt_time(cursor_s)})")
    if check_only:
        print("[OK] Dry-run check passed cleanly!")
        return

    # Save SRT & YouTube chapters
    (out_dir / "subtitles.srt").write_text("\n".join(srt_blocks), encoding="utf-8")
    if chapter_lines:
        (out_dir / "youtube_chapters.txt").write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")

    # Build master audio WAV
    master_narr = np.concatenate(narration_parts)
    peak = np.max(np.abs(master_narr))
    if peak > 0:
        master_narr = master_narr * (0.88 / peak)
    amb_preset = sb.get("ambient_preset", cfg["audio"]["ambient_preset"])
    amb_gain = float(sb.get("ambient_gain", cfg["audio"]["ambient_gain"]))
    master_audio = np.clip(master_narr + synth_ambient_bed(len(master_narr), sr, amb_preset, amb_gain), -0.98, 0.98)

    wav_path = out_dir / "_master_audio.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((master_audio * 32767.0).astype(np.int16).tobytes())

    # Encode 1080p 30fps MP4
    mp4_name = output_name or f"{sb['project_slug']}.mp4"
    out_mp4 = out_dir / mp4_name
    ff_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{w}x{h}", "-r", str(fps), "-i", "pipe:0",
        "-i", str(wav_path),
        "-c:v", "libx264", "-preset", cfg["video"]["preset"], "-crf", str(cfg["video"]["crf"]),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)

    for item in timeline:
        sid = item["id"]
        nf = item["nf"]
        dur = item["dur"]
        print(f"Rendering {sid} ({nf} frames)...", flush=True)

        if item["mode"] == "veo":
            frames = load_video_frames(item["clip_path"])
            v0, v1 = item["veo_window"]
            idx_start = v0 * (len(frames) - 1)
            idx_end = v1 * (len(frames) - 1)
            for fi in range(nf):
                t = fi / fps
                u = fi / max(1, nf - 1)
                frame = sample_blended_frame(frames, idx_start + u * (idx_end - idx_start), w, h)
                if item["fade_in"] and t < 0.45:
                    a = ease_out_cubic(t / 0.45)
                    frame = cv2.addWeighted(frame, a, np.full_like(frame, PARCHMENT_BGR), 1.0 - a, 0)
                proc.stdin.write(frame.tobytes())
        else:
            base = cv2.imread(str(item["img_path"]))
            for fi in range(nf):
                t = fi / fps
                u = fi / max(1, nf - 1)
                frame = render_ken_burns_frame(base, item["camera"], u, t, dur, w, h)
                if item["fade_in"] and t < 0.45:
                    a = ease_out_cubic(t / 0.45)
                    frame = cv2.addWeighted(frame, a, np.full_like(frame, PARCHMENT_BGR), 1.0 - a, 0)
                proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg failed with exit code {ret}")
    wav_path.unlink(missing_ok=True)
    print(f"[DONE] Rendered: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")


def main():
    parser = argparse.ArgumentParser(description="Render 1080p COLAI Finance video from storyboard.json.")
    parser.add_argument("project", help="Project folder name under projects/ or full path")
    parser.add_argument("--output", default=None, help="Optional output MP4 filename inside 05_output/")
    parser.add_argument("--check", action="store_true", help="Validate all assets & timeline without rendering")
    args = parser.parse_args()

    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project
    render_project(p, output_name=args.output, check_only=args.check)


if __name__ == "__main__":
    main()
