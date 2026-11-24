"""Semantic facial targets; not mesh-specific blendshapes."""
from dataclasses import dataclass, fields
from types import MappingProxyType
import math

@dataclass(frozen=True)
class Expression:
    brow_raise: float = 0
    brow_furrow: float = 0
    cheek_raise: float = 0
    smile: float = 0
    frown: float = 0
    jaw_open: float = 0
    squint: float = 0
    head_tilt: float = 0

PRESETS = MappingProxyType({
    "neutral": Expression(),
    "happy": Expression(.2,0,.65,.8,0,.1,.2,5),
    "curious": Expression(.65,0,.1,.15,0,.1,0,8),
    "concerned": Expression(.3,.55,0,0,.45,.05,.1,-4),
    "surprised": Expression(.9,0,0,0,0,.65,0,0),
    "focused": Expression(0,.35,0,0,0,0,.25,0),
})

def blend(source: Expression, target: Expression, progress: float) -> Expression:
    if not math.isfinite(progress) or not 0 <= progress <= 1:
        raise ValueError("Invalid expression progress")
    for expression in (source,target):
        for field in fields(Expression):
            v = getattr(expression,field.name)
            low,high = (-15,15) if field.name == "head_tilt" else (0,1)
            if not math.isfinite(v) or not low <= v <= high:
                raise ValueError("Expression channel outside bounds")
    u = progress*progress*(3-2*progress)
    return Expression(*(getattr(source,f.name)*(1-u)+getattr(target,f.name)*u
                        for f in fields(Expression)))

@dataclass(frozen=True)
class FacialTargets:
    expression: Expression
    eyelid_closure: float
    eyelashes_visible: bool = True

def compose(expression: Expression, blink_closure: float) -> FacialTargets:
    blend(expression,expression,0)
    if not math.isfinite(blink_closure) or not 0 <= blink_closure <= 1:
        raise ValueError("Invalid blink closure")
    closure = 1-(1-blink_closure)*(1-expression.squint)
    return FacialTargets(expression,closure)
