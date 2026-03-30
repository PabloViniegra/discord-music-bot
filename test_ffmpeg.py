"""Test script to verify FFmpeg can play YouTube streams."""

import sys
import yt_dlp

# Extract a test video
ydl_opts = {
    "format": "bestaudio/best",
    "quiet": False,
    "no_warnings": False,
}

query = "never fade away cyberpunk"

with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    print(f"Searching for: {query}")
    info = ydl.extract_info(f"ytsearch:{query}", download=False)

    if info and "entries" in info:
        video = info["entries"][0]

        print(f"\nTitle: {video['title']}")
        print(f"URL: {video['webpage_url']}")
        print(f"Audio URL: {video['url'][:100]}...")
        print(f"Format: {video.get('format_note', 'unknown')}")
        print(f"\nHTTP Headers:")
        for key, value in video.get("http_headers", {}).items():
            print(f"  {key}: {value}")

        # Test FFmpeg command
        print("\n" + "=" * 60)
        print("Testing FFmpeg playback (first 5 seconds)...")
        print("=" * 60)

        import subprocess

        ffmpeg_cmd = [
            "ffmpeg",
            "-reconnect",
            "1",
            "-reconnect_streamed",
            "1",
            "-reconnect_delay_max",
            "5",
            "-user_agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36",
            "-i",
            video["url"],
            "-vn",
            "-b:a",
            "128k",
            "-t",
            "5",  # Only 5 seconds for testing
            "-f",
            "null",
            "-",
        ]

        result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)

        print(f"\nReturn code: {result.returncode}")
        print("\nSTDOUT:")
        print(result.stdout)
        print("\nSTDERR:")
        print(result.stderr[-2000:] if len(result.stderr) > 2000 else result.stderr)
