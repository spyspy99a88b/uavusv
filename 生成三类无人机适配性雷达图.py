from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


# ======================
# 1. 字体：楷体优先
# ======================
plt.rcParams["font.sans-serif"] = [
    "KaiTi", "STKaiti", "Kaiti SC", "SimKai", "楷体",
    "SimSun", "Microsoft YaHei"
]
plt.rcParams["axes.unicode_minus"] = False

# ======================
# 2. 六维主体数据
# 数值越高表示该维度表现越优
# ======================
data = {
    "岸基无人机": [1, 5, 5, 2, 5, 2],
    "可回收无人机": [2.5, 3.5, 3.5, 4, 3, 3],
    "艇载一次性无人机": [4, 3, 2.5, 5, 4, 5],
}

colors = {
    "岸基无人机": "#1F6ED4",
    "可回收无人机": "#18A84A",
    "艇载一次性无人机": "#FF7A00",
}

# ======================
# 3. 雷达图基础
# ======================
N = 6
angles = np.linspace(0, 2 * np.pi, N, endpoint=False)
angles_closed = np.concatenate([angles, [angles[0]]])

fig = plt.figure(figsize=(12, 9), dpi=220, facecolor="white")
ax = plt.subplot(111, polar=True)

ax.set_theta_offset(np.pi / 2)
ax.set_theta_direction(-1)
ax.set_ylim(0, 5.8)
ax.set_yticks([])
ax.set_xticks([])
ax.grid(False)
ax.spines["polar"].set_visible(False)

# ======================
# 4. 六边形网格
# ======================
for radius in range(1, 6):
    ax.plot(
        angles_closed,
        np.full(N + 1, radius),
        color="#B8B8B8",
        linewidth=0.8,
        linestyle="--" if radius < 5 else "-",
        alpha=0.8
    )

for angle in angles:
    ax.plot(
        [angle, angle],
        [0, 5],
        color="#B8B8B8",
        linewidth=0.8,
        linestyle="--",
        alpha=0.8
    )

ax.plot(
    angles_closed,
    np.full(N + 1, 5),
    color="#333333",
    linewidth=1.2
)

# ======================
# 5. 数据多边形：全部闭合
# ======================
for name, values in data.items():
    values_closed = values + [values[0]]

    ax.plot(
        angles_closed,
        values_closed,
        color=colors[name],
        linewidth=2.8,
        marker="o",
        markersize=7.5,
        markerfacecolor=colors[name],
        markeredgecolor="white",
        markeredgewidth=1.2,
        label=name
    )

    ax.fill(
        angles_closed,
        values_closed,
        color=colors[name],
        alpha=0.15
    )

# ======================
# 9. 扩展能力标记
# 不破坏六边形主体
# ======================
# 从右下角沿轴线向外延伸，表示可继续扩展的评价维度
extension_angle = angles[2]
extension_tip_angle = extension_angle + np.deg2rad(8)

ax.annotate(
    "",
    xy=(extension_tip_angle, 5.62),
    xytext=(extension_angle, 4.98),
    arrowprops=dict(
        arrowstyle="-|>",
        color="#7C3AED",
        lw=2.6,
        linestyle="--",
        mutation_scale=18,
        shrinkA=0,
        shrinkB=0
    ),
    annotation_clip=False
)

ax.text(
    extension_tip_angle,
    5.78,
    "...",
    fontsize=25,
    color="#7C3AED",
    fontweight="bold",
    ha="left",
    va="center",
    rotation=0,
    clip_on=False
)

# ======================
# 11. 保存
# ======================
output_dir = Path(__file__).resolve().parent
png_path = output_dir / "三类无人机适配性雷达图_扩展型.png"
svg_path = output_dir / "三类无人机适配性雷达图_扩展型.svg"

plt.tight_layout(rect=[0.03, 0.03, 0.95, 0.97])
plt.savefig(str(png_path), dpi=300, bbox_inches="tight")
plt.savefig(str(svg_path), bbox_inches="tight")

print("已生成：{}".format(png_path))
print("已生成：{}".format(svg_path))

plt.show()
