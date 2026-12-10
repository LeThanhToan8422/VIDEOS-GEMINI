"""Free Local AI Lip-Sync Engine (Wav2Lip-GAN ONNX + YuNet Face Tracker + Optional GFPGANv1.4 Face Restore).
Zero cloud credits, zero PyTorch required — runs cleanly on ONNX Runtime + OpenCV + SciPy.
Produces 30fps pre-timed 03_clips/<scene_id>_lipsync.mp4 synced 1:1 to 01_audio/<scene_id>.mp3!
"""
import argparse
import json
import math
import subprocess
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from scipy import signal

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
BRAND_CFG_PATH = ROOT / "brand" / "channel_config.json"

W2L_SR = 16000
N_FFT = 800
HOP_SIZE = 200
WIN_SIZE = 800
N_MELS = 80
FMIN = 55.0
FMAX = 7600.0
PREEMPHASIS = 0.97
REF_LEVEL_DB = 20.0
MIN_LEVEL_DB = -100.0
MAX_ABS_VALUE = 4.0
MEL_STEP_SIZE = 16


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


# ---------------- Exact Wav2Lip Mel Spectrogram (Pure NumPy + SciPy) ----------------
def hz_to_mel(hz):
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def mel_to_hz(mel):
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def build_mel_basis():
    """Slaney-normalized Mel filterbank matching librosa.filters.mel(..., htk=False)."""
    n_freqs = N_FFT // 2 + 1
    fftfreqs = np.linspace(0, W2L_SR / 2.0, n_freqs)
    min_mel = hz_to_mel(FMIN)
    max_mel = hz_to_mel(FMAX)
    mels = np.linspace(min_mel, max_mel, N_MELS + 2)
    mel_f = mel_to_hz(mels)

    weights = np.zeros((N_MELS, n_freqs), dtype=np.float32)
    fdiff = np.diff(mel_f)
    ramps = np.subtract.outer(mel_f, fftfreqs)
    for i in range(N_MELS):
        lower = -ramps[i] / fdiff[i]
        upper = ramps[i + 2] / fdiff[i + 1]
        weights[i] = np.maximum(0.0, np.minimum(lower, upper))
    # Slaney area normalization
    enorm = 2.0 / (mel_f[2 : N_MELS + 2] - mel_f[:N_MELS])
    weights *= enorm[:, np.newaxis]
    return weights


def load_audio_16k(mp3_path: Path, lead_in_s: float, tail_pause_s: float) -> np.ndarray:
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-i", str(mp3_path),
        "-f", "f32le", "-ac", "1", "-ar", str(W2L_SR), "pipe:1",
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    wav = np.frombuffer(p.stdout, dtype=np.float32).copy()
    lead = np.zeros(int(round(lead_in_s * W2L_SR)), dtype=np.float32)
    tail = np.zeros(int(round(tail_pause_s * W2L_SR)), dtype=np.float32)
    return np.concatenate([lead, wav, tail])


def compute_wav2lip_mel(wav: np.ndarray) -> np.ndarray:
    # Preemphasis
    x = signal.lfilter([1.0, -PREEMPHASIS], [1.0], wav).astype(np.float32)
    # STFT matching librosa (Hann window, center=True)
    pad = N_FFT // 2
    x_pad = np.pad(x, (pad, pad), mode="reflect")
    win = np.hanning(WIN_SIZE).astype(np.float32)
    n_frames = 1 + (len(x_pad) - N_FFT) // HOP_SIZE
    frames = np.lib.stride_tricks.as_strided(
        x_pad,
        shape=(n_frames, N_FFT),
        strides=(x_pad.strides[0] * HOP_SIZE, x_pad.strides[0]),
    )
    spec = np.abs(np.fft.rfft(frames * win[None, :], n=N_FFT, axis=1)).T  # [401, T]
    mel_basis = build_mel_basis()
    S = np.dot(mel_basis, spec)  # [80, T]
    min_level = np.exp(MIN_LEVEL_DB / 20.0 * np.log(10.0))
    S_db = 20.0 * np.log10(np.maximum(min_level, S)) - REF_LEVEL_DB
    S_norm = np.clip(
        (2.0 * MAX_ABS_VALUE) * ((S_db - MIN_LEVEL_DB) / (-MIN_LEVEL_DB)) - MAX_ABS_VALUE,
        -MAX_ABS_VALUE,
        MAX_ABS_VALUE,
    )
    return S_norm.astype(np.float32)


