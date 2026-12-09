Optional: place these Windows executables in this folder and they will be
bundled next to the app (the app looks for them here automatically):

  ffmpeg.exe, ffprobe.exe  - from https://www.gyan.dev/ffmpeg/builds/
                             (ffmpeg-release-essentials.zip -> bin\ folder)
                             or https://github.com/BtbN/FFmpeg-Builds/releases
  yt-dlp.exe               - from https://github.com/yt-dlp/yt-dlp/releases

If a tool is missing here, the app falls back to the system PATH, so you
can also just install ffmpeg and yt-dlp system-wide instead.
Local-file transcription works even without any of these.
