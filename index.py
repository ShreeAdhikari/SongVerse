#!/usr/bin/env python3
"""
song_fx_lyrics_video.py

Turn an uploaded song into a "slowed + reverb" or "sped up / nightcore"
version, with synced lyrics burned into an .mp4 for YouTube.

REQUIREMENTS
    - ffmpeg installed and on PATH (https://ffmpeg.org/download.html)
    - Python 3.8+
    - (optional, only for auto-syncing plain-text lyrics) openai-whisper:
          pip install openai-whisper

INPUT LYRICS FORMATS SUPPORTED
    1) A .lrc file (timed lyrics), e.g.:
          [00:12.34]First line of the song
          [00:16.02]Second line
    2) A plain .txt file with one lyric line per line, and NO timestamps.
       In this case pass --auto-sync and whisper will generate the timing
       for you from the original (unmodified) audio.

USAGE EXAMPLES
    # Slowed + reverb, with an already-timed .lrc file
    python song_fx_lyrics_video.py song.mp3 --mode slowed --lyrics song.lrc \
        --background cover.jpg --out slowed_reverb_video.mp4

    # Sped up (nightcore style), auto-sync plain lyrics with whisper
    python song_fx_lyrics_video.py song.mp3 --mode speedup --lyrics lyrics.txt \
        --auto-sync --background cover.jpg --out sped_up_video.mp4

    # Just the audio effect, no video/lyrics
    python song_fx_lyrics_video.py song.mp3 --mode slowed --audio-only

NOTES ON YOUTUBE / COPYRIGHT
    Modifying a song's speed/pitch does not remove copyright. If you don't
    own the rights or a license to the track, YouTube's Content ID will
    very likely flag/mute/monetize-claim the upload, and depending on the
    rights holder it can also get the video taken down or your channel
    strike. This script is purely a technical tool -- rights clearance is
    on you.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import List, Optional


# --------------------------------------------------------------------------
# Utilities
# --------------------------------------------------------------------------

def check_ffmpeg():
    if shutil.which("ffmpeg") is None:
        sys.exit(
            "ERROR: ffmpeg not found on PATH. Install it first:\n"
            "  macOS:   brew install ffmpeg\n"
            "  Ubuntu:  sudo apt install ffmpeg\n"
            "  Windows: https://ffmpeg.org/download.html"
        )


def run(cmd: List[str]):
    """Run a subprocess command, raising with full output on failure."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(cmd)}\n--- stderr ---\n{result.stderr}"
        )
    return result


# --------------------------------------------------------------------------
# 1) AUDIO EFFECT (slowed + reverb  /  sped up)
# --------------------------------------------------------------------------

def process_audio(
    input_path: str,
    output_path: str,
    mode: str,
    speed: float,
    reverb_strength: float = 0.35,
):
    """
    mode: 'slowed' or 'speedup'
    speed: playback rate multiplier.
        slowed  -> typically 0.75-0.9  (0.85 is a common "slowed+reverb" default)
        speedup -> typically 1.15-1.3  (1.25 is a common "nightcore" default)

    asetrate changes the sample rate the audio is *interpreted* at, which
    shifts pitch and speed together (the classic slowed/nightcore sound).
    aresample brings it back to a standard playback rate afterwards.
    A few chained aecho filters approximate a reverb tail for the slowed
    version.
    """
    check_ffmpeg()

    # Get original sample rate so the pitch/speed shift is accurate
    probe = run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate", "-of",
        "default=noprint_wrappers=1:nokey=1", input_path
    ])
    orig_rate = int(probe.stdout.strip())
    new_rate = int(orig_rate * speed)

    filters = [f"asetrate={new_rate}", f"aresample={orig_rate}"]

    if mode == "slowed":
        # Layer a few echoes with decreasing gain/delay to fake a reverb tail
        filters.append(f"aecho=0.8:0.9:60:{reverb_strength}")
        filters.append(f"aecho=0.7:0.8:150:{reverb_strength * 0.6}")
        filters.append(f"aecho=0.6:0.7:300:{reverb_strength * 0.3}")
        # Gentle low-pass to soften the high end, common in slowed edits
        filters.append("lowpass=f=9000")
    elif mode == "speedup":
        # Nightcore edits are usually left brighter/cleaner, no reverb
        pass
    else:
        raise ValueError("mode must be 'slowed' or 'speedup'")

    filter_str = ",".join(filters)

    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-filter:a", filter_str,
        "-vn", output_path,
    ]
    run(cmd)
    print(f"[audio] wrote {output_path}  (speed x{speed}, mode={mode})")


