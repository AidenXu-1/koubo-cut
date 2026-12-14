#!/usr/bin/env python3
"""按断句稿生成帧精确 EDL、字幕和与成片同源的剪后音频，供 Remotion Studio 预览。

用法: rc_cut.py <工程> [--keep-timing] [--sent 0.6 --comma 0.35 --word 0.2 --max-gap 0.45]
产出: _cut/edl.json、_cut/subs.json、public/cut_audio.wav、src/edl_preview.ts。不渲染视频。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rc_common import load_glossary  # noqa: E402
from gate import require_previous  # noqa: E402

FPS = 30
RATE = 48000
SPF = RATE // FPS
EN_RATE = 16000
WIN = 160
EDGE = 0.08
HOOK_SECS = 5.0
HEAD_LEAD = 0.12          # 片头第一声之前最多保留的静音
HOOK = {"word": 0.15, "comma": 0.25, "sent": 0.4, "max_gap": 0.35}
TARGET_LUFS = -13.0
TARGET_TP = -1.0          # 成片音频真峰值上限（dBTP），WAV 和 AAC 解码后都要满足
TP_START = -1.4           # 限幅器起始天花板；AAC 编码会再抬一点峰值，留出余量
LIMIT_HOLD = 0.02         # 限幅器前后各看 20ms，增益变化落在峰值两侧
OVERSAMPLE = 4
FIR_HALF = 12
NO_LINE_START = set("的了着地得")
SENT = set("。？！?!")
COMMA = set("，,、；;：:")


def parse_cell(cell):
    deleted = cell.startswith("[") and cell.endswith("]")
    if deleted:
        return cell[1:-1], False, ""
    m = re.fullmatch(r"(.+?)\{(.*)\}", cell)
    if m:
        return m.group(1), True, m.group(2)
    return cell, True, cell


def parse_script(path, tokens):
    plan, cursor = [], 0
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        body = raw.split("#", 1)[0].strip()
        if not body:
            continue
        dropped = body.startswith("~")
        body = body.lstrip("~").strip()
        end = ""
        while body and body[-1] in SENT | COMMA:
            end = body[-1] if not end else end
            body = body[:-1]
        row = []
        for cell in filter(None, body.split("|")):
            inner = ""
            while cell and cell[-1] in SENT | COMMA:
                inner = cell[-1]
                cell = cell[:-1]
            text, keep, shown = parse_cell(cell)
            if cursor >= len(tokens) or tokens[cursor]["t"] != text:
                expected = tokens[cursor]["t"] if cursor < len(tokens) else "结束"
                raise SystemExit(f"断句稿第 {line_no} 行对不上：写的是「{text}」，这里应是「{expected}」")
            row.append({**tokens[cursor], "i": cursor, "keep": keep and not dropped, "show": "" if dropped else shown, "mark": inner})
            cursor += 1
        if row:
            row[-1]["mark"] = end or row[-1]["mark"] or "，"
            plan.append(row)
    if cursor != len(tokens):
        raise SystemExit(f"断句稿少了词：写到第 {cursor} 个，应有 {len(tokens)} 个")
    return plan


def decode(master, rate, channels, extra=None):
    args = ["ffmpeg", "-v", "error", "-i", str(master), "-map", "0:a:0"]
    if extra:
        args += ["-af", extra]
    args += ["-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(args, check=True, capture_output=True).stdout, dtype=np.float32)


class Env:
    def __init__(self, master):
        pcm = decode(master, EN_RATE, 1, "highpass=f=100")
        n = len(pcm) // WIN
        rms = np.sqrt(np.mean(pcm[:n * WIN].reshape(n, WIN) ** 2, axis=1))
        self.db = 20 * np.log10(np.maximum(rms, 1e-6))
        audible = self.db[self.db > -85]
        self.floor = float(np.percentile(audible, 10)) if len(audible) else -60.0
        self.quiet = self.floor + 8

    def idx(self, t):
        return int(np.clip(t * 100, 0, len(self.db) - 1))

    def tail(self, a, b):
        i, j = self.idx(a), self.idx(b)
        for k in range(i, j + 1):
            if np.all(self.db[k:min(k + 12, len(self.db))] <= self.quiet):
                return k / 100
        return None

    def onset(self, a, b):
        i, j = self.idx(a), self.idx(b)
        for k in range(j, i - 1, -1):
            if self.db[k] <= self.quiet:
                return (k + 1) / 100
        return None

    def first_voice(self, a, b):
        """a 之后第一段连续 30ms 的人声起点；刀口只能吃掉这之前的静音。"""
        i, j = self.idx(a), self.idx(b)
        for k in range(i, j + 1):
            if np.all(self.db[k:min(k + 3, len(self.db))] > self.quiet):
                return k / 100
        return None

    def valley(self, a, b):
        i, j = self.idx(a), self.idx(b)
        if j <= i:
            return a
        return (i + int(np.argmin(self.db[i:j + 1]))) / 100


def retime_silent_words(tokens, env):
    """whisper 偶尔把停顿前的词标到停顿后：词落在静音里，而它前面有没归属的人声，就移回那段人声。"""
    voiced = env.db > env.quiet
    out = [dict(t) for t in tokens]
    i = 0
    while i < len(out):
        a, b = env.idx(out[i]["s"]), env.idx(out[i]["e"])
        if voiced[a:b + 1].any():
            i += 1
            continue
        j = i
        while j + 1 < len(out) and not voiced[env.idx(out[j + 1]["s"]):env.idx(out[j + 1]["e"]) + 1].any():
            j += 1
        floor = out[i - 1]["e"] if i else max(0.0, out[i]["s"] - 1.5)
        lo, k = env.idx(floor) + 4, env.idx(out[i]["s"]) - 15     # 紧贴上一词的是它的尾音；离得太近不用移
        while k >= lo and not voiced[k]:
            k -= 1
        if k >= lo:
            end = k
            while k - 1 >= lo and (voiced[k - 1] or voiced[max(lo, k - 10):k].any()):
                k -= 1
            if end - k >= 8:
                start, span = k / 100, (end + 1 - k) / 100
                weights = [max(len(t["t"]), 1) for t in out[i:j + 1]]
                at = start
                for t, w in zip(out[i:j + 1], weights):
                    t["s"], t["e"] = at, at + span * w / sum(weights)
                    at = t["e"]
        i = j + 1
    return out


def kept_tokens(plan):
    rows = []
    for line_id, row in enumerate(plan):
        for pos, tok in enumerate(row):
            if tok["keep"]:
                rows.append({**tok, "line": line_id, "line_end": pos == len(row) - 1 or not any(x["keep"] for x in row[pos + 1:])})
    if not rows:
        raise SystemExit("断句稿里没有保留的内容")
    return rows


def pause_kind(tok):
    mark = tok.get("mark", "")
    if mark in SENT:
        return "sent"
    if mark in COMMA or tok["line_end"]:
        return "comma"
    return "word"


def plan_edl(tokens, kept, env, profile, total):
    a = max(0.0, kept[0]["s"] - 0.08)
    first_on = env.onset(max(0, kept[0]["s"] - 0.3), kept[0]["s"] + 0.08)
    start = max(0.0, (first_on if first_on is not None else a) - 0.04)
    # 转写给第一个词的时间常常偏早，前面会带上一截静音：片头最多留 HEAD_LEAD 秒，从真正开口前起
    voiced = env.first_voice(start, kept[0]["e"] + 1.0)
    if voiced is not None and voiced - start > HEAD_LEAD:
        start = voiced - HEAD_LEAD
    ranges, cur = [], start
    output = 0.0
    for x, y in zip(kept, kept[1:]):
        hook = output + (x["e"] - cur) < HOOK_SECS
        p = {k: min(profile[k], HOOK[k]) if hook else profile[k] for k in profile}
        kind = pause_kind(x)
        target = p[kind]
        removed = y["i"] > x["i"] + 1
        next_tok = tokens[x["i"] + 1]
        prev_tok = tokens[y["i"] - 1]
        lim_a = next_tok["s"] + EDGE if removed else y["s"] + EDGE
        lim_b = prev_tok["e"] - EDGE if removed else x["e"] - EDGE
        tail = env.tail(x["s"] + 0.35 * (x["e"] - x["s"]), lim_a)
        late = y["s"] + 0.35 * (y["e"] - y["s"])
        if removed:
            onset = env.onset(max(lim_b, x["s"]), y["s"])     # 从词头往回找，词中间的小谷不算入点
            onset = onset if onset is not None else env.onset(max(lim_b, x["s"]), late)
        else:
            onset = env.first_voice(tail, y["e"]) if tail is not None else None
        if removed:
            out = min(tail + target / 2, lim_a) if tail is not None else env.valley(x["e"] - EDGE, lim_a)
            back = max(onset - target / 2, lim_b) if onset is not None else env.valley(lim_b, y["s"] + EDGE)
        else:
            if tail is None or onset is None or onset <= tail:
                continue
            silence = onset - tail
            limit = p["max_gap"] if kind == "word" else target + 0.03
            if silence <= limit:
                continue
            out, back = tail + target / 2, onset - target / 2
        if back <= out:
            continue
        ranges.append((cur, out))
        output += out - cur
        cur = back
    last = kept[-1]
    tail = env.tail(last["s"] + 0.35 * (last["e"] - last["s"]), min(total, last["e"] + 0.8))
    ranges.append((cur, min(total, (tail if tail is not None else last["e"]) + 0.16)))

    segs, at = [], 0
    for s, e in ranges:
        fa, fb = round(s * FPS), max(round(e * FPS), round(s * FPS) + 1)
        if segs and fa <= segs[-1]["to"]:
            at += fb - segs[-1]["to"]
            segs[-1]["to"] = fb
            continue
        if segs and fb - fa < 2:
            continue
        segs.append({"at": at, "from": fa, "to": fb})
        at += fb - fa
    return segs, at


def to_output(segs, t):
    frame = t * FPS
    for s in segs:
        if s["from"] <= frame <= s["to"]:
            return (s["at"] + frame - s["from"]) / FPS
    after = [s for s in segs if s["from"] > frame]
    return after[0]["at"] / FPS if after else (segs[-1]["at"] + segs[-1]["to"] - segs[-1]["from"]) / FPS


def width(text):
    return sum(0.55 if c.isascii() else 1 for c in text)


def build_subs(plan, segs):
    subs, warnings = [], []
    for row in plan:
        parts, cur = [], []
        for tok in row:
            if tok["keep"]:
                cur.append(tok)
                if tok["mark"] and tok is not row[-1]:
                    parts.append(cur)
                    cur = []
        if cur:
            parts.append(cur)
        for part in parts:
            text = "".join(t["show"] for t in part).strip()
            if not text:
                continue
            tail = part[-1]["mark"]
            if tail in "？！?!":
                text += tail
            a, b = to_output(segs, part[0]["s"]), to_output(segs, part[-1]["e"])
            subs.append([round(a, 3), round(max(b, a + 0.3), 3), text])
            if width(text) > 11:
                warnings.append(f"超过 11 字宽：{text}")
            if text[0] in NO_LINE_START:
                warnings.append(f"行首虚词：{text}")
    for x, y in zip(subs, subs[1:]):
        x[1] = min(x[1], y[0])
    return subs, warnings


def stereo(master):
    pcm = decode(master, RATE, 2).reshape(-1, 2).copy()
    # 每个来源独立判断偏声道。整片只看一次会抹掉另一台设备录在相反声道的人声。
    mapping = master.with_name("source-map.json")
    spans = [(0, len(pcm))]
    if mapping.is_file():
        sources = json.loads(mapping.read_text(encoding="utf-8"))["segments"]
        spans = [(row["timeline_start_frame"] * SPF, row["timeline_end_frame"] * SPF) for row in sources]
    for start, end in spans:
        part = pcm[start:end]
        if not len(part):
            continue
        rms = np.sqrt(np.mean(part ** 2, axis=0)) + 1e-9
        if abs(20 * math.log10(rms[0] / rms[1])) >= 3:
            loud = int(np.argmax(rms))
            part[:, 1 - loud] = part[:, loud]
    return pcm


def splice(pcm, segs):
    need = sum(s["to"] - s["from"] for s in segs) * SPF
    out = np.zeros((need, 2), dtype=np.float32)
    fade = np.linspace(0, 1, SPF, dtype=np.float32)[:, None]
    for s in segs:
        a, b = s["from"] * SPF, s["to"] * SPF
        chunk = pcm[a:min(b, len(pcm))].copy()
        if len(chunk) < b - a:
            chunk = np.vstack([chunk, np.zeros((b - a - len(chunk), 2), dtype=np.float32)])
        n = min(SPF, len(chunk) // 2)
        chunk[:n] *= fade[:n]
        chunk[-n:] *= fade[:n][::-1]
        pos = s["at"] * SPF
        out[pos:pos + len(chunk)] = chunk
    return out


def write_wav(path, pcm):
    data = (np.clip(pcm, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())


def ebur(path):
    """返回 (整体响度 LUFS, 真峰值 dBTP)，都是 ffmpeg ebur128 的实测值。"""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    found, peak = re.findall(r"I:\s+(-?[\d.]+) LUFS", err), re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    if not found or not peak:
        raise SystemExit(f"无法测量响度和真峰值：{path}")
    return float(found[-1]), float(peak[-1])


def peak_envelope(pcm):
    """每个采样点附近的真峰值估计：原采样点 + 4 倍过采样的 3 个插值相位，取两声道最大。"""
    env = np.abs(pcm).max(axis=1)
    span = np.arange(-FIR_HALF, FIR_HALF)
    window = np.hanning(2 * FIR_HALF + 2)[1:-1]
    for phase in range(1, OVERSAMPLE):
        taps = np.sinc(span + 1 - phase / OVERSAMPLE) * window
        taps = (taps / taps.sum()).astype(np.float32)
        for ch in range(2):
            env = np.maximum(env, np.abs(np.convolve(pcm[:, ch], taps, mode="same")))
    return env


def sliding_min(x, radius):
    """x[i-radius..i+radius] 的最小值（van Herk 算法，长音频也是线性时间）。"""
    w = 2 * radius + 1
    pad = np.concatenate([np.full(radius, x[0]), x, np.full(radius + (-(len(x) + 2 * radius) % w), x[-1])])
    blocks = pad.reshape(-1, w)
    left = np.minimum.accumulate(blocks, axis=1).ravel()
    right = np.minimum.accumulate(blocks[:, ::-1], axis=1)[:, ::-1].ravel()
    return np.minimum(right[:len(x)], left[w - 1:w - 1 + len(x)])


def limit_true_peak(pcm, ceiling_db):
    """零延迟前瞻限幅：不改变采样数和音画对齐。

    每点增益先取前后 LIMIT_HOLD 内的最小值，再做同宽度平滑；平滑窗口里的值都不大于该点需要的增益，峰值不会漏过。
    """
    ceiling = 10 ** (ceiling_db / 20)
    need = np.minimum(1.0, ceiling / np.maximum(peak_envelope(pcm), 1e-9))
    if need.min() >= 1.0:
        return pcm
    radius = int(RATE * LIMIT_HOLD)
    held = sliding_min(need, radius)
    total = np.cumsum(np.concatenate([[0.0], np.pad(held, radius, mode="edge")]))
    smooth = (total[2 * radius + 1:] - total[:-(2 * radius + 1)]) / (2 * radius + 1)
    return pcm * smooth[:len(pcm), None].astype(np.float32)


def aac_true_peak(wav, tmp):
    """按 rc_finalize 的编码参数压一遍 AAC，量解码后的真峰值。"""
    probe = Path(tmp) / "tp.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-c:a", "aac", "-b:a", "320k", str(probe)], check=True)
    return ebur(probe)[1]


def master_audio(pcm, out):
    """定响度到 -13 LUFS，并保证 WAV 和 AAC 的真峰值都不超过 TARGET_TP。"""
    with tempfile.TemporaryDirectory() as tmp:
        measured = Path(tmp) / "m.wav"
        write_wav(measured, pcm * 10 ** (-12 / 20))     # 留余量测原始响度，避免 16-bit 削波影响读数
        gain = TARGET_LUFS - (ebur(measured)[0] + 12)
        ceiling = TP_START
        for _ in range(8):
            write_wav(out, limit_true_peak(pcm * 10 ** (gain / 20), ceiling))
            level, wav_tp = ebur(out)
            peak = max(wav_tp, aac_true_peak(out, tmp))
            if abs(level - TARGET_LUFS) <= 0.2 and peak <= TARGET_TP:
                return gain, level, peak
            if peak > TARGET_TP:
                ceiling -= peak - TARGET_TP + 0.05
            gain += TARGET_LUFS - level
    raise SystemExit(f"❌ 响度和真峰值没有同时达标：{level:.2f} LUFS，{peak:.2f} dBTP（目标 {TARGET_LUFS} LUFS，≤{TARGET_TP} dBTP）。这段素材可能本身有严重削波，请换音轨或手动处理")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    ap.add_argument("--sent", type=float, default=0.6)
    ap.add_argument("--comma", type=float, default=0.35)
    ap.add_argument("--word", type=float, default=0.2)
    ap.add_argument("--max-gap", type=float, default=0.45)
    ap.add_argument("--keep-timing", action="store_true", help="接回已手剪的整条视频，保留全部画面和停顿，只处理声音与字幕")
    a = ap.parse_args()
    project = a.project.resolve()
    require_previous(project, "cut")
    if (project / "_gate/preview.json").exists():
        raise SystemExit("本条粗剪已经确认。请用 batch.py revise --stage cut 收存核对记录后再改")
    if (project / "_gate/manual-edit.txt").is_file():
        a.keep_timing = True
    cut = project / "_cut"
    tokens = json.loads((cut / "tokens.json").read_text(encoding="utf-8"))
    master = cut / "master.mp4"
    env = Env(master)
    tokens = retime_silent_words(tokens, env)
    plan = parse_script(cut / "script.txt", tokens)
    kept = kept_tokens(plan)
    profile = {"sent": a.sent, "comma": a.comma, "word": a.word, "max_gap": a.max_gap}
    total = len(env.db) / 100
    if a.keep_timing:
        if len(kept) != len(tokens):
            raise SystemExit("保留手剪节奏时不能删音。去掉 ~ 和 []，需要隐藏的口头词用 字{}。")
        proxy = project / "public/cut_source.mp4"
        count = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                         "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(proxy)], text=True)
        frames = int(count.strip().split(",")[0])
        if frames <= 0 or abs(frames / FPS - total) > 0.1:
            raise SystemExit("手剪视频的画面和声音时长相差超过 0.1 秒，请先核实完整音轨。")
        segs = [{"at": 0, "from": 0, "to": frames}]
        profile = {"keep_timing": True}
    else:
        segs, frames = plan_edl(tokens, kept, env, profile, total)
    subs, warnings = build_subs(plan, segs)
    pcm = splice(stereo(master), segs)
    audio = project / "public/cut_audio.wav"
    gain, level, peak = master_audio(pcm, audio)
    stamp = audio.stat().st_mtime_ns
    served = f"cut_audio_{stamp}.wav"
    for old in (project / "public").glob("cut_audio_*.wav"):
        old.unlink()
    (project / "public" / served).hardlink_to(audio)
    edl = {"fps": FPS, "frames": frames, "audio": served, "gain_db": round(gain, 2), "profile": profile, "segs": segs}
    (cut / "edl.json").write_text(json.dumps(edl, ensure_ascii=False, indent=1), encoding="utf-8")
    (cut / "subs.json").write_text(json.dumps(subs, ensure_ascii=False, indent=0), encoding="utf-8")
    words = []
    for t in kept:
        if t["show"]:
            words.append([t["show"], round(to_output(segs, t["s"]), 3)])
    (cut / "words_out.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    ts = ("export const EDL = " + json.dumps({"fps": FPS, "frames": frames, "audio": served, "segs": segs}, ensure_ascii=False) + ";\n"
          "export const EDL_SUBS: [number, number, string][] = " + json.dumps(subs, ensure_ascii=False) + ";\n")
    (project / "src/edl_preview.ts").write_text(ts, encoding="utf-8")
    print(f"✅ {total:.2f}s → {frames / FPS:.2f}s（{len(segs)} 段，{len(subs)} 条字幕，人声增益 {gain:+.1f} dB，{level:.1f} LUFS，真峰值 {peak:.1f} dBTP）")
    shown = "".join(s[2] for s in subs)
    for wrong, right, _ in load_glossary():
        if wrong in shown:
            warnings.append(f"术语表：字幕里还有「{wrong}」，应为「{right}」。在 script.txt 用 字{{改字}} 改，闸门不放行")
    for warning in warnings:
        print("⚠", warning)
    print("下一步：通读上面生成的 _cut/subs.json 全文查同音字、人名、数字，写 _gate/proofread.md，再跑 rc_qa.py")


if __name__ == "__main__":
    main()
