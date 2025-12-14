import json
from pathlib import Path

import numpy as np
import pandas as pd
import pretty_midi
from music21 import converter, chord, stream


def load_midi(path: str) -> pretty_midi.PrettyMIDI:
    return pretty_midi.PrettyMIDI(path)


def extract_note_events(pm: pretty_midi.PrettyMIDI):
    events = []
    for track_idx, inst in enumerate(pm.instruments):
        # 如果是鼓轨道，用单独标签，避免被当成小提琴、钢琴等旋律乐器
        if inst.is_drum:
            instrument_name = "Drums"
        else:
            try:
                instrument_name = pretty_midi.program_to_instrument_name(inst.program)
            except Exception:
                instrument_name = f"Program_{inst.program}"
        for note in inst.notes:
            events.append({
                "t": float(note.start),
                "type": "note_on",
                "pitch": int(note.pitch),
                "vel": int(note.velocity),
                "dur": float(note.end - note.start),
                "track": int(track_idx),
                "instrument": instrument_name,
                # 先占位，后面再填
                "chord": None,
                "tempo": None,
            })
    events.sort(key=lambda e: e["t"])
    return events


def build_time_grid(pm: pretty_midi.PrettyMIDI, subdivision: int = 4):
    """按拍子建立时间网格；subdivision=4 表示 1 拍划分为 4 份（16 分音符）"""
    # 取 tempo map
    tempo_changes, tempi = pm.get_tempo_changes()  # times, tempi(bpm)
    duration = pm.get_end_time()

    # 简单做法：用整首曲子的平均 tempo
    avg_tempo = float(np.average(tempi))
    seconds_per_beat = 60.0 / avg_tempo
    step = seconds_per_beat / subdivision

    grid = np.arange(0, duration + step, step)
    return grid, avg_tempo


def compute_rhythm_density(events, grid, window_size: int = 1):
    """
    计算节拍密度：每个栅格点附近 window_size 个步长内的 note_on 数量
    """
    times = np.array([e["t"] for e in events])
    densities = []

    step = grid[1] - grid[0]
    half_window = window_size * step / 2

    for t in grid:
        mask = (times >= t - half_window) & (times < t + half_window)
        densities.append(mask.sum())

    return np.array(densities)


def compute_velocity_curve(events, grid, window_size: int = 4):
    """力度曲线：用滑动窗口对 velocity 做平均"""
    times = np.array([e["t"] for e in events])
    vels = np.array([e["vel"] for e in events])
    vel_curve = []

    step = grid[1] - grid[0]
    half_window = window_size * step / 2

    for t in grid:
        mask = (times >= t - half_window) & (times < t + half_window)
        if mask.any():
            vel_curve.append(float(vels[mask].mean()))
        else:
            vel_curve.append(0.0)
    return np.array(vel_curve)


def compute_melody_contour(events, grid):
    """
    非严格：选择平均力度最高的轨道当主旋律，按时间排序输出音高轨迹。
    返回与 grid 等长的 pitch（无音符时设为 NaN）。
    """
    df = pd.DataFrame(events)
    # 找平均力度最高的轨道
    track_stats = df.groupby("track")["vel"].mean()
    melody_track = int(track_stats.idxmax())

    mel_notes = df[df["track"] == melody_track].sort_values("t")
    mel_times = mel_notes["t"].to_numpy()
    mel_pitch = mel_notes["pitch"].to_numpy()

    contour = np.full_like(grid, fill_value=np.nan, dtype=float)

    # 简单方法：在 note 起始最近的栅格点上填 pitch，之后保持到下一音符
    current_pitch = np.nan
    note_idx = 0
    for i, t in enumerate(grid):
        while note_idx < len(mel_times) and mel_times[note_idx] <= t:
            current_pitch = mel_pitch[note_idx]
            note_idx += 1
        contour[i] = float(current_pitch) if not np.isnan(current_pitch) else np.nan
    return contour


