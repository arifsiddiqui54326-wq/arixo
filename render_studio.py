import argparse
import asyncio
import base64
import json
import math
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
from PIL import Image
from playwright.sync_api import sync_playwright

from templates import render_slide_html, render_thumbnail_html

# Built-in ElevenLabs Male Creator voices (verified across all account tiers)
DEFAULT_ELEVEN_MALE_VOICES = [
    ("TX3LPaxmHKxFdv7VOQHJ", "Liam (Energetic Creator)"),
    ("iP95p4xoKVk53GoZ742B", "Chris (Conversational Casual)"),
    ("nPczCjzI2devNBz1zQrb", "Brian (Deep Narrator)"),
    ("pNInz6obpgDQGcFmaJgB", "Adam (Classic YouTube)"),
    ("onwK4e9ZLuTAKqWW03F9", "Daniel (Clear Tech)"),
]


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    cand = Path.home() / ".local" / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if cand.exists():
        return str(cand)
    raise RuntimeError("ffmpeg binary not found on PATH or ~/.local/bin")


def get_audio_duration(ffmpeg_bin: str, audio_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        probe_cand = Path(ffmpeg_bin).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if probe_cand.exists():
            ffprobe = str(probe_cand)
    if ffprobe:
        res = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True, check=False
        )
        try:
            val = float(res.stdout.strip())
            if val > 0.1:
                return val
        except ValueError:
            pass
    res = subprocess.run([ffmpeg_bin, "-i", str(audio_path)], capture_output=True, text=True, check=False)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    if m:
        h, mn, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return h * 3600 + mn * 60 + sec
    return 10.0


def build_continuous_script(sections: List[Dict[str, Any]]) -> Tuple[str, List[Tuple[int, int, str]]]:
    """Join all section scripts into a single continuous take while tracking character ranges per slide."""
    parts: List[str] = []
    ranges: List[Tuple[int, int, str]] = []
    cursor = 0
    for idx, sec in enumerate(sections):
        raw = str(sec.get("ttsLines") or sec.get("spokenLines") or sec.get("headline") or "").strip()
        clean = re.sub(r"\s+", " ", raw).strip()
        if not clean:
            clean = "Ab agla important step samajhte hain."
        if clean[-1] not in ".!?।":
            clean += "."
        if idx > 0:
            parts.append(" ")
            cursor += 1
        start_c = cursor
        parts.append(clean)
        cursor += len(clean)
        ranges.append((start_c, cursor, clean))
    return "".join(parts), ranges


