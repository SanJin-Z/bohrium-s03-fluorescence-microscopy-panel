# S03｜荧光显微组图与比例尺

面向多通道 16 位灰度 TIFF 与 OME-XML/JSON 元数据的科研显微组图 Skill，根入口为 `make_figure.py <输入目录> <输出目录>`。

## 目录结构

- `SKILL.md`：Skill 主入口与执行流程
- `make_figure.py`：根路径 CLI（零 `tifffile` 依赖的 16 位多页 TIFF/OME-XML 解析、跨样品统一显示范围、Merge 合成、比例尺与全套导出）
- `references/microscopy-rules.md`：物理像素尺寸换算与显示范围规范
- `selftest/selftest.py`：动态生成 16 位 OME-TIFF 的离线回归测试
- `SUBMISSION.md` / `GITHUB_URL.txt`：提交说明与公开仓库索引
