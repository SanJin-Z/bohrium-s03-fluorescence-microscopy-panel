# 荧光显微组图元数据与合成规范

## 1. 像素尺寸与单位换算

统一换算至微米每像素（$\mu\text{m}/\text{px}$）：
- `nm` / `nanometer`：$\times 10^{-3}$
- `µm` / `um` / `micrometer`：$\times 1$
- `mm` / `millimeter`：$\times 10^3$
- `cm` / `centimeter`：$\times 10^4$
- TIFF ResolutionUnit（Tag 296）：`2` = inch（$25400 / \text{dpi}\ \mu\text{m}/\text{px}$），`3` = cm（$10000 / \text{dpc}\ \mu\text{m}/\text{px}$）。

## 2. 跨样品同通道统一显示范围

对通道 $c$ 与样品 $s$：
- 归一化公式：$I_{\text{norm}}(s,c) = \operatorname{clip}\left(\frac{I(s,c) - v_{\min, c}}{v_{\max, c} - v_{\min, c}}, 0, 1\right)$
- $v_{\min, c}, v_{\max, c}$ 只与通道 $c$ 有关，与样品 $s$ 无关。

## 3. 比例尺长度

$$L_{\text{px}} = \frac{L_{\mu\text{m}}}{\text{pixel\_size}_{\mu\text{m}/\text{px}}}$$

比例尺线段直接绘制在像素坐标系上，确保不随图幅缩放而改变物理长度比例。