# ---------------- Video & Face Detection ----------------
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


def sample_blended(frames, pos: float):
    n = len(frames)
    pos = clamp(pos, 0.0, n - 1.001)
    i0 = int(math.floor(pos))
    i1 = min(n - 1, i0 + 1)
    frac = pos - i0
    if frac < 0.02 or i0 == i1:
        return frames[i0].copy()
    if frac > 0.98:
        return frames[i1].copy()
    return cv2.addWeighted(frames[i0], 1.0 - frac, frames[i1], frac, 0)


def detect_smooth_face_boxes(frames, yunet_path: Path):
    h, w = frames[0].shape[:2]
    det = cv2.FaceDetectorYN_create(str(yunet_path), "", (w, h), 0.65, 0.3, 5)
    raw_boxes = []
    last_box = None
    for fr in frames:
        _, faces = det.detect(fr)
        if faces is not None and len(faces) > 0:
            # Pick largest / highest-confidence face
            f = faces[0]
            x, y, bw, bh = f[0], f[1], f[2], f[3]
            # Standard Wav2Lip crop with gentle chin padding
            x1 = max(0.0, x - bw * 0.04)
            x2 = min(float(w), x + bw * 1.04)
            y1 = max(0.0, y + bh * 0.02)
            y2 = min(float(h), y + bh * 1.14)
            last_box = np.array([x1, y1, x2, y2], dtype=np.float32)
        raw_boxes.append(last_box)

    # Backfill if first few frames missed
    first_valid = next((b for b in raw_boxes if b is not None), None)
    if first_valid is None:
        return None
    filled = [b if b is not None else first_valid.copy() for b in raw_boxes]

    # Smooth EMA forward + backward pass for rock-steady zero-jitter tracking
    smoothed = [filled[0].copy()]
    alpha = 0.30
    for b in filled[1:]:
        smoothed.append(alpha * b + (1.0 - alpha) * smoothed[-1])
    for i in range(len(smoothed) - 2, -1, -1):
        smoothed[i] = alpha * smoothed[i] + (1.0 - alpha) * smoothed[i + 1]
    return [b.astype(int) for b in smoothed]


