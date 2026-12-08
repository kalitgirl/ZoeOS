"""RC104 renderer-neutral composition; blink and speech remain external clocks."""
from math import isfinite
from time import monotonic
from .attention_controller import AttentionController
from .expression_controller import ExpressionController, ACTIVITY
from .facial_expression import EXPRESSIONS
from .personality_profile import profile
from .gaze_tracking import target_gaze


def unit(value):
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("invalid_animation_channel")
    return float(value)


class CharacterBehaviour:
    def __init__(self, *, clock=monotonic):
        self.attention = AttentionController(clock=clock)
        self.expression = ExpressionController()

    def reset(self):
        self.attention.reset()
        self.expression.reset()

    def step(self, origin, travel, *, dt, activity="idle", mode="natural",
             traits=None, expression=None, left_closure=0, right_closure=0,
             mouth_opening=0, speech_active=False, reduced_motion=False):
        # Validate before advancing either smoothing controller.
        left, right, mouth = map(unit, (left_closure, right_closure, mouth_opening))
        unit(dt)
        if type(speech_active) is not bool or type(reduced_motion) is not bool:
            raise ValueError("invalid_animation_flag")
        profile(mode, traits)
        if expression is not None and (not isinstance(expression, str) or expression not in EXPRESSIONS):
            raise ValueError("unsupported_expression")
        if not isinstance(activity, str):
            raise ValueError("invalid_activity")
        target_gaze(origin, origin, travel)
        known = activity in ACTIVITY
        quiet = reduced_motion or not known
        gaze = self.attention.step(origin, travel, dt=dt, activity=activity,
                                   reduced_motion=quiet)
        face = self.expression.step(activity=activity, mode=mode, traits=traits,
                                    expression=expression, dt=dt, reduced_motion=quiet)
        if quiet:
            left = right = 0.0
        return {"schema_version": 1, "attention": gaze, "expression": face,
                "eyes": {"left_closure": left, "right_closure": right},
                "speech": {"opening": mouth if speech_active and known else 0.0},
                "preserve_eyelashes": True, "preserve_eye_art": True,
                "neck_scale": 1.0, "identity_changed": False}
