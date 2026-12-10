import argparse
import asyncio
import base64
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
from PIL import Image
from playwright.sync_api import sync_playwright

from templates import render_slide_html, render_thumbnail_html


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
    # Fallback via ffmpeg stderr duration line
    res = subprocess.run([ffmpeg_bin, "-i", str(audio_path)], capture_output=True, text=True, check=False)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    if m:
        h, mn, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return h * 3600 + mn * 60 + sec
    return 5.0


async def synthesize_section_tts(
    text: str,
    out_mp3: Path,
    voice: str = "hi-IN-MadhurNeural",
    rate: str = "+6%",
    pitch: str = "-2Hz",
) -> List[Tuple[float, float, str]]:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        clean = "Is step ko dhyan se samjhte hain."
    voices_to_try = [voice, "en-IN-PrabhatNeural"] if voice != "en-IN-PrabhatNeural" else [voice]
    last_err: Optional[Exception] = None
    for v in voices_to_try:
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(clean, v, rate=rate, pitch=pitch, boundary="WordBoundary")
                boundaries: List[Tuple[float, float, str]] = []
                with open(out_mp3, "wb") as f:
                    async for chunk in comm.stream():
                        ctype = chunk.get("type")
                        if ctype == "audio":
                            f.write(chunk["data"])
                        elif ctype == "WordBoundary":
                            start_s = float(chunk.get("offset", 0)) / 10_000_000.0
                            dur_s = max(0.08, float(chunk.get("duration", 0)) / 10_000_000.0)
                            w = str(chunk.get("text", "")).strip()
                            if w:
                                boundaries.append((start_s, dur_s, w))
                if out_mp3.exists() and out_mp3.stat().st_size > 256:
                    return boundaries
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"edge-tts failed after retries: {last_err}")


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
    tts_text: str,
) -> List[Tuple[float, float, str]]:
    words = [w for w in re.split(r"\s+", (caption_text or "").strip()) if w]
    if not words:
        return []
    tts_words = [w for w in re.split(r"\s+", (tts_text or "").strip()) if w]
    chunk_size = 5
    chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
    events: List[Tuple[float, float, str]] = []

    # Use WordBoundary timing directly if caption matches TTS words closely
    if len(word_boundaries) >= 3 and abs(len(word_boundaries) - len(words)) <= max(2, int(len(words) * 0.25)):
        ratio = len(word_boundaries) / max(1, len(words))
        for idx in range(0, len(words), chunk_size):
            end_word_idx = min(len(words) - 1, idx + chunk_size - 1)
            wb_start_idx = min(len(word_boundaries) - 1, int(idx * ratio))
            wb_end_idx = min(len(word_boundaries) - 1, int(end_word_idx * ratio))
            t0 = section_start + word_boundaries[wb_start_idx][0]
            t1 = section_start + word_boundaries[wb_end_idx][0] + word_boundaries[wb_end_idx][1]
            t1 = min(section_start + spoken_duration, max(t0 + 0.35, t1 + 0.08))
            events.append((t0, t1, " ".join(words[idx : idx + chunk_size])))
        return events

    # Proportional word-length timing when caption is clean Roman Hinglish & voice is native phonetic Hindi
    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", ch))) for ch in chunks]
    total_w = max(1, sum(weights))
    cursor = section_start + 0.08
    usable_dur = max(0.8, spoken_duration - 0.16)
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


