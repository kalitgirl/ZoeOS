from pathlib import Path
from tempfile import TemporaryDirectory

from skills.imagegen.local_backend import LocalBackendError, LocalModelConfig, runtime_status
from skills.imagegen.runner import ImageRequest, configured_providers, plan_request


def test_local_provider_is_preferred_over_hosted_provider():
    providers = configured_providers({
        "ZOEIMAGEGEN_MODEL_PATH": "/models/zoe",
        "OPENAI_API_KEY": "test-key",
    })
    assert providers == ["local", "openai"]


def test_local_model_config_defaults_offline():
    cfg = LocalModelConfig.from_env({"ZOEIMAGEGEN_MODEL_PATH": "/tmp/model"})
    assert cfg.local_files_only is True


def test_network_must_be_explicitly_enabled():
    cfg = LocalModelConfig.from_env({
        "ZOEIMAGEGEN_MODEL_PATH": "/tmp/model",
        "ZOEIMAGEGEN_ALLOW_NETWORK": "1",
    })
    assert cfg.local_files_only is False


def test_missing_model_path_fails_truthfully():
    try:
        LocalModelConfig.from_env({})
    except LocalBackendError as exc:
        assert "ZOEIMAGEGEN_MODEL_PATH" in str(exc)
    else:
        raise AssertionError("missing local model path must fail")


def test_runtime_status_reports_nonexistent_model_directory():
    cfg = LocalModelConfig(model_path="/definitely/not/a/zoe/model")
    status = runtime_status(cfg)
    assert status["ready"] is False
    assert any("does not exist" in item for item in status["blockers"])


def test_local_model_directory_validation():
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        cfg = LocalModelConfig(model_path=str(path))
        assert cfg.validate() == path.resolve()


def test_simple_local_generation_plan_selects_local():
    request = ImageRequest(prompt="portrait lit by soft window light", seed=123)
    plan = plan_request(request, providers=["local", "openai"])
    assert plan["ok"] is True
    assert plan["provider"] == "local"
    assert plan["provenance"]["local_first"] is True


def test_unimplemented_local_reference_control_is_not_silently_ignored():
    from skills.imagegen.runner import ReferenceImage

    request = ImageRequest(
        prompt="same subject in a new scene",
        references=(ReferenceImage(source="subject.png", role="identity"),),
    )
    plan = plan_request(request, providers=["local"])
    assert plan["ok"] is False
    assert "identity_reference" in plan["blocker"]


def main():
    tests = [
        test_local_provider_is_preferred_over_hosted_provider,
        test_local_model_config_defaults_offline,
        test_network_must_be_explicitly_enabled,
        test_missing_model_path_fails_truthfully,
        test_runtime_status_reports_nonexistent_model_directory,
        test_local_model_directory_validation,
        test_simple_local_generation_plan_selects_local,
        test_unimplemented_local_reference_control_is_not_silently_ignored,
    ]
    for test in tests:
        test()
    print(f"Zoe ImageGen v0.2 smoke: {len(tests)}/{len(tests)} passed")


if __name__ == "__main__":
    main()