def resolve_elevenlabs_voice(api_key: str, preferred_voice_id: str = "") -> Tuple[str, str]:
    """Pick explicit Voice ID, else auto-discover Indian/Hindi Male voice in user library, else Liam/Chris."""
    explicit = preferred_voice_id.strip() or os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if explicit:
        return explicit, f"custom:{explicit[:8]}"
    try:
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/voices",
            headers={"xi-api-key": api_key, "Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        voices = payload.get("voices") or []

        def score_voice(v: Dict[str, Any]) -> int:
            labels = v.get("labels") or {}
            blob = " ".join([
                str(v.get("name") or ""),
                str(v.get("category") or ""),
                json.dumps(labels, ensure_ascii=False),
            ]).lower()
            gender = str(labels.get("gender") or "").lower()
            if "female" in gender or "woman" in blob:
                return -100
            sc = 0
            if gender == "male":
                sc += 20
            if any(k in blob for k in ("hindi", "indian", "hinglish", "urdu")):
                sc += 60
            if any(k in blob for k in ("aakash", "vikram", "arjun", "rakshit", "kabir", "rohit", "aman")):
                sc += 35
            if v.get("category") in ("cloned", "professional", "generated"):
                sc += 25
            if any(k in blob for k in ("conversational", "youtube", "social", "narration", "young", "energetic")):
                sc += 10
            return sc

        ranked = sorted(voices, key=score_voice, reverse=True)
        if ranked and score_voice(ranked[0]) >= 30:
            chosen = ranked[0]
            return str(chosen["voice_id"]), str(chosen.get("name") or chosen["voice_id"])
    except Exception as exc:
        print(f"[warn] ElevenLabs /v1/voices lookup skipped: {exc}")

    return DEFAULT_ELEVEN_MALE_VOICES[0]


def synthesize_elevenlabs_continuous(
    ffmpeg_bin: str,
    full_text: str,
    char_ranges: List[Tuple[int, int, str]],
    out_mp3: Path,
    api_key: str,
    preferred_voice_id: str = "",
) -> Tuple[str, float, List[Tuple[float, float]], List[List[Tuple[float, float, str]]]]:
    voice_id, voice_label = resolve_elevenlabs_voice(api_key, preferred_voice_id)
    model_id = os.environ.get("ELEVENLABS_MODEL_ID", "").strip() or "eleven_flash_v2_5"

    body = json.dumps({
        "text": full_text,
        "model_id": model_id,
        "voice_settings": {
            "stability": 0.40,
            "similarity_boost": 0.78,
            "style": 0.12,
            "use_speaker_boost": True,
            "speed": 1.08,
        },
    }).encode("utf-8")

    # Try chosen voice; if missing from account, fall back cleanly through built-in premade creators
    candidate_voices = [(voice_id, voice_label)] + [v for v in DEFAULT_ELEVEN_MALE_VOICES if v[0] != voice_id]
    last_err: Optional[Exception] = None
    data: Optional[Dict[str, Any]] = None
    used_label = voice_label

    for vid, vname in candidate_voices:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                used_label = vname
                break
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            last_err = RuntimeError(f"HTTP {exc.code}: {err_body[:300]}")
            if exc.code in (400, 404) and "voice" in err_body.lower():
                continue
            raise last_err
        except Exception as exc:
            last_err = exc
            raise

    if not data or "audio_base64" not in data:
        raise RuntimeError(f"ElevenLabs returned empty response: {last_err}")

    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    total_dur = get_audio_duration(ffmpeg_bin, out_mp3)

    align = data.get("alignment") or {}
    c_starts = align.get("character_start_times_seconds") or []
    c_ends = align.get("character_end_times_seconds") or []

    windows: List[Tuple[float, float]] = []
    sec_words: List[List[Tuple[float, float, str]]] = []

    if len(c_starts) == len(full_text) and len(c_ends) == len(full_text):
        # Compute continuous seamless slide splits strictly between consecutive spoken segments
        split_points: List[float] = [0.0]
        for idx in range(len(char_ranges) - 1):
            _, end_prev, _ = char_ranges[idx]
            start_next, _, _ = char_ranges[idx + 1]
            t_prev_end = float(c_ends[max(0, end_prev - 1)])
            t_next_start = float(c_starts[min(len(c_starts) - 1, start_next)])
            split_points.append(round((t_prev_end + t_next_start) / 2.0, 3))
        split_points.append(round(total_dur + 0.35, 3))

        for idx, (sc, ec, sec_txt) in enumerate(char_ranges):
            w_start = split_points[idx]
            w_end = max(w_start + 0.8, split_points[idx + 1])
            windows.append((w_start, w_end))
            wb: List[Tuple[float, float, str]] = []
            for m in re.finditer(r"\S+", sec_txt):
                abs_s = sc + m.start()
                abs_e = min(len(c_ends) - 1, sc + m.end() - 1)
                wt0 = float(c_starts[abs_s]) - w_start
                wt1 = float(c_ends[abs_e]) - w_start
                wb.append((max(0.0, wt0), max(0.08, wt1 - wt0), m.group(0)))
            sec_words.append(wb)
    else:
        windows, sec_words = _proportional_windows(char_ranges, total_dur)

    return f"elevenlabs:{model_id}:{used_label}", total_dur, windows, sec_words


def _proportional_windows(
    char_ranges: List[Tuple[int, int, str]], total_dur: float
) -> Tuple[List[Tuple[float, float]], List[List[Tuple[float, float, str]]]]:
    weights = [max(10, ec - sc) for sc, ec, _ in char_ranges]
    tot_w = max(1, sum(weights))
    windows: List[Tuple[float, float]] = []
    sec_words: List[List[Tuple[float, float, str]]] = []
    cur = 0.0
    for idx, (sc, ec, _) in enumerate(char_ranges):
        dur = total_dur * ((ec - sc) / tot_w)
        end_t = (total_dur + 0.35) if idx == len(char_ranges) - 1 else (cur + dur)
        windows.append((round(cur, 3), round(end_t, 3)))
        sec_words.append([])
        cur += dur
    return windows, sec_words


async def _synthesize_edge_continuous_async(
    full_text: str,
    out_mp3: Path,
    voice: str,
    rate: str,
    pitch: str,
) -> Tuple[str, List[Tuple[float, float, str]]]:
    voices_to_try = []
    for cand in (voice, "hi-IN-MadhurNeural", "en-US-BrianMultilingualNeural", "en-IN-PrabhatNeural"):
        if cand and cand not in voices_to_try:
            voices_to_try.append(cand)
    last_err: Optional[Exception] = None
    for v in voices_to_try:
        # BrianMultilingualNeural rejects non-SentenceBoundary or heavy rate tweaks on mixed scripts
        bd = "SentenceBoundary" if "Multilingual" in v else "WordBoundary"
        use_rate = "+18%" if (rate in ("+6%", "+22%") and "Multilingual" in v) else rate
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(full_text, v, rate=use_rate, pitch=pitch, boundary=bd)
                boundaries: List[Tuple[float, float, str]] = []
                with open(out_mp3, "wb") as f:
                    async for chunk in comm.stream():
                        ctype = chunk.get("type")
                        if ctype == "audio":
                            f.write(chunk["data"])
                        elif ctype in ("WordBoundary", "SentenceBoundary"):
                            start_s = float(chunk.get("offset", 0)) / 10_000_000.0
                            dur_s = max(0.08, float(chunk.get("duration", 0)) / 10_000_000.0)
                            w = str(chunk.get("text", "")).strip()
                            if w:
                                boundaries.append((start_s, dur_s, w))
                if out_mp3.exists() and out_mp3.stat().st_size > 256:
                    return v, boundaries
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"edge-tts continuous synthesis failed: {last_err}")


