"""Exercise the actual frozen EXE without Python/FFmpeg on PATH, from another cwd."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image, ImageCms, ImageDraw


def isolated_environment():
    env = os.environ.copy()
    env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
    for key in list(env):
        if key.upper().startswith(("PYTHON", "IMAGEIO_", "CONVERTER_360_")) or key.upper() in ("TCL_LIBRARY", "TK_LIBRARY"):
            del env[key]
    return env


def check_export(command, env):
    with tempfile.TemporaryDirectory(prefix="360-converter-portable-") as temp:
        work = Path(temp) / "проверка с пробелами"
        work.mkdir()
        source = work / "панорама.jpg"
        image = Image.new("RGB", (720, 360), "red")
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 719, 89), fill="magenta")
        draw.rectangle((0, 270, 719, 359), fill="cyan")
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        exif = Image.Exif()
        exif[270] = "TEST ONLY"
        image.save(source, icc_profile=icc, exif=exif)
        before = source.read_bytes()
        for views in (1, 4, 6):
            output = work / f"out-{views}"
            result = subprocess.run([*command, str(source), "--output", str(output),
                                     "--views", str(views), "--width", "128", "--height", "96"],
                                    cwd=work, env=env, timeout=180, capture_output=True)
            assert result.returncode == 0, (result.returncode, result.stderr)
            reports = list(output.glob("*/report.json"))
            assert len(reports) == 1, f"Missing report for {views} views"
            report = json.loads(reports[0].read_text(encoding="utf-8"))
            assert not report["errors"] and not report["cancelled"], report
            assert len(report["files"]) == views, report
            for item in report["files"]:
                with Image.open(reports[0].parent / item["output"]) as frame:
                    assert frame.size == (128, 128 if views == 6 else 96)
                    assert frame.info["icc_profile"] == icc
                    assert len(frame.getexif()) == 0
        assert source.read_bytes() == before


def check(bundle: Path):
    if bundle.is_file():
        return check_onefile(bundle)
    executable = bundle / "360-конвертер.exe"
    ffmpeg = bundle / "bin" / "ffmpeg.exe"
    manifest = json.loads((bundle / "licenses" / "FFmpeg-provenance.json").read_text(encoding="utf-8"))
    with ffmpeg.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == manifest["sha256"]
    check_export([str(executable), "--cli"], isolated_environment())
    print("Portable EXE passed: 1/4/6 JPEG views, ICC, no EXIF, unchanged source, system-only PATH.")


def check_onefile(executable: Path):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(executable))
    entries = {name.replace("\\", "/"): name for name in archive.toc}
    required = ("bin/ffmpeg.exe", "licenses/FFmpeg-provenance.json", "licenses/FFmpeg-GPLv3.txt",
                "licenses/imageio-ffmpeg-BSD.txt", "PYTHON-LICENSE.txt", "THIRD_PARTY.md",
                "presets/cube-six.json", "presets/horizontal-four.json", "presets/standard.json")
    assert all(name in entries for name in required), "Missing embedded runtime or license data"
    manifest = json.loads(archive.extract(entries["licenses/FFmpeg-provenance.json"]))
    assert hashlib.sha256(archive.extract(entries["bin/ffmpeg.exe"])).hexdigest() == manifest["sha256"]
    assert not any(name.lower().endswith((".jpg", ".jpeg", ".clixml")) for name in entries)
    with tempfile.TemporaryDirectory(prefix="360-converter-single-exe-") as temp:
        folder = Path(temp) / "только один exe"
        folder.mkdir()
        standalone = folder / executable.name
        shutil.copyfile(executable, standalone)
        unpack = Path(temp) / "runtime-temp"
        unpack.mkdir()
        env = isolated_environment()
        env["TEMP"] = env["TMP"] = str(unpack)
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        check_export([str(standalone), "--cli"], env)
        assert list(folder.iterdir()) == [standalone], "Unexpected companion files"
        assert not list(unpack.glob("_MEI*")), "Temporary runtime was not cleaned up"
    print("Single EXE passed: embedded FFmpeg checksum and licenses, 1/4/6 JPEG views, ICC, no EXIF, unchanged source, system-only PATH, no companion files, temporary runtime cleaned up.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    check(parser.parse_args().bundle.resolve())
