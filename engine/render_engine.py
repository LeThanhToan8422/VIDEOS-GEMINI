"""Universal 1080p 30fps COLAI 's Finance Video Render Engine v2.
Features:
- Part-by-part rendering (--part part_01) AND full-episode rendering (default)
- Automatic 1.07x edge overscan on Flow assets (removes bottom-right Veo/Gemini corner watermarks cleanly)
- Smooth transitions between scenes ('crossfade', 'slide_left', 'dip_black', 'cut')
- Animated gold-accented Section Lower-Third banners & Key-Number Callout pills
- Subtle synthesized transition whoosh & callout chime SFX mixed under voiceover
- Natural real-time Veo speed with cosine ping-pong loop for long narration segments
- Automatic subtitles.srt + youtube_chapters.txt export
"""
import argparse
import json
import math
import subprocess
import wave
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BRAND_CFG_PATH = ROOT / "brand" / "channel_config.json"
DARK_BG_BGR = (18, 16, 14)
FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t):
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t):
    t = clamp(t)
    c1 = 1.35
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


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
            [174.61, 220.00, 261.63, 329.63],
            [196.00, 246.94, 293.66, 392.00],
            [220.00, 261.63, 329.63, 392.00],
            [130.81, 196.00, 261.63, 329.63],
        ]
    else:
        chords = [
            [146.83, 220.00, 261.63, 329.63],
            [116.54, 174.61, 220.00, 293.66],
            [174.61, 220.00, 261.63, 329.63],
            [130.81, 196.00, 261.63, 293.66],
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


def synth_whoosh(sr: int, dur_s: float = 0.28, gain: float = 0.06) -> np.ndarray:
    """Soft airy transition whoosh."""
    n = int(dur_s * sr)
    rng = np.random.default_rng(7)
    noise = rng.normal(0.0, 1.0, n).astype(np.float32)
    # Simple 2-pass moving average for warm low-mid whoosh
    k = np.ones(45, dtype=np.float32) / 45.0
    filtered = np.convolve(noise, k, mode="same")
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)
    env = np.clip(np.sin(np.pi * t), 0.0, 1.0) ** 1.6
    return filtered * env * gain


def synth_chime(sr: int, dur_s: float = 0.45, gain: float = 0.05) -> np.ndarray:
    """Subtle warm two-note chime for chapter banners and key callouts."""
    n = int(dur_s * sr)
    t = np.arange(n, dtype=np.float32) / sr
    env = np.exp(-t * 8.5) * np.minimum(1.0, t / 0.015)
    sig = 0.6 * np.sin(2 * np.pi * 587.33 * t) + 0.4 * np.sin(2 * np.pi * 880.0 * t)
    return (sig * env * gain).astype(np.float32)


def build_brand_watermark(w: int, h: int):
    bw, bh = 250, 74
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [2, 2, bw - 3, bh - 3], radius=16,
        fill=(14, 15, 18, 215), outline=(218, 178, 96, 150), width=2
    )
    cx, cy = 40, bh // 2
    draw.arc([cx - 20, cy - 20, cx + 20, cy + 20], start=42, end=318, fill=(245, 245, 245, 245), width=5)
    draw.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=42, end=318, fill=(230, 184, 92, 245), width=4)
    f_top = ImageFont.truetype(FONT_BOLD, 22)
    f_sub = ImageFont.truetype(FONT_REG, 17)
    draw.text((72, 13), "COLAI 's", font=f_top, fill=(248, 248, 248, 248))
    draw.text((73, 40), "FINANCE", font=f_sub, fill=(230, 184, 92, 235))

    arr = np.array(img)
    bgr = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2BGR)
    alpha = (arr[:, :, 3:4].astype(np.float32)) / 255.0
    x0 = w - bw - 28
    y0 = h - bh - 24
    return bgr, alpha, (x0, y0, x0 + bw, y0 + bh)


def apply_overlay(frame: np.ndarray, bgr: np.ndarray, alpha: np.ndarray, x0: int, y0: int):
    fh, fw = frame.shape[:2]
    oh, ow = bgr.shape[:2]
    x1, y1 = min(fw, x0 + ow), min(fh, y0 + oh)
    dx0, dy0 = max(0, x0), max(0, y0)
    if x1 <= dx0 or y1 <= dy0:
        return frame
    sx0, sy0 = dx0 - x0, dy0 - y0
    sx1, sy1 = sx0 + (x1 - dx0), sy0 + (y1 - dy0)
    roi = frame[dy0:y1, dx0:x1].astype(np.float32)
    a = alpha[sy0:sy1, sx0:sx1]
    blended = roi * (1.0 - a) + bgr[sy0:sy1, sx0:sx1].astype(np.float32) * a
    frame[dy0:y1, dx0:x1] = np.clip(blended, 0, 255).astype(np.uint8)
    return frame