def annotate_chords_with_music21(midi_path: str, grid):
    """
    用 music21 做简单和弦识别，返回与 grid 等长的 chord label 列表。
    注意：music21 节拍和时间轴可能与 pretty_midi 有细微差异，先用简单版本。
    """
    s = converter.parse(midi_path)
    # 展开所有部分成一个平面流
    flat = s.chordify()
    # 构建一个基于时间（quarterLength）的列表
    chords_by_time = []
    for el in flat.recurse().getElementsByClass(chord.Chord):
        chords_by_time.append((float(el.offset), el))

    # 将 music21 的 offset 映射到秒（非常粗糙：用全局 tempo 近似）
    # 更严谨做法是从 MIDI 读取 tempo map 后换算 quarterLength -> 秒
    if len(chords_by_time) == 0:
        return [None] * len(grid)

    # 这里假设 1 quarter note = 1 beat，和 pretty_midi 的 avg_tempo 一致
    # 所以只把 offset 当作“拍”，与 grid 的索引粗略对齐
    # 简化：将 offset 线性映射到 [0, duration]
    offsets = np.array([t for t, _ in chords_by_time])
    min_off, max_off = offsets.min(), offsets.max()
    duration = grid[-1]
    if max_off == min_off:
        offset_to_time = lambda off: 0.0
    else:
        offset_to_time = lambda off: (off - min_off) / (max_off - min_off) * duration

    chord_times = np.array([offset_to_time(t) for t, _ in chords_by_time])

    labels = []
    idx = 0
    for t in grid:
        while idx + 1 < len(chord_times) and chord_times[idx + 1] <= t:
            idx += 1
        ch = chords_by_time[idx][1]
        # 有些情况下只有单音，commonName 会是 "note" —— 这种就不当作和弦
        name = ch.commonName
        if not name or (isinstance(name, str) and name.lower() == "note"):
            try:
                root = ch.root()
                name = root.name if root is not None else None
            except Exception:
                name = None
        labels.append(name)
    return labels


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F",
              "F#", "G", "G#", "A", "A#", "B"]

CHORD_TEMPLATES = {
    # 三和弦
    "maj":  [0, 4, 7],
    "min":  [0, 3, 7],
    "dim":  [0, 3, 6],
    "aug":  [0, 4, 8],
    # 七和弦
    "dom7": [0, 4, 7, 10],   # 属七
    "maj7": [0, 4, 7, 11],   # 大七
    "min7": [0, 3, 7, 10],   # 小七
    "hdim7": [0, 3, 6, 10],  # 半减七
}

CHORD_QUALITY_LABEL = {
    "maj": "major",
    "min": "minor",
    "dim": "diminished",
    "aug": "augmented",
    "dom7": "dominant 7",
    "maj7": "major 7",
    "min7": "minor 7",
    "hdim7": "half-diminished 7",
}


def classify_chord_from_pitches(pitch_classes: set[int]) -> str | None:
    """
    纯数学规则的和弦识别：
    - 输入为 pitch class 集合（0-11，不区分八度）
    - 遍历 12 个根音 + 各种和弦模板，计算匹配度
    - 返回类似 'E major', 'C minor 7' 这样的标签；匹配度太低则返回 None
    """
    if len(pitch_classes) < 2:
        return None

    pcs = set(pitch_classes)

    # 只在当前实际出现的音里选根音，更符合“轮流把每个音当 root”的直觉
    best_score = None
    best_root = None
    best_quality = None

    for root in pcs:
        for quality, intervals in CHORD_TEMPLATES.items():
            templ = {(root + iv) % 12 for iv in intervals}
            matches = len(pcs & templ)
            if quality in ("maj", "min", "dim", "aug"):
                # 三和弦至少要有 2 个匹配音
                if matches < 2:
                    continue
            else:
                # 七和弦至少有 3 个音（允许缺一个）
                if matches < 3:
                    continue

            extra = len(pcs - templ)
            missing = len(templ - pcs)
            # 简单评分：匹配多加分，额外/缺失音减分
            score = matches * 2 - extra - missing

            if best_score is None or score > best_score:
                best_score = score
                best_root = root
                best_quality = quality

    if best_score is None or best_score <= 0 or best_root is None or best_quality is None:
        return None

    root_name = NOTE_NAMES[best_root]
    quality_label = CHORD_QUALITY_LABEL.get(best_quality, best_quality)
    return f"{root_name} {quality_label}"


