#!/usr/bin/env python3
"""Offline self-test suite for s03-fluorescence-microscopy-panel (TemporaryDirectory only).
Dynamically builds multi-page 16-bit OME-XML TIFFs and sidecar JSONs to test cross-sample
uniform display ranges, physical scale bar math, 300-dpi PNG, editable SVG, PDF, and figure_info.json."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, TiffImagePlugin

SKILL_ROOT = Path(__file__).resolve().parent.parent
TOOL = SKILL_ROOT / "make_figure.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(TOOL), *args], text=True, capture_output=True)


def write_multipage_16bit_ome_tif(path: Path, pages: list[np.ndarray], pixel_size_val: float, unit: str) -> None:
    ome_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<OME xmlns="http://www.openmicroscopy.org/Schemas/OME/2016-06">'
        '<Image ID="Image:0" Name="Sample">'
        f'<Pixels ID="Pixels:0" Type="uint16" SignificantBits="16" SizeX="{pages[0].shape[1]}" SizeY="{pages[0].shape[0]}" '
        f'SizeC="{len(pages)}" PhysicalSizeX="{pixel_size_val}" PhysicalSizeXUnit="{unit}" '
        f'PhysicalSizeY="{pixel_size_val}" PhysicalSizeYUnit="{unit}">'
        '<Channel ID="Channel:0:0" Name="DAPI"/>'
        '<Channel ID="Channel:0:1" Name="GFP"/>'
        '</Pixels></Image></OME>'
    )
    pil_pages = [Image.fromarray(p.astype(np.uint16), mode="I;16") for p in pages]
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[270] = ome_xml
    pil_pages[0].save(
        path,
        format="TIFF",
        save_all=True,
        append_images=pil_pages[1:],
        tiffinfo=ifd,
    )


def test_s03_multipage_16bit_and_uniform_ranges() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        in_dir = root / "case_in"
        out_dir = root / "case_out"
        in_dir.mkdir(parents=True, exist_ok=True)

        # Sample 1: dimmer GFP (max ~12000), OME-XML pixel size = 500 nm = 0.5 um/px
        h, w = 128, 128
        yy, xx = np.mgrid[0:h, 0:w]
        dapi1 = ((xx - 64) ** 2 + (yy - 64) ** 2 < 25 ** 2).astype(np.uint16) * 40000 + 500
        gfp1 = ((xx - 64) ** 2 + (yy - 64) ** 2 < 35 ** 2).astype(np.uint16) * 11500 + 400
        write_multipage_16bit_ome_tif(in_dir / "ctrl.tif", [dapi1, gfp1], 500.0, "nm")

        # Sample 2: brighter GFP (max ~50000), sidecar JSON overrides pixel size = 0.25 um/px
        dapi2 = ((xx - 60) ** 2 + (yy - 70) ** 2 < 22 ** 2).astype(np.uint16) * 42000 + 500
        gfp2 = ((xx - 60) ** 2 + (yy - 70) ** 2 < 32 ** 2).astype(np.uint16) * 49500 + 400
        write_multipage_16bit_ome_tif(in_dir / "treated.tif", [dapi2, gfp2], 0.25, "µm")
        (in_dir / "treated.json").write_text(json.dumps({"pixel_size_um": 0.25, "bit_depth": 16}), encoding="utf-8")

        (in_dir / "figure.json").write_text(
            json.dumps(
                {
                    "title": "Synthetic Dual-Sample Fluorescence Panel",
                    "channels": [
                        {"name": "DAPI", "index": 0, "color": "#0072FF"},
                        {"name": "GFP", "index": 1, "color": "#00FF00"},
                    ],
                    "samples": [
                        {"name": "Control", "file": "ctrl.tif"},
                        {"name": "Treated", "file": "treated.tif"},
                    ],
                    "include_merge": True,
                    "scale_bar_um": 20.0,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        res = run_cli(str(in_dir), str(out_dir), "--diagnose")
        assert res.returncode == 0, res.stderr + res.stdout

        info = json.loads((out_dir / "figure_info.json").read_text(encoding="utf-8"))
        rj = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))
        assert rj["status"] == "completed"
        # Uniform GFP range must reflect pooled max (~50000), NOT Control's ~11900!
        gfp_range = rj["uniform_display_ranges"]["GFP"]
        assert gfp_range[1] > 40000, f"Expected pooled high range for GFP, got {gfp_range}"
        # Scale bar math: 20 / 0.5 = 40 px for Control, 20 / 0.25 = 80 px for Treated
        assert abs(info["samples"][0]["scale_bar_px"] - 40.0) < 1e-3
        assert abs(info["samples"][1]["scale_bar_px"] - 80.0) < 1e-3
        assert info["samples"][0]["bit_depth"] == 16

        # Export checks: SVG editable text, PDF non-empty, PNG 300 dpi
        svg_root = ET.fromstring((out_dir / "figure.svg").read_text(encoding="utf-8"))
        assert any(el.tag.endswith("text") for el in svg_root.iter())
        assert (out_dir / "figure.pdf").stat().st_size > 500
        with Image.open(out_dir / "figure.png") as im:
            dpi = im.info.get("dpi")
            assert dpi and abs(dpi[0] - 300.0) < 1.0, f"Expected 300 dpi, got {dpi}"


def test_s03_missing_dir_fail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        res = run_cli(str(root / "missing"), str(root / "out"))
        assert res.returncode == 2
        assert json.loads((root / "out" / "result.json").read_text(encoding="utf-8"))["status"] == "failed"


if __name__ == "__main__":
    test_s03_multipage_16bit_and_uniform_ranges()
    test_s03_missing_dir_fail()
    print("ALL S03 SELFTESTS PASSED (2/2 suites)")
