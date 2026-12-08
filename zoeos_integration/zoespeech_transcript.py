"""Bounded session-local transcript assembly; no network or persistence."""
import re


def _normalise(word):
    return re.sub(r"[^\w']", "", word.casefold())


class Transcript:
    def __init__(self):
        self._words = []
        self._next = 0
        self._closed = False

    def append(self, text, *, sequence, overlap=False):
        if self._closed or type(sequence) is not int or sequence != self._next:
            raise ValueError("invalid_transcript_sequence")
        if not isinstance(text, str) or len(text) > 8192 or type(overlap) is not bool:
            raise ValueError("invalid_transcript_input")
        words = text.split()
        trim = 0
        if overlap:
            # Only reconcile multiword matches on explicitly overlapping audio.
            for n in range(min(4, len(words), len(self._words)), 1, -1):
                left = [_normalise(w) for w in self._words[-n:]]
                right = [_normalise(w) for w in words[:n]]
                if all(left) and left == right and len(set(left)) > 1:
                    trim = n
                    break
        if len(self._words) + len(words) - trim > 4096:
            raise ValueError("transcript_capacity_exceeded")
        self._words.extend(words[trim:])
        self._next += 1
        return self.snapshot()

    def snapshot(self):
        return {"text": " ".join(self._words), "final": self._closed,
                "next_sequence": self._next}

    def finish(self):
        self._closed = True
        return self.snapshot()
