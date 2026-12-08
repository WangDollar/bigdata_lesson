# 图的风格约定

同一讲的图要像一套：同样的字体、配色、尺寸和标注方式。

## 约定

| 项目 | 约定 |
|---|---|
| 背景 | 白底，不用深色主题，网格浅灰或者不画 |
| 字体 | 中文无衬线，按顺序找本机有的：Noto Sans CJK SC、Source Han Sans SC、PingFang SC、Heiti SC、Microsoft YaHei、SimHei；同时设置 `axes.unicode_minus = False`，否则负号会显示成方框 |
| 尺寸 | 单图约 6.5 × 4 英寸，多面板图宽 10–12 英寸；`dpi=200` 保存，`bbox_inches="tight"` |
| 配色 | 全讲固定一套类别色，同一个概念在每张图里用同一个颜色（比如“正确做法”始终是蓝色、“错误做法”始终是橙色）；不用彩虹色 |
| 参考线 | 真值、随机水平（如 AUC = 0.5）等有意义的参考值用灰色虚线，并直接在线旁写上文字 |
| 重复结果 | 有重复时画出每次的点，或者画均值 ± 标准差，不要只画一个均值 |
| 标注 | 少量直接标注，不要每个点都写数字；图例放在不挡数据的位置 |
| 标题 | 图里只放短标题，或者不放；“这张图想说明什么”写在 md 的图注里 |
| 文件名 | `<实验编号>-<英文短名>.png`，例如 `E1A-complexity.png`、`X1-E4-k-sweep.png`（X 表示自改实验）、`Q8-flowchart.png` |
| 位置 | 探索阶段放 `.tmp/lessonNN/figures/`。定稿沿用本讲已有的位置（第 9 讲是 `report/figures/`，第 11 讲是 `outputs/figures/`），新的一讲默认 `outputs/figures/`；同目录放一份 README，每张图一行说明 |

## 字体设置片段

```python
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

CANDIDATES = ["Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC",
              "Heiti SC", "Microsoft YaHei", "SimHei"]
have = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.sans-serif"] = [f for f in CANDIDATES if f in have] + ["DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["savefig.facecolor"] = "white"
```

运行时出现 `Glyph ... missing from font` 警告，说明中文字体没找到，要先解决再交图。

## 每张图画完都要自查

1. 打开 PNG 看一遍，不要只看代码有没有报错。
2. 检查文字有没有互相重叠、有没有被截断、有没有方框乱码。
3. 坐标轴的名字和单位写清楚。AUC 这类指标，坐标轴范围要能看出和参考线的距离。
4. 这张图看完能不能一眼得出图注那句话。看不出来，就换图形或者拆成多个面板。
5. 和前面几张图的风格一致。

## 流程图

设计题（工作单要求时）的流程图，讨论阶段先用 ASCII 画在对话里，方便来回改。定稿后再用 matplotlib 画成 PNG。流程图里要标出：

- 每一步用哪部分数据；
- 哪些步骤需要 fit、在哪里 fit；
- 锁起来的部分，比如测试集、外层测试折；
- 最后报告的是哪个分数。