# --------------------------------------------------------------------------
# 2) LYRICS PARSING + TIME SCALING
# --------------------------------------------------------------------------

@dataclass
class LyricLine:
    start: float  # seconds
    text: str


LRC_TIME_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def parse_lrc(path: str) -> List[LyricLine]:
    lines = []
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            matches = list(LRC_TIME_RE.finditer(raw))
            if not matches:
                continue
            text = LRC_TIME_RE.sub("", raw).strip()
            for m in matches:
                minutes, seconds = m.groups()
                t = int(minutes) * 60 + float(seconds)
                lines.append(LyricLine(start=t, text=text))
    lines.sort(key=lambda l: l.start)
    return lines


def auto_sync_lyrics(audio_path: str, text_path: str) -> List[LyricLine]:
    """
    Use whisper to transcribe the ORIGINAL (unmodified-speed) audio and get
    timestamps, then align each of your plain-text lyric lines to the
    closest transcribed segment start time in order.

    This works best when your text file's line breaks roughly match how
    the vocals phrase the song.
    """
    try:
        import whisper
    except ImportError:
        sys.exit(
            "ERROR: --auto-sync requires openai-whisper.\n"
            "Install it with:  pip install openai-whisper\n"
            "(also requires ffmpeg, which you already have)"
        )

    with open(text_path, "r", encoding="utf-8") as f:
        target_lines = [l.strip() for l in f if l.strip()]

    print("[lyrics] transcribing original audio with whisper (this can take a while)...")
    model = whisper.load_model("small")
    result = model.transcribe(audio_path, word_timestamps=False)
    segments = result["segments"]  # each has 'start' and 'text'

    # Simple sequential alignment: walk through whisper segments in order
    # and assign one to each of your target lyric lines, in order.
    lines = []
    seg_idx = 0
    for target in target_lines:
        if seg_idx < len(segments):
            start = segments[seg_idx]["start"]
            seg_idx += 1
        else:
            # ran out of segments; extrapolate using last known gap
            start = lines[-1].start + 3.0 if lines else 0.0
        lines.append(LyricLine(start=start, text=target))

    print(f"[lyrics] auto-synced {len(lines)} lines from whisper transcription")
    return lines


def scale_lyric_times(lines: List[LyricLine], speed: float) -> List[LyricLine]:
    """
    If the track now plays at `speed` (e.g. 0.85 = slower), everything in
    the new audio happens later in wall-clock time by a factor of 1/speed.
    """
    factor = 1.0 / speed
    return [LyricLine(start=l.start * factor, text=l.text) for l in lines]


def write_ass_subtitles(lines: List[LyricLine], audio_duration: float, out_path: str,
                         font: str = "Arial", font_size: int = 52):
    """
    Write a simple centered-lyrics .ass subtitle file. Each line is shown
    from its start time until the next line begins (or +4s for the last one).
    """
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyrics,{font},{font_size},&H00FFFFFF,&H00000000,&H80000000,0,0,1,3,1,2,60,60,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def fmt_time(t: float) -> str:
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = t % 60
        return f"{h:d}:{m:02d}:{s:05.2f}"

    events = []
    for i, line in enumerate(lines):
        end = lines[i + 1].start if i + 1 < len(lines) else min(line.start + 4.0, audio_duration)
        end = max(end, line.start + 0.5)
        text = line.text.replace("\n", "\\N")
        events.append(f"Dialogue: 0,{fmt_time(line.start)},{fmt_time(end)},Lyrics,,0,0,0,,{text}")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")

    print(f"[lyrics] wrote subtitle file {out_path} ({len(lines)} lines)")