def render_video_track(
    ffmpeg_bin: str,
    work_dir: Path,
    sections: List[Dict[str, Any]],
    topic_title: str,
    accent_hex: str,
    voice: str,
    rate: str,
    pitch: str,
    is_short: bool,
    screenshot_uri: Optional[str],
    out_mp4: Path,
) -> Dict[str, Any]:
    sub_dir = work_dir / ("short_build" if is_short else "yt4k_build")
    sub_dir.mkdir(parents=True, exist_ok=True)
    vw, vh, scale = (540, 960, 2) if is_short else (1920, 1080, 2)
    out_w, out_h = vw * scale, vh * scale  # 1080x1920 or 3840x2160 (4K UHD)

    # Synthesize all audio sections concurrently for speed
    async def synth_all() -> List[List[Tuple[float, float, str]]]:
        tasks = []
        for idx, sec in enumerate(sections):
            tts_txt = str(sec.get("ttsLines") or sec.get("spokenLines") or sec.get("headline") or "").strip()
            mp3_path = sub_dir / f"voice_{idx:02d}.mp3"
            tasks.append(synthesize_section_tts(tts_txt, mp3_path, voice=voice, rate=rate, pitch=pitch))
        return await asyncio.gather(*tasks)

    all_boundaries = asyncio.run(synth_all())

    concat_list_path = sub_dir / "concat.txt"
    concat_entries: List[str] = []
    ass_events: List[Tuple[float, float, str]] = []
    total_cursor = 0.0

    # Render HTML slides in one Playwright browser session for blazing speed
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=scale)
        page = ctx.new_page()

        for idx, sec in enumerate(sections):
            mp3_raw = sub_dir / f"voice_{idx:02d}.mp3"
            wav_pad = sub_dir / f"voice_{idx:02d}.wav"
            spoken_dur = get_audio_duration(ffmpeg_bin, mp3_raw)
            pad_tail = 0.35
            seg_dur = round(spoken_dur + pad_tail, 3)

            # Pad audio cleanly with 0.35s silence
            subprocess.run(
                [ffmpeg_bin, "-y", "-i", str(mp3_raw), "-af", f"apad=pad_dur={pad_tail}", "-t", f"{seg_dur:.3f}", "-ar", "48000", "-ac", "2", str(wav_pad)],
                capture_output=True, check=True
            )

            # Build synchronized captions
            cap_txt = str(sec.get("captionLines") or sec.get("spokenLines") or sec.get("ttsLines") or "").strip()
            tts_txt = str(sec.get("ttsLines") or sec.get("spokenLines") or "").strip()
            ass_events.extend(
                build_caption_events_for_section(cap_txt, total_cursor, spoken_dur, all_boundaries[idx], tts_txt)
            )
            total_cursor += seg_dur

            # Render 4K/HD slide PNG
            html_str = render_slide_html(
                sec, idx, len(sections), topic_title, accent_hex=accent_hex, is_short=is_short, screenshot_data_uri=screenshot_uri
            )
            slide_png = sub_dir / f"slide_{idx:02d}.png"
            page.set_content(html_str, wait_until="load")
            page.wait_for_timeout(120)
            page.screenshot(path=str(slide_png), type="png")

            # Convert static 4K PNG -> smooth subtle fade segment MP4
            seg_vid = sub_dir / f"seg_{idx:02d}.mp4"
            fade_out_st = max(0.25, seg_dur - 0.25)
            vf = f"scale={out_w}:{out_h},fade=t=in:st=0:d=0.22,fade=t=out:st={fade_out_st:.3f}:d=0.22,format=yuv420p"
            subprocess.run(
                [
                    ffmpeg_bin, "-y",
                    "-loop", "1", "-framerate", "24", "-t", f"{seg_dur:.3f}", "-i", str(slide_png),
                    "-i", str(wav_pad),
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "192k",
                    "-shortest", str(seg_vid)
                ],
                capture_output=True, check=True
            )
            concat_entries.append(f"file '{seg_vid.name}'")

        browser.close()

    concat_list_path.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
    merged_raw = sub_dir / "merged_raw.mp4"
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", concat_list_path.name, "-c", "copy", merged_raw.name],
        cwd=str(sub_dir), capture_output=True, check=True
    )

    # Burn crisp .ass captions + generate ultra-soft royalty-free ambient pad mixed softly under Male voice
    ass_path = sub_dir / "subs.ass"
    write_ass_file(ass_path, ass_events, out_w, out_h, is_short=is_short)

    pad_expr = "0.025*sin(2*PI*110*t)+0.018*sin(2*PI*164.81*t)+0.015*sin(2*PI*220*t)+0.012*sin(2*PI*329.63*t)"
    filter_complex = (
        f"[0:v]ass=subs.ass[vout];"
        f"aevalsrc='{pad_expr}':s=48000:d={total_cursor:.3f},lowpass=f=420,volume=0.22,"
        f"afade=t=in:st=0:d=1.5,afade=t=out:st={max(0.5, total_cursor - 2.0):.3f}:d=1.8[bgm];"
        f"[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[voice];"
        f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2,aresample=48000[aout]"
    )
    maxrate = "2800k" if is_short else "5500k"
    bufsize = "5600k" if is_short else "11000k"
    subprocess.run(
        [
            ffmpeg_bin, "-y",
            "-i", merged_raw.name,
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-maxrate", maxrate, "-bufsize", bufsize,
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out_mp4.resolve()),
        ],
        cwd=str(sub_dir), capture_output=True, check=True
    )

    return {
        "path": str(out_mp4),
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
    rate = str(manifest.get("rate") or "+6%")
    pitch = str(manifest.get("pitch") or "-2Hz")
    ref_url = str(manifest.get("referenceUrl") or "").strip()

    screenshot_uri = capture_reference_screenshot(ref_url, out_dir / "ref_capture.png") if ref_url else None

    # 1. Render crisp 1280x720 High-CTR Thumbnail (<2MB JPEG)
    thumb_spec = manifest.get("thumbnailSpec") or {}
    thumb_html = render_thumbnail_html(thumb_spec, topic_title, screenshot_data_uri=screenshot_uri)
    thumb_png = out_dir / "thumb_raw.png"
    thumb_jpg = out_dir / "thumb.jpg"
    render_html_to_image(thumb_html, thumb_png, vw=1280, vh=720, scale=1, img_type="png")
    with Image.open(thumb_png) as im:
        im.convert("RGB").save(thumb_jpg, format="JPEG", quality=92, optimize=True)
    if thumb_png.exists():
        thumb_png.unlink()

    # 2. Render Full 4K (3840x2160) Deep-Research YouTube Tutorial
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
            is_short=False,
            screenshot_uri=screenshot_uri,
            out_mp4=out_dir / "youtube_4k.mp4",
        )

    # 3. Render 9:16 Vertical YouTube Short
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
            is_short=True,
            screenshot_uri=screenshot_uri,
            out_mp4=out_dir / "short_9x16.mp4",
        )

    result = {
        "jobId": manifest.get("jobId") or "local-test",
        "topicTitle": topic_title,
        "voiceUsed": voice,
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
