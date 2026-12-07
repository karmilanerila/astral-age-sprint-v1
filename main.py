"""Astral Age Sprint — entrypoint.

Copies the pre-rendered 8-still sheet (keyframes.jpg, built from
video.mp4 with the exact ffmpeg/ffprobe/awk commands in the bounty
RULES) to /output/entry.png and prints that path.

Standard library only. Deterministic: the output is a byte copy of
keyframes.jpg, which the generator reproduces identically on re-run.
"""

import os
import shutil


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "keyframes.jpg")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "entry.png")
    with open(src, "rb") as f:
        data = f.read()
    if not data:
        raise SystemExit("keyframes.jpg is empty, refusing to hand in a blank sheet")
    if data[:3] != b"\xff\xd8\xff":
        raise SystemExit("keyframes.jpg is not a JPEG, refusing to hand in a bad sheet")
    with open(out, "wb") as f:
        f.write(data)
    os.chmod(out, 0o644)
    written = os.path.getsize(out)
    if written != len(data) or written > 1_048_576:
        raise SystemExit(f"entry.png failed gate: {written} bytes")
    print(out)
    print(f"entry.png: {written} bytes")


if __name__ == "__main__":
    main()
