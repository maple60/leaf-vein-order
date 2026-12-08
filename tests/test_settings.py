from pathlib import Path

import pytest

from leaf_vein_order.settings import (
    DEFAULT_SETTINGS,
    DEFAULT_SETTINGS_YAML,
    EXAMPLE_SETTINGS_NAME,
    PROJECT_SETTINGS_NAME,
    find_settings_path,
    load_settings,
    reset_settings_file,
    resolve_output_dir,
    save_language,
    write_default_settings,
)


def test_default_yaml_matches_built_in_defaults(tmp_path):
    path = write_default_settings(tmp_path / "config.yaml")

    loaded = load_settings(path)

    assert loaded.values == DEFAULT_SETTINGS
    assert loaded.warnings == []
    assert load_settings(None).values == DEFAULT_SETTINGS


def test_missing_file_uses_defaults(tmp_path):
    loaded = load_settings(tmp_path / "none.yaml")

    assert loaded.values == DEFAULT_SETTINGS
    assert loaded.warnings == []


def test_partial_file_overrides_only_given_keys(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        "calibration:\n  value: 2400\ncleanup:\n  max_hole_px: 10\n",
        encoding="utf-8",
    )

    loaded = load_settings(path)

    assert loaded.values["calibration"]["value"] == 2400.0
    assert loaded.values["calibration"]["method"] == "dpi"
    assert loaded.values["cleanup"]["max_hole_px"] == 10
    assert loaded.values["cleanup"]["small_object_px"] == 100
    assert loaded.warnings == []


def test_invalid_values_fall_back_with_warnings(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        "calibration:\n  method: ruler\n  value: -5\n"
        "cleanup:\n  max_hole_px: 1.5\n"
        "measurement:\n  leaf_area_unit: m2\n  colour: red\n"
        "extra: {}\n",
        encoding="utf-8",
    )

    loaded = load_settings(path)

    assert loaded.values == DEFAULT_SETTINGS
    assert len(loaded.warnings) == 6


