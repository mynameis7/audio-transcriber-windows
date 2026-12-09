# Audio Transcriber - Windows packaging kit

`audio_transcriber.py` is a small desktop app (tkinter) that transcribes a
local audio/video file or a YouTube link (via yt-dlp) using faster-whisper,
and saves the result as a Word `.docx`.

This kit packages it as a Windows executable with PyInstaller.

> **Note:** PyInstaller cannot cross-compile. The `.exe` must be built on a
> Windows machine (or via the included GitHub Actions workflow). This Linux
> dev box can only prepare and sanity-check the kit.

## Option A - build on any Windows 10/11 PC

1. Install **Python 3.12** from https://www.python.org/downloads/
   (3.11/3.13 also work; 3.14 may lack prebuilt wheels for ctranslate2).
2. Copy this whole folder to the PC.
3. *(Optional)* Put `ffmpeg.exe`, `ffprobe.exe`, `yt-dlp.exe` into `tools\`
   - see `tools\README.txt`. They get bundled automatically. YouTube
   downloads need yt-dlp + ffmpeg; plain local files do not.
4. Double-click **`build_windows.bat`** (or run it from cmd).
   It installs [uv](https://docs.astral.sh/uv/) if missing, creates the
   virtual environment with `uv sync`, and runs PyInstaller via `uv run`.
5. Result: **`dist\AudioTranscriber\AudioTranscriber.exe`**.
   Distribute the *entire* `AudioTranscriber` folder (one-folder build -
   faster startup and fewer antivirus false positives than one-file).

Manual equivalent (if you already have uv):

```
uv python install 3.12
uv sync
uv run pyinstaller --noconfirm audio_transcriber.spec
```

## First run on a target machine

- The chosen Whisper model (`small` by default) downloads from Hugging Face
  on first use (~460 MB; `medium` is ~1.5 GB) and is cached under
  `%USERPROFILE%\.cache\huggingface`. After that it works offline.
- For offline deployment, copy that cache folder from a prepared machine.

## Option B - build via GitHub Actions (no Windows PC needed)

Push this folder to a GitHub repo; the included
`.github/workflows/build-windows.yml` builds on `windows-latest` and uploads
`AudioTranscriber-windows-x64` as a downloadable artifact (Actions tab).

## Tuning

- Default model: edit `DEFAULT_MODEL` in `audio_transcriber.py`.
- To show a console for debugging, set `console=True` in the spec.
