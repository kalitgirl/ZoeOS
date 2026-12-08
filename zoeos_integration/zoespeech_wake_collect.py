"""Private, opt-in real-speech corpus collection for ZoeSpeech wake training."""
import argparse
import csv
import hashlib
import io
import os
from pathlib import Path
import re
import tempfile
import wave

RATE = 16000
FIELDS = ("path", "label", "split", "group", "consent")
GROUP = re.compile(r"[A-Za-z0-9_-]{3,64}")


def validate(data, label):
    if label not in ("positive", "negative"):
        raise ValueError("invalid_label")
    if len(data) > RATE*2*300+4096:
        raise ValueError("audio_too_large")
    with wave.open(io.BytesIO(data), "rb") as source:
        if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (RATE,1,2):
            raise ValueError("expected_16k_mono_pcm16")
        frames = source.getnframes()
        if not RATE//2 <= frames <= RATE*(2 if label=="positive" else 300):
            raise ValueError("invalid_duration")
        pcm = source.readframes(frames)
        if len(pcm) != frames*2:
            raise ValueError("truncated_wav")
    # Reject digital silence and detect duplicates by PCM rather than WAV metadata.
    if not any(pcm):
        raise ValueError("silent_audio")
    return hashlib.sha256(pcm).hexdigest()


def add(root, data, label, split, group, consent):
    if consent is not True or split not in ("train","test") or not GROUP.fullmatch(group):
        raise ValueError("consent_and_valid_group_required")
    digest = validate(data,label)
    root = Path(root).expanduser().resolve()
    if any((p/".git").exists() for p in (root,*root.parents)):
        raise ValueError("corpus_must_be_outside_git")
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.stat().st_mode & 0o077:
        raise ValueError("corpus_directory_must_be_private")
    manifest = root/"manifest.csv"
    lock = root/".collect.lock"
    fd = os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    dest = root/(digest+".wav")
    created = False
    temp = None
    try:
        rows = []
        if manifest.exists():
            with manifest.open(newline="",encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                if tuple(reader.fieldnames or ()) != FIELDS:
                    raise ValueError("invalid_manifest")
                rows = list(reader)
        if any(r["group"]==group and r["split"]!=split for r in rows):
            raise ValueError("source_group_leakage")
        if dest.exists() or any(r["path"]==dest.name for r in rows):
            raise ValueError("duplicate_audio")
        with os.fdopen(os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as handle:
            created = True
            handle.write(data)
        rows.append(dict(path=dest.name,label=label,split=split,group=group,consent="yes"))
        with tempfile.NamedTemporaryFile(mode="w",newline="",encoding="utf-8",dir=root,delete=False) as handle:
            temp = Path(handle.name)
            writer=csv.DictWriter(handle,fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temp,manifest)
        return dest.name
    except Exception:
        if created:
            dest.unlink(missing_ok=True)
        raise
    finally:
        if temp:
            temp.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def record(seconds):
    import sounddevice as sd
    if not .5 <= seconds <= 300:
        raise ValueError("invalid_duration")
    input("Press Enter to start recording. Everyone audible must consent. ")
    print("Recording now.")
    pcm = sd.rec(round(seconds*RATE),samplerate=RATE,channels=1,dtype="int16",blocking=True)
    print("Recording stopped.")
    buffer = io.BytesIO()
    with wave.open(buffer,"wb") as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(RATE)
        out.writeframes(pcm.astype("<i2",copy=False).tobytes())
    return buffer.getvalue()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--label",required=True,choices=["positive","negative"])
    p.add_argument("--split",required=True,choices=["train","test"])
    p.add_argument("--group",required=True,help="Pseudonymous speaker or recording source; same group for all derivatives.")
    p.add_argument("--consent",action="store_true",help="Confirm permission of everyone audible and rights to use recording.")
    src=p.add_mutually_exclusive_group(required=True)
    src.add_argument("--wav",type=Path)
    src.add_argument("--record-seconds",type=float)
    args=p.parse_args()
    if not args.consent:
        p.error("explicit consent required")
    if not GROUP.fullmatch(args.group):
        p.error("invalid group")
    if args.wav:
        if args.wav.stat().st_size > RATE*2*300+4096:
            p.error("audio too large")
        data=args.wav.read_bytes()
    else:
        limit=2 if args.label=="positive" else 300
        if not .5 <= args.record_seconds <= limit:
            p.error("invalid duration")
        data=record(args.record_seconds)
    if input("Save this recording to the private corpus? [y/N] ").strip().lower()!="y":
        print("Discarded.")
        return
    print("Saved:",add(args.root,data,args.label,args.split,args.group,True))


if __name__=="__main__":
    main()
