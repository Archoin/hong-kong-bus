"""
Generate the 3 selected cozy BGM tracks for Hong Kong Bus:
  - assets/audio/bgm_morning.wav   ('Sunlit Rhodes & Tea' — waking up in the morning)
  - assets/audio/bgm_afternoon.wav ('Midday Minibus Groove' — busy working in the afternoon)
  - assets/audio/bgm_night.wav     ('Skyline Glow' — night and high)
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bgm_synth import (
    CozyTrack,
    save_wav,
    synth_rhodes,
    synth_wurlitzer,
    synth_kalimba,
    synth_vibraphone,
    synth_flute,
    synth_warm_pad,
    synth_dream_lead,
    synth_brass_stab,
    synth_upright_bass,
    synth_funk_bass,
    synth_sub_synth_bass,
    synth_kick,
    synth_snare_brush,
    synth_snare_crisp,
    synth_rim,
    synth_hihat,
    synth_shaker,
    synth_woodblock,
)

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "audio")


def build_bgm_morning(out_path: str | None = None):
    """'Sunlit Rhodes & Tea' — Warm Lo-Fi Cozy Morning Jazz | 84 BPM | F Major | 16 bars (~45.7s)."""
    tr = CozyTrack(bpm=84, bars=16, beats_per_bar=4, swing=0.18, seed=101)
    chords = [
        (41, [53, 57, 60, 64, 67]),
        (38, [50, 53, 57, 60, 64]),
        (43, [55, 58, 62, 65, 69]),
        (36, [52, 58, 62, 64, 69]),
        (45, [57, 60, 64, 67, 71]),
        (38, [54, 57, 60, 64, 67]),
        (43, [55, 58, 62, 65, 69]),
        (36, [53, 55, 58, 62, 67]),
        (46, [58, 62, 65, 69, 72]),
        (45, [57, 60, 64, 67, 71]),
        (43, [55, 58, 62, 65, 69]),
        (41, [53, 57, 60, 64, 67]),
        (46, [58, 62, 65, 69, 72]),
        (45, [57, 60, 64, 67, 71]),
        (43, [55, 58, 62, 65, 69]),
        (36, [52, 58, 62, 64, 69]),
    ]
    for bar, (bass_root, voicing) in enumerate(chords):
        b = bar * 4.0
        tr.add_chord("music", synth_rhodes, voicing, b + 0.0, 2.4, vel=0.68, strum_ms=22.0, pan_spread=0.38, gain=0.95)
        if bar % 2 == 0:
            tr.add_chord("music", synth_rhodes, voicing[1:], b + 2.5, 1.4, vel=0.50, strum_ms=16.0, pan_spread=0.32, gain=0.80)
        else:
            tr.add_chord("music", synth_rhodes, voicing[1:], b + 3.0, 0.95, vel=0.54, strum_ms=14.0, pan_spread=0.32, gain=0.82)
        if bar >= 8:
            tr.add_chord("music", synth_warm_pad, [voicing[0], voicing[2], voicing[3]], b, 3.8,
                         vel=0.45, strum_ms=0.0, pan_spread=0.55, gain=0.42, brightness=1350.0)
        next_root = chords[(bar + 1) % 16][0]
        fifth = bass_root + 7 if bass_root + 7 <= 52 else bass_root - 5
        tr.add_note("dry", synth_upright_bass, bass_root, b + 0.0, 1.8, vel=0.80, pan=-0.05, gain=1.0)
        tr.add_note("dry", synth_upright_bass, fifth, b + 2.5, 0.9, vel=0.65, pan=-0.05, gain=0.90)
        approach = next_root - 1 if abs(next_root - bass_root) > 2 else next_root + 2
        tr.add_note("dry", synth_upright_bass, approach, b + 3.5, 0.45, vel=0.60, pan=-0.05, gain=0.85)
        tr.add_drum("dry", synth_kick(0.68, punchy=False), b + 0.0, pan=0.0, gain=0.78)
        if bar % 2 == 1:
            tr.add_drum("dry", synth_kick(0.50, punchy=False), b + 2.5, pan=0.0, gain=0.70)
        tr.add_drum("drums", synth_snare_brush(0.55, tr.rng), b + 1.0, pan=-0.12, gain=0.72)
        tr.add_drum("drums", synth_snare_brush(0.62, tr.rng), b + 3.0, pan=-0.12, gain=0.76)
        for step in range(8):
            vel_sh = 0.48 if step % 2 == 0 else 0.30
            tr.add_drum("drums", synth_shaker(vel_sh, tr.rng), b + step * 0.5, pan=0.28, gain=0.62)
        if bar in (7, 15):
            tr.add_drum("drums", synth_rim(0.55), b + 3.5, pan=0.15, gain=0.65)
            tr.add_drum("drums", synth_rim(0.45), b + 3.75, pan=0.22, gain=0.58)

    kalimba_melody = [
        (0.5, 72, 0.75, 0.72), (1.5, 76, 0.75, 0.78), (2.5, 74, 1.25, 0.75),
        (4.5, 72, 0.75, 0.70), (5.5, 69, 1.5, 0.76),
        (8.5, 70, 0.75, 0.72), (9.5, 72, 0.75, 0.76), (10.5, 74, 1.0, 0.80), (11.5, 72, 0.5, 0.68),
        (12.0, 69, 1.75, 0.74), (14.5, 67, 1.0, 0.66),
        (16.5, 72, 0.75, 0.74), (17.5, 76, 0.75, 0.80), (18.5, 79, 1.25, 0.82),
        (20.5, 76, 0.75, 0.74), (21.5, 74, 1.5, 0.76),
        (24.5, 72, 0.75, 0.72), (25.5, 74, 0.75, 0.76), (26.5, 72, 1.0, 0.74),
        (28.0, 69, 1.0, 0.72), (29.5, 67, 1.5, 0.70),
        (32.0, 77, 1.0, 0.78), (33.5, 76, 0.75, 0.74), (34.5, 74, 1.25, 0.78),
        (36.5, 72, 0.75, 0.74), (37.5, 76, 1.5, 0.80),
        (40.5, 74, 0.75, 0.76), (41.5, 72, 0.75, 0.72), (42.5, 70, 1.0, 0.74),
        (44.0, 69, 2.0, 0.76),
        (48.0, 77, 0.75, 0.78), (49.0, 79, 0.75, 0.82), (50.0, 76, 1.5, 0.78),
        (52.5, 74, 0.75, 0.74), (53.5, 72, 1.5, 0.76),
        (56.5, 70, 0.75, 0.72), (57.5, 72, 0.75, 0.76), (58.5, 74, 1.25, 0.78),
        (60.5, 72, 1.0, 0.72), (62.0, 69, 1.5, 0.68),
    ]
    for beat, note, dur, vel in kalimba_melody:
        tr.add_note("lead", synth_kalimba, note, beat, dur, vel=vel, pan=0.18, gain=0.95)
    for beat, note, dur, vel in [
        (35.0, 81, 1.5, 0.55), (39.0, 79, 1.5, 0.52), (45.5, 76, 2.0, 0.54),
        (51.0, 81, 1.5, 0.56), (55.0, 76, 1.5, 0.52), (61.0, 76, 2.2, 0.50),
    ]:
        tr.add_note("lead", synth_flute, note, beat, dur, vel=vel, pan=-0.22, gain=0.72, rng=tr.rng)

    audio = tr.render(reverb_mix=0.28, reverb_decay=0.76, lead_delay_beats=0.75, lead_delay_mix=0.18, vinyl=0.0022)
    save_wav(out_path or os.path.join(OUT_DIR, "bgm_morning.wav"), audio)


def build_bgm_afternoon(out_path: str | None = None):
    """'Midday Minibus Groove' — Upbeat Cozy Jazz-Funk / Shibuya-kei | 116 BPM | Bb Major | 16 bars (~33.1s)."""
    tr = CozyTrack(bpm=116, bars=16, beats_per_bar=4, swing=0.14, seed=201)
    chords = [
        (46, [58, 62, 65, 69, 72]),
        (43, [55, 58, 62, 65, 69]),
        (48, [55, 58, 62, 63, 67]),
        (41, [53, 57, 60, 63, 67]),
        (46, [58, 62, 65, 69, 72]),
        (43, [55, 59, 62, 65, 69]),
        (48, [55, 58, 62, 63, 67]),
        (41, [53, 58, 60, 63, 67]),
        (51, [58, 62, 63, 67, 70]),
        (41, [53, 57, 60, 63, 67]),
        (50, [57, 60, 62, 65, 69]),
        (43, [55, 58, 62, 65, 69]),
        (48, [55, 58, 62, 63, 67]),
        (41, [53, 57, 60, 63, 67]),
        (46, [58, 62, 65, 69, 72]),
        (41, [53, 57, 60, 63, 67]),
    ]
    for bar, (bass_root, voicing) in enumerate(chords):
        b = bar * 4.0
        for off, dur, vel in [(0.0, 0.45, 0.78), (0.75, 0.35, 0.62), (1.5, 0.65, 0.72), (2.5, 0.45, 0.74), (3.5, 0.40, 0.66)]:
            tr.add_chord("music", synth_wurlitzer, voicing[:4], b + off, dur,
                         vel=vel, strum_ms=8.0, pan_spread=0.35, gain=0.88)
        next_root = chords[(bar + 1) % 16][0]
        r_low = bass_root - 12 if bass_root >= 48 else bass_root
        fifth = r_low + 7
        tr.add_note("dry", synth_funk_bass, r_low, b + 0.0, 0.45, vel=0.88, gain=1.0)
        tr.add_note("dry", synth_funk_bass, r_low + 12, b + 0.75, 0.35, vel=0.72, gain=0.88)
        tr.add_note("dry", synth_funk_bass, r_low, b + 1.5, 0.55, vel=0.82, gain=0.96)
        tr.add_note("dry", synth_funk_bass, fifth, b + 2.5, 0.45, vel=0.78, gain=0.92)
        tr.add_note("dry", synth_funk_bass, next_root - 12 if next_root >= 48 else next_root - 2, b + 3.5, 0.40, vel=0.74, gain=0.88)
        tr.add_drum("dry", synth_kick(0.84, punchy=True), b + 0.0, gain=0.88)
        tr.add_drum("dry", synth_kick(0.72, punchy=True), b + 1.5, gain=0.80)
        tr.add_drum("dry", synth_kick(0.78, punchy=True), b + 2.5, gain=0.84)
        tr.add_drum("drums", synth_snare_crisp(0.76, tr.rng), b + 1.0, pan=-0.08, gain=0.82)
        tr.add_drum("drums", synth_snare_crisp(0.82, tr.rng), b + 3.0, pan=-0.08, gain=0.86)
        for step in range(8):
            is_open = (step == 7 and bar % 2 == 1)
            tr.add_drum("drums", synth_hihat(0.56 if step % 2 == 0 else 0.38, open_hat=is_open, rng=tr.rng),
                        b + step * 0.5, pan=0.26, gain=0.74)
        if bar >= 8:
            tr.add_drum("drums", synth_woodblock(0.52, high=True), b + 0.5, pan=-0.30, gain=0.62)
            tr.add_drum("drums", synth_woodblock(0.46, high=False), b + 2.25, pan=0.32, gain=0.58)
        if bar in (7, 15):
            tr.add_drum("drums", synth_snare_crisp(0.60, tr.rng), b + 3.5, pan=-0.05, gain=0.72)
            tr.add_drum("drums", synth_snare_crisp(0.72, tr.rng), b + 3.75, pan=0.05, gain=0.78)
        if bar in (3, 7, 11, 15):
            tr.add_chord("music", synth_brass_stab, [voicing[1], voicing[2], voicing[3]], b + 2.5, 0.5,
                         vel=0.66, strum_ms=4.0, pan_spread=0.45, gain=0.72)
            tr.add_chord("music", synth_brass_stab, [voicing[1], voicing[2], voicing[3]], b + 3.5, 0.45,
                         vel=0.72, strum_ms=4.0, pan_spread=0.45, gain=0.76)

    mel = [
        (0.0, 74, 0.5, 0.80), (0.5, 77, 0.5, 0.84), (1.0, 82, 0.75, 0.88), (2.0, 79, 0.5, 0.78), (2.5, 77, 1.0, 0.82),
        (4.5, 74, 0.5, 0.76), (5.0, 77, 0.5, 0.80), (5.5, 74, 0.75, 0.78), (6.5, 70, 1.0, 0.76),
        (8.0, 72, 0.5, 0.78), (8.5, 74, 0.5, 0.80), (9.0, 75, 0.75, 0.84), (10.0, 74, 0.5, 0.76), (10.5, 72, 0.75, 0.78),
        (12.0, 77, 1.25, 0.84), (13.5, 74, 0.75, 0.76),
        (16.0, 74, 0.5, 0.80), (16.5, 77, 0.5, 0.84), (17.0, 82, 0.75, 0.88), (18.0, 84, 0.75, 0.90), (19.0, 82, 0.75, 0.84),
        (20.0, 79, 0.75, 0.82), (21.0, 77, 0.5, 0.78), (21.5, 74, 1.25, 0.80),
        (24.0, 75, 0.5, 0.80), (24.5, 77, 0.5, 0.82), (25.0, 79, 0.75, 0.84), (26.0, 77, 0.5, 0.78), (26.5, 75, 0.75, 0.78),
        (28.0, 74, 1.0, 0.80), (29.5, 72, 1.25, 0.76),
        (32.0, 79, 0.75, 0.86), (33.0, 82, 0.5, 0.86), (33.5, 84, 0.75, 0.90), (34.5, 82, 1.0, 0.84),
        (36.0, 81, 0.75, 0.84), (37.0, 79, 0.5, 0.80), (37.5, 77, 1.25, 0.82),
        (40.0, 77, 0.5, 0.82), (40.5, 79, 0.5, 0.84), (41.0, 81, 0.75, 0.86), (42.0, 79, 0.5, 0.80), (42.5, 77, 0.75, 0.80),
        (44.0, 74, 1.5, 0.82), (46.0, 77, 0.75, 0.78),
        (48.0, 75, 0.5, 0.80), (48.5, 79, 0.5, 0.84), (49.0, 82, 0.75, 0.86), (50.0, 79, 0.5, 0.80), (50.5, 75, 0.75, 0.78),
        (52.0, 77, 0.75, 0.84), (53.0, 81, 0.5, 0.86), (53.5, 79, 1.0, 0.82),
        (56.0, 77, 0.5, 0.82), (56.5, 74, 0.5, 0.78), (57.0, 77, 0.75, 0.84), (58.0, 82, 1.25, 0.88),
        (60.5, 79, 0.75, 0.80), (61.5, 77, 1.0, 0.78),
    ]
    for beat, note, dur, vel in mel:
        tr.add_note("lead", synth_vibraphone, note, beat, dur, vel=vel, pan=0.14, gain=0.96)
        if beat >= 32.0:
            tr.add_note("lead", synth_kalimba, note, beat, dur * 0.7, vel=vel * 0.58, pan=-0.18, gain=0.68)

    audio = tr.render(reverb_mix=0.20, reverb_decay=0.66, lead_delay_beats=0.5, lead_delay_mix=0.14)
    save_wav(out_path or os.path.join(OUT_DIR, "bgm_afternoon.wav"), audio)


def build_bgm_night(out_path: str | None = None):
    """'Skyline Glow (Cozy House)' — Euphoric Cozy Lo-Fi House | 118 BPM | C Minor / Eb Major | 16 bars (~32.5s)."""
    tr = CozyTrack(bpm=118, bars=16, beats_per_bar=4, swing=0.0, seed=302)
    chords = [
        (36, [55, 58, 60, 63, 67]),
        (44, [56, 60, 63, 67, 70]),
        (39, [55, 58, 62, 63, 67]),
        (46, [56, 58, 63, 65, 67]),
        (36, [55, 58, 60, 63, 67]),
        (44, [56, 60, 63, 67, 70]),
        (41, [53, 56, 60, 63, 67]),
        (43, [55, 58, 62, 65, 67]),
        (44, [56, 60, 63, 67, 70]),
        (46, [56, 58, 62, 65, 67]),
        (36, [55, 58, 60, 63, 67]),
        (39, [55, 58, 62, 63, 67]),
        (41, [53, 56, 60, 63, 67]),
        (43, [55, 58, 62, 65, 69]),
        (44, [56, 60, 63, 67, 70]),
        (46, [56, 58, 62, 65, 67]),
    ]
    for bar, (bass_root, voicing) in enumerate(chords):
        b = bar * 4.0
        tr.add_chord("music", synth_warm_pad, [voicing[0], voicing[2], voicing[3], voicing[4]], b + 0.0, 3.9,
                     vel=0.60, strum_ms=0.0, pan_spread=0.65, gain=0.56, brightness=2100.0)
        tr.add_chord("music", synth_rhodes, voicing, b + 0.0, 1.8, vel=0.68, strum_ms=10.0, pan_spread=0.45, gain=0.88)
        tr.add_chord("music", synth_rhodes, voicing, b + 2.5, 1.4, vel=0.60, strum_ms=10.0, pan_spread=0.45, gain=0.82)
        arp_seq = [voicing[1] + 12, voicing[2] + 12, voicing[3] + 12, voicing[4] + 12,
                   voicing[3] + 12, voicing[2] + 12, voicing[4] + 12, voicing[3] + 12]
        for i, an in enumerate(arp_seq):
            if bar >= 8 or i % 2 == 0:
                tr.add_note("music", synth_kalimba, an, b + i * 0.5, 0.55,
                            vel=0.46 if i % 2 == 0 else 0.36, pan=-0.35 + (i % 4) * 0.23, gain=0.68)
        r = bass_root - 12 if bass_root >= 44 else bass_root
        for off, dur, vel in [(0.5, 0.45, 0.74), (1.5, 0.45, 0.72), (2.5, 0.45, 0.76), (3.5, 0.45, 0.70)]:
            tr.add_note("dry", synth_sub_synth_bass, r, b + off, dur, vel=vel, gain=0.74)
        tr.add_note("dry", synth_sub_synth_bass, r + 7, b + 3.0, 0.40, vel=0.66, gain=0.68)
        for beat_i in range(4):
            tr.add_drum("dry", synth_kick(0.76, punchy=True), b + beat_i, gain=0.76)
        tr.add_drum("drums", synth_snare_crisp(0.72, tr.rng), b + 1.0, pan=-0.04, gain=0.78)
        tr.add_drum("drums", synth_snare_crisp(0.76, tr.rng), b + 3.0, pan=0.04, gain=0.80)
        for beat_i in range(4):
            tr.add_drum("drums", synth_hihat(0.56, open_hat=True, rng=tr.rng), b + beat_i + 0.5, pan=0.25, gain=0.72)
            tr.add_drum("drums", synth_shaker(0.36, tr.rng), b + beat_i + 0.25, pan=-0.28, gain=0.58)
            tr.add_drum("drums", synth_shaker(0.42, tr.rng), b + beat_i + 0.75, pan=-0.24, gain=0.62)

    mel = [
        (0.5, 79, 1.0, 0.82), (2.0, 77, 0.75, 0.78), (3.0, 75, 0.75, 0.80),
        (4.5, 79, 1.25, 0.84), (6.5, 82, 1.25, 0.88),
        (8.5, 79, 1.0, 0.82), (10.0, 77, 0.75, 0.78), (11.0, 75, 0.75, 0.78),
        (12.0, 74, 2.25, 0.80),
        (16.5, 79, 1.0, 0.84), (18.0, 82, 0.75, 0.86), (19.0, 84, 0.75, 0.90),
        (20.5, 82, 1.25, 0.86), (22.5, 79, 1.25, 0.84),
        (24.5, 77, 1.0, 0.82), (26.0, 79, 0.75, 0.84), (27.0, 75, 0.75, 0.80),
        (28.0, 74, 2.25, 0.80),
        (32.0, 84, 1.25, 0.90), (33.5, 82, 0.75, 0.86), (34.5, 79, 1.25, 0.86),
        (36.0, 82, 1.25, 0.88), (37.5, 86, 0.75, 0.92), (38.5, 84, 1.25, 0.90),
        (40.0, 87, 1.5, 0.92), (42.0, 84, 0.75, 0.86), (43.0, 82, 0.75, 0.84),
        (44.0, 79, 2.5, 0.86),
        (48.0, 80, 1.0, 0.86), (49.5, 82, 0.75, 0.88), (50.5, 84, 1.25, 0.90),
        (52.0, 82, 1.25, 0.86), (53.5, 79, 1.5, 0.84),
        (56.0, 80, 1.0, 0.86), (57.5, 79, 0.75, 0.82), (58.5, 77, 1.25, 0.82),
        (60.0, 77, 2.25, 0.82),
    ]
    for beat, note, dur, vel in mel:
        tr.add_note("lead", synth_dream_lead, note, beat, dur, vel=vel, pan=0.06, gain=1.18, brightness=3500.0)

    audio = tr.render(
        reverb_mix=0.32, reverb_decay=0.78,
        lead_delay_beats=0.75, lead_delay_mix=0.22,
        sidechain_beats=1.0, sidechain_depth=0.42,
        vinyl=0.0020,
    )
    save_wav(out_path or os.path.join(OUT_DIR, "bgm_night.wav"), audio)


def build_all():
    t0 = time.time()
    for fn in [build_bgm_morning, build_bgm_afternoon, build_bgm_night]:
        fn()
    print(f"Built 3 cozy BGM tracks in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    build_all()
