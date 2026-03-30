"""Test yt-dlp directly to see what URL it provides."""

import yt_dlp
import subprocess

YTDL_OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": False,
    "no_warnings": False,
    "default_search": "auto",
    "source_address": "0.0.0.0",
}

url = "https://www.youtube.com/watch?v=AN1RJF55NXI"

print(f"Extracting info for: {url}")
print("=" * 60)

with yt_dlp.YoutubeDL(YTDL_OPTIONS) as ydl:
    info = ydl.extract_info(url, download=False)

    if info:
        print(f"\nTitle: {info.get('title')}")
        print(f"Format: {info.get('format')}")
        audio_url = info.get("url", "")
        print(f"Audio URL: {audio_url[:150]}...")

        # Check if formats are available
        formats = info.get("formats", [])
        print(f"\nAvailable formats: {len(formats)}")

        # Find best audio
        audio_formats = [
            f
            for f in formats
            if f.get("acodec") != "none" and f.get("vcodec") == "none"
        ]
        if audio_formats:
            best_audio = audio_formats[-1]
            print(f"\nBest audio format:")
            print(f"  Format ID: {best_audio.get('format_id')}")
            print(f"  Extension: {best_audio.get('ext')}")
            print(f"  Audio codec: {best_audio.get('acodec')}")
            print(f"  Audio bitrate: {best_audio.get('abr', 'unknown')}")

            # Try with yt-dlp's get_url
            print(f"\nTrying to play with yt-dlp's URL...")
            test_url = best_audio.get("url", audio_url)

            # Test with ffprobe first (less invasive)
            print("\nTesting with ffprobe...")
            ffprobe_cmd = [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                "-user_agent",
                info.get("http_headers", {}).get("User-Agent", "Mozilla/5.0"),
                test_url,
            ]

            result = subprocess.run(
                ffprobe_cmd, capture_output=True, text=True, timeout=10
            )

            if result.returncode == 0:
                print(f"SUCCESS! Duration: {result.stdout.strip()}s")
                print("\nThe URL is VALID and accessible by FFmpeg!")
            else:
                print(f"FAILED with return code: {result.returncode}")
                print(f"STDERR: {result.stderr}")
        else:
            print("\nNo audio-only formats found!")
