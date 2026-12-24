#!/usr/bin/env python3
"""
One-command PV pipeline for Neon Bus: Hong Kong (香港小巴飛車).

Examples:
  # Validate clearances & generate PV priority block list (fast, headless):
  python3 tools/pv/render_pv.py --validate

  # Capture 5 preview stills per shot (fast visual scouting):
  python3 tools/pv/render_pv.py --stills

  # Render full 720p30 draft PV:
  python3 tools/pv/render_pv.py --draft

  # Re-render only one shot after updating a building block, then re-stitch:
  python3 tools/pv/render_pv.py --draft --shot=04_bus_stop

  # Render final 1080p60 master PV (with optional custom trailer music):
  python3 tools/pv/render_pv.py --master --music=/path/to/track.wav
"""

import argparse
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
GODOT_BIN = Path("/Applications/Godot.app/Contents/MacOS/Godot")
FFMPEG_BIN = Path(shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg")


def run_cmd(cmd, cwd=REPO_ROOT):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    if cmd[0] == GODOT_BIN:
        # SceneTree script errors can leave Godot idle, or exit successfully
        # without writing any frames. Never assemble an older cache in that case.
        with subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace") as proc:
            completed = False
            for line in proc.stdout:
                print(line, end="", flush=True)
                if line.startswith(("SHOT_DONE ", "STILLS_DONE ", "VALIDATION_SAVED ")):
                    completed = True
                # Metal can report a fence timeout during shader warmup and
                # continue. Require the completion markers and full frame set.
                if line.strip() == "ERROR: timeout waiting for fence":
                    continue
                if line.startswith(("SCRIPT ERROR:", "ERROR:")):
                    proc.terminate()
                    sys.exit("Godot failed while running the PV director.")
            if proc.wait():
                sys.exit(proc.returncode)
            if not completed:
                sys.exit("Godot stopped before producing output.")
        return
    res = subprocess.run([str(c) for c in cmd], cwd=str(cwd))
    if res.returncode != 0:
        sys.exit(res.returncode)


def load_storyboard(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_priority_blocks_md(report_path: Path, out_md: Path):
    if not report_path.exists():
        return
    data = json.loads(report_path.read_text(encoding="utf-8"))
    lines = [
        "# PV Priority Block List — Neon Bus: Hong Kong (香港小巴飛車)",
        "",
        "Auto-generated from `tools/pv/render_pv.py --validate`. Blocks are ranked by camera exposure and proximity across all PV shots.",
        "",
        "## Shot Clearance Summary",
        "",
        "| Shot ID | Duration (s) | Route (m) | Cam Inside | Cam Occluded | Bus Wall Hits | Tram Hits | Traffic Hits | Sightline |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for sid, sinfo in data.get("shots", {}).items():
        lines.append(
            f"| `{sid}` | {sinfo['duration']:.1f} | {sinfo['route_length_m']:.1f} | "
            f"{sinfo['cam_inside_samples']} | {sinfo['cam_occluded_samples']} | {sinfo['bus_wall_samples']} | {sinfo['tram_samples']} | "
            f"{sinfo['traffic_samples']} | {sinfo['sightline_target']} |"
        )
    lines += [
        "",
        "## Top Priority Blocks for Retexturing / Polish",
        "",
        "| Rank | Block | Score | Samples | Min Dist (m) | Visible In Shots |",
        "| ---: | :--- | ---: | ---: | ---: | :--- |",
    ]
    for idx, b in enumerate(data.get("priority_blocks", [])[:30], 1):
        shots_str = ", ".join(f"`{s}`" for s in b["shots"])
        lines.append(
            f"| {idx} | `{b['block']}` | {b['score']:.2f} | {b['samples']} | {b['min_dist_m']:.1f} | {shots_str} |"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote priority block report: {out_md}")


def _load_font(candidates, size: int):
    for path, idx in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
    return ImageFont.load_default()


def render_title_card_png(out_png: Path, width: int, height: int, closing=False):
    """Generates a crisp transparent PNG bilingual title overlay (no subtitle) for the Victoria Harbour reveal."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = height / 1080.0

    en_font = _load_font(
        [
            ("/System/Library/Fonts/Avenir Next.ttc", 0),
            ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
            ("/System/Library/Fonts/Helvetica.ttc", 0),
        ],
        int(round(72 * scale)),
    )
    cn_font = _load_font(
        [
            ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
            ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
            ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
        ],
        int(round(62 * scale)),
    )

    en_title = "NEON BUS: HONG KONG"
    cn_title = "香港小巴飛車"

    # Upper sky zone above Victoria Harbour & Kowloon skyline
    y_en = int(round(height * 0.14))
    y_cn = y_en + int(round(92 * scale))

    def draw_centered(draw_obj, text, y, font, fill):
        bbox = draw_obj.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        x = (width - tw) // 2
        draw_obj.text((x, y), text, font=font, fill=fill)
        return x, tw

    # Soft dark atmospheric halo behind letters for razor-sharp legibility against morning sky
    backdrop = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(backdrop)
    draw_centered(bdraw, en_title, y_en, en_font, (12, 22, 38, 175))
    draw_centered(bdraw, cn_title, y_cn, cn_font, (12, 22, 38, 175))
    backdrop = backdrop.filter(ImageFilter.GaussianBlur(radius=max(6, int(round(16 * scale)))))

    # Subtle warm sunset/neon amber rim glow
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    draw_centered(gdraw, en_title, y_en, en_font, (255, 200, 110, 145))
    draw_centered(gdraw, cn_title, y_cn, cn_font, (255, 130, 95, 165))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(3, int(round(8 * scale)))))

    # Crisp directional drop shadow
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    off = max(2, int(round(4 * scale)))
    draw_centered(sdraw, en_title, y_en + off, en_font, (8, 14, 24, 215))
    draw_centered(sdraw, cn_title, y_cn + off, cn_font, (8, 14, 24, 215))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(2, int(round(4 * scale)))))

    img = Image.alpha_composite(img, backdrop)
    img = Image.alpha_composite(img, shadow)
    img = Image.alpha_composite(img, glow)

    # Crisp foreground typography
    fdraw = ImageDraw.Draw(img)
    draw_centered(fdraw, en_title, y_en, en_font, (255, 250, 236, 255))
    draw_centered(fdraw, cn_title, y_cn, cn_font, (255, 226, 158, 255))

    if closing:
        credit_font = _load_font([("/System/Library/Fonts/Helvetica.ttc", 0)], round(25 * scale))
        for i, text in enumerate([
            "Map data © OpenStreetMap contributors   •   openstreetmap.org/copyright",
            "Survey and stops © Lands Department and Transport Department, HKSAR Government   •   DATA.GOV.HK",
            "Backdrop terrain   •   Copernicus DEM via Open-Meteo",
        ]):
            fdraw.text((width/2, height*(.864+.035*i)), text, font=credit_font,
                       anchor="mm", fill=(246,244,233,245), stroke_width=max(1,round(2*scale)),
                       stroke_fill=(6,14,23,200))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)


def _read_wav_mono(path: Path, target_rate: int = 44100):
    if not path.exists():
        return []
    with wave.open(str(path), "rb") as w:
        nch = w.getnchannels()
        sw = w.getsampwidth()
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        return []
    total = len(raw) // (2 * nch)
    samples = []
    for i in range(total):
        acc = 0.0
        for c in range(nch):
            val = struct.unpack_from("<h", raw, (i * nch + c) * 2)[0]
            acc += val / 32768.0
        samples.append(acc / nch)
    if rate == target_rate:
        return samples
    # Linear resample to target_rate
    out_len = max(1, int(round(len(samples) * target_rate / rate)))
    out = [0.0] * out_len
    ratio = (len(samples) - 1) / max(1, out_len - 1)
    for i in range(out_len):
        src = i * ratio
        i0 = int(src)
        i1 = min(len(samples) - 1, i0 + 1)
        f = src - i0
        out[i] = samples[i0] * (1.0 - f) + samples[i1] * f
    return out


def _synth_octopus_doot(rate: int = 44100):
    """Iconic crisp Hong Kong Octopus card 'doot' chime (short 2-tone clean beep)."""
    dur = 0.14
    n = int(dur * rate)
    out = [0.0] * n
    for i in range(n):
        t = i / rate
        env = min(1.0, t * 180.0) * math.exp(-t * 16.0)
        freq = 1568.0 if t < 0.045 else 2093.0
        out[i] = (math.sin(2.0 * math.pi * freq * t) + 0.18 * math.sin(4.0 * math.pi * freq * t)) * 0.35 * env
    return out


def _synth_soft_ambience(total_s: float, night_start_s: float, rate: int = 44100):
    """Gentle wind/harbour breeze in daytime transitioning to soft night drizzle."""
    rng = random.Random(42)
    n = int(total_s * rate)
    out = [0.0] * n
    lp = 0.0
    lp2 = 0.0
    for i in range(n):
        t = i / rate
        white = rng.uniform(-1.0, 1.0)
        lp += (white - lp) * 0.045
        lp2 += (lp - lp2) * 0.03
        # Smooth swell of gentle breeze & night rain texture
        breeze = lp2 * (0.045 + 0.015 * math.sin(2.0 * math.pi * 0.17 * t))
        night_blend = max(0.0, min(1.0, (t - night_start_s) / 4.0))
        drizzle = (lp - lp2) * 0.035 * night_blend
        out[i] = breeze + drizzle
    return out


TRANSITIONS = {"fade": "fade", "wipe": "wipeleft", "fadeblack": "fadeblack"}


def timeline(shots, default_duration):
    """One set of offsets for the video crossfades, engine and passenger cues."""
    offsets = []
    start = 0.0
    for i, shot in enumerate(shots):
        duration = float(shot["duration"])
        offsets.append((start, duration))
        start += duration
        if i + 1 < len(shots):
            transition = shot.get("transition_out", {})
            overlap = float(transition.get("duration", default_duration))
            if transition.get("type", "fade") not in TRANSITIONS:
                raise ValueError(f"Unknown transition on {shot['id']}")
            if not 0 < overlap < min(duration, float(shots[i + 1]["duration"])):
                raise ValueError(f"Invalid transition length on {shot['id']}")
            start -= overlap
    return offsets, start


def build_pv_audio(shots: list, shot_dirs: dict, out_wav: Path, music_path: Path, xfade_s: float):
    rate = 44100
    offsets, total_s = timeline(shots, xfade_s)
    total_samples = int(math.ceil(total_s * rate))
    mix = _synth_soft_ambience(total_s, max(0.0, total_s - 18.0), rate)
    if len(mix) < total_samples:
        mix.extend([0.0] * (total_samples - len(mix)))

    def add_clip(clip, start_s: float, gain: float = 1.0):
        s0 = int(round(start_s * rate))
        for j, val in enumerate(clip):
            idx = s0 + j
            if 0 <= idx < total_samples:
                mix[idx] += val * gain

    # Music bed: starts gently during the opening canyon, swells at the BotW reveal (~8-9s), fades cleanly at end
    music = _read_wav_mono(music_path, rate)
    if music:
        m_len = len(music)
        for i in range(total_samples):
            t = i / rate
            # Envelope: quiet intimate intro -> swell at BotW reveal (8s-12s) -> warm hold -> gentle outro fade
            if t < 6.5:
                vol = 0.24
            elif t < 11.5:
                u = (t - 6.5) / 5.0
                vol = 0.24 + 0.34 * (u * u * (3.0 - 2.0 * u))
            elif t > total_s - 4.5:
                u = max(0.0, (total_s - t) / 4.5)
                vol = 0.58 * (u * u * (3.0 - 2.0 * u))
            else:
                vol = 0.58
            mix[i] += music[i % m_len] * vol

    # Subtle continuous minibus engine hum (ducks during wide aerials/outro)
    eng = _read_wav_mono(REPO_ROOT / "assets/audio/engine.wav", rate)
    if eng:
        e_len = len(eng)
        for idx, s in enumerate(shots):
            t0, dur = offsets[idx]
            eng_gain = float(s.get("engine_gain", 0.14))
            if eng_gain <= 0.0:
                continue
            n_seg = int(dur * rate)
            base = int(t0 * rate)
            for j in range(n_seg):
                pos = base + j
                if pos >= total_samples:
                    break
                lt = j / rate
                fade = min(1.0, lt / 0.6) * min(1.0, (dur - lt) / 0.6)
                mix[pos] += eng[j % e_len] * eng_gain * max(0.0, fade)

    # Synchronized SFX stems from shot meta.json events
    sfx_bell = _read_wav_mono(REPO_ROOT / "assets/audio/bell.wav", rate)
    sfx_coin = _read_wav_mono(REPO_ROOT / "assets/audio/coin.wav", rate)
    sfx_horn = _read_wav_mono(REPO_ROOT / "assets/audio/horn.wav", rate)
    sfx_doot = _synth_octopus_doot(rate)

    for idx, s in enumerate(shots):
        t0, dur = offsets[idx]
        sid = s["id"]
        meta_p = shot_dirs[sid] / "meta.json"
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            for ev in meta.get("events", []):
                et = t0 + float(ev.get("t", 0.0))
                kind = ev.get("kind", "")
                if kind == "door_open" and sfx_bell:
                    add_clip(sfx_bell, et, 0.22)
                elif kind == "board":
                    add_clip(sfx_doot, et + 0.18, 0.28)
                elif kind == "alight" and sfx_coin:
                    add_clip(sfx_coin, et + 0.15, 0.14)
        for cue in s.get("sfx_cues", []):
            ct = t0 + float(cue.get("t", 0.0))
            ck = cue.get("kind", "")
            cg = float(cue.get("gain", 0.25))
            if ck == "bell" and sfx_bell:
                add_clip(sfx_bell, ct, cg)
            elif ck == "horn" and sfx_horn:
                add_clip(sfx_horn, ct, cg)
            elif ck == "doot":
                add_clip(sfx_doot, ct, cg)

    # Soft limiter & 16-bit stereo WAV export
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        frames = bytearray()
        for sample in mix:
            limited = math.tanh(sample * 1.15) * 0.92
            iv = int(max(-1.0, min(1.0, limited)) * 32767)
            frames.extend(struct.pack("<hh", iv, iv))
        w.writeframes(bytes(frames))
    print(f"Mixed PV audio ({total_s:.2f}s): {out_wav}")
    return total_s


def encode_shot_clip(shot_dir: Path, out_mp4: Path, fps: int, crf: int):
    meta = json.loads((shot_dir / "meta.json").read_text(encoding="utf-8"))
    ext = meta.get("format", "jpg")
    if meta["fps"] != fps:
        raise ValueError(f"Expected {fps} fps in {shot_dir}")
    for i in range(meta["frames"]):
        frame = shot_dir / f"frame_{i:05d}.{ext}"
        if not frame.is_file() or not frame.stat().st_size:
            raise FileNotFoundError(frame)
    pattern = str(shot_dir / f"frame_%05d.{ext}")
    run_cmd([
        FFMPEG_BIN, "-y",
        "-framerate", str(fps),
        "-i", pattern,
        "-frames:v", str(meta["frames"]),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", str(crf),
        "-preset", "medium",
        "-movflags", "+faststart",
        str(out_mp4),
    ])


def trailer_audio_args():
    # Apply programme loudness to the full mix, keeping quiet sections and
    # synchronized effects intact. Resample after the true-peak limiter.
    return ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000",
            "-c:a", "aac", "-b:a", "192k"]


def assemble_pv(sb: dict, out_dir: Path, fps: int, width: int, height: int, crf: int, music_path: Path, tag: str):
    shots = sb.get("shots", [])
    xfade_default = float(sb.get("default_xfade", 0.65))
    clips_dir = out_dir / f"clips_{tag}"
    clips_dir.mkdir(parents=True, exist_ok=True)

    shot_dirs = {}
    clip_paths = []
    for s in shots:
        sid = s["id"]
        sdir = out_dir / "shots" / sid
        if not (sdir / "meta.json").exists():
            print(f"ERROR: Missing rendered frames for shot '{sid}' in {sdir}", file=sys.stderr)
            sys.exit(1)
        meta = json.loads((sdir / "meta.json").read_text())
        expected = (width, height, fps, round(float(s["duration"]) * fps))
        if (meta["width"], meta["height"], meta["fps"], meta["frames"]) != expected:
            raise ValueError(f"Stale frames in {sdir}, re-render {sid} for {tag}")
        shot_dirs[sid] = sdir
        cmp4 = clips_dir / f"{sid}.mp4"
        encode_shot_clip(sdir, cmp4, fps, crf)
        clip_paths.append(cmp4)

    cards = []
    if sb.get("title_cards", True):
        reveal_title_png = out_dir / f"title_reveal_{width}x{height}.png"
        render_title_card_png(reveal_title_png, width, height)
        closing_png = out_dir / f"title_close_{width}x{height}.png"
        render_title_card_png(closing_png, width, height, closing=True)
        cards = [reveal_title_png, closing_png]

    # Build mixed audio track
    audio_wav = out_dir / f"pv_audio_{tag}.wav"
    offsets, cur_dur = timeline(shots, xfade_default)
    total_s = build_pv_audio(shots, shot_dirs, audio_wav, music_path, xfade_default)

    # Assemble video with transitions + fade-in/out + bilingual title on Victoria Harbour reveal
    # The shots are followed by the two overlays and the final mix.
    inputs = []
    for cp in clip_paths:
        inputs += ["-i", str(cp)]
    title_input_idx = len(clip_paths)
    for card in cards:
        inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{total_s:.3f}", "-i", str(card)]
    audio_input_idx = title_input_idx + len(cards)
    inputs += ["-i", str(audio_wav)]

    filters = []
    for i in range(len(clip_paths)):
        filters.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{i}]")

    last_v = "v0"
    for i in range(1, len(clip_paths)):
        tr = shots[i - 1].get("transition_out", {})
        ff_trans = TRANSITIONS[tr.get("type", "fade")]
        tr_dur = float(tr.get("duration", xfade_default))
        offset = offsets[i][0]
        nxt = f"xf{i}"
        filters.append(
            f"[{last_v}][v{i}]xfade=transition={ff_trans}:duration={tr_dur:.3f}:offset={offset:.3f}[{nxt}]"
        )
        last_v = nxt

    if cards:
        # Overlay bilingual title card during the BotW Victoria Harbour reveal (Shot 1 clear panorama hold)
        shot1_dur = float(shots[0]["duration"])
        shot1_xfade = float(shots[0].get("transition_out", {}).get("duration", xfade_default))
        title_start = max(1.0, shot1_dur - 4.9)
        title_fade_in = 1.2
        title_fade_out_start = max(title_start + 1.8, shot1_dur - shot1_xfade - 1.0)
        filters.append(
            f"[{title_input_idx}:v]format=rgba,"
            f"fade=t=in:st={title_start:.3f}:d={title_fade_in:.3f}:alpha=1,"
            f"fade=t=out:st={title_fade_out_start:.3f}:d=1.0:alpha=1[title_ov]"
        )
        filters.append(f"[{last_v}][title_ov]overlay=0:0:shortest=1[opening]")
        filters.append(f"[{title_input_idx+1}:v]format=rgba,fade=t=in:st={max(0.0, total_s-5.4):.3f}:d=0.9:alpha=1[end_card]")
        filters.append("[opening][end_card]overlay=0:0:shortest=1[v_titled]")
        last_v = "v_titled"
    filters.append(
        f"[{last_v}]fade=t=in:st=0:d=0.8,fade=t=out:st={max(0.1, cur_dur - 1.1):.3f}:d=1.1,format=yuv420p[vout]"
    )

    # A lighting or architecture review must never replace the full trailer.
    stem = "district_review" if sb.get("review_only") else "neon_bus_hk_pv"
    out_mp4 = out_dir / f"{stem}_{tag}.mp4"
    # Keep the last complete review available if the encoder is interrupted.
    temporary = out_mp4.with_suffix(".partial.mp4")
    run_cmd([
        FFMPEG_BIN, "-y",
        *inputs,
        "-filter_complex_threads", "4",
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", f"{audio_input_idx}:a",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", str(crf),
        "-preset", "slow" if tag == "master_1080p60" else "medium",
        *trailer_audio_args(),
        "-shortest",
        "-movflags", "+faststart",
        str(temporary),
    ])
    temporary.replace(out_mp4)
    label = "DISTRICT REVIEW" if sb.get("review_only") else "PV"
    print(f"\n=== {label} READY: {out_mp4} ({cur_dur:.1f}s @ {width}x{height} {fps}fps) ===")


def main():
    ap = argparse.ArgumentParser(description="Neon Bus: Hong Kong PV pipeline")
    ap.add_argument("--storyboard", default="tools/pv/storyboard.json")
    ap.add_argument("--out-dir", default="captures/pv")
    ap.add_argument("--shot", default="", help="Render only this shot ID")
    ap.add_argument("--validate", action="store_true", help="Run headless clearance validation & priority blocks")
    ap.add_argument("--stills", action="store_true", help="Capture 5 preview stills per shot (no assembly)")
    ap.add_argument("--draft", action="store_true", help="Render 1280x720 @ 30fps draft")
    ap.add_argument("--master", action="store_true", help="Render 1920x1080 @ 60fps master")
    ap.add_argument("--assemble-only", action="store_true", help="Skip Godot rendering; assemble existing shot frames")
    ap.add_argument("--music", default="assets/audio/bgm_afternoon.wav", help="Background music WAV path")
    args = ap.parse_args()

    sb_path = (REPO_ROOT / args.storyboard).resolve()
    out_dir = (REPO_ROOT / args.out_dir).resolve()
    music_path = (REPO_ROOT / args.music).resolve()
    sb = load_storyboard(sb_path)

    if not sb.get("shots"):
        ap.error("Storyboard has no shots")
    if args.shot and args.shot not in {s["id"] for s in sb["shots"]}:
        ap.error(f"Unknown shot {args.shot}")
    timeline(sb["shots"], float(sb.get("default_xfade", .65)))

    if args.assemble_only and (args.stills or args.validate):
        ap.error("--assemble-only requires a movie render mode")
    if args.draft and args.master:
        ap.error("Choose --draft or --master")
    if args.validate:
        cmd = [
            GODOT_BIN, "--headless", "--path", str(REPO_ROOT),
            "--script", "tools/pv/pv_director.gd", "--",
            f"--storyboard={args.storyboard}",
            f"--out-dir={out_dir}",
            "--validate",
        ]
        if args.shot:
            cmd.append(f"--shot={args.shot}")
        run_cmd(cmd)
        report = out_dir / "validation_report.json"
        write_priority_blocks_md(report, out_dir / "priority_blocks.md")
        results = json.loads(report.read_text())["shots"]
        expected = {args.shot} if args.shot else {s["id"] for s in sb["shots"]}
        if set(results) != expected or any(s["issues"] for s in results.values()):
            sys.exit(f"Clearance failed. See {report}")
        return

    if args.master:
        fps, width, height, crf, tag = 60, 1920, 1080, 16, "master_1080p60"
    else:
        fps, width, height, crf, tag = 30, 1280, 720, 19, "draft_720p30"

    if not args.assemble_only:
        cmd = [
            GODOT_BIN, "--fixed-fps", str(fps), "--path", str(REPO_ROOT),      # every frame the same time step, however busy the machine is
            "--script", "tools/pv/pv_director.gd", "--",
            f"--storyboard={args.storyboard}",
            f"--out-dir={out_dir}",
            f"--fps={fps}",
            f"--width={width}",
            f"--height={height}",
        ]
        if args.shot:
            cmd.append(f"--shot={args.shot}")
        if args.stills:
            cmd.append("--stills")
        run_cmd(cmd)

    if args.stills:
        print(f"Preview stills saved under {out_dir / 'shots'}")
        return

    # Assemble full PV if all shots exist (even when --shot was used to refresh one shot)
    all_present = all((out_dir / "shots" / s["id"] / "meta.json").exists() for s in sb.get("shots", []))
    if all_present:
        assemble_pv(sb, out_dir, fps, width, height, crf, music_path, tag)
    elif args.shot:
        # Encode standalone clip for single-shot inspection
        sdir = out_dir / "shots" / args.shot
        out_single = out_dir / f"shot_{args.shot}_{tag}.mp4"
        encode_shot_clip(sdir, out_single, fps, crf)
        print(f"Single shot clip ready: {out_single}")
    else:
        sys.exit("Incomplete shot cache, render the missing shots first.")


if __name__ == "__main__":
    main()