def synthesize_edge_continuous(
    ffmpeg_bin: str,
    full_text: str,
    char_ranges: List[Tuple[int, int, str]],
    out_mp3: Path,
    voice: str = "hi-IN-MadhurNeural",
    rate: str = "+22%",
    pitch: str = "+0Hz",
) -> Tuple[str, float, List[Tuple[float, float]], List[List[Tuple[float, float, str]]]]:
    used_voice, boundaries = asyncio.run(
        _synthesize_edge_continuous_async(full_text, out_mp3, voice=voice, rate=rate, pitch=pitch)
    )
    total_dur = get_audio_duration(ffmpeg_bin, out_mp3)

    # Map cumulative word counts in each section to Edge WordBoundary timestamps
    sec_word_counts = [max(1, len(re.findall(r"\S+", sec_txt))) for _, _, sec_txt in char_ranges]
    tot_words = sum(sec_word_counts)

    if len(boundaries) >= max(len(char_ranges) * 2, int(tot_words * 0.55)):
        split_points: List[float] = [0.0]
        cum_words = 0
        ratio = len(boundaries) / max(1, tot_words)
        for idx in range(len(char_ranges) - 1):
            cum_words += sec_word_counts[idx]
            b_idx = min(len(boundaries) - 1, max(0, int(round(cum_words * ratio)) - 1))
            t_end = boundaries[b_idx][0] + boundaries[b_idx][1]
            t_next = boundaries[min(len(boundaries) - 1, b_idx + 1)][0]
            split_points.append(round((t_end + t_next) / 2.0, 3))
        split_points.append(round(total_dur + 0.35, 3))

        windows: List[Tuple[float, float]] = []
        sec_words: List[List[Tuple[float, float, str]]] = []
        cum_words = 0
        for idx, wc in enumerate(sec_word_counts):
            w_s = split_points[idx]
            w_e = max(w_s + 0.8, split_points[idx + 1])
            windows.append((w_s, w_e))
            b_start = min(len(boundaries), int(round(cum_words * ratio)))
            b_end = min(len(boundaries), int(round((cum_words + wc) * ratio)))
            sec_words.append([(max(0.0, t0 - w_s), dur, txt) for t0, dur, txt in boundaries[b_start:b_end]])
            cum_words += wc
        return f"edge_continuous:{used_voice}", total_dur, windows, sec_words

    windows, sec_words = _proportional_windows(char_ranges, total_dur)
    return f"edge_continuous:{used_voice}", total_dur, windows, sec_words


