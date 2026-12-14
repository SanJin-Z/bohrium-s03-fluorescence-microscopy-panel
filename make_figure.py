#!/usr/bin/env python3
"""Root CLI entrypoint for S03: Multi-channel fluorescence microscopy panel & scale bar.
Usage: make_figure.py <input_dir> <output_dir> [--inspect] [--diagnose] [--case case.json]
Pure Python 3 stdlib + numpy + PIL + matplotlib (zero tifffile dependency)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageSequence


DEFAULT_CHANNEL_COLORS = {
    "dapi": "#0072FF",
    "hoechst": "#0072FF",
    "blue": "#0072FF",
    "405": "#0072FF",
    "gfp": "#00FF00",
    "egfp": "#00FF00",
    "fitc": "#00FF00",
    "alexa488": "#00FF00",
    "green": "#00FF00",
    "488": "#00FF00",
    "rfp": "#FF2020",
    "mcherry": "#FF2020",
    "tritc": "#FF2020",
    "cy3": "#FF2020",
    "alexa568": "#FF2020",
    "alexa594": "#FF2020",
    "red": "#FF2020",
    "561": "#FF2020",
    "594": "#FF2020",
    "cy5": "#FF00FF",
    "alexa647": "#FF00FF",
    "farred": "#FF00FF",
    "magenta": "#FF00FF",
    "640": "#FF00FF",
    "647": "#FF00FF",
    "yfp": "#FFFF00",
    "yellow": "#FFFF00",
    "cfp": "#00FFFF",
    "cyan": "#00FFFF",
    "brightfield": "#FFFFFF",
    "bf": "#FFFFFF",
    "gray": "#FFFFFF",
    "dic": "#FFFFFF",
}

NAMED_COLORS = {
    "blue": "#0072FF",
    "green": "#00FF00",
    "red": "#FF2020",
    "magenta": "#FF00FF",
    "purple": "#CC44FF",
    "yellow": "#FFFF00",
    "cyan": "#00FFFF",
    "white": "#FFFFFF",
    "gray": "#FFFFFF",
    "grey": "#FFFFFF",
    "orange": "#FF8800",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def unit_to_um(val: float, unit: str) -> float:
    u = (unit or "um").strip().lower().replace("µ", "u").replace("μ", "u")
    if u in {"nm", "nanometer", "nanometers"}:
        return val * 1e-3
    if u in {"mm", "millimeter", "millimeters"}:
        return val * 1000.0
    if u in {"cm", "centimeter", "centimeters"}:
        return val * 10000.0
    if u in {"m", "meter", "meters"}:
        return val * 1e6
    return val  # default um / micrometer


def color_to_rgb01(color_val: Any, channel_name: str = "") -> Tuple[Tuple[float, float, float], str]:
    if isinstance(color_val, (list, tuple)) and len(color_val) >= 3:
        vals = [float(x) for x in color_val[:3]]
        if max(vals) > 1.0:
            vals = [v / 255.0 for v in vals]
        vals = [max(0.0, min(1.0, v)) for v in vals]
        hx = "#{:02X}{:02X}{:02X}".format(int(vals[0] * 255), int(vals[1] * 255), int(vals[2] * 255))
        return (vals[0], vals[1], vals[2]), hx

    if isinstance(color_val, str) and color_val.strip():
        s = color_val.strip().lower()
        if s in NAMED_COLORS:
            s = NAMED_COLORS[s]
        if re.match(r"^#[0-9a-f]{6}$", s, re.I):
            r = int(s[1:3], 16) / 255.0
            g = int(s[3:5], 16) / 255.0
            b = int(s[5:7], 16) / 255.0
            return (r, g, b), s.upper()

    cname = re.sub(r"[\s_\-]+", "", (channel_name or "").lower())
    for k, hx in DEFAULT_CHANNEL_COLORS.items():
        if k in cname:
            r = int(hx[1:3], 16) / 255.0
            g = int(hx[3:5], 16) / 255.0
            b = int(hx[5:7], 16) / 255.0
            return (r, g, b), hx
    return (0.0, 1.0, 0.0), "#00FF00"


def parse_ome_xml(desc: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"channels": []}
    if not desc or "<" not in desc:
        return out
    try:
        root = ET.fromstring(desc)
    except ET.ParseError:
        return out

    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "Pixels":
            px_x = el.attrib.get("PhysicalSizeX")
            px_y = el.attrib.get("PhysicalSizeY")
            unit_x = el.attrib.get("PhysicalSizeXUnit", "µm")
            sig_bits = el.attrib.get("SignificantBits")
            ptype = el.attrib.get("Type")
            if px_x:
                out["pixel_size_um"] = unit_to_um(float(px_x), unit_x)
                out["pixel_size_raw"] = {"value": float(px_x), "unit": unit_x}
            if px_y:
                out["pixel_size_y_um"] = unit_to_um(float(px_y), el.attrib.get("PhysicalSizeYUnit", unit_x))
            if sig_bits:
                out["bit_depth"] = int(sig_bits)
            elif ptype:
                out["bit_depth"] = 16 if "16" in ptype else (8 if "8" in ptype else 16)
        elif tag == "Channel":
            out["channels"].append(
                {
                    "name": el.attrib.get("Name") or el.attrib.get("ID") or "",
                    "color": el.attrib.get("Color"),
                }
            )
    return out


def rational_to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except Exception:
        if isinstance(val, tuple) and len(val) == 2 and val[1]:
            return float(val[0]) / float(val[1])
    return None


def read_tiff_and_metadata(tiff_path: Path, sidecar_json: Optional[Path] = None) -> Dict[str, Any]:
    pages: List[np.ndarray] = []
    ome_meta: Dict[str, Any] = {}
    bit_depth: Optional[int] = None
    tiff_pixel_um: Optional[float] = None
    meta_sources: List[str] = []

    with Image.open(tiff_path) as img:
        tags = getattr(img, "tag_v2", {}) or {}
        desc = tags.get(270)
        if isinstance(desc, bytes):
            desc = desc.decode("utf-8", errors="ignore")
        if isinstance(desc, str) and desc.strip():
            ome_meta = parse_ome_xml(desc)
            if ome_meta.get("pixel_size_um") or ome_meta.get("channels"):
                meta_sources.append("OME-XML(tag270)")

        bps = tags.get(258)
        if isinstance(bps, (tuple, list)) and bps:
            bit_depth = int(bps[0])
        elif isinstance(bps, int):
            bit_depth = bps

        xres = rational_to_float(tags.get(282))
        runit = tags.get(296)
        if xres and xres > 0 and runit in (2, 3):
            tiff_pixel_um = (25400.0 / xres) if runit == 2 else (10000.0 / xres)
            meta_sources.append("TIFF-ResolutionTag")

        for frame in ImageSequence.Iterator(img):
            arr = np.array(frame)
            if arr.ndim == 3:
                # If a page was saved RGB, take max/mean grayscale fallback
                arr = arr[..., 0]
            pages.append(arr)

    if not pages:
        raise ValueError(f"No image pages read from {tiff_path}")

    if bit_depth is None:
        dt = pages[0].dtype
        if dt == np.uint16 or "16" in str(dt):
            bit_depth = 16
        elif dt == np.uint8:
            bit_depth = 8
        else:
            bit_depth = ome_meta.get("bit_depth") or 16

    json_meta: Dict[str, Any] = {}
    if sidecar_json and sidecar_json.exists():
        json_meta = read_json(sidecar_json)
        meta_sources.append(sidecar_json.name)

    # Resolve pixel_size_um: sidecar JSON > OME-XML > TIFF resolution tag
    pixel_um: Optional[float] = None
    for k in ["pixel_size_um", "pixel_size", "um_per_pixel", "physical_size_x_um", "PhysicalSizeX"]:
        if k in json_meta and json_meta[k] is not None:
            v = json_meta[k]
            if isinstance(v, dict):
                pixel_um = unit_to_um(float(v["value"]), str(v.get("unit", "um")))
            else:
                unit = str(json_meta.get("pixel_size_unit") or json_meta.get("PhysicalSizeXUnit") or "um")
                pixel_um = unit_to_um(float(v), unit)
            break
    if pixel_um is None:
        pixel_um = ome_meta.get("pixel_size_um") or tiff_pixel_um

    if "bit_depth" in json_meta and json_meta["bit_depth"]:
        bit_depth = int(json_meta["bit_depth"])
    elif ome_meta.get("bit_depth"):
        bit_depth = int(ome_meta["bit_depth"])

    channels_meta = json_meta.get("channels") or ome_meta.get("channels") or []
    return {
        "tiff_path": str(tiff_path),
        "pages": pages,
        "height": int(pages[0].shape[0]),
        "width": int(pages[0].shape[1]),
        "n_pages": len(pages),
        "dtype": str(pages[0].dtype),
        "bit_depth": bit_depth,
        "pixel_size_um": pixel_um,
        "channels_meta": channels_meta,
        "metadata_sources": meta_sources,
        "sidecar_raw": json_meta,
    }


def find_figure_config(input_dir: Path) -> Tuple[Path, Dict[str, Any]]:
    for cand in ["figure.json", "config.json", "layout.json", "spec.json"]:
        p = input_dir / cand
        if p.exists():
            return p, read_json(p)
    # Fallback: any json that has 'samples' or 'channels'
    for p in sorted(input_dir.glob("*.json")):
        if p.name in {"case.json", "result.json"}:
            continue
        try:
            obj = read_json(p)
            if isinstance(obj, dict) and ("samples" in obj or "channels" in obj or "scale_bar_um" in obj):
                return p, obj
        except Exception:
            pass
    raise FileNotFoundError(f"No figure.json / microscopy config JSON found in {input_dir}")


def resolve_samples_and_channels(input_dir: Path, cfg: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Normalize samples and channel definitions from figure.json + directory TIFFs."""
    raw_channels = cfg.get("channels") or []
    norm_channels: List[Dict[str, Any]] = []
    for idx, ch in enumerate(raw_channels):
        if isinstance(ch, str):
            rgb, hx = color_to_rgb01(None, ch)
            norm_channels.append({"name": ch, "page_index": idx, "rgb": rgb, "hex": hx, "display_range": None})
        elif isinstance(ch, dict):
            name = str(ch.get("name") or ch.get("label") or ch.get("channel") or f"Ch{idx+1}")
            rgb, hx = color_to_rgb01(ch.get("color") or ch.get("pseudocolor"), name)
            dr = ch.get("display_range") or ch.get("contrast") or ch.get("range")
            if dr is None and (ch.get("vmin") is not None and ch.get("vmax") is not None):
                dr = [float(ch["vmin"]), float(ch["vmax"])]
            elif dr is None and (ch.get("min") is not None and ch.get("max") is not None):
                dr = [float(ch["min"]), float(ch["max"])]
            norm_channels.append(
                {
                    "name": name,
                    "page_index": int(ch.get("index", ch.get("page", idx))),
                    "rgb": rgb,
                    "hex": hx,
                    "display_range": [float(dr[0]), float(dr[1])] if isinstance(dr, (list, tuple)) and len(dr) == 2 else None,
                }
            )

    raw_samples = cfg.get("samples") or []
    samples: List[Dict[str, Any]] = []
    if raw_samples:
        for idx, sp in enumerate(raw_samples):
            if isinstance(sp, str):
                tp = (input_dir / sp).resolve()
                samples.append({"name": tp.stem, "tiff_path": tp, "channel_files": None, "pixel_size_um": None})
            elif isinstance(sp, dict):
                sname = str(sp.get("name") or sp.get("label") or sp.get("sample_id") or f"Sample {idx+1}")
                rel_t = sp.get("file") or sp.get("tiff") or sp.get("path") or sp.get("image")
                tp = (input_dir / rel_t).resolve() if rel_t else None
                ch_files = sp.get("channel_files") or sp.get("files")
                px_override = sp.get("pixel_size_um") or sp.get("pixel_size")
                samples.append({"name": sname, "tiff_path": tp, "channel_files": ch_files, "pixel_size_um": float(px_override) if px_override else None})
    else:
        for tp in sorted(list(input_dir.glob("*.tif")) + list(input_dir.glob("*.tiff"))):
            samples.append({"name": tp.stem, "tiff_path": tp.resolve(), "channel_files": None, "pixel_size_um": None})

    loaded_samples: List[Dict[str, Any]] = []
    for sp in samples:
        if sp["tiff_path"] and sp["tiff_path"].exists():
            tp = sp["tiff_path"]
            sidecar = tp.with_suffix(".json")
            if not sidecar.exists() and tp.name.endswith(".ome.tif"):
                sidecar = tp.parent / (tp.name[:-8] + ".json")
            meta = read_tiff_and_metadata(tp, sidecar if sidecar.exists() else None)
        elif sp.get("channel_files"):
            # Support separate single-channel TIFF files per sample (list or dict)
            cf = sp["channel_files"]
            file_items = list(cf.values()) if isinstance(cf, dict) else list(cf)
            pages: List[np.ndarray] = []
            base_meta: Optional[Dict[str, Any]] = None
            for rel_f in file_items:
                fp = (input_dir / str(rel_f)).resolve()
                if fp.exists():
                    sc = fp.with_suffix(".json")
                    m = read_tiff_and_metadata(fp, sc if sc.exists() else None)
                    pages.append(m["pages"][0])
                    if base_meta is None:
                        base_meta = m
            if not base_meta or not pages:
                continue
            meta = base_meta
            meta["pages"] = pages
            meta["n_pages"] = len(pages)
        else:
            continue

        if sp["pixel_size_um"]:
            meta["pixel_size_um"] = sp["pixel_size_um"]
            meta["metadata_sources"].append("figure.json")
        if cfg.get("pixel_size_um") and meta["pixel_size_um"] is None:
            meta["pixel_size_um"] = float(cfg["pixel_size_um"])
            meta["metadata_sources"].append("figure.json(global)")
        meta["name"] = sp["name"]
        loaded_samples.append(meta)

    # Infer norm_channels if figure.json didn't declare them explicitly
    if not norm_channels and loaded_samples:
        s0 = loaded_samples[0]
        n_ch = s0["n_pages"]
        cmeta = s0["channels_meta"]
        for i in range(n_ch):
            cname = str(cmeta[i].get("name")) if i < len(cmeta) and isinstance(cmeta[i], dict) and cmeta[i].get("name") else f"Channel {i+1}"
            ccol = cmeta[i].get("color") if i < len(cmeta) and isinstance(cmeta[i], dict) else None
            rgb, hx = color_to_rgb01(ccol, cname)
            norm_channels.append({"name": cname, "page_index": i, "rgb": rgb, "hex": hx, "display_range": None})

    return loaded_samples, norm_channels