def build_banner_overlay(text: str, is_callout: bool = False):
    """Build sleek animated gold-accented lower-third or key-number callout pill."""
    f = ImageFont.truetype(FONT_BOLD, 30 if is_callout else 28)
    dummy = Image.new("RGBA", (10, 10))
    bbox = ImageDraw.Draw(dummy).textbbox((0, 0), text, font=f)
    tw = bbox[2] - bbox[0]
    bw = min(1100, tw + 76)
    bh = 64
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    border_col = (230, 184, 92, 230) if is_callout else (218, 178, 96, 170)
    draw.rounded_rectangle([2, 2, bw - 3, bh - 3], radius=14, fill=(14, 16, 20, 222), outline=border_col, width=2)
    # Left gold accent bar
    draw.rounded_rectangle([14, 14, 22, bh - 14], radius=4, fill=(230, 184, 92, 250))
    text_col = (245, 205, 110, 255) if is_callout else (245, 245, 245, 250)
    draw.text((38, 14), text, font=f, fill=text_col)
    arr = np.array(img)
    return cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2BGR), (arr[:, :, 3:4].astype(np.float32)) / 255.0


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


def sample_blended_frame(frames, src_pos: float, w: int, h: int, overscan: float = 1.07):
    """Sub-frame interpolation + subtle overscan crop to strip edge watermarks cleanly."""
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
    return apply_camera(f, zoom=overscan, pan_x=0.5, pan_y=0.48, w=w, h=h)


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


def render_ken_burns_frame(base, preset: str, u: float, t: float, dur: float, w: int, h: int, overscan: float = 1.07):
    eu = ease_in_out(u)
    if preset == "static":
        frame = apply_camera(base, overscan, 0.50, 0.48, w, h)
    elif preset == "zoom_out":
        frame = apply_camera(base, overscan + 0.08 - 0.07 * eu, 0.50, 0.48, w, h)
    elif preset == "pan_lr":
        frame = apply_camera(base, overscan + 0.06, 0.15 + 0.70 * eu, 0.48, w, h)
    elif preset == "pan_rl":
        frame = apply_camera(base, overscan + 0.06, 0.85 - 0.70 * eu, 0.48, w, h)
    elif preset == "skyline_glide":
        frame = apply_camera(base, overscan + 0.09 - 0.07 * eu, 0.25 + 0.35 * eu, 0.25 + 0.45 * eu, w, h)
    elif preset == "infographic_2col":
        if u < 0.18:
            k = ease_in_out(u / 0.18)
            z, px, py = overscan + 0.26 * k, 0.50 - 0.42 * k, 0.48
        elif u < 0.52:
            k = ease_in_out((u - 0.18) / 0.34)
            z, px, py = overscan + 0.26, 0.08 + 0.04 * k, 0.46 + 0.04 * k
        elif u < 0.84:
            k = ease_in_out((u - 0.52) / 0.32)
            z, px, py = overscan + 0.26, 0.12 + 0.80 * k, 0.50 - 0.02 * k
        else:
            k = ease_in_out((u - 0.84) / 0.16)
            z, px, py = overscan + 0.26 * (1.0 - k), 0.92 - 0.42 * k, 0.48
        frame = apply_camera(base, z, px, py, w, h)
    elif preset == "title_outro":
        frame = apply_camera(base, overscan + 0.07 * eu, 0.50, 0.48, w, h)
        rem = dur - t
        if rem < 0.7:
            a = ease_in_out(rem / 0.7)
            frame = cv2.addWeighted(frame, a, np.full_like(frame, DARK_BG_BGR), 1.0 - a, 0)
    else:  # default zoom_in
        frame = apply_camera(base, overscan + 0.06 * eu, 0.50, 0.48, w, h)
    return frame


