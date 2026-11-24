"""Create free synthetic TRAINING examples only using local eSpeak NG and FFmpeg.

Do not treat synthetic speech from this generator as independent test data.
Add consented real recordings and licensed background samples separately.
"""
import argparse
import csv
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

POSITIVE = ("Hey Zoe",)
NEGATIVE = ("Hey Joey", "Hey Joe", "Hey so", "Hey you", "Zoe", "Hello there",
            "Show me", "Go away", "Okay", "Hey Siri", "Hey Sophie",
            "Can you hear me", "I am speaking", "Play the music")
VOICES = ("en-gb", "en-gb+f2", "en-gb+m2", "en-sc", "en-us", "en-us+f3")
SPEEDS = (145, 165, 185)
PITCHES = (35, 50, 65)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    ffmpeg = shutil.which("ffmpeg")
    if not espeak or not ffmpeg:
        p.error("install espeak-ng (or espeak) and ffmpeg locally first")
    root = args.output
    root.mkdir(parents=True, exist_ok=False)
    rows = []
    seen = set()
    with tempfile.TemporaryDirectory() as temp:
        raw = Path(temp) / "source.wav"
        for label, phrases in (("positive", POSITIVE), ("negative", NEGATIVE)):
            for phrase in phrases:
                for voice in VOICES:
                    for speed in SPEEDS:
                        for pitch in PITCHES:
                            name = f"{label}_{len(rows):06d}.wav"
                            dest = root / name
                            subprocess.run([espeak, "-v", voice, "-s", str(speed),
                                            "-p", str(pitch), "-w", str(raw), phrase],
                                           check=True, timeout=20, stdout=subprocess.DEVNULL)
                            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(raw),
                                            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                                            "-n", str(dest)], check=True, timeout=20)
                            with wave.open(str(dest), "rb") as wav:
                                valid = 8000 <= wav.getnframes() <= 32000
                                digest = hashlib.sha256(wav.readframes(wav.getnframes())).digest()
                            if not valid or digest in seen:
                                dest.unlink()
                                continue
                            seen.add(digest)
                            rows.append({"path":name,"label":label,"split":"train",
                                         "group":"synthetic_espeak_family","consent":"yes"})
    with (root/"synthetic_train.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path","label","split","group","consent"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Generated {len(rows)} synthetic training clips; independent held-out data still required.")


if __name__ == "__main__":
    main()
