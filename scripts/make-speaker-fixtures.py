"""Generate original test tones or convert a local reference clip for hardware diagnostics."""
import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", required=True, help="Path to ffmpeg executable")
    parser.add_argument("--source", type=Path, help="Optional local audio; do not commit outputs from this mode")
    parser.add_argument("--start", type=float, default=5.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    formats = (("wav", "pcm_s16le", 523), ("mp3", "libmp3lame", 659))
    for extension, codec, frequency in formats:
        source = (["-ss", str(args.start), "-i", str(args.source)] if args.source else
                  ["-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=16000"])
        extra = ["-b:a", "40k", "-write_xing", "0", "-id3v2_version", "0"] if extension == "mp3" else []
        subprocess.run(
            [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *source, "-t", "2.5", "-ac", "1",
             "-ar", "16000", "-vn", "-map_metadata", "-1", "-af",
             "afade=t=in:d=0.05,afade=t=out:st=2.40:d=0.10", "-c:a", codec, *extra,
             str(args.output / f"speaker.{extension}")],
            check=True,
        )


if __name__ == "__main__":
    main()