def blend_transition(prev_fr: np.ndarray, cur_fr: np.ndarray, kind: str, p: float) -> np.ndarray:
    p = ease_in_out(p)
    if kind == "slide_left":
        w = cur_fr.shape[1]
        shift = int(round(w * (1.0 - p)))
        out = np.empty_like(cur_fr)
        if shift < w:
            out[:, : w - shift] = prev_fr[:, shift:]
            out[:, w - shift :] = cur_fr[:, :shift]
        else:
            out[:] = prev_fr
        # Subtle motion blend
        return cv2.addWeighted(out, 0.85, cur_fr, 0.15 * p, 0)
    if kind == "dip_black":
        if p < 0.5:
            a = 1.0 - (p * 2.0)
            return cv2.addWeighted(prev_fr, a, np.full_like(prev_fr, DARK_BG_BGR), 1.0 - a, 0)
        a = (p - 0.5) * 2.0
        return cv2.addWeighted(cur_fr, a, np.full_like(cur_fr, DARK_BG_BGR), 1.0 - a, 0)
    # default crossfade
    return cv2.addWeighted(prev_fr, 1.0 - p, cur_fr, p, 0)


def render_project(
    project_dir: Path,
    part_filter: str | None = None,
    output_name: str | None = None,
    check_only: bool = False,
    with_watermark: bool = True,
    overscan: float = 1.07,
):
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

    scenes = sb["scenes"]
    if part_filter:
        scenes = [s for s in scenes if s.get("part_id") == part_filter]
        if not scenes:
            raise SystemExit(f"[ERROR] No scenes found with part_id='{part_filter}'")

    errors = []
    timeline = []
    narration_parts = []
    sfx_events = []  # (sample_idx, sfx_array)
    srt_blocks = []
    chapter_map = {c["scene_id"]: c["label"] for c in sb.get("chapters", [])}
    chapter_lines = []
    cursor_s = 0.0
    whoosh_sfx = synth_whoosh(sr)
    chime_sfx = synth_chime(sr)

    for idx, sc in enumerate(scenes, start=1):
        sid = sc["id"]
        mp3_path = audio_dir / f"{sid}.mp3"
        mode = sc.get("mode", "ken_burns")
        clip_path = clip_dir / f"{sid}.mp4"
        img_path = find_image(img_dir, sid)

        if mode == "veo" and not clip_path.exists():
            if img_path:
                print(f"[WARN] {sid}: Veo clip missing, falling back to 2D image.")
                mode = "ken_burns"
            else:
                errors.append(f"Missing Veo clip AND fallback image for {sid}")
                continue

        if not mp3_path.exists():
            errors.append(f"Missing audio: {mp3_path}")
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

        trans = sc.get("transition", "crossfade" if idx > 1 else "cut")
        if idx > 1 and trans in ("crossfade", "slide_left", "dip_black"):
            sfx_events.append((int(cursor_s * sr), whoosh_sfx))

        banner_text = sc.get("banner")
        callout_text = sc.get("callout")
        if banner_text or callout_text:
            sfx_events.append((int((cursor_s + 0.15) * sr), chime_sfx))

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
            "transition": trans,
            "banner": banner_text,
            "callout": callout_text,
            "fade_in": idx == 1,
            "fade_out": idx == len(scenes),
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

    suffix = f"_{part_filter}" if part_filter else ""
    (out_dir / f"subtitles{suffix}.srt").write_text("\n".join(srt_blocks), encoding="utf-8")
    if chapter_lines:
        (out_dir / f"youtube_chapters{suffix}.txt").write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")

    master_narr = np.concatenate(narration_parts)
    peak = np.max(np.abs(master_narr))
    if peak > 0:
        master_narr = master_narr * (0.88 / peak)
    amb_preset = sb.get("ambient_preset", cfg["audio"]["ambient_preset"])
    amb_gain = float(sb.get("ambient_gain", cfg["audio"]["ambient_gain"]))
    master_audio = master_narr + synth_ambient_bed(len(master_narr), sr, amb_preset, amb_gain)
    for pos, sfx in sfx_events:
        s1 = min(len(master_audio), pos + len(sfx))
        if s1 > pos >= 0:
            master_audio[pos:s1] += sfx[: s1 - pos]
    master_audio = np.clip(np.nan_to_num(master_audio, nan=0.0, posinf=0.0, neginf=0.0), -0.98, 0.98)

    wav_path = out_dir / "_master_audio.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((master_audio * 32767.0).astype(np.int16).tobytes())

    mp4_name = output_name or f"{sb['project_slug']}{suffix}.mp4"
    out_mp4 = out_dir / mp4_name
    wm = build_brand_watermark(w, h) if with_watermark else None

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

    last_frame = None
    trans_frames = 10  # 0.33s crisp transition

    for item in timeline:
        sid = item["id"]
        nf = item["nf"]
        dur = item["dur"]
        print(f"Rendering {sid} ({nf} frames)...", flush=True)

        banner_ov = build_banner_overlay(item["banner"], is_callout=False) if item["banner"] else None
        callout_ov = build_banner_overlay(item["callout"], is_callout=True) if item["callout"] else None

        if item["mode"] == "veo":
            frames = load_video_frames(item["clip_path"])
            v0, v1 = item["veo_window"]
            idx_start = v0 * (len(frames) - 1)
            idx_end = v1 * (len(frames) - 1)
            span = max(1.0, idx_end - idx_start)
            clip_nat_dur = span / 24.0
        else:
            base = cv2.imread(str(item["img_path"]))

        for fi in range(nf):
            t = fi / fps
            u = fi / max(1, nf - 1)
            if item["mode"] == "veo":
                if dur <= clip_nat_dur * 1.22:
                    src_pos = idx_start + u * span
                else:
                    cycle = (t * 0.95) / max(clip_nat_dur, 0.5)
                    phase = cycle % 2.0
                    tri = phase if phase <= 1.0 else (2.0 - phase)
                    smooth_u = 0.5 - 0.5 * math.cos(math.pi * tri)
                    src_pos = idx_start + smooth_u * span
                frame = sample_blended_frame(frames, src_pos, w, h, overscan=overscan)
            else:
                frame = render_ken_burns_frame(base, item["camera"], u, t, dur, w, h, overscan=overscan)

            if last_frame is not None and item["transition"] != "cut" and fi < trans_frames:
                frame = blend_transition(last_frame, frame, item["transition"], (fi + 1) / trans_frames)

            # Animated lower-third banner (0.2s -> 3.6s)
            if banner_ov is not None and 0.15 <= t <= 3.8:
                b_bgr, b_alpha = banner_ov
                in_p = ease_out_back(clamp((t - 0.15) / 0.35))
                out_a = 1.0 if t < 3.3 else clamp((3.8 - t) / 0.5)
                x_pos = int(-320 * (1.0 - in_p) + 48 * in_p)
                frame = apply_overlay(frame, b_bgr, b_alpha * out_a, x_pos, h - 118)

            # Animated key-number callout pill (0.4s -> 4.2s)
            if callout_ov is not None and 0.35 <= t <= 4.3:
                c_bgr, c_alpha = callout_ov
                in_p = ease_out_back(clamp((t - 0.35) / 0.30))
                out_a = 1.0 if t < 3.8 else clamp((4.3 - t) / 0.5)
                y_pos = int(42 + (1.0 - in_p) * -30)
                frame = apply_overlay(frame, c_bgr, c_alpha * out_a, 48, y_pos)

            if item["fade_in"] and t < 0.45:
                a = ease_out_cubic(t / 0.45)
                frame = cv2.addWeighted(frame, a, np.full_like(frame, DARK_BG_BGR), 1.0 - a, 0)
            if item["fade_out"] and (dur - t) < 0.65:
                a = ease_in_out((dur - t) / 0.65)
                frame = cv2.addWeighted(frame, a, np.full_like(frame, DARK_BG_BGR), 1.0 - a, 0)
            if wm is not None:
                frame = apply_overlay(frame, wm[0], wm[1], wm[2][0], wm[2][1])

            last_frame = frame
            proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg failed with exit code {ret}")
    wav_path.unlink(missing_ok=True)
    print(f"[DONE] Rendered: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")


def main():
    parser = argparse.ArgumentParser(description="Render 1080p 16:9 COLAI 's Finance video from storyboard.json.")
    parser.add_argument("project", help="Project folder name under projects/ or full path")
    parser.add_argument("--part", default=None, help="Optional part_id filter (e.g. part_01)")
    parser.add_argument("--output", default=None, help="Optional output MP4 filename inside 05_output/")
    parser.add_argument("--no-watermark", action="store_true", help="Disable bottom-right COLAI 's Finance corner badge")
    parser.add_argument("--overscan", type=float, default=1.07, help="Overscan crop factor to strip corner marks (default 1.07)")
    parser.add_argument("--check", action="store_true", help="Validate all assets & timeline without rendering")
    args = parser.parse_args()

    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project
    render_project(
        p,
        part_filter=args.part,
        output_name=args.output,
        check_only=args.check,
        with_watermark=not args.no_watermark,
        overscan=args.overscan,
    )


if __name__ == "__main__":
    main()