# --------------------------------------------------------------------------
# 3) VIDEO ASSEMBLY
# --------------------------------------------------------------------------

def get_duration(path: str) -> float:
    probe = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ])
    return float(probe.stdout.strip())


def build_video(processed_audio: str, ass_path: Optional[str], background: Optional[str],
                 output_path: str, resolution=(1920, 1080)):
    """
    background: path to an image (loops as a static video) or a video file.
                If None, a plain dark background is generated.
    ass_path:   subtitle file to burn in. If None, outputs audio-only-visual video.
    """
    check_ffmpeg()
    w, h = resolution
    duration = get_duration(processed_audio)

    if background:
        is_image = os.path.splitext(background)[1].lower() in (".jpg", ".jpeg", ".png", ".webp")
        video_input = ["-loop", "1", "-i", background] if is_image else ["-i", background]
    else:
        video_input = ["-f", "lavfi", "-i", f"color=c=0x101014:s={w}x{h}"]

    vf_parts = [f"scale={w}:{h}:force_original_aspect_ratio=increase", f"crop={w}:{h}"]
    if ass_path:
        # escape path for ffmpeg filter syntax
        escaped = ass_path.replace(":", "\\:")
        vf_parts.append(f"subtitles={escaped}")
    vf = ",".join(vf_parts)

    cmd = [
        "ffmpeg", "-y",
        *video_input,
        "-i", processed_audio,
        "-vf", vf,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-t", str(duration),
        output_path,
    ]
    run(cmd)
    print(f"[video] wrote {output_path}")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio", help="Path to the input song (mp3/wav/etc)")
    ap.add_argument("--mode", choices=["slowed", "speedup"], required=True)
    ap.add_argument("--speed", type=float, default=None,
                     help="Speed multiplier. Defaults: slowed=0.85, speedup=1.25")
    ap.add_argument("--lyrics", help="Path to .lrc (timed) or .txt (plain, needs --auto-sync)")
    ap.add_argument("--auto-sync", action="store_true",
                     help="Auto-generate timing for plain-text lyrics using whisper")
    ap.add_argument("--background", help="Image or video to use as the video background")
    ap.add_argument("--audio-only", action="store_true", help="Skip video generation entirely")
    ap.add_argument("--out", default=None, help="Output file path")
    ap.add_argument("--workdir", default="./fx_output", help="Where intermediate files go")
    args = ap.parse_args()

    os.makedirs(args.workdir, exist_ok=True)
    speed = args.speed or (0.85 if args.mode == "slowed" else 1.25)

    processed_audio = os.path.join(args.workdir, f"processed_{args.mode}.mp3")
    process_audio(args.audio, processed_audio, args.mode, speed)

    if args.audio_only:
        final_audio_out = args.out or f"{args.mode}_output.mp3"
        shutil.copy(processed_audio, final_audio_out)
        print(f"\nDone. Audio file: {final_audio_out}")
        return

    lines = None
    if args.lyrics:
        ext = os.path.splitext(args.lyrics)[1].lower()
        if ext == ".lrc":
            raw_lines = parse_lrc(args.lyrics)
        elif args.auto_sync:
            raw_lines = auto_sync_lyrics(args.audio, args.lyrics)
        else:
            sys.exit("A .txt lyrics file needs --auto-sync, or provide a timed .lrc file instead.")
        lines = scale_lyric_times(raw_lines, speed)

    ass_path = None
    if lines:
        ass_path = os.path.join(args.workdir, "lyrics.ass")
        duration = get_duration(processed_audio)
        write_ass_subtitles(lines, duration, ass_path)

    out = args.out or f"{args.mode}_video.mp4"
    build_video(processed_audio, ass_path, args.background, out)
    print(f"\nDone. Video ready to upload: {out}")


if __name__ == "__main__":
    main()

#python3 index.py "/full/path/to/song.mp3" --mode slowed --audio-only
