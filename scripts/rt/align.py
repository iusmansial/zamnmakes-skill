"""Precision narration alignment: 48 kHz 24-bit PCM conversion, RMS phrase slicing, and SRT generation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import math
import re
import shutil
import subprocess
import numpy as np
import soundfile as sf
from .core import RATE, load
from .chapters import stamp


def _ffmpeg(*args):
    binary = shutil.which('ffmpeg')
    if not binary:
        raise SystemExit('FFmpeg is required on PATH for audio conversion.')
    cmd = [binary, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)]
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def to_pcm48(src, dest, *, channels=None):
    """Convert any FFmpeg-readable voice or score file into 48 kHz 24-bit PCM WAV."""
    src, dest = Path(src), Path(dest)
    if not src.is_file():
        raise FileNotFoundError(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ac = channels
    if ac is None:
        try:
            info = sf.info(src)
            ac = 1 if info.channels == 1 else 2
        except RuntimeError:
            ac = 1
    if ac not in (1, 2):
        raise ValueError('Channels must be 1 (mono) or 2 (stereo)')
    with TemporaryDirectory(dir=dest.parent) as td:
        tmp = Path(td) / 'pcm48.wav'
        _ffmpeg('-i', src, '-vn', '-sn', '-ar', RATE, '-ac', ac, '-c:a', 'pcm_s24le', tmp)
        tmp.replace(dest)
    return dest


def detect_phrases(wav_path, *, threshold_db=-38.0, min_silence=0.28, min_phrase=0.22,
                   pad=0.04, frame_ms=10.0, floor_db=-56.0):
    """Segment spoken phrases in a WAV file via frame-level RMS silence detection."""
    x, sr = sf.read(str(wav_path), always_2d=True, dtype='float32')
    if len(x) == 0:
        raise ValueError(f'Empty audio file: {wav_path}')
    duration = len(x) / sr
    mono = np.mean(x, axis=1)
    hop = max(1, round(sr * frame_ms / 1000.0))
    n_frames = max(1, math.ceil(len(mono) / hop))
    padded = np.zeros(n_frames * hop, dtype='float32')
    padded[:len(mono)] = mono
    rms = np.sqrt(np.mean(padded.reshape(n_frames, hop) ** 2, axis=1))
    peak_rms = float(rms.max())
    if peak_rms < 1e-5:
        raise ValueError(f'Silent audio file: {wav_path}')
    thresh = max(10 ** (floor_db / 20.0), peak_rms * (10 ** (threshold_db / 20.0)))
    active = rms >= thresh

    # Bridge interior silences shorter than min_silence so brief stops stay intact.
    min_sil_frames = max(1, round(min_silence / (hop / sr)))
    idx = np.flatnonzero(active)
    if len(idx) == 0:
        raise ValueError(f'No speech detected above threshold in {wav_path}')

    raw_spans = []
    start_f = int(idx[0])
    prev_f = int(idx[0])
    for f in idx[1:]:
        f = int(f)
        if f - prev_f - 1 >= min_sil_frames:
            raw_spans.append((start_f, prev_f + 1))
            start_f = f
        prev_f = f
    raw_spans.append((start_f, prev_f + 1))

    # Filter out tiny clicks shorter than min_phrase.
    min_phrase_frames = max(1, round(min_phrase / (hop / sr)))
    spans = [(a * hop / sr, min(duration, b * hop / sr))
             for a, b in raw_spans if (b - a) >= min_phrase_frames]
    if not spans:
        spans = [(raw_spans[0][0] * hop / sr, min(duration, raw_spans[-1][1] * hop / sr))]

    # Apply symmetric breathing pad without overlapping neighbors or exceeding duration.
    padded_spans = []
    for i, (a, b) in enumerate(spans):
        lo = max(0.0, a - pad)
        hi = min(duration, b + pad)
        if i > 0:
            prev_mid = 0.5 * (spans[i - 1][1] + a)
            lo = max(lo, prev_mid)
        if i + 1 < len(spans):
            next_mid = 0.5 * (b + spans[i + 1][0])
            hi = min(hi, next_mid)
        lo_r = math.floor(lo * 1000.0 + 0.5) / 1000.0
        hi_r = min(duration, math.floor(hi * 1000.0) / 1000.0)
        if hi_r <= lo_r:
            hi_r = min(duration, lo_r + 0.01)
        if hi_r > lo_r:
            seg = mono[round(lo_r * sr):round(hi_r * sr)]
            if len(seg) and float(np.abs(seg).max()) >= 1e-4:
                padded_spans.append((lo_r, hi_r))
    if not padded_spans:
        raise ValueError(f'No usable spoken phrases detected in {wav_path}')
    return padded_spans


def compute_timeline(phrases, target_seconds, *, lead_in=0.6, tail_out=2.0,
                     reveal_indices=None, reveal_pause=1.8, min_gap=0.18,
                     min_reveal_pause=1.4, max_reveal_pause=2.2):
    """Place 100% of spoken phrases at 1.0x cadence to hit target_seconds with quiet reveal pauses."""
    if not phrases:
        raise ValueError('At least one spoken phrase is required')
    if target_seconds <= 0:
        raise ValueError('target_seconds must be positive')

    spans = [(float(a), float(b)) for a, b in phrases]
    durations = [b - a for a, b in spans]
    if any(d <= 0 for d in durations):
        raise ValueError('Phrase durations must be positive')
    spoken = sum(durations)
    if spoken > target_seconds + 1e-6:
        raise ValueError(
            f'Spoken audio ({spoken:.2f}s) exceeds target runtime ({target_seconds:.2f}s). '
            'Cut words before speeding up speech.'
        )

    n = len(spans)
    headroom = max(0.0, target_seconds - spoken)
    min_inter = min_gap * max(0, n - 1)
    edge_budget = max(0.0, headroom - min_inter) if headroom > min_inter else headroom * 0.25
    edge_req = lead_in + tail_out
    if edge_req > 0 and edge_req > edge_budget:
        scale = edge_budget / edge_req
        eff_lead = lead_in * scale
        eff_tail = tail_out * scale
    else:
        eff_lead = lead_in
        eff_tail = tail_out

    gap_budget = max(0.0, target_seconds - spoken - eff_lead - eff_tail)

    # Select 1-2 intentional quiet breathing pauses before major emotional reveals.
    if reveal_indices is None:
        if n >= 6 and target_seconds >= 90.0:
            rev = sorted({max(1, min(n - 1, round(n * 0.36))),
                          max(1, min(n - 1, round(n * 0.72)))})
        elif n >= 3:
            rev = [max(1, min(n - 1, round(n * 0.70)))]
        else:
            rev = []
    else:
        rev = sorted({int(i) for i in reveal_indices if 1 <= int(i) < n})

    gaps = [0.0] * max(0, n - 1)
    if n > 1:
        rev_slots = [i - 1 for i in rev]
        std_slots = [i for i in range(n - 1) if i not in rev_slots]
        target_rev = max(min_reveal_pause, min(max_reveal_pause, float(reveal_pause)))

        if rev_slots:
            reserve_std = min(len(std_slots) * min_gap, gap_budget * 0.45)
            avail_rev = max(0.0, gap_budget - reserve_std)
            per_rev = min(target_rev, avail_rev / len(rev_slots)) if avail_rev > 0 else 0.0
            for slot in rev_slots:
                gaps[slot] = per_rev
            rem = max(0.0, gap_budget - per_rev * len(rev_slots))
        else:
            rem = gap_budget

        if std_slots:
            weights = [max(0.0, spans[s + 1][0] - spans[s][1]) + 0.35 for s in std_slots]
            w_sum = sum(weights) or float(len(std_slots))
            for slot, w in zip(std_slots, weights):
                gaps[slot] = rem * (w / w_sum)
        elif rev_slots and rem > 0:
            for slot in rev_slots:
                gaps[slot] += rem / len(rev_slots)

    narration = []
    pauses = []
    cursor = eff_lead
    for i, (lo, hi) in enumerate(spans):
        dur = hi - lo
        at = round(cursor, 3)
        if at + dur > target_seconds:
            at = max(0.0, math.floor((target_seconds - dur) * 1000.0) / 1000.0)
        narration.append([round(lo, 3), round(hi, 3), at])
        cursor = at + dur
        if i < n - 1:
            g = gaps[i]
            pauses.append({
                'before_phrase': i + 1,
                'at': round(cursor, 3),
                'duration': round(g, 3),
                'reveal': (i + 1) in rev,
            })
            cursor += g

    return narration, pauses


def slice_timeline(phrases, target_seconds, **kwargs):
    """Return the mix.json narration list [[src_start, src_end, timeline_at], ...]."""
    narration, _ = compute_timeline(phrases, target_seconds, **kwargs)
    return narration


def _wrap_caption(text, max_chars=46):
    words = ' '.join(text.split()).split()
    if not words:
        return ''
    line = ' '.join(words)
    if len(line) <= max_chars:
        return line
    best_split = None
    best_score = 10 ** 9
    for i in range(1, len(words)):
        a = ' '.join(words[:i])
        b = ' '.join(words[i:])
        score = abs(len(a) - len(b)) + max(0, len(a) - max_chars) * 4 + max(0, len(b) - max_chars) * 4
        if score < best_score:
            best_score = score
            best_split = (a, b)
    return '\n'.join(best_split) if best_split else line


def _split_script_lines(script):
    if isinstance(script, Path):
        text = script.read_text(encoding='utf-8-sig')
    elif isinstance(script, str):
        text = script
    else:
        return [' '.join(str(s).split()) for s in script if str(s).strip()]
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(raw_lines) > 1:
        return raw_lines
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]
    return sentences or [text.strip()]


def build_captions(narration, script=None, *, max_chars=46):
    """Build non-overlapping timecoded SRT captions mapped directly to narration segments."""
    if not narration:
        return '', []
    lines = _split_script_lines(script) if script is not None else [
        f'Line {i + 1}' for i in range(len(narration))
    ]
    n = len(narration)
    m = len(lines)

    if m == n:
        paired = lines
    elif m > n:
        # Pack extra lines proportionally across spoken segment durations.
        durs = [hi - lo for lo, hi, _ in narration]
        total_d = sum(durs) or float(n)
        word_counts = [max(1, len(ln.split())) for ln in lines]
        total_w = sum(word_counts)
        paired = []
        cursor = 0
        cum_d = 0.0
        for i, d in enumerate(durs):
            cum_d += d
            if i == n - 1:
                chunk = lines[cursor:]
            else:
                target_w = total_w * (cum_d / total_d)
                end = cursor + 1
                acc = sum(word_counts[:end])
                while end < m - (n - 1 - i) and acc < target_w:
                    end += 1
                    acc += word_counts[end - 1]
                chunk = lines[cursor:end]
                cursor = end
            paired.append(' '.join(chunk))
    else:
        # Spread fewer script lines across all narration slots by word proportion.
        words = ' '.join(lines).split()
        durs = [hi - lo for lo, hi, _ in narration]
        total_d = sum(durs) or float(n)
        paired = []
        cursor = 0
        cum_d = 0.0
        for i, d in enumerate(durs):
            cum_d += d
            if i == n - 1:
                chunk = words[cursor:]
            else:
                end = max(cursor + 1, round(len(words) * (cum_d / total_d)))
                end = min(end, len(words) - (n - 1 - i))
                chunk = words[cursor:end]
                cursor = end
            paired.append(' '.join(chunk) if chunk else '')

    cues = []
    last_end = 0
    for (lo, hi, at), text in zip(narration, paired):
        clean = _wrap_caption(text, max_chars=max_chars)
        if not clean:
            continue
        start_ms = max(last_end, round(at * 1000))
        end_ms = max(start_ms + 100, round((at + (hi - lo)) * 1000))
        cues.append((start_ms, end_ms, clean))
        last_end = end_ms

    blocks = [
        f'{i}\n{stamp(a)} --> {stamp(b)}\n{txt}\n'
        for i, (a, b, txt) in enumerate(cues, 1)
    ]
    return '\n'.join(blocks), cues


def align_narration(src_audio, project_dir, target_seconds, *, script=None,
                    reveal_indices=None, reveal_pause=1.8, lead_in=0.6, tail_out=2.0,
                    update_mix=False, channels=1, phrases=None, **detect_kwargs):
    """End-to-end voice alignment: PCM48 conversion, RMS slicing, pause insertion, and SRT export."""
    project_dir = Path(project_dir)
    voice_dir = project_dir / 'voice'
    voice_dir.mkdir(parents=True, exist_ok=True)
    wav_dest = voice_dir / 'voice.wav'
    # A bad or overlong take must not replace a previously aligned performance.
    with TemporaryDirectory(dir=voice_dir) as tmp:
        take = to_pcm48(src_audio, Path(tmp) / 'take.wav', channels=channels)
        if phrases is None:
            phrases = detect_phrases(take, **detect_kwargs)
        narration, pauses = compute_timeline(
            phrases, target_seconds,
            lead_in=lead_in, tail_out=tail_out,
            reveal_indices=reveal_indices, reveal_pause=reveal_pause,
        )
        take.replace(wav_dest)

    srt_dest = None
    srt_text = ''
    cue_count = 0
    if script is not None:
        srt_text, cue_list = build_captions(narration, script)
        srt_dest = voice_dir / 'captions.srt'
        srt_dest.write_text(srt_text, encoding='utf-8')
        cue_count = len(cue_list)

    if update_mix:
        mix_path = project_dir / 'mix.json'
        cfg = load(mix_path) if mix_path.is_file() else {'narration': [], 'events': []}
        cfg.pop('continuous_gain', None)
        cfg['narration'] = narration
        cfg['voice_target'] = float(target_seconds)
        mix_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    spoken = round(sum(hi - lo for lo, hi, _ in narration), 3)
    return {
        'wav': str(wav_dest),
        'srt': str(srt_dest) if srt_dest else None,
        'phrases': len(narration),
        'cues': cue_count,
        'spoken_seconds': spoken,
        'target_seconds': float(target_seconds),
        'narration': narration,
        'pauses': pauses,
        'reveal_pauses': [p for p in pauses if p['reveal']],
    }
