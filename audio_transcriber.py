#!/usr/bin/env python3
"""Audio -> Word transcriber.

A small dialog that accepts an audio/video file or a YouTube link,
downloads the audio with yt-dlp when needed, transcribes it locally
with faster-whisper, and saves the result as a .docx document.

Usage:  python3 audio_transcriber.py
"""

import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

MODELS = ["tiny", "base", "small", "medium", "large-v3"]
DEFAULT_MODEL = "medium"  # better accuracy (e.g. Chinese/accents); slower on CPU

FILE_TYPES = [
    ("Audio / video files", "*.wav *.mp3 *.m4a *.ogg *.oga *.opus *.flac *.aac "
                             "*.wma *.mp4 *.webm *.mkv *.avi *.mov *.m4v *.mpg *.ts"),
    ("All files", "*.*"),
]


class Cancelled(Exception):
    pass


def is_url(s: str) -> bool:
    return s.lower().startswith(("http://", "https://"))


def _tools_dir():
    """Bundled helper binaries live in tools/ (next to the script, or inside
    the PyInstaller bundle when packaged)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "tools"
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "tools"
    return Path(__file__).resolve().parent / "tools"


def find_tool(name):
    """Locate a helper binary: bundled tools/ dir first, then system PATH."""
    local = _tools_dir() / (name + (".exe" if os.name == "nt" else ""))
    if local.exists():
        return [str(local)]
    p = shutil.which(name)
    return [p] if p else None


def ytdlp_cmd():
    cmd = find_tool("yt-dlp") or find_tool("youtube-dl")
    if cmd:
        return cmd
    if not getattr(sys, "frozen", False):
        return [sys.executable, "-m", "yt_dlp"]
    raise RuntimeError(
        "yt-dlp not found: install it, or put yt-dlp.exe in the tools folder")


def get_duration(path):
    cmd = find_tool("ffprobe")
    if not cmd:
        return None
    try:
        out = subprocess.run(
            cmd + ["-v", "error", "-show_entries", "format=duration",
                   "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip())
    except Exception:
        return None


def fmt_ts(seconds):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def default_out_name(source):
    """Suggest <name>_transcript.docx based on the source."""
    if is_url(source):
        title = ""
        try:
            out = subprocess.run(
                ytdlp_cmd() + ["--skip-download", "--no-playlist",
                               "--print", "title", source],
                capture_output=True, text=True, timeout=60)
            lines = [l for l in out.stdout.strip().splitlines() if l.strip()]
            if lines:
                title = lines[-1]
        except Exception:
            pass
        if title:
            safe = re.sub(r"[^\w \-]", "", title).strip()
            safe = re.sub(r"\s+", "_", safe)[:80]
            if safe:
                return safe + "_transcript.docx"
        return "youtube_transcript.docx"
    return Path(source).stem + "_transcript.docx"


def run_pipeline(source, out_path, model, timestamps, post, cancel_evt):
    """Full pipeline; runs on a worker thread.

    post(kind, text): kind is 'log', 'status' or 'done'.
    Raises on failure; raises Cancelled if cancel_evt is set.
    """
    tmpdir = None
    audio = source
    try:
        # ---- 1. obtain audio -------------------------------------------
        if is_url(source):
            tmpdir = tempfile.mkdtemp(prefix="whisper_")
            out_tmpl = str(Path(tmpdir) / "audio.%(ext)s")
            cmd = ytdlp_cmd() + ["--newline", "--no-playlist",
                                 "-f", "bestaudio/best",
                                 "-o", out_tmpl, source]
            post("log", "Downloading audio with yt-dlp: " + source)
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                line = line.rstrip()
                if cancel_evt.is_set():
                    proc.kill()
                    raise Cancelled()
                m = re.search(r"(\d+(?:\.\d+)?)%", line)
                if m and "[download]" in line:
                    post("status", f"Downloading... {m.group(1)}%")
                elif line.strip():
                    post("log", line)
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"yt-dlp exited with code {rc}")
            files = sorted(Path(tmpdir).glob("audio.*"))
            if not files:
                raise RuntimeError("yt-dlp produced no audio file")
            audio = str(files[0])
            post("log", f"Downloaded: {audio}")
        else:
            if not Path(source).is_file():
                raise FileNotFoundError(f"No such file: {source}")

        if cancel_evt.is_set():
            raise Cancelled()

        # ---- 2. transcribe ----------------------------------------------
        duration = get_duration(audio)
        if duration:
            post("status", f"Audio duration: {fmt_ts(duration)}")
        elif not find_tool("ffprobe"):
            post("log", "NOTE: ffprobe not found (install ffmpeg) — "
                        "duration metadata will be skipped")

        post("log", f"Loading Whisper model '{model}' "
                    f"(first use of a new model downloads it)...")
        t0 = time.time()
        from faster_whisper import WhisperModel
        model_obj = WhisperModel(model, device="cpu", compute_type="int8")
        post("log", f"Model loaded in {time.time() - t0:.1f}s. Transcribing...")

        t0 = time.time()
        seg_iter, info = model_obj.transcribe(audio, beam_size=5,
                                              vad_filter=True)
        segments = []
        n_words = 0
        for seg in seg_iter:
            if cancel_evt.is_set():
                raise Cancelled()
            text = seg.text.strip()
            if not text:
                continue
            segments.append((seg.start, seg.end, text))
            n_words += len(text.split())
            if duration:
                post("status",
                     f"Transcribing... {fmt_ts(seg.end)} / {fmt_ts(duration)}")
            else:
                post("status", f"Transcribing... {len(segments)} segments")
        post("log", f"Transcription finished in {time.time() - t0:.1f}s "
                    f"({len(segments)} segments, {n_words} words)")

        # ---- 3. write the Word document ----------------------------------
        post("log", "Writing Word document...")
        from docx import Document
        doc = Document()
        doc.add_heading("Transcript", 0)

        meta = doc.add_paragraph()

        def meta_line(label, value):
            r = meta.add_run(f"{label}: ")
            r.bold = True
            meta.add_run(str(value) + "\n")

        meta_line("Source", source)
        meta_line("Created", datetime.now().strftime("%Y-%m-%d %H:%M"))
        meta_line("Engine", f"faster-whisper '{model}' (int8, CPU)")
        if duration:
            meta_line("Duration", fmt_ts(duration))
        meta_line("Words", n_words)
        doc.add_paragraph()

        for start, end, text in segments:
            p = doc.add_paragraph()
            if timestamps:
                r = p.add_run(f"[{fmt_ts(start)}]  ")
                r.bold = True
            p.add_run(text)

        doc.save(out_path)
        post("log", f"Saved: {out_path}")
        post("done", str(out_path))
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


# ----------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Audio -> Word Transcriber")
        self.geometry("660x500")
        self.minsize(540, 400)

        self.q = queue.Queue()
        self.worker = None
        self.cancel_evt = threading.Event()

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        # row 0: source
        ttk.Label(frm, text="Audio file or YouTube link:").grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        self.source_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.source_var).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Button(frm, text="Browse...", command=self.browse).grid(
            row=1, column=2, padx=(8, 0))

        # row 1: options
        opt = ttk.Frame(frm)
        opt.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        ttk.Label(opt, text="Whisper model:").pack(side="left")
        self.model_var = tk.StringVar(value=DEFAULT_MODEL)
        ttk.Combobox(opt, textvariable=self.model_var, values=MODELS,
                     state="readonly", width=10).pack(side="left", padx=(6, 16))
        self.ts_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Timestamps",
                        variable=self.ts_var).pack(side="left")

        # row 2: buttons
        btns = ttk.Frame(frm)
        btns.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        self.run_btn = ttk.Button(btns, text="Transcribe to Word...",
                                  command=self.start)
        self.run_btn.pack(side="left")
        self.cancel_btn = ttk.Button(btns, text="Cancel",
                                     command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))

        # row 3: log
        self.log = scrolledtext.ScrolledText(
            frm, height=14, state="disabled", wrap="word",
            font=("TkFixedFont", 9))
        self.log.grid(row=4, column=0, columnspan=3,
                      sticky="nsew", pady=(4, 0))
        frm.rowconfigure(4, weight=1)

        # row 4: status
        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(frm, textvariable=self.status_var,
                  relief="sunken", anchor="w").grid(
            row=5, column=0, columnspan=3, sticky="ew", pady=(8, 0),
            padx=(0, 0), ipady=2)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.log_msg("Paste a YouTube link or pick a local audio/video file, "
                     "then press 'Transcribe to Word...'.")
        self.after(100, self._poll)

    # ---- helpers -----------------------------------------------------
    def log_msg(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def browse(self):
        path = filedialog.askopenfilename(
            title="Choose an audio or video file", filetypes=FILE_TYPES)
        if path:
            self.source_var.set(path)

    def set_running(self, running):
        self.run_btn.configure(state="disabled" if running else "normal")
        self.cancel_btn.configure(state="normal" if running else "disabled")

    # ---- actions -------------------------------------------------------
    def start(self):
        source = self.source_var.get().strip()
        if not source:
            messagebox.showwarning("Nothing to do",
                                   "Enter a file path or YouTube link first.")
            return
        source = str(Path(source).expanduser())

        out_path = filedialog.asksaveasfilename(
            title="Save Word document as...",
            initialfile=default_out_name(source),
            defaultextension=".docx",
            filetypes=[("Word document", "*.docx")])
        if not out_path:
            return

        self.cancel_evt.clear()
        self.set_running(True)
        self.status_var.set("Working...")
        self.log_msg(f"Source: {source}")
        self.log_msg(f"Output: {out_path}")

        model = self.model_var.get()
        timestamps = self.ts_var.get()
        self.worker = threading.Thread(
            target=self._run,
            args=(source, out_path, model, timestamps),
            daemon=True)
        self.worker.start()

    def _run(self, source, out_path, model, timestamps):
        def post(kind, text):
            self.q.put((kind, text))
        try:
            run_pipeline(source, out_path, model, timestamps,
                         post, self.cancel_evt)
        except Cancelled:
            post("error", "Cancelled.")
        except Exception as e:
            post("error", f"{type(e).__name__}: {e}")

    def _poll(self):
        try:
            while True:
                kind, text = self.q.get_nowait()
                if kind == "log":
                    self.log_msg(text)
                elif kind == "status":
                    self.status_var.set(text)
                elif kind == "done":
                    self.set_running(False)
                    self.status_var.set(f"Done — saved to {text}")
                    self.log_msg("Done.")
                elif kind == "error":
                    self.set_running(False)
                    self.status_var.set("Error — see log.")
                    self.log_msg("ERROR: " + text)
                    messagebox.showerror("Transcription failed", text)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def cancel(self):
        if self.worker and self.worker.is_alive():
            self.cancel_evt.set()
            self.status_var.set("Cancelling...")
            self.log_msg("Cancel requested — stopping after current step.")

    def on_close(self):
        self.cancel_evt.set()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()