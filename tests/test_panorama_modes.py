from dataclasses import asdict, replace
import json

import pytest
from PIL import Image

from converter_360.core import (ConversionError, Settings, inspect_source, load_preset,
                                projection_filter, save_preset, settings_for_mode)


def test_profile_defaults_preserve_export_options_and_apply_once():
    original = Settings(yaw=12, pitch=3, roll=4, width=2048, height=1024, quality=88, views=4)
    bike = settings_for_mode("bicycle", original)
    assert (bike.yaw, bike.pitch, bike.roll) == (180, 40, -7)
    assert (bike.width, bike.height, bike.quality, bike.views) == (2048, 1024, 88, 4)
    assert settings_for_mode("bicycle", bike) == bike
    classic = settings_for_mode("classic", bike)
    assert (classic.yaw, classic.pitch, classic.roll) == (0, 0, 0)
    for yaw, pitch in ((0, 0), (90, 0), (180, 0), (-90, 0), (0, 90), (0, -90)):
        assert projection_filter(bike, yaw, pitch) == projection_filter(replace(bike, panorama_mode="classic"), yaw, pitch)


@pytest.mark.parametrize("mode", ["unknown", "", None, True])
def test_rejects_invalid_profile(mode):
    with pytest.raises(ConversionError):
        Settings(panorama_mode=mode).validate()
    with pytest.raises(ConversionError):
        settings_for_mode(mode)


def test_legacy_and_calibrated_presets_keep_exact_angles(tmp_path):
    path = tmp_path / "preset.json"
    legacy = asdict(Settings(yaw=25, pitch=-4, roll=2))
    legacy.pop("panorama_mode")
    path.write_text(json.dumps({"schema_version": 1, "settings": legacy}), encoding="utf-8")
    assert load_preset(path) == Settings(yaw=25, pitch=-4, roll=2)
    corrected = replace(settings_for_mode("bicycle"), yaw=170, pitch=38, roll=-6)
    save_preset(path, corrected)
    assert json.loads(path.read_text())['schema_version'] == 2
    assert load_preset(path) == corrected


def test_cli_profile_preset_and_explicit_angles_precedence(tmp_path, monkeypatch):
    from converter_360 import cli
    captured = []
    monkeypatch.setattr(cli, "find_ffmpeg", lambda explicit: "verified-ffmpeg")
    monkeypatch.setattr(cli, "check_ffmpeg", lambda executable: None)
    def export(sources, output, options, ffmpeg):
        captured.append((sources, options))
        return {"errors": [], "files": []}
    monkeypatch.setattr(cli, "batch_export", export)
    source = tmp_path / "source.png"
    args = [str(source), "--output", str(tmp_path / "out")]
    assert cli.main(args) == 0
    assert captured[-1][1] == Settings()
    assert cli.main(args + ["--mode", "bicycle", "--yaw", "175"]) == 0
    assert captured[-1][1] == replace(settings_for_mode("bicycle"), yaw=175)
    preset = tmp_path / "bike.json"
    custom = replace(settings_for_mode("bicycle"), pitch=32, width=2000)
    save_preset(preset, custom)
    assert cli.main(args + ["--preset", str(preset)]) == 0
    assert captured[-1][1] == custom
    assert cli.main(args + ["--preset", str(preset), "--mode", "classic", "--roll", "1"]) == 0
    assert captured[-1][1] == replace(settings_for_mode("classic", custom), roll=1)
    folder = tmp_path / "inputs"
    folder.mkdir()
    for name in ("one.png", "two.JPG", "three.txt"):
        (folder / name).write_text("file")
    (folder / "directory.png").mkdir()
    assert cli.main([str(folder), "--output", str(tmp_path / "out")]) == 0
    assert {p.name for p in captured[-1][0]} == {"one.png", "two.JPG"}


def test_png_panorama_accepted_but_other_projection_and_format_rejected(tmp_path):
    path = tmp_path / "panorama.png"
    Image.new("RGB", (400, 200), "red").save(path)
    assert (inspect_source(path).width, inspect_source(path).height) == (400, 200)
    Image.new("RGB", (400, 300), "red").save(path)
    with pytest.raises(ConversionError, match="2:1"):
        inspect_source(path)
    Image.new("RGB", (400, 200), "red").save(path, format="BMP")
    with pytest.raises(ConversionError, match="JPEG"):
        inspect_source(path)
