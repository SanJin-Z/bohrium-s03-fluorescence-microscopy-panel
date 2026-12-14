# S03｜科研绘图·荧光显微组图与比例尺

## 好任务

本 Skill 面向细胞生物学与显微成像中的多通道荧光显微组图制作任务：输入为多页 16 位灰度 TIFF 显微图像（含 OME-XML 或同名 JSON 元数据）与组图配置 `figure.json`，期望产出为包含各通道伪彩图、合成 `Merge` 图与精确物理比例尺的 `figure.svg`、`figure.pdf`、300 dpi `figure.png`、`figure_info.json` 及 `result.json`。

明确不处理的情况：绝不裁剪原图视野或非等比拉伸破坏纵横比；绝不使用生成模型重绘或篡改显微像素结构；同一荧光通道在不同样品间必须强制共享完全相同的灰度显示范围，绝不各自拉伸对比度；缺失物理像素尺寸时不编造默认比例尺。

## 好作品

- `SKILL.md`：规定“先用 `--inspect` 探测真实样品、通道、OME/JSON 物理尺寸与显示范围 → 运行 `make_figure.py <输入目录> <输出目录>` → 复核导出与元数据一致”的标准化流程。
- `make_figure.py`（Skill 根目录入口）：仅依赖 Python 3 标准库 + `numpy` + `PIL` + `matplotlib`（零 `tifffile` 依赖，规避容器缺库风险）；支持多页 16 位 TIFF 与分通道单页 TIFF 读取、OME-XML（Tag 270）+ TIFF 分辨率标签 + 同名 JSON 三级元数据融合及 `nm`/`µm`/`mm` 单位换算、跨样品同通道合并像素池统一 `[vmin, vmax]` 显示范围、加性/最大值 `Merge`、1:1 等比视野完整保留、精确 `bar_px = scale_bar_um / pixel_size_um` 比例尺绘制，以及 `<text>` 可编辑 SVG + PDF + 300 dpi PNG + `figure_info.json` 全套导出。
- `references/microscopy-rules.md`：整理单位换算、跨样品统一显示范围与比例尺公式。
- `selftest/selftest.py`：在临时目录动态生成真实多页 16 位带 OME-XML 的 `.tif` 文件与同名 `.json` 样品组完成测试，不在提交包中残留任何二进制图像。

## 好效果

本机已完成以下实际验证（不编造线上实跑分数）：
1. 使用 `python3 -B -m py_compile` 通过 `make_figure.py` 与 `selftest/selftest.py` 语法检查；
2. 运行 `python3 -B selftest/selftest.py` 通过 2/2 套件：验证了双样品（`500 nm/px` OME-XML 与 `0.25 µm/px` 同名 JSON 覆盖）16 位多页 TIFF 读取、跨样品 GFP 统一显示范围（按合并高信号样品上限统一映射，不单独拉亮暗样品）、精确比例尺像素长度（`40 px` 与 `80 px`）、可编辑 `<text>` `figure.svg`、`figure.pdf`、精确 `300 dpi` `figure.png`、`figure_info.json` 与缺目录诚实 `failed` 退出；
3. 官方公开下载包未附带固定案例的 TIFF 与 `figure.json` 原件，上述结果基于动态生成的合成 16 位 OME-TIFF 夹具。