def format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - math.floor(sec)) * 100))
    if cs >= 100:
        s += 1
        cs -= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_caption_events_for_section(
    caption_text: str,
    section_start: float,
    spoken_duration: float,
    word_boundaries: List[Tuple[float, float, str]],
) -> List[Tuple[float, float, str]]:
    words = [w for w in re.split(r"\s+", (caption_text or "").strip()) if w]
    if not words:
        return []
    chunk_size = 5
    chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
    events: List[Tuple[float, float, str]] = []

    if len(word_boundaries) >= 3 and abs(len(word_boundaries) - len(words)) <= max(3, int(len(words) * 0.32)):
        ratio = len(word_boundaries) / max(1, len(words))
        for idx in range(0, len(words), chunk_size):
            end_word_idx = min(len(words) - 1, idx + chunk_size - 1)
            wb_start_idx = min(len(word_boundaries) - 1, int(idx * ratio))
            wb_end_idx = min(len(word_boundaries) - 1, int(end_word_idx * ratio))
            t0 = section_start + word_boundaries[wb_start_idx][0]
            t1 = section_start + word_boundaries[wb_end_idx][0] + word_boundaries[wb_end_idx][1]
            t1 = min(section_start + spoken_duration, max(t0 + 0.35, t1 + 0.06))
            events.append((t0, t1, " ".join(words[idx : idx + chunk_size])))
        return events

    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", ch))) for ch in chunks]
    total_w = max(1, sum(weights))
    cursor = section_start + 0.04
    usable_dur = max(0.8, spoken_duration - 0.10)
    for ch, w in zip(chunks, weights):
        dur = usable_dur * (w / total_w)
        events.append((cursor, min(section_start + spoken_duration, cursor + dur), ch))
        cursor += dur
    return events


def write_ass_file(
    ass_path: Path,
    events: List[Tuple[float, float, str]],
    width: int,
    height: int,
    is_short: bool,
) -> None:
    font_size = 56 if is_short else 74
    margin_v = 240 if is_short else 92
    margin_lr = 64 if is_short else 220
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H0000FFFF,&H00090D16,&HAA090D16,-1,0,0,0,100,100,0,0,4,4,0,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for t0, t1, txt in events:
        safe = txt.replace("{", "").replace("}", "").replace("\n", " ")
        lines.append(f"Dialogue: 0,{format_ass_time(t0)},{format_ass_time(t1)},Default,,0,0,0,,{safe}")
    ass_path.write_text("\n".join(lines), encoding="utf-8")


def capture_reference_screenshot(url: str, out_png: Path) -> Optional[str]:
    if not url or not url.startswith("http"):
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=10000)
            page.wait_for_timeout(1200)
            page.screenshot(path=str(out_png), type="png")
            browser.close()
        b64 = base64.b64encode(out_png.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        return None


def render_html_to_image(
    html_str: str,
    out_path: Path,
    vw: int,
    vh: int,
    scale: int,
    img_type: str = "png",
    quality: Optional[int] = None,
) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=scale)
        page = ctx.new_page()
        page.set_content(html_str, wait_until="load")
        page.wait_for_timeout(150)
        kwargs: Dict[str, Any] = {"path": str(out_path), "type": img_type}
        if quality is not None and img_type == "jpeg":
            kwargs["quality"] = quality
        page.screenshot(**kwargs)
        browser.close()


def synthesize_continuous_track(
    ffmpeg_bin: str,
    sections: List[Dict[str, Any]],
    out_mp3: Path,
    voice: str,
    rate: str,
    pitch: str,
    eleven_voice_id: str = "",
) -> Tuple[str, float, List[Tuple[float, float]], List[List[Tuple[float, float, str]]]]:
    """Synthesize uninterrupted 1-pass creator narration (ElevenLabs first, continuous Edge fallback)."""
    full_text, char_ranges = build_continuous_script(sections)
    eleven_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if eleven_key:
        try:
            return synthesize_elevenlabs_continuous(
                ffmpeg_bin=ffmpeg_bin,
                full_text=full_text,
                char_ranges=char_ranges,
                out_mp3=out_mp3,
                api_key=eleven_key,
                preferred_voice_id=eleven_voice_id,
            )
        except Exception as exc:
            print(f"[warn] ElevenLabs failed, falling back to continuous Edge TTS: {exc}")

    return synthesize_edge_continuous(
        ffmpeg_bin=ffmpeg_bin,
        full_text=full_text,
        char_ranges=char_ranges,
        out_mp3=out_mp3,
        voice=voice,
        rate=rate,
        pitch=pitch,
    )


