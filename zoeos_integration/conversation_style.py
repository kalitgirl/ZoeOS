"""Bounded communication preferences learned only from explicit owner feedback."""
import math
import re
from copy import deepcopy

DAY = 86400
VALUES = {"length": ("concise", "balanced", "detailed"),
          "tone": ("warm", "neutral", "formal"),
          "language": ("en-GB", "en-US"),
          "pace": ("slower", "normal", "faster")}
HINTS = {"length": {"concise": "Prefer concise replies.", "balanced": "Use moderate detail.", "detailed": "Prefer detailed explanations."},
         "tone": {"warm": "Use a warm conversational tone.", "neutral": "Use a neutral tone.", "formal": "Use a formal tone."},
         "language": {"en-GB": "Use British English spelling.", "en-US": "Use American English spelling."},
         "pace": {"slower": "Use shorter clauses and clear pauses in spoken responses.", "normal": "Use natural spoken phrasing.", "faster": "Prefer direct spoken phrasing without unnecessary pauses."}}
PATTERNS = {
    "length": {"concise": r"(?:keep (?:your )?replies shorter|be more concise|i prefer (?:short|shorter|concise) replies)",
               "detailed": r"(?:give more detailed replies|be more detailed|i prefer detailed replies)",
               "balanced": r"(?:use balanced replies|i prefer balanced replies)"},
    "tone": {"warm": r"(?:use a warmer tone|be more conversational|i prefer a warm tone)",
             "neutral": r"(?:use a neutral tone|i prefer a neutral tone)",
             "formal": r"(?:use a more formal tone|i prefer a formal tone)"},
    "language": {"en-GB": r"(?:use british english|i prefer british english)",
                 "en-US": r"(?:use american english|i prefer american english)"},
    "pace": {"slower": r"(?:speak more slowly|speak slower|i prefer slower speech)",
             "normal": r"(?:speak at a normal pace|i prefer normal speaking pace)",
             "faster": r"(?:speak faster|speak more quickly|i prefer faster speech)"}}


def recognise(text):
    if not isinstance(text, str) or len(text)>120 or "\n" in text or "?" in text:
        return None
    clean=re.sub(r"^please\s+", "", text.strip().lower()).rstrip(".! ")
    for axis, options in PATTERNS.items():
        for value, pattern in options.items():
            if re.fullmatch(pattern, clean):
                return axis,value
    return None


def active(state, now):
    result={}
    if not isinstance(state,dict):
        return result
    for axis,row in state.items():
        if axis not in VALUES or not isinstance(row,dict) or row.get("value") not in VALUES[axis]:
            continue
        expiry=row.get("expires")
        if type(expiry) not in (int,float) or not math.isfinite(expiry) or expiry<=now:
            continue
        count=row.get("count")
        last=row.get("last_counted")
        days=row.get("days")
        if type(count) is not int or not 1<=count<=1000 or type(last) not in (int,float) or not math.isfinite(last):
            continue
        if not isinstance(days,list) or not 1<=len(days)<=30 or any(type(d) is not int for d in days):
            continue
        result[axis]={"value":row["value"],"count":count,"last_counted":last,"days":list(days),"expires":expiry}
    return result


def observe(state, axis, value, now, *, explicit=False):
    if axis not in VALUES or value not in VALUES[axis] or not math.isfinite(now):
        raise ValueError("invalid_style_preference")
    result=active(state,now)
    old=result.get(axis)
    if old and old["value"]==value:
        row=deepcopy(old)
        if now-row["last_counted"]>=600:
            row["count"]=min(1000,row["count"]+1)
            row["last_counted"]=now
            row["days"]=sorted(set(row["days"]+[int(now//DAY)]))[-30:]
    else:
        row={"value":value,"count":1,"last_counted":now,"days":[int(now//DAY)]}
    duration=180*DAY if explicit or (row["count"]>=3 and len(row["days"])>=2) else 7*DAY
    row["expires"]=max(row.get("expires",0),now+duration)
    result[axis]=row
    return result


def instructions(values):
    """Only fixed host strings enter model instructions; never stored free text."""
    if not isinstance(values,dict):
        return ""
    hints=[HINTS[a][values[a]] for a in HINTS if isinstance(values.get(a),str) and values[a] in HINTS[a]]
    return " ".join(hints)
