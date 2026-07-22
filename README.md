# SongVerber 🎶

Turn any song into a **slowed + reverb** or **sped up / nightcore** edit — with
synced lyrics burned into a video — ready to upload to YouTube.

---

## Features

- 🐢 **Slowed + reverb** mode — lowers pitch/tempo together and layers an echo tail
- ⚡ **Sped up (nightcore)** mode — raises pitch/tempo together
- 🎚️ Custom speed control (not locked to the defaults)
- 📝 Lyrics sync from a timed `.lrc` file, **or** auto-timing from plain text via Whisper
- 🎬 Generates an upload-ready `.mp4` with lyrics burned in over a background image
- 🎧 Or skip video entirely and just export the processed audio

---

## Requirements

| Tool | Required? | Install |
|---|---|---|
| Python 3.8+ | ✅ Yes | [python.org](https://www.python.org/downloads/) |
| ffmpeg | ✅ Yes | `brew install ffmpeg` (Mac) · `sudo apt install ffmpeg` (Linux) · [ffmpeg.org](https://ffmpeg.org/download.html) (Windows) |
| openai-whisper | Optional — only for auto-syncing plain-text lyrics | `pip install openai-whisper` |

Check ffmpeg is working:
```bash
ffmpeg -version
```

---

## Setup

```bash
git clone https://github.com/yourusername/SongVerber.git
cd SongVerber
```

Put your song file (and lyrics file / background image, if using them) in this
same folder — the script reads them by filename relative to wherever you run
the command from.

---

## Usage

Basic form:
```bash
python3 index.py <song_file> --mode <slowed|speedup> [options]
```

### Audio only, no video
```bash
python3 index.py song.mp3 --mode slowed --audio-only
```

### Slowed + reverb, with a synced video
```bash
python3 index.py song.mp3 --mode slowed --lyrics song.lrc \
    --background cover.jpg --out slowed_reverb_video.mp4
```

### Sped up (nightcore), auto-syncing plain-text lyrics
```bash
python3 index.py song.mp3 --mode speedup --lyrics lyrics.txt \
    --auto-sync --background cover.jpg --out sped_up_video.mp4
```

### Custom speed
```bash
# subtle slowdown
python3 index.py song.mp3 --mode slowed --speed 0.95 --audio-only

# deep slowdown
python3 index.py song.mp3 --mode slowed --speed 0.7 --audio-only

# mild nightcore
python3 index.py song.mp3 --mode speedup --speed 1.1 --audio-only
```

---

## Options

| Flag | Description | Default |
|---|---|---|
| `audio` (positional) | Path to the input song | — required |
| `--mode` | `slowed` or `speedup` | — required |
| `--speed` | Playback speed multiplier. `<1.0` = slower/lower pitch, `>1.0` = faster/higher pitch | `0.85` for slowed, `1.25` for speedup |
| `--lyrics` | Path to a `.lrc` (timed) or `.txt` (plain) lyrics file | none |
| `--auto-sync` | Auto-generate timing for plain-text lyrics using Whisper | off |
| `--background` | Image or video used as the video background | plain dark background |
| `--audio-only` | Skip video generation, export processed audio only | off |
| `--out` | Output file path | `<mode>_video.mp4` / `<mode>_output.mp3` |
| `--workdir` | Folder for intermediate files | `./fx_output` |

---

## Lyrics files

**Timed `.lrc` file** (each line has a timestamp already):
```
[00:12.34]First line of the song
[00:16.02]Second line
```

**Plain `.txt` file** (no timestamps — requires `--auto-sync`):
```
First line of the song
Second line
```

Timestamps are automatically rescaled to match whatever `--speed` you choose,
so you never need to re-time lyrics by hand for different speeds.

---

## Troubleshooting

**`Operation not permitted` when pointing at a file in `~/Music`**
macOS sandboxes Terminal's access to the Music library. Either:
- Grant access: System Settings → Privacy & Security → Files and Folders (or Full Disk Access) → enable Terminal, then restart Terminal, **or**
- Simpler: copy the song file out of `~/Music` into this project folder and reference it directly.

**`No such file or directory`**
Check for typos in the path, and make sure you're pointing at an actual audio
file (e.g. ending in `.mp3` / `.m4a`), not a folder.

**Only one set of quotes**
If your file path has spaces, wrap it in a single pair of double quotes:
```bash
python3 index.py "/path/with spaces/song.mp3" --mode slowed --audio-only
```
Don't nest single quotes inside — that becomes part of the filename and breaks the path.

**Whisper errors on `--auto-sync`**
Make sure it's installed: `pip install openai-whisper`. First run downloads a
model file (a few hundred MB) — this only happens once.

---

## ⚠️ Copyright note

Changing a song's speed or pitch does not remove copyright. If you don't own
the rights or a license to a track, uploading it to YouTube — even edited —
can still trigger Content ID claims, monetization redirection, or takedowns
depending on the rights holder. This tool is a technical utility only;
clearing rights to use a song is your responsibility.

---

## License

MIT — use, modify, and share freely.
