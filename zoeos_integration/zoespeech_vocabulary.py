"""Host-opt-in vocabulary hints for ordinary local Whisper dictation."""
import os
import re
from .vocabulary_memory import term_key

DEFAULT_TERMS = ("ZoeOS", "ZoeVoiceGen", "ZoeEvolution", "ZoeSpeech",
                 "ZoeMemory", "ZoeSurfaceCorrect", "Live2D", "ONNX", "Whisper")
MAX_CUSTOM = 12
TERM = re.compile(r"[A-Za-z0-9][A-Za-z0-9 '\-]{0,39}", re.ASCII)


def available(backend, environ=None):
    env = os.environ if environ is None else environ
    return backend == "whisper" and env.get("ZOEOS_SPEECH_VOCABULARY", "").strip() == "1"


def vocabulary_prompt(backend, requested=False, environ=None, *, learned_terms=()):
    """Explicit host and confirmed owner vocabulary; never raw dialogue or audio-derived text."""
    env = os.environ if environ is None else environ
    if requested is not True or not available(backend, env):
        return None
    raw = env.get("ZOEOS_SPEECH_TERMS", "")
    if len(raw) > 1024:
        raw = ""
    terms = list(DEFAULT_TERMS)
    seen = {t.lower() for t in terms}
    for item in raw.split(",")[:MAX_CUSTOM]:
        term = item.strip()
        if not TERM.fullmatch(term) or len(term.split()) > 4 or term.lower() in seen:
            continue
        terms.append(term)
        seen.add(term.lower())
    if env.get("ZOEOS_SPEECH_LEARNED_VOCABULARY", "") == "1" and isinstance(learned_terms,(list,tuple)):
        for term in learned_terms[:6]:
            try:
                key=term_key(term)
            except ValueError:
                continue
            if key not in seen:
                terms.append(term)
                seen.add(key)
    return "British English. " + ", ".join(terms) + "."


def decoder_options(backend, requested=False, environ=None, *, learned_terms=()):
    options = {"language": "en", "task": "transcribe", "fp16": False,
               "condition_on_previous_text": False}
    prompt = vocabulary_prompt(backend, requested, environ, learned_terms=learned_terms)
    if prompt is not None:
        options["initial_prompt"] = prompt
    return options
