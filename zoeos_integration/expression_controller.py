"""RC103 presentation-only expression transitions; not a renderer binding."""
from math import exp, isfinite
from .facial_expression import expression_cue, EXPRESSIONS
from .personality_profile import profile

ACTIVITY = {"idle": "neutral", "listening": "curious", "thinking": "thinking",
            "speaking": "neutral", "working": "thinking"}


class ExpressionController:
    def __init__(self):
        self.reset()

    def reset(self):
        self.values = (0.0, 0.0, 0.0)

    def step(self, *, activity="idle", mode="natural", traits=None,
             expression=None, dt=0.0, reduced_motion=False):
        if type(dt) not in (int, float) or not isfinite(dt) or not 0 <= dt <= 1:
            raise ValueError("invalid_expression_dt")
        if type(reduced_motion) is not bool:
            raise ValueError("invalid_reduced_motion")
        p = profile(mode, traits)
        if expression is not None and (not isinstance(expression, str) or expression not in EXPRESSIONS):
            raise ValueError("unsupported_expression")
        known = isinstance(activity, str) and activity in ACTIVITY
        name = (expression or ACTIVITY[activity]) if known else "neutral"
        if expression is None and known and mode == "calm" and activity in ("idle", "listening"):
            name = "calm"
        intensity = .25 + .5 * p["traits"].get("expressiveness", .5)
        if mode == "focused":
            intensity *= .65
        cue = expression_cue(name, intensity=intensity)
        goal = (cue.brow_raise, cue.brow_furrow, cue.smile)
        if reduced_motion or not known:
            self.reset()
            name = "neutral"
        else:
            alpha = 1 - exp(-dt / .18)
            self.values = tuple(a + alpha * (b - a) for a, b in zip(self.values, goal))
        return {"expression_target": name, "brow_raise": self.values[0],
                "brow_furrow": self.values[1], "smile": self.values[2],
                "preserve_eyelashes": True, "preserve_eye_art": True,
                "identity_changed": False, "execution_authorized": False}