def test_broken_yaml_uses_defaults(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("calibration: [unclosed\n", encoding="utf-8")

    loaded = load_settings(path)

    assert loaded.values == DEFAULT_SETTINGS
    assert "Could not read" in loaded.warnings[0]


def test_reset_writes_defaults_and_keeps_backup(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("calibration:\n  value: 600\n", encoding="utf-8")

    backup = reset_settings_file(path)

    assert backup.read_text(encoding="utf-8") == "calibration:\n  value: 600\n"
    assert load_settings(path).values == DEFAULT_SETTINGS
    assert reset_settings_file(tmp_path / "new.yaml") is None


def test_project_file_takes_precedence(tmp_path, monkeypatch):
    import platformdirs

    monkeypatch.setattr(
        platformdirs, "user_config_dir", lambda *args, **kwargs: str(tmp_path / "user")
    )
    assert find_settings_path(tmp_path) == tmp_path / "user" / "config.yaml"

    write_default_settings(tmp_path / PROJECT_SETTINGS_NAME)
    assert find_settings_path(tmp_path) == tmp_path / PROJECT_SETTINGS_NAME


def test_resolve_output_dir(tmp_path):
    assert resolve_output_dir("output", tmp_path) == tmp_path / "output"
    absolute = tmp_path / "elsewhere"
    assert resolve_output_dir(str(absolute), tmp_path / "x") == absolute


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_committed_example_matches_built_in_defaults():
    example = REPO_ROOT / EXAMPLE_SETTINGS_NAME

    # read_text converts CRLF to LF, so a Windows checkout compares equal.
    assert example.read_text(encoding="utf-8") == DEFAULT_SETTINGS_YAML
    loaded = load_settings(example)
    assert loaded.values == DEFAULT_SETTINGS
    assert loaded.warnings == []


def test_example_is_copied_when_project_file_is_missing(tmp_path, monkeypatch):
    import platformdirs

    monkeypatch.setattr(
        platformdirs, "user_config_dir", lambda *args, **kwargs: str(tmp_path / "user")
    )
    (tmp_path / EXAMPLE_SETTINGS_NAME).write_text(
        "calibration:\n  value: 600\n", encoding="utf-8"
    )

    path = find_settings_path(tmp_path)

    assert path == tmp_path / PROJECT_SETTINGS_NAME
    assert load_settings(path).values["calibration"]["value"] == 600.0

    # An existing (customized) file is never overwritten by the example.
    path.write_text("calibration:\n  value: 2400\n", encoding="utf-8")
    assert find_settings_path(tmp_path) == path
    assert load_settings(path).values["calibration"]["value"] == 2400.0


def test_tertiary_gauge_setting_accepts_null_or_positive(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("auto_order:\n  tertiary_min_gauge_mm: 0.05\n", encoding="utf-8")
    assert load_settings(path).values["auto_order"]["tertiary_min_gauge_mm"] == 0.05

    path.write_text("auto_order:\n  tertiary_min_gauge_mm: -1\n", encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.values["auto_order"]["tertiary_min_gauge_mm"] is None
    assert any("tertiary_min_gauge_mm" in warning for warning in loaded.warnings)


def test_tertiary_box_settings_are_validated(tmp_path):
    path = tmp_path / "settings.yaml"
    path.write_text("tertiary_boxes:\n  size_mm: 15\n  count: 4\n", encoding="utf-8")
    assert load_settings(path).values["tertiary_boxes"] == {"size_mm": 15.0, "count": 4}

    path.write_text("tertiary_boxes:\n  size_mm: 0\n  count: 0\n", encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.values["tertiary_boxes"] == {"size_mm": 10.0, "count": 3}
    assert len(loaded.warnings) == 2


def test_preserve_labels_guard_setting_is_a_boolean(tmp_path):
    path = tmp_path / "settings.yaml"
    path.write_text("order_labels:\n  keep_preserve_labels_off: false\n", encoding="utf-8")
    assert load_settings(path).values["order_labels"]["keep_preserve_labels_off"] is False

    path.write_text("order_labels:\n  keep_preserve_labels_off: maybe\n", encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.values["order_labels"]["keep_preserve_labels_off"] is True
    assert len(loaded.warnings) == 1


def test_language_setting_is_validated(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("display:\n  language: ja\n", encoding="utf-8")
    assert load_settings(path).values["display"]["language"] == "ja"

    path.write_text("display:\n  language: fr\n", encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.values["display"]["language"] == "en"
    assert any("display.language" in warning for warning in loaded.warnings)


def test_save_language_keeps_comments_and_other_values(tmp_path):
    path = write_default_settings(tmp_path / "config.yaml")
    before = path.read_text(encoding="utf-8")

    save_language(path, "ja")
    after = path.read_text(encoding="utf-8")
    assert load_settings(path).values["display"]["language"] == "ja"
    assert after.replace("language: ja", "language: en") == before

    # A file without a display section gets one; other keys survive.
    path.write_text("# mine\ncalibration:\n  value: 2400\n", encoding="utf-8")
    save_language(path, "ja")
    loaded = load_settings(path)
    assert loaded.values["display"]["language"] == "ja"
    assert loaded.values["calibration"]["value"] == 2400.0
    assert "# mine" in path.read_text(encoding="utf-8")

    # A display section without a language line gets the line added.
    path.write_text("display:\ncalibration:\n  value: 600\n", encoding="utf-8")
    save_language(path, "en")
    loaded = load_settings(path)
    assert loaded.values["display"]["language"] == "en"
    assert loaded.values["calibration"]["value"] == 600.0
    assert not loaded.warnings


def test_save_language_creates_missing_file_and_rejects_unknown(tmp_path):
    path = tmp_path / "sub" / "config.yaml"
    save_language(path, "ja")
    assert load_settings(path).values["display"]["language"] == "ja"
    with pytest.raises(ValueError):
        save_language(path, "fr")