def annotate_chords_from_events(
    events,
    grid,
    min_notes_for_chord: int = 2,
    min_note_duration: float = 0.03,
    window_multiplier: float = 2.0,
    min_fraction_in_window: float = 0.2,
):
    """
    更精细的基于事件的和弦识别：
    - 完全忽略鼓轨（instrument == "Drums"）
    - 在每个时间栅格点 t 上收集「当前正在发声」的音符集合
    - 使用 music21.chord.Chord(pitches) 识别和弦类型（major/minor/diminished/dominant seventh 等）
    - 如果音符数量 < min_notes_for_chord，则认为没有和弦（返回 None）
    """
    if not events:
        return [None] * len(grid)

    # 只看非鼓音符，并过滤掉极短的“经过音”
    pitched_events = [
        e
        for e in events
        if e.get("instrument") != "Drums" and e.get("dur", 0.0) >= min_note_duration
    ]
    if not pitched_events:
        # 整首都是鼓，没有和弦
        return [None] * len(grid)

    starts = np.array([e["t"] for e in pitched_events], dtype=float)
    ends = np.array([e["t"] + e["dur"] for e in pitched_events], dtype=float)
    pitches = np.array([e["pitch"] for e in pitched_events], dtype=int)

    labels: list[str | None] = []
    if len(grid) < 2:
        return [None] * len(grid)

    step = float(grid[1] - grid[0])
    window = step * window_multiplier
    half_window = window / 2.0

    for t in grid:
        # 查看在 [t - half_window, t + half_window] 内与窗口有重叠的音符
        win_start = t - half_window
        win_end = t + half_window
        mask = (starts < win_end) & (ends > win_start)
        idxs = np.where(mask)[0]

        if idxs.size == 0:
            labels.append(None)
            continue

        # 计算每个 pitch 在窗口中的重叠时长，作为权重
        pitch_durations = {}
        for i in idxs:
            overlap_start = max(starts[i], win_start)
            overlap_end = min(ends[i], win_end)
            dur = max(0.0, overlap_end - overlap_start)
            if dur <= 0.0:
                continue
            p = int(pitches[i])
            pitch_durations[p] = pitch_durations.get(p, 0.0) + dur

        if not pitch_durations:
            labels.append(None)
            continue

        # 只保留在窗口内占比足够大的音，弱化短暂经过音
        threshold = window * min_fraction_in_window
        active_pitches = [
            p for p, d in pitch_durations.items() if d >= threshold
        ]

        if len(active_pitches) < min_notes_for_chord:
            labels.append(None)
            continue

        # 转为 pitch class（0-11，不区分八度）
        pcs = {p % 12 for p in active_pitches}
        name = classify_chord_from_pitches(pcs)
        labels.append(name)

    return labels


def assign_chords_to_events(events, grid, chord_labels):
    """
    按时间把栅格上的 chord label 映射回每个 note 事件，
    这样 events.json 里的 "chord" 字段就不再是 null。
    """
    grid = np.asarray(grid)
    n = len(grid)
    for e in events:
        t = e["t"]
        # 找到 t 所在/之前的最近栅格点索引
        idx = int(np.searchsorted(grid, t, side="right") - 1)
        if idx < 0:
            idx = 0
        elif idx >= n:
            idx = n - 1
        e["chord"] = chord_labels[idx]


def compute_chord_segments(grid, chord_labels):
    """
    把按时间栅格的 chord_labels 合并成连续区间：
    返回形如 [{start, end, chord}, ...]，便于后续做和弦进行分析。
    """
    segments = []
    if not grid.size or not chord_labels:
        return segments

    current_chord = chord_labels[0]
    start_t = float(grid[0])

    for i in range(1, len(grid)):
        t = float(grid[i])
        ch = chord_labels[i]
        # 当和弦发生变化（包括 None <-> 非 None）时，结束前一个区间
        if ch != current_chord:
            segments.append({
                "start": start_t,
                "end": t,
                "chord": current_chord,
            })
            current_chord = ch
            start_t = t

    # 收尾
    segments.append({
        "start": start_t,
        "end": float(grid[-1]),
        "chord": current_chord,
    })
    return segments


def compute_beats(pm: pretty_midi.PrettyMIDI):
    """
    根据 MIDI 的节拍信息划分拍子（使用 beats）。
    返回 [{index, start, end}, ...]。
    """
    beats = pm.get_beats()
    beat_segments = []
    if beats is None or len(beats) == 0:
        # 如果没有 beat 信息，就退化为整首一个“超级拍子”
        beat_segments.append({
            "index": 0,
            "start": 0.0,
            "end": float(pm.get_end_time()),
        })
        return beat_segments

    end_time = float(pm.get_end_time())
    for i, start in enumerate(beats):
        start_t = float(start)
        if i + 1 < len(beats):
            end_t = float(beats[i + 1])
        else:
            end_t = end_time
        beat_segments.append({
            "index": i,
            "start": start_t,
            "end": end_t,
        })
    return beat_segments


def compute_beat_chords(grid, chord_labels, beats):
    """
    基于已有的栅格级 chord_labels，按拍子 majority vote 得到每个拍子的主和弦。
    返回 [{index, start, end, chord}, ...]。
    """
    grid = np.asarray(grid)
    beat_chords = []
    if grid.size == 0:
        return beat_chords

    for b in beats:
        start = b["start"]
        end = b["end"]
        # 找到落在该拍子内的所有栅格索引
        mask = (grid >= start) & (grid < end)
        idxs = np.where(mask)[0]
        if idxs.size == 0:
            chord_val = None
        else:
            # 对该拍子内的和弦做多数投票，忽略 None
            from collections import Counter

            vals = [chord_labels[i] for i in idxs if chord_labels[i] is not None]
            if not vals:
                chord_val = None
            else:
                counter = Counter(vals)
                chord_val, _ = counter.most_common(1)[0]

        beat_chords.append({
            "index": b["index"],
            "start": start,
            "end": end,
            "chord": chord_val,
        })

    return beat_chords