def create_lower_face_mask(w: int, h: int) -> np.ndarray:
    """Soft feathered mask covering only the lower mouth/chin region so eyes & nose stay 100% original."""
    mask = np.zeros((h, w), dtype=np.float32)
    cx = w // 2
    cy = int(h * 0.72)
    rx = int(w * 0.40)
    ry = int(h * 0.25)
    cv2.ellipse(mask, (cx, cy), (rx, ry), 0, 0, 360, 1.0, -1)
    k = max(11, (min(w, h) // 7) | 1)
    mask = cv2.GaussianBlur(mask, (k, k), 0)
    return mask[:, :, None]


def enhance_face_gfpgan(face_bgr: np.ndarray, gfp_sess: ort.InferenceSession) -> np.ndarray:
    fh, fw = face_bgr.shape[:2]
    inp = cv2.resize(face_bgr, (512, 512), interpolation=cv2.INTER_CUBIC)
    inp_rgb = cv2.cvtColor(inp, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    inp_norm = (inp_rgb - 0.5) / 0.5
    inp_nchw = np.transpose(inp_norm, (2, 0, 1))[None, :, :, :]
    out_nchw = gfp_sess.run(None, {gfp_sess.get_inputs()[0].name: inp_nchw})[0][0]
    out_rgb = np.clip((np.transpose(out_nchw, (1, 2, 0)) * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    out_bgr = cv2.cvtColor(out_rgb, cv2.COLOR_RGB2BGR)
    return cv2.resize(out_bgr, (fw, fh), interpolation=cv2.INTER_AREA)


def lipsync_scene(project_dir: Path, scene: dict, cfg: dict, w2l_sess, gfp_sess, yunet_path: Path):
    sid = scene["id"]
    fps = cfg["video"]["fps"]
    clip_path = project_dir / "03_clips" / f"{sid}.mp4"
    mp3_path = project_dir / "01_audio" / f"{sid}.mp3"
    out_path = project_dir / "03_clips" / f"{sid}_lipsync.mp4"

    if not clip_path.exists() or not mp3_path.exists():
        print(f"[SKIP] {sid}: missing clip or audio.")
        return

    lead = float(scene.get("lead_in_s", cfg["audio"]["default_lead_in_s"]))
    tail = float(scene.get("tail_pause_s", cfg["audio"]["default_tail_pause_s"]))
    v0, v1 = scene.get("veo_window", [0.0, 0.98])

    wav = load_audio_16k(mp3_path, lead, tail)
    dur_s = len(wav) / W2L_SR
    nf = int(round(dur_s * fps))
    mel = compute_wav2lip_mel(wav)

    print(f"[LIPSYNC] {sid}: {dur_s:.2f}s ({nf} frames @ {fps}fps)...", flush=True)
    raw_frames = load_video_frames(clip_path)
    n_src = len(raw_frames)
    idx_start = v0 * (n_src - 1)
    idx_end = v1 * (n_src - 1)

    # Pre-sample 30fps frames aligned 1:1 with exact scene audio duration
    timed_frames = [
        sample_blended(raw_frames, idx_start + (fi / max(1, nf - 1)) * (idx_end - idx_start))
        for fi in range(nf)
    ]

    boxes = detect_smooth_face_boxes(timed_frames, yunet_path)
    if boxes is None:
        print(f"[WARN] {sid}: no face detected, skipping lip-sync.")
        return

    # Build mel chunks per frame
    mel_idx_mult = 80.0 / fps
    mel_chunks = []
    for fi in range(nf):
        s_idx = int(fi * mel_idx_mult)
        if s_idx + MEL_STEP_SIZE > mel.shape[1]:
            chunk = mel[:, -MEL_STEP_SIZE:]
        else:
            chunk = mel[:, s_idx : s_idx + MEL_STEP_SIZE]
        if chunk.shape[1] < MEL_STEP_SIZE:
            chunk = np.pad(chunk, ((0, 0), (0, MEL_STEP_SIZE - chunk.shape[1])), mode="edge")
        mel_chunks.append(chunk)

    # Batch inference through Wav2Lip-GAN ONNX (batch=16 for speed)
    batch_size = 16
    out_frames = []
    in_src_name = w2l_sess.get_inputs()[0].name
    in_tgt_name = w2l_sess.get_inputs()[1].name

    for b0 in range(0, nf, batch_size):
        b1 = min(nf, b0 + batch_size)
        img_batch = []
        mel_batch = []
        crops_meta = []

        for fi in range(b0, b1):
            fr = timed_frames[fi]
            x1, y1, x2, y2 = boxes[fi]
            crop = fr[y1:y2, x1:x2]
            face96 = cv2.resize(crop, (96, 96), interpolation=cv2.INTER_AREA)
            masked = face96.copy()
            masked[48:, :] = 0
            combined = np.concatenate((masked, face96), axis=2).astype(np.float32) / 255.0
            img_batch.append(np.transpose(combined, (2, 0, 1)))  # [6, 96, 96]
            mel_batch.append(mel_chunks[fi][None, :, :])         # [1, 80, 16]
            crops_meta.append((fi, x1, y1, x2, y2))

        pred = w2l_sess.run(
            None,
            {
                in_src_name: np.stack(mel_batch, axis=0).astype(np.float32),
                in_tgt_name: np.stack(img_batch, axis=0).astype(np.float32),
            },
        )[0]  # [B, 3, 96, 96]

        for k, (fi, x1, y1, x2, y2) in enumerate(crops_meta):
            fr = timed_frames[fi].copy()
            p_bgr = np.clip(np.transpose(pred[k], (1, 2, 0)) * 255.0, 0, 255).astype(np.uint8)
            cw, ch = x2 - x1, y2 - y1
            p_resized = cv2.resize(p_bgr, (cw, ch), interpolation=cv2.INTER_CUBIC)

            # Optional GFPGAN face restoration for razor-sharp lips & teeth
            if gfp_sess is not None:
                # Composite Wav2Lip mouth onto original face crop before GFPGAN so upper face stays faithful
                orig_crop = fr[y1:y2, x1:x2]
                m_lo = create_lower_face_mask(cw, ch)
                pre_gfp = np.clip(
                    orig_crop.astype(np.float32) * (1.0 - m_lo) + p_resized.astype(np.float32) * m_lo,
                    0, 255
                ).astype(np.uint8)
                gfp_face = enhance_face_gfpgan(pre_gfp, gfp_sess)
                # Blend enhanced mouth/jaw cleanly back onto original frame
                blended = orig_crop.astype(np.float32) * (1.0 - m_lo) + gfp_face.astype(np.float32) * m_lo
                fr[y1:y2, x1:x2] = np.clip(blended, 0, 255).astype(np.uint8)
            else:
                orig_crop = fr[y1:y2, x1:x2]
                m_lo = create_lower_face_mask(cw, ch)
                blended = orig_crop.astype(np.float32) * (1.0 - m_lo) + p_resized.astype(np.float32) * m_lo
                fr[y1:y2, x1:x2] = np.clip(blended, 0, 255).astype(np.uint8)

            out_frames.append(fr)

    # Encode clean 30fps MP4
    fh, fw = out_frames[0].shape[:2]
    ff_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{fw}x{fh}", "-r", str(fps), "-i", "pipe:0",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16",
        "-pix_fmt", "yuv420p", str(out_path),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    for fr in out_frames:
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg encode failed for {sid}")
    print(f"  [OK] Saved lip-synced clip -> {out_path} ({out_path.stat().st_size / 1e6:.2f} MB)", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Run free local Wav2Lip-GAN + GFPGAN lip-sync on host scenes.")
    parser.add_argument("project", help="Project folder name under projects/ or full path")
    parser.add_argument("--scenes", nargs="+", default=None, help="Specific scene IDs (default: all uses_host=true veo scenes)")
    parser.add_argument("--no-gfpgan", action="store_true", help="Skip GFPGAN sharpening for faster preview")
    args = parser.parse_args()

    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project
    cfg = json.loads(BRAND_CFG_PATH.read_text(encoding="utf-8"))
    sb = json.loads((p / "storyboard.json").read_text(encoding="utf-8"))

    yunet_path = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
    w2l_path = MODELS_DIR / "wav2lip_gan.onnx"
    gfp_path = MODELS_DIR / "GFPGANv1.4.onnx"

    providers = ["CPUExecutionProvider"]
    w2l_sess = ort.InferenceSession(str(w2l_path), providers=providers)
    gfp_sess = None if args.no_gfpgan else ort.InferenceSession(str(gfp_path), providers=providers)

    target_ids = set(args.scenes) if args.scenes else None
    for sc in sb["scenes"]:
        if target_ids is not None:
            if sc["id"] not in target_ids:
                continue
        else:
            if not (sc.get("uses_host") and sc.get("mode") == "veo"):
                continue
        lipsync_scene(p, sc, cfg, w2l_sess, gfp_sess, yunet_path)


if __name__ == "__main__":
    main()
