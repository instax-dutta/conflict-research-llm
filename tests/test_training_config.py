import re
import pathlib

ROOT = pathlib.Path(__file__).parents[1]


def _config():
    text = (ROOT / "configs" / "training.example.yaml").read_text()
    model_id = re.search(r'^\s*id:\s*"([^"]+)"', text, re.M).group(1)
    revision = re.search(r'^\s*revision:\s*"([^"]+)"', text, re.M).group(1)
    return model_id, revision


def _trainer_default():
    text = (ROOT / "training" / "train_qlora.py").read_text()
    return re.search(r'^DEFAULT_MODEL = "([^"]+)"', text, re.M).group(1)


def _readme_model():
    text = (ROOT / "README.md").read_text()
    return re.search(r"- Base checkpoint: `([^`]+)`", text).group(1)


def test_config_trainer_and_readme_name_the_same_base():
    model_id, _ = _config()
    assert _trainer_default() == model_id
    assert _readme_model() == model_id


def test_revision_is_pinned_to_a_commit():
    _, revision = _config()
    assert re.fullmatch(r"[0-9a-f]{40}", revision), revision


def test_base_is_the_abliterated_thinking_build():
    model_id, _ = _config()
    assert model_id == "saidutta69/Qwen3-4B-Thinking-heretic"


def test_trainer_reads_the_config_instead_of_hardcoding():
    text = (ROOT / "training" / "train_qlora.py").read_text()
    assert "configs/training.yaml" in text
    assert "model_cfg.get(\"revision\")" in text


def test_3090_config_preserves_effective_batch_and_short_sequence():
    import yaml

    text = (ROOT / "configs" / "training.3090.yaml").read_text()
    cfg = yaml.safe_load(text)
    opt = cfg["optimization"]
    assert opt["per_device_train_batch_size"] * opt["gradient_accumulation_steps"] == 16
    assert cfg["data"]["max_length"] == 256
    assert opt["gradient_checkpointing"] is False
    assert cfg["model"]["revision"] == _config()[1]


def test_trainer_reads_optimization_from_config():
    text = (ROOT / "training" / "train_qlora.py").read_text()
    for key in ("data_cfg.get(\"max_length\")", "opt_cfg.get(\"per_device_train_batch_size\")",
                "opt_cfg.get(\"gradient_checkpointing\""):
        assert key in text