def compute_uniform_display_ranges(
    samples: List[Dict[str, Any]],
    channels: List[Dict[str, Any]],
    cfg: Dict[str, Any],
) -> Dict[str, List[float]]:
    """Enforce ONE identical [vmin, vmax] per channel across ALL samples."""
    global_ranges = cfg.get("display_ranges") or {}
    pct_lo = float(cfg.get("percentile_low", 1.0))
    pct_hi = float(cfg.get("percentile_high", 99.6))

    ranges: Dict[str, List[float]] = {}
    for ch in channels:
        cname = ch["name"]
        pidx = ch["page_index"]

        explicit = ch.get("display_range") or global_ranges.get(cname)
        if isinstance(explicit, (list, tuple)) and len(explicit) == 2:
            ranges[cname] = [float(explicit[0]), float(explicit[1])]
            continue

        pooled: List[np.ndarray] = []
        for sp in samples:
            if 0 <= pidx < len(sp["pages"]):
                arr = sp["pages"][pidx].astype(np.float64).ravel()
                if len(arr) > 200000:
                    step = max(1, len(arr) // 200000)
                    arr = arr[::step]
                pooled.append(arr)
        if not pooled:
            ranges[cname] = [0.0, 65535.0]
            continue
        cat = np.concatenate(pooled)
        vmin = float(np.percentile(cat, pct_lo))
        vmax = float(np.percentile(cat, pct_hi))
        if vmax <= vmin:
            vmin = float(np.min(cat))
            vmax = float(np.max(cat))
        if vmax <= vmin:
            vmax = vmin + 1.0
        ranges[cname] = [round(vmin, 4), round(vmax, 4)]
    return ranges


def render_microscopy_panels(
    samples: List[Dict[str, Any]],
    channels: List[Dict[str, Any]],
    ranges: Dict[str, List[float]],
    cfg: Dict[str, Any],
    out_dir: Path,
) -> Dict[str, Any]:
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Liberation Sans", "Noto Sans CJK SC"]
    plt.rcParams["axes.unicode_minus"] = False

    include_merge = bool(cfg.get("include_merge", True))
    merge_mode = str(cfg.get("merge_mode", "additive")).lower()
    scale_bar_um = float(cfg.get("scale_bar_um") or cfg.get("scale_bar") or 20.0)
    bar_pos = str(cfg.get("scale_bar_position") or "bottom_right").lower()

    col_defs = list(channels) + ([{"name": "Merge", "is_merge": True}] if include_merge else [])
    n_rows = len(samples)
    n_cols = len(col_defs)

    # Preserve aspect ratio of images
    ref_h = samples[0]["height"]
    ref_w = samples[0]["width"]
    img_aspect = ref_h / max(1, ref_w)
    panel_w_in = float(cfg.get("panel_width_in", 2.15))
    panel_h_in = panel_w_in * img_aspect
    fig_w = max(4.0, n_cols * panel_w_in + 0.9)
    fig_h = max(2.8, n_rows * panel_h_in + 0.95)

    fig, axes = plt.subplots(n_rows, n_cols, figsize=(fig_w, fig_h), dpi=300, squeeze=False)
    warnings: List[str] = []
    scale_records: List[Dict[str, Any]] = []

    for r_i, sp in enumerate(samples):
        h, w = sp["height"], sp["width"]
        px_um = sp.get("pixel_size_um")
        bar_px = (scale_bar_um / px_um) if (px_um and px_um > 0) else None
        if bar_px is None:
            warnings.append(f"Sample '{sp['name']}': missing pixel_size_um; scale bar omitted.")
        elif bar_px > w * 0.85:
            warnings.append(f"Sample '{sp['name']}': scale_bar_px={bar_px:.1f} exceeds 85% of image width={w}.")

        scale_records.append(
            {
                "sample": sp["name"],
                "pixel_size_um": round(px_um, 6) if px_um else None,
                "scale_bar_um": scale_bar_um,
                "scale_bar_px": round(bar_px, 4) if bar_px else None,
            }
        )

        ch_rgbs: List[np.ndarray] = []
        for c_i, ch in enumerate(channels):
            ax = axes[r_i, c_i]
            pidx = ch["page_index"]
            cname = ch["name"]
            vmin, vmax = ranges[cname]
            if 0 <= pidx < len(sp["pages"]):
                raw = sp["pages"][pidx].astype(np.float64)
                norm = np.clip((raw - vmin) / max(vmax - vmin, 1e-12), 0.0, 1.0)
                rgb_vec = np.array(ch["rgb"], dtype=np.float64)
                rgb_img = norm[..., None] * rgb_vec[None, None, :]
                ch_rgbs.append(rgb_img)
                ax.imshow(np.clip(rgb_img, 0.0, 1.0), aspect="equal", interpolation="nearest")
            else:
                warnings.append(f"Sample '{sp['name']}' missing page {pidx} for channel '{cname}'.")
                ax.set_facecolor("black")

            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_linewidth(0.6)
                spine.set_color("#333333")
            if r_i == 0:
                ax.set_title(cname, fontsize=9.5, fontweight="bold", pad=5)
            if c_i == 0:
                ax.set_ylabel(sp["name"], fontsize=9.5, fontweight="bold", labelpad=6)

        if include_merge:
            ax_m = axes[r_i, n_cols - 1]
            if ch_rgbs:
                if merge_mode == "max":
                    merged = np.max(np.stack(ch_rgbs, axis=0), axis=0)
                else:
                    merged = np.clip(np.sum(np.stack(ch_rgbs, axis=0), axis=0), 0.0, 1.0)
                ax_m.imshow(merged, aspect="equal", interpolation="nearest")
            else:
                ax_m.set_facecolor("black")
            ax_m.set_xticks([])
            ax_m.set_yticks([])
            for spine in ax_m.spines.values():
                spine.set_linewidth(0.6)
                spine.set_color("#333333")
            if r_i == 0:
                ax_m.set_title("Merge", fontsize=9.5, fontweight="bold", pad=5)

        # Draw exact physical scale bar on Merge panel (or last channel if no Merge)
        if bar_px and bar_px > 0:
            target_ax = axes[r_i, n_cols - 1]
            margin_x = max(6.0, w * 0.06)
            margin_y = max(6.0, h * 0.07)
            if "left" in bar_pos:
                x0 = margin_x
                x1 = min(w - margin_x, x0 + bar_px)
            else:
                x1 = w - margin_x
                x0 = max(margin_x, x1 - bar_px)
            y_bar = (margin_y if "top" in bar_pos else h - margin_y)
            target_ax.plot([x0, x1], [y_bar, y_bar], color="#FFFFFF", linewidth=2.6, solid_capstyle="butt")
            lbl_y = y_bar + max(5.0, h * 0.05) if "top" in bar_pos else y_bar - max(5.0, h * 0.045)
            target_ax.text(
                (x0 + x1) / 2.0,
                lbl_y,
                f"{scale_bar_um:g} µm",
                color="#FFFFFF",
                fontsize=7.5,
                fontweight="bold",
                ha="center",
                va="top" if "top" in bar_pos else "bottom",
            )

    if cfg.get("title"):
        fig.suptitle(str(cfg["title"]), fontsize=11, fontweight="bold", y=0.985)
    fig.tight_layout(rect=[0, 0, 1, 0.95] if cfg.get("title") else None, pad=0.6)

    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / "figure.svg"
    pdf_path = out_dir / "figure.pdf"
    png_path = out_dir / "figure.png"

    fig.savefig(svg_path, format="svg")
    fig.savefig(pdf_path, format="pdf")
    fig.savefig(png_path, format="png", dpi=300)
    plt.close(fig)

    # Ensure PNG explicitly embeds 300x300 DPI metadata cleanly
    with Image.open(png_path) as pim:
        actual_dpi = pim.info.get("dpi")
        png_size = pim.size
        if not actual_dpi or abs(actual_dpi[0] - 300.0) > 1.0:
            pim.save(png_path, dpi=(300, 300))
            actual_dpi = (300.0, 300.0)

    svg_root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    svg_texts = [el for el in svg_root.iter() if el.tag.endswith("text")]
    svg_imgs = [el for el in svg_root.iter() if el.tag.endswith("image")]

    return {
        "scale_records": scale_records,
        "warnings": warnings,
        "exports_audit": {
            "svg": {"path": "figure.svg", "bytes": svg_path.stat().st_size, "text_elements": len(svg_texts), "image_elements": len(svg_imgs), "editable_text_ok": len(svg_texts) > 0},
            "pdf": {"path": "figure.pdf", "bytes": pdf_path.stat().st_size},
            "png": {"path": "figure.png", "bytes": png_path.stat().st_size, "size_px": list(png_size), "dpi": [round(float(actual_dpi[0]), 2), round(float(actual_dpi[1]), 2)]},
        },
    }


def load_case_contract(explicit_case: Optional[str], input_dir: Path) -> Tuple[Optional[str], Dict[str, Any]]:
    cands = [Path(explicit_case)] if explicit_case else []
    cands.extend([Path("/input/case.json"), input_dir / "case.json", input_dir.parent / "case.json"])
    for cp in cands:
        if cp.exists():
            try:
                obj = read_json(cp)
                return obj.get("case_id"), obj.get("output_contract") or {}
            except Exception:
                pass
    return None, {}


def main() -> int:
    parser = argparse.ArgumentParser(description="S03 fluorescence microscopy panel & scale bar builder")
    parser.add_argument("input_dir", help="Directory containing figure.json and TIFF microscopy images")
    parser.add_argument("output_dir", help="Output directory")
    parser.add_argument("--inspect", action="store_true", help="Inspect detected samples, OME/JSON metadata, and display ranges")
    parser.add_argument("--diagnose", action="store_true", help="Print diagnostic summary to stderr")
    parser.add_argument("--case", default=None, help="Optional case.json path")
    args = parser.parse_args()

    in_dir = Path(args.input_dir).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    case_id, _ = load_case_contract(args.case, in_dir)

    if not in_dir.is_dir():
        err = {"case_id": case_id, "status": "failed", "reason": f"Input directory does not exist: {in_dir}"}
        write_json(out_dir / "result.json", err)
        print(json.dumps(err, ensure_ascii=False, indent=2))
        return 2

    try:
        cfg_path, cfg = find_figure_config(in_dir)
        samples, channels = resolve_samples_and_channels(in_dir, cfg)
    except Exception as exc:
        err = {"case_id": case_id, "status": "failed", "reason": str(exc)}
        write_json(out_dir / "result.json", err)
        print(json.dumps(err, ensure_ascii=False, indent=2))
        return 2

    if not samples or not channels:
        err = {"case_id": case_id, "status": "failed", "reason": f"No valid TIFF samples or channels found in {in_dir}"}
        write_json(out_dir / "result.json", err)
        print(json.dumps(err, ensure_ascii=False, indent=2))
        return 2

    ranges = compute_uniform_display_ranges(samples, channels, cfg)

    if args.inspect:
        summary = {
            "ok": True,
            "case_id": case_id,
            "config_path": str(cfg_path),
            "channels": [{"name": c["name"], "hex": c["hex"], "page_index": c["page_index"], "display_range": ranges[c["name"]]} for c in channels],
            "samples": [{"name": s["name"], "width": s["width"], "height": s["height"], "n_pages": s["n_pages"], "bit_depth": s["bit_depth"], "pixel_size_um": s["pixel_size_um"], "metadata_sources": s["metadata_sources"]} for s in samples],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    render_res = render_microscopy_panels(samples, channels, ranges, cfg, out_dir)
    warnings = render_res["warnings"]

    figure_info = {
        "case_id": case_id,
        "generated_at": now_iso(),
        "config_source": {"file": cfg_path.name, "sha256": file_sha256(cfg_path)},
        "uniform_channel_settings": [
            {
                "channel": c["name"],
                "page_index": c["page_index"],
                "color_hex": c["hex"],
                "display_range": ranges[c["name"]],
            }
            for c in channels
        ],
        "merge_included": bool(cfg.get("include_merge", True)),
        "merge_mode": str(cfg.get("merge_mode", "additive")).lower(),
        "samples": [
            {
                "name": s["name"],
                "file": Path(s["tiff_path"]).name,
                "sha256": file_sha256(Path(s["tiff_path"])),
                "width_px": s["width"],
                "height_px": s["height"],
                "n_pages": s["n_pages"],
                "dtype": s["dtype"],
                "bit_depth": s["bit_depth"],
                "pixel_size_um": s["pixel_size_um"],
                "scale_bar_um": next((r["scale_bar_um"] for r in render_res["scale_records"] if r["sample"] == s["name"]), None),
                "scale_bar_px": next((r["scale_bar_px"] for r in render_res["scale_records"] if r["sample"] == s["name"]), None),
                "metadata_sources": s["metadata_sources"],
            }
            for s in samples
        ],
        "exports": render_res["exports_audit"],
        "warnings": warnings,
    }
    write_json(out_dir / "figure_info.json", figure_info)

    status = "completed_with_warnings" if warnings else "completed"
    result = {
        "case_id": case_id,
        "status": status,
        "reason": "; ".join(warnings) if warnings else "All microscopy panels, uniform channel display ranges, physical scale bars, and 300 dpi exports completed.",
        "figure_svg": "figure.svg",
        "figure_pdf": "figure.pdf",
        "figure_png": "figure.png",
        "figure_info": "figure_info.json",
        "uniform_display_ranges": ranges,
        "scale_bars": render_res["scale_records"],
        "exports_audit": render_res["exports_audit"],
        "warnings": warnings,
        "generated_at": now_iso(),
    }
    write_json(out_dir / "result.json", result)
    if args.diagnose:
        print(f"[S03] status={status} samples={len(samples)} channels={[c['name'] for c in channels]}", file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