def compute_measures(pm: pretty_midi.PrettyMIDI):
    """
    根据 MIDI 的节拍信息划分小节（使用 downbeats）。
    返回 [{index, start, end}, ...]。
    """
    downbeats = pm.get_downbeats()
    measures = []
    if downbeats is None or len(downbeats) == 0:
        # 如果没有 downbeat 信息，就退化为整首一个"超级小节"
        measures.append({
            "index": 0,
            "start": 0.0,
            "end": float(pm.get_end_time()),
        })
        return measures

    end_time = float(pm.get_end_time())
    for i, start in enumerate(downbeats):
        start_t = float(start)
        if i + 1 < len(downbeats):
            end_t = float(downbeats[i + 1])
        else:
            end_t = end_time
        measures.append({
            "index": i,
            "start": start_t,
            "end": end_t,
        })
    return measures


def compute_measure_chords_from_beats(beat_chords, measures):
    """
    基于拍子级和弦，按小节 majority vote 得到每个小节的主和弦。
    返回 [{index, start, end, chord}, ...]。
    """
    measure_chords = []
    if not beat_chords or not measures:
        return measure_chords

    for m in measures:
        start = m["start"]
        end = m["end"]
        # 找到落在该小节内的所有拍子
        from collections import Counter

        beat_chords_in_measure = [
            b["chord"]
            for b in beat_chords
            if b["start"] >= start and b["start"] < end and b["chord"] is not None
        ]

        if not beat_chords_in_measure:
            chord_val = None
        else:
            # 对该小节内的拍子级和弦做多数投票
            counter = Counter(beat_chords_in_measure)
            chord_val, _ = counter.most_common(1)[0]

        measure_chords.append({
            "index": m["index"],
            "start": start,
            "end": end,
            "chord": chord_val,
        })

    return measure_chords


def export(events, grid, tempo, rhythm_density, velocity_curve, melody_contour,
           chord_labels, beat_chords, measure_chords, out_prefix: str = "output"):
    # 1) 事件级 JSON
    for e in events:
        e["tempo"] = tempo  # 简化：全局 tempo

    with open(f"{out_prefix}_events.json", "w", encoding="utf-8") as f:
        json.dump(events, f, ensure_ascii=False, indent=2)

    # 2) 栅格时间序列 CSV
    df = pd.DataFrame({
        "t": grid,
        "rhythm_density": rhythm_density,
        "velocity": velocity_curve,
        "melody_pitch": melody_contour,
        "chord": chord_labels,
    })
    df.to_csv(f"{out_prefix}_time_series.csv", index=False)

    # 3) 拍子级主和弦 JSON
    with open(f"{out_prefix}_beat_chords.json", "w", encoding="utf-8") as f:
        json.dump(beat_chords, f, ensure_ascii=False, indent=2)

    # 4) 小节级主和弦 JSON（基于拍子级和弦做 majority vote）
    with open(f"{out_prefix}_measure_chords.json", "w", encoding="utf-8") as f:
        json.dump(measure_chords, f, ensure_ascii=False, indent=2)


def main(midi_path: str, out_prefix: str = "song"):
    pm = load_midi(midi_path)
    events = extract_note_events(pm)
    grid, tempo = build_time_grid(pm, subdivision=4)

    rhythm_density = compute_rhythm_density(events, grid, window_size=1)
    velocity_curve = compute_velocity_curve(events, grid, window_size=4)
    melody_contour = compute_melody_contour(events, grid)
    # chord_labels = annotate_chords_with_music21(midi_path, grid)
    # 使用事件驱动的和弦识别（忽略鼓，并给出更具体的和弦类型）
    chord_labels = annotate_chords_from_events(events, grid)

    # 基于 MIDI beats 划分拍子，并在拍子级别上做主和弦 majority vote
    beats = compute_beats(pm)
    beat_chords = compute_beat_chords(grid, chord_labels, beats)

    # 基于拍子级和弦，在小节级别上做主和弦 majority vote
    measures = compute_measures(pm)
    measure_chords = compute_measure_chords_from_beats(beat_chords, measures)

    # 把和弦标签写回每个事件
    assign_chords_to_events(events, grid, chord_labels)

    export(events, grid, tempo, rhythm_density, velocity_curve, melody_contour,
           chord_labels, beat_chords, measure_chords, out_prefix=out_prefix)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("midi_path", type=str)
    parser.add_argument("--out_prefix", type=str, default="song")
    args = parser.parse_args()

    main(args.midi_path, args.out_prefix)