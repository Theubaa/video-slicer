#!/usr/bin/env python3
"""
video_splitter_zip.py

Split a (very large) video into fixed-length chunks (default: 60 seconds)
without re-encoding (fast, -c copy), rename chunks as "chunk1.ext", "chunk2.ext", ...
and package them into a .zip file.

Requires: ffmpeg and ffprobe in PATH.
Tested with Python 3.9+.

Usage:
  python video_splitter_zip.py /path/to/video.mp4
  python video_splitter_zip.py /path/to/video.mp4 --chunk-seconds 60 --output-dir ./out --prefix chunk

Notes:
- For the fastest processing and to avoid quality loss, this script uses stream copy (-c copy).
  If your input has non-keyframe-friendly codecs, some chunks may not start exactly on the requested
  boundary. To force re-encoding (slower), pass --reencode.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

def which(cmd: str) -> Optional[str]:
    """Return full path to an executable or None if not found."""
    return shutil.which(cmd)

def check_dependencies() -> None:
    """Ensure ffmpeg and ffprobe are available."""
    missing = []
    if not which("ffmpeg"):
        missing.append("ffmpeg")
    if not which("ffprobe"):
        missing.append("ffprobe")
    if missing:
        print(f"Error: Missing dependencies: {', '.join(missing)}. "
              f"Please install them and ensure they are in your PATH.", file=sys.stderr)
        sys.exit(1)

def get_duration_s(input_path: Path) -> Optional[float]:
    """Return the duration in seconds using ffprobe, or None if it fails."""
    try:
        # ffprobe prints duration as a float (seconds) with -show_entries format=duration
        cmd = [
            "ffprobe", "-v", "error", "-hide_banner",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_path)
        ]
        out = subprocess.check_output(cmd, text=True).strip()
        return float(out)
    except Exception:
        return None

def run_ffmpeg_segment(
    input_path: Path,
    out_dir: Path,
    chunk_seconds: int,
    ext: str,
    reencode: bool = False
) -> List[Path]:
    """
    Use ffmpeg to segment the video into fixed-length chunks.
    Returns the list of generated paths in numeric order.
    """
    # We first write with a numeric pattern, then rename to user-friendly "chunkN"
    pattern = out_dir / f"tmp_%05d{ext}"
    common = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-i", str(input_path),
        "-map", "0",
        "-f", "segment",
        "-segment_time", str(chunk_seconds),
        "-reset_timestamps", "1"
    ]

    if reencode:
        # Re-encode to widely compatible settings (slower, but frame-accurate chunk starts).
        # You can tweak the preset/bitrate if needed.
        cmd = common + ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-b:a", "160k", str(pattern)]
    else:
        # Fast stream copy (no re-encoding)
        cmd = common + ["-c", "copy", str(pattern)]

    subprocess.check_call(cmd)

    # Collect generated files matching the pattern
    files = sorted(out_dir.glob(f"tmp_*{ext}"))
    return files

def safe_rename_chunks(
    files: List[Path],
    prefix: str,
    ext: str
) -> List[Path]:
    """Rename tmp_* files to prefix1.ext, prefix2.ext, ... and return new paths."""
    renamed = []
    # Use a temporary staging rename to avoid collisions
    for idx, p in enumerate(files, start=1):
        final = p.with_name(f"{prefix}{idx}{ext}")
        p.rename(final)
        renamed.append(final)
    return renamed

def zip_chunks(chunks_dir: Path, zip_base_path: Path) -> Path:
    """
    Create a zip archive containing the chunk files.
    Returns the path to the created zip (zip_base_path with .zip extension).
    """
    # shutil.make_archive returns the path to the archive (without extension passed in some versions),
    # but we compute reliably:
    base = str(zip_base_path)
    zip_path = shutil.make_archive(base, "zip", root_dir=chunks_dir)
    return Path(zip_path)

def humanize_seconds(total_seconds: float) -> str:
    total_seconds = int(total_seconds)
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    if h > 0:
        return f"{h}h {m}m {s}s"
    elif m > 0:
        return f"{m}m {s}s"
    else:
        return f"{s}s"

def main() -> None:
    parser = argparse.ArgumentParser(description="Split a large video into fixed-length chunks and zip them.")
    parser.add_argument("input", type=str, help="Path to the input video file (e.g., /path/to/video.mp4)")
    parser.add_argument("--chunk-seconds", type=int, default=60, help="Chunk size in seconds (default: 60)")
    parser.add_argument("--output-dir", type=str, default=None, help="Directory to place the chunks and zip (default: alongside input)")
    parser.add_argument("--prefix", type=str, default="chunk", help="Filename prefix for chunks (default: 'chunk')")
    parser.add_argument("--reencode", action="store_true", help="Force re-encoding (slower, more accurate segment boundaries)")

    args = parser.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists() or not input_path.is_file():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    check_dependencies()

    # Determine extension and output root
    ext = input_path.suffix  # keep container/extension (e.g., .mp4, .mkv)
    if not ext:
        # default to .mp4 if no extension
        ext = ".mp4"

    # Output base directory
    out_root = Path(args.output_dir).expanduser().resolve() if args.output_dir else input_path.parent
    base_name = input_path.stem
    chunks_dir = out_root / f"{base_name}_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    # Print basic info
    duration = get_duration_s(input_path)
    if duration is not None:
        print(f"Input: {input_path.name}")
        print(f"Duration: {humanize_seconds(duration)} ({duration:.2f}s)")
    else:
        print(f"Input: {input_path.name}")
        print("Duration: unknown (ffprobe failed)")

    # Segment with ffmpeg
    try:
        files = run_ffmpeg_segment(
            input_path=input_path,
            out_dir=chunks_dir,
            chunk_seconds=max(1, int(args.chunk_seconds)),
            ext=ext,
            reencode=bool(args.reencode),
        )
    except subprocess.CalledProcessError as e:
        print("ffmpeg failed during segmentation.", file=sys.stderr)
        print("Tip: Try again with --reencode to force re-encoding.", file=sys.stderr)
        sys.exit(e.returncode)

    if not files:
        print("No chunks were generated. Nothing to do.", file=sys.stderr)
        sys.exit(2)

    # Rename files to chunk1.ext, chunk2.ext, ...
    renamed = safe_rename_chunks(files, args.prefix, ext)

    # Create a zip archive containing only the chunk files
    zip_base = out_root / f"{base_name}_chunks"
    zip_path = zip_chunks(chunks_dir, zip_base)

    # Summary
    total_size_bytes = sum(p.stat().st_size for p in renamed)
    print(f"Created {len(renamed)} chunks in: {chunks_dir}")
    print(f"Total chunks size: {total_size_bytes / (1024*1024):.2f} MB")
    print(f"Zip file: {zip_path}")

if __name__ == "__main__":
    main()
