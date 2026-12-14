---
name: "fluorescence-microscopy-panel-builder"
description: "Assemble multi-sample, multi-channel 16-bit grayscale TIFF fluorescence microscopy panels with OME-XML or JSON metadata, enforce identical per-channel display ranges across all samples, build additive Merge panels, draw exact physical scale bars, and export editable figure.svg, figure.pdf, 300-dpi figure.png, figure_info.json, and result.json via make_figure.py."
---

# S03｜荧光显微组图与比例尺

本 Skill 指导 Agent 使用根目录脚本 `/skills/weekly-skill/make_figure.py`（或运行时按真实输入适配的副本）处理多通道 16 位灰度 TIFF 显微图像、`figure.json` 与 OME-XML / 同名 JSON 元数据，输出符合科研规范的多通道组图与完整元数据记录。

## 一、核心原则与硬边界

1. **先读真实输入并校验元数据**：读取 `/input/task.md`、`/input/case.json`（若存在）、`figure.json` 与 TIFF/JSON 元数据，运行 `make_figure.py <输入目录> <输出目录> --inspect` 核对通道顺序、像素物理尺寸单位（`nm`/`µm`/`mm`）、位深及样品映射。如遇特殊元数据键名，可复制至 `/app/work/make_figure.py` 扩展别名后执行。
2. **跨样品同通道显示范围绝对一致**：同一荧光通道在不同样品间必须采用**完全相同的灰度显示范围 `[vmin, vmax]`**（优先遵循 `figure.json` 显式范围，否则基于所有样品该通道的合并像素池计算统一分位数范围），严禁单样品独立拉伸导致强弱对比失真。
3. **保留完整视野与原始纵横比**：严格以 1:1 像素比例（`aspect="equal"`）完整呈现每张显微图像，严禁为了对齐版面裁剪视野或非等比拉伸；严禁使用生成式模型重绘或篡改真实显微结构。
4. **物理比例尺精确换算**：严格按 `bar_px = scale_bar_um / pixel_size_um` 在图内绘制精确比例尺，并在 `figure_info.json` 如实记录物理尺寸、像素长度、位深与显示范围。
5. **全套导出要求**：
   - `figure.svg`：显微影像以无损位图嵌入，所有样品名、通道标题与比例尺标注保留为可编辑 `<text>`；
   - `figure.pdf`：矢量文字+无损影像 PDF；
   - `figure.png`：严格 **300 dpi** 位图；
   - `figure_info.json` 与 `result.json`。

## 二、标准执行流程

### 步骤 1：探测输入结构与物理元数据

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
mkdir -p /app/work /app/output
python3 "$SKILL_DIR/make_figure.py" <输入目录> /app/output --inspect
```

核对输出的 `samples`、`channels`、`pixel_size_um`、`bit_depth`、`display_ranges` 与 `scale_bar_um`。

### 步骤 2：生成多通道荧光组图与元数据

```bash
python3 "$SKILL_DIR/make_figure.py" <输入目录> /app/output --diagnose
```

### 步骤 3：核验输出文件与一致性

确认 `/app/output/` 下齐全且通过审计：
1. `figure.svg` 合法可解析、含可编辑 `<text>`、嵌入位图未失真；
2. `figure.png` 分辨率元数据确为 `300 dpi`（可用图像工具打开目视确认比例尺清晰、无遮挡关键细胞结构、伪彩与通道标题对应正确）；
3. `figure.pdf` 非空可读；
4. `figure_info.json` 与 `result.json` 中的 `pixel_size_um`、`bit_depth`、`display_ranges`、`scale_bar_px` 与实际图稿完全一致。

## 三、异常处理与失败出口

| 异常情形 | 处理动作 |
|---|---|
| 缺少 `figure.json` 或 TIFF 图像文件 | 脚本写诚实 `status="failed"` 至 `result.json` 并返回非零退出码 |
| 某样品缺失物理像素尺寸元数据 | 不猜测默认 `1.0 µm/px`；若无可回查像素尺寸则跳过绘制该样品比例尺或降级为 `partial`/`completed_with_warnings` 并明确标出 `pixel_size_missing` |
| 某样品的某通道帧缺失 | 不拿其他样品/通道替补，保留空白占位并如实记入 `warnings` |

## 四、运行依赖与约束

- 仅依赖 Python 3 标准库 + `numpy` + `PIL` + `matplotlib`（无需 `tifffile`）；
- 离线无网运行，不篡改原始显微像素。