def render_video_track(
    ffmpeg_bin: str,
    work_dir: Path,
    sections: List[Dict[str, Any]],
    topic_title: str,
    accent_hex: str,
    voice: str,
    rate: str,
    pitch: str,
    eleven_voice_id: str,
    is_short: bool,
    screenshot_uri: Optional[str],
    out_mp4: Path,
) -> Dict[str, Any]:
    sub_dir = work_dir / ("short_build" if is_short else "yt4k_build")
    sub_dir.mkdir(parents=True, exist_ok=True)
    vw, vh, scale = (540, 960, 2) if is_short else (1920, 1080, 2)
    out_w, out_h = vw * scale, vh * scale

    voice_mp3 = sub_dir / "voice_full.mp3"
    voice_used, audio_dur, windows, all_boundaries = synthesize_continuous_track(
        ffmpeg_bin=ffmpeg_bin,
        sections=sections,
        out_mp3=voice_mp3,
        voice=voice,
        rate=rate,
        pitch=pitch,
        eleven_voice_id=eleven_voice_id,
    )

    concat_list_path = sub_dir / "concat.txt"
    concat_entries: List[str] = []
    ass_events: List[Tuple[float, float, str]] = []
    total_cursor = max(audio_dur + 0.35, windows[-1][1] if windows else audio_dur + 0.35)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=scale)
        page = ctx.new_page()

        for idx, sec in enumerate(sections):
            w_start, w_end = windows[idx]
            seg_dur = round(max(0.8, w_end - w_start), 3)

            cap_txt = str(sec.get("captionLines") or sec.get("spokenLines") or sec.get("ttsLines") or "").strip()
            ass_events.extend(
                build_caption_events_for_section(cap_txt, w_start, seg_dur, all_boundaries[idx])
            )

            html_str = render_slide_html(
                sec, idx, len(sections), topic_title, accent_hex=accent_hex, is_short=is_short, screenshot_data_uri=screenshot_uri
            )
            slide_png = sub_dir / f"slide_{idx:02d}.png"
            page.set_content(html_str, wait_until="load")
            page.wait_for_timeout(120)
            page.screenshot(path=str(slide_png), type="png")

            seg_vid = sub_dir / f"seg_{idx:02d}.mp4"
            fade_out_st = max(0.25, seg_dur - 0.18)
            vf = f"scale={out_w}:{out_h},fade=t=in:st=0:d=0.16,fade=t=out:st={fade_out_st:.3f}:d=0.16,format=yuv420p"
            subprocess.run(
                [
                    ffmpeg_bin, "-y",
                    "-loop", "1", "-framerate", "24", "-t", f"{seg_dur:.3f}", "-i", str(slide_png),
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-an", str(seg_vid)
                ],
                capture_output=True, check=True
            )
            concat_entries.append(f"file '{seg_vid.name}'")

        browser.close()

    concat_list_path.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
    merged_silent = sub_dir / "merged_silent.mp4"
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", concat_list_path.name, "-c", "copy", merged_silent.name],
        cwd=str(sub_dir), capture_output=True, check=True
    )

    ass_path = sub_dir / "subs.ass"
    write_ass_file(ass_path, ass_events, out_w, out_h, is_short=is_short)

    pad_expr = "0.025*sin(2*PI*110*t)+0.018*sin(2*PI*164.81*t)+0.015*sin(2*PI*220*t)+0.012*sin(2*PI*329.63*t)"
    filter_complex = (
        f"[0:v]ass=subs.ass[vout];"
        f"aevalsrc='{pad_expr}':s=48000:d={total_cursor:.3f},lowpass=f=420,volume=0.16,"
        f"afade=t=in:st=0:d=1.2,afade=t=out:st={max(0.5, total_cursor - 1.8):.3f}:d=1.5[bgm];"
        f"[1:a]apad=pad_dur=0.6,atrim=0:{total_cursor:.3f},loudnorm=I=-15:TP=-1.5:LRA=11[voice];"
        f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2,aresample=48000[aout]"
    )
    maxrate = "2800k" if is_short else "5500k"
    bufsize = "5600k" if is_short else "11000k"
    subprocess.run(
        [
            ffmpeg_bin, "-y",
            "-i", merged_silent.name,
            "-i", voice_mp3.name,
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-maxrate", maxrate, "-bufsize", bufsize,
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total_cursor:.3f}",
            "-movflags", "+faststart",
            str(out_mp4.resolve()),
        ],
        cwd=str(sub_dir), capture_output=True, check=True
    )

    return {
        "path": str(out_mp4),
        "voiceEngine": voice_used,
        "width": out_w,
        "height": out_h,
        "durationSec": round(total_cursor, 2),
        "sizeBytes": out_mp4.stat().st_size,
        "sectionsCount": len(sections),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Zero-Logo 4K AI Tutorial Video & Thumbnail Studio")
    parser.add_argument("--manifest", help="Path to manifest JSON")
    parser.add_argument("--manifest-b64", help="Base64 encoded manifest JSON")
    parser.add_argument("--out-dir", default="out", help="Output directory")
    args = parser.parse_args()

    if args.manifest_b64:
        raw_json = base64.b64decode(args.manifest_b64).decode("utf-8")
        manifest = json.loads(raw_json)
    elif args.manifest:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    elif os.environ.get("MANIFEST_B64"):
        raw_json = base64.b64decode(os.environ["MANIFEST_B64"]).decode("utf-8")
        manifest = json.loads(raw_json)
    else:
        raise SystemExit("Must pass --manifest, --manifest-b64, or MANIFEST_B64 env")

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg()

    topic_title = str(manifest.get("topicTitle") or "AI Engineering Deep Dive")
    accent = str(manifest.get("accentHex") or "#38BDF8")
    voice = str(manifest.get("voice") or "hi-IN-MadhurNeural")
    rate = str(manifest.get("rate") or "+22%")
    pitch = str(manifest.get("pitch") or "+0Hz")
    eleven_voice_id = str(manifest.get("elevenVoiceId") or "")
    ref_url = str(manifest.get("referenceUrl") or "").strip()

    screenshot_uri = capture_reference_screenshot(ref_url, out_dir / "ref_capture.png") if ref_url else None

    thumb_spec = manifest.get("thumbnailSpec") or {}
    thumb_html = render_thumbnail_html(thumb_spec, topic_title, screenshot_data_uri=screenshot_uri)
    thumb_png = out_dir / "thumb_raw.png"
    thumb_jpg = out_dir / "thumb.jpg"
    render_html_to_image(thumb_html, thumb_png, vw=1280, vh=720, scale=1, img_type="png")
    with Image.open(thumb_png) as im:
        im.convert("RGB").save(thumb_jpg, format="JPEG", quality=92, optimize=True)
    if thumb_png.exists():
        thumb_png.unlink()

    yt_sections = manifest.get("youtubeSections") or []
    yt_meta = {}
    if yt_sections:
        yt_meta = render_video_track(
            ffmpeg_bin=ffmpeg_bin,
            work_dir=out_dir,
            sections=yt_sections,
            topic_title=topic_title,
            accent_hex=accent,
            voice=voice,
            rate=rate,
            pitch=pitch,
            eleven_voice_id=eleven_voice_id,
            is_short=False,
            screenshot_uri=screenshot_uri,
            out_mp4=out_dir / "youtube_4k.mp4",
        )

    short_sections = manifest.get("shortSections") or yt_sections[:4]
    short_meta = {}
    if short_sections:
        short_meta = render_video_track(
            ffmpeg_bin=ffmpeg_bin,
            work_dir=out_dir,
            sections=short_sections,
            topic_title=topic_title,
            accent_hex=accent,
            voice=voice,
            rate=rate,
            pitch=pitch,
            eleven_voice_id=eleven_voice_id,
            is_short=True,
            screenshot_uri=screenshot_uri,
            out_mp4=out_dir / "short_9x16.mp4",
        )

    result = {
        "jobId": manifest.get("jobId") or "local-test",
        "topicTitle": topic_title,
        "voiceUsed": yt_meta.get("voiceEngine") or short_meta.get("voiceEngine") or voice,
        "hasLiveScreenshot": bool(screenshot_uri),
        "thumbnail": {
            "path": str(thumb_jpg),
            "sizeBytes": thumb_jpg.stat().st_size,
        },
        "youtube4k": yt_meta,
        "short9x16": short_meta,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
