"""Bounded personality presentation derived from canonical continuity and owner preferences."""
from math import isfinite

MODES = {
    "natural": {},
    "creative": {"tone": "warm", "length": "detailed"},
    "focused": {"tone": "neutral", "length": "concise"},
    "calm": {"tone": "warm", "pace": "slower"},
}
TRAITS = ("curiosity", "playfulness", "expressiveness", "patience", "caution", "affectionate_expression")
MODE_HINTS = {
    "natural": "Maintain your usual conversational presentation.",
    "creative": "Explore relevant creative alternatives when appropriate.",
    "focused": "Prioritise the current task and avoid unnecessary digressions.",
    "calm": "Use patient, clear phrasing without assuming anyone's emotional state.",
}
AXES = {"length": {"concise", "balanced", "detailed"},
        "tone": {"warm", "neutral", "formal"},
        "language": {"en-GB", "en-US"},
        "pace": {"slower", "normal", "faster"}}


def profile(mode, traits=None, preferences=None):
    if not isinstance(mode,str) or mode not in MODES:
        raise ValueError("invalid_personality_mode")
    traits = traits if isinstance(traits,dict) else {}
    preferences = preferences if isinstance(preferences,dict) else {}
    values = {}
    for key in TRAITS:
        value = traits.get(key)
        if type(value) in (int,float) and isfinite(value) and 0<=value<=1:
            values[key]=round(value,4)
    style = {}
    # Existing verified character tendencies are soft defaults only.
    if values.get("affectionate_expression",0)>=.65:
        style["tone"]="warm"
    if values.get("expressiveness",0)>=.8:
        style["length"]="detailed"
    style.update(MODES[mode])
    for axis,value in preferences.items():
        if axis in AXES and isinstance(value,str) and value in AXES[axis]:
            style[axis]=value
    return {"mode":mode,"style":style,"traits":values,
            "identity_changed":False,"execution_authorized":False}


def guidance(mode, traits=None):
    """Only fixed host text; never turn memories into instructions."""
    if not isinstance(mode,str) or mode not in MODES:
        return ""
    values=profile(mode,traits)["traits"]
    hints=[MODE_HINTS[mode]]
    if values.get("curiosity",0)>=.7:
        hints.append("Offer relevant follow-up ideas when useful, not unsolicited work.")
    if values.get("patience",0)>=.7:
        hints.append("Explain difficult steps patiently.")
    if values.get("caution",0)>=.7:
        hints.append("Be explicit about uncertainty and unresolved prerequisites.")
    return " ".join(hints)
