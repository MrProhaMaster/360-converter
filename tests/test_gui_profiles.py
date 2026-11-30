from dataclasses import asdict, replace
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from converter_360.core import Settings, settings_for_mode, save_preset
from converter_360.preview import rotation
from test_gui_cli import gui_app, wait_ui


def choose(app, label):
    app.profile_choice.set(label)
    app.change_mode()


def test_startup_profiles_reset_and_home(gui_app):
    app = gui_app
    bike = settings_for_mode("bicycle")
    assert app.settings() == bike
    assert app.profile_choice.get() == "Велосъёмка"
    app.vars["yaw"].set("25")
    app.vars["fov"].set("105")
    app.gizmo.key(SimpleNamespace(keysym="Home", state=0))
    np.testing.assert_allclose(rotation(app.settings().yaw, app.settings().pitch, app.settings().roll),
                               rotation(bike.yaw, bike.pitch, bike.roll), atol=1e-6)
    assert app.settings().fov == 105
    app.reset()
    assert app.settings() == bike
    choose(app, "Обычная панорама")
    assert app.settings() == Settings()
    app.vars["yaw"].set("33")
    app.reset()
    assert app.settings() == Settings()
    choose(app, "Велосъёмка")
    assert app.settings() == bike


def test_pinned_classic_does_not_change_unpinned_bicycle(gui_app, panorama, tmp_path, ffmpeg):
    app = gui_app
    first = panorama[0]
    second = tmp_path / "second.jpg"
    second.write_bytes(first.read_bytes())
    app.add_paths([first, second])
    classic = Settings(yaw=20, width=64, height=64)
    app.apply_settings(classic)
    app.pin_settings()
    choose(app, "Велосъёмка")
    bike = settings_for_mode("bicycle", classic)
    assert app.per_file[first] == classic
    assert app.general_settings == bike
    app.select_file()  # Return to the saved classical orientation of the pinned file.
    assert app.settings() == classic
    assert app.general_settings == bike
    app.output.set(str(tmp_path / "mixed"))
    app.ffmpeg.set(ffmpeg)
    app.start_export(views=4)
    wait_ui(app, lambda: app.last_report is not None)
    assert not app.last_report["errors"]
    assert len(app.last_report["files"]) == 8
    for item in app.last_report["files"]:
        expected = classic if item["source"] == first.name else bike
        assert item["settings"] == asdict(replace(expected, views=4))
    app.filelist.selection_clear(0, "end")
    app.filelist.selection_set(1)
    app.select_file()
    assert app.settings() == bike
    assert app.profile_choice.get() == "Велосъёмка"


def test_png_profile_preview_and_quick_export(gui_app, panorama, tmp_path, ffmpeg):
    app = gui_app
    source = tmp_path / "bicycle.png"
    with Image.open(panorama[0]) as im:
        im.save(source, icc_profile=panorama[1])
    before = source.read_bytes()
    app.add_paths([source])
    app.apply_settings(settings_for_mode("bicycle", Settings(width=64, height=64)))
    wait_ui(app, lambda: app.preview_image is not None)
    app.ffmpeg.set(ffmpeg)
    app.output.set(str(tmp_path / "png-results"))
    app.quick_export()
    wait_ui(app, lambda: app.last_report is not None)
    assert not app.last_report["errors"]
    assert len(app.last_report["files"]) == 4
    assert all(f["settings"]["panorama_mode"] == "bicycle" for f in app.last_report["files"])
    assert source.read_bytes() == before


def test_preset_restores_profile_and_custom_angles(gui_app, tmp_path, monkeypatch):
    from converter_360 import gui
    options = replace(settings_for_mode("bicycle"), yaw=165, roll=-12)
    path = tmp_path / "bike.json"
    save_preset(path, options)
    choose(gui_app, "Обычная панорама")
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kwargs: str(path))
    gui_app.open_preset()
    assert gui_app.settings() == options
    assert gui_app.profile_choice.get() == "Велосъёмка"


def test_changing_mode_on_pinned_file_keeps_global_export_size(gui_app, panorama):
    app = gui_app
    app.add_paths([panorama[0]])
    global_options = settings_for_mode("bicycle", Settings(width=1024, height=768, views=4))
    app.apply_settings(global_options)
    pinned = Settings(width=64, height=64, views=6)
    app.per_file[panorama[0]] = pinned
    app.select_file()
    choose(app, "Обычная панорама")
    assert app.general_settings == settings_for_mode("classic", global_options)
    assert app.per_file[panorama[0]] == pinned
    app.vars["yaw"].set("25")
    wait_ui(app, lambda: app.preview_image is not None and not app.preview_busy and not app.preview_dirty)
    assert "не закреплены" in app.profile_hint.get()
    assert "Закрепить за фото" in app.status.get()
    app.pin_settings()
    assert "не закреплены" not in app.profile_hint.get()
