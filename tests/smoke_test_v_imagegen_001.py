from skills.imagegen.runner import (
    ImageGenRequestError,
    ImageRequest,
    NoCompatibleProviderError,
    ReferenceImage,
    choose_provider,
    plan_request,
    request_fingerprint,
)


def expect_error(fn, error_type):
    try:
        fn()
    except error_type:
        return
    raise AssertionError(f"expected {error_type.__name__}")


basic = ImageRequest(prompt="a glass orchid lit from within", seed=42)
assert request_fingerprint(basic) == request_fingerprint(basic)
assert choose_provider(basic, ["local"]) == "local"

identity = ImageRequest(
    prompt="portrait at a DJ booth",
    references=(ReferenceImage("ref://portrait-01", role="identity", strength=0.9),),
)
assert choose_provider(identity, ["openai"]) == "openai"

composition = ImageRequest(
    prompt="two boats aligned bow-to-bow",
    references=(ReferenceImage("ref://layout", role="composition", strength=0.8),),
)
expect_error(lambda: choose_provider(composition, ["local"]), NoCompatibleProviderError)
expect_error(lambda: choose_provider(composition, ["openai"]), NoCompatibleProviderError)

inpaint = ImageRequest(
    prompt="replace the selected flower with a rose",
    mode="inpaint",
    source_image="file://source.png",
    mask_image="file://mask.png",
)
expect_error(lambda: choose_provider(inpaint, ["local"]), NoCompatibleProviderError)
expect_error(
    lambda: ImageRequest(prompt="repair the hand", mode="inpaint", source_image="file://x.png").normalized(),
    ImageGenRequestError,
)

plan = plan_request(
    ImageRequest(prompt="transparent perfume bottle", transparent_background=True),
    providers=[],
)
assert plan["ok"] is False
assert plan["provider"] is None
assert "no configured image provider" in plan["blocker"]

expect_error(
    lambda: ReferenceImage("ref://x", role="identity", strength=1.5).normalized(),
    ImageGenRequestError,
)
expect_error(lambda: ImageRequest(prompt=" ", mode="generate").normalized(), ImageGenRequestError)

print("imagegen foundation smoke: PASS (8 checks)")
