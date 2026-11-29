# 星夜 · Ly 登录界面

给 Arch Linux 的 [Ly](https://github.com/fairy-witch/ly) 登录管理器写的**真彩终端动画**：盲文点阵星空、银河、城市剪影、流星和会闪的航空灯。

![preview](images/preview.png)

视频演示：[`video/demo-1080p.mp4`](video/demo-1080p.mp4) · 介绍视频：[`video/intro-1080p.mp4`](video/intro-1080p.mp4)

B站演示：[BV1WA1uzwEvb](https://www.bilibili.com/video/BV1WA1uzwEvb)

## 有什么

- **盲文星空**：每个终端格装 2×4 个点，160×50 的格子等效 320×200 的点阵；星星是亚格子的点，不是方块
- **银河**：高斯带 × 两层噪声，倾斜方向固定，星点密度和底色分开算
- **城市**：程序生成远/近两层楼、窗户、天线，最高楼顶有一盏红色航空灯，1.7 秒闪一次
- **流星**：20 格拖尾，尾巴暖橙、头部纯白，随机 3~8 秒一颗
- **真彩**：Ly ≥ 1.5.0 的 Lua 动画 API 支持 `0xSSRRGGBB`，配合 kmscon 的 24 位色输出
- **同一个场景两种输出**：终端里是 Lua 动画；`generator/render_video.py` 能把同一套场景渲染成 MP4（做登录背景、视频都行）

## 目录

```
generator/
  star_night_braille.py   # 场景生成器（原版，输出 asciicast / PNG / GIF）
  render_video.py         # 把同一场景逐帧渲染成 MP4
ly/
  starry.lua              # Ly 1.5.0 的 Lua 动画（本仓库主角）
  config.ini              # Ly 配置片段
kmscon/
  kmscon.conf             # kmscon 配置片段（真彩、字号）
images/preview.png        # 效果图（取自动画视频的一帧，即终端里看到的样子）
images/render.png         # 生成器同场景渲染出的 PNG 示例
video/demo-1080p.mp4      # 8 秒演示
```

## 依赖

| 用途 | 需要 |
| --- | --- |
| 登录界面动画 | Ly ≥ 1.5.0、kmscon（Ly 跑在 kmscon 里才有 24 位色） |
| 生成器 | Python 3、Pillow（只在生成 PNG/GIF/视频时需要） |
| 视频 | ffmpeg、任意带盲文字形的等宽字体（默认 Maple Mono NF CN） |

## 安装

### 1. Ly 1.5.0 + kmscon

Lua 动画是 Ly 1.5.0 才有的。Arch 包里的版本如果还不够，需要自己编：

```bash
git clone --depth 1 --branch v1.5.0 https://github.com/fairy-witch/ly
cd ly && zig build -Doptimize=ReleaseFast
sudo install -m755 zig-out/bin/ly-dm /usr/bin/ly-dm
```

> Arch 的 **AUR `ly-git`** 装出来也是 `/usr/bin/ly-dm`（不用自己编）；官方 `extra/ly` 包的二进制叫 `ly`，要自己编 1.5.0 替换。

kmscon 用 `ly-kmsconvt@tty1` 跑（这个单元随 Ly 一起装）：

```ini
# /usr/lib/systemd/system/ly-kmsconvt@.service 的 ExecStart
/usr/bin/kmscon --font-engine unifont --vt=%I --seats=seat0 --login -- /usr/bin/ly-dm --use-kmscon-vt
```

> `--font-engine unifont` 是点阵字体，只能整数缩放：`font-size=16` 是原生 8×16（320×100 格），`32` 是 2 倍（160×50 格）。要更细只能换 `--font-engine freetype --font-name "Maple Mono NF CN" --font-size 10` 这类矢量字体（需要能覆盖盲文字形 U+2800–28FF）。

### 2. 配置 Ly

把 `ly/starry.lua` 放到 `~/.config/ly/starry.lua`，再把 `ly/config.ini` 里的配置合进你的 `~/.config/ly/config.ini`（`/etc/ly/config.ini` 通常是它的软链接）：

```ini
animation = lua
lua_animation_file = /home/你/.config/ly/starry.lua
animation_frame_delay = 35

# 配色（朱黄 sand 档；想压暗天空可换深色：bg 0x00182340 / fg 0x00E9DFCB / border_fg 0x005E6E9E）
bg = 0x00E4D2B9
fg = 0x00473F32
border_fg = 0x009B371E
error_bg = 0x00E4D2B9
error_fg = 0x01892710

# 面板
blank_box = true
box_title = Ly
text_in_center = true
margin_box_h = 7
margin_box_v = 3
input_len = 34
clock = %H:%M
lang = zh_CN

# 隐藏角落（可选）
corner_top_left = ""
corner_top_right = ""
corner_bottom_left = ""
```

重启 `ly-kmsconvt@tty1` 或重启机器生效。

## 重新生成

```bash
# 8 秒 1080p 演示；参数：格宽 格高 像素宽 像素高 秒数 fps 输出 随机种子
python3 generator/render_video.py 120 36 16 30 8 15 demo.mp4 7

# 只想要一张封面：用主生成器（输出 asciicast / PNG / GIF 二选一）
python3 generator/star_night_braille.py --theme blue --width 120 --height 36 \
    --duration 60 --fps 15 --png preview.png
```

两个脚本任意目录都能跑，脚本内部按自身位置找模块；`render_video.py` 依赖 `ffmpeg`，字体默认写死 Maple Mono NF CN，改字体改脚本第 13 行。

四套主题：`blue`（默认）、`desert`、`mono`、`comet`，在 `star_night_braille.py` 的 `THEMES` 里。

## 几个坑

1. **Ly 的 UI 每格都会用配置里的 `bg` 填底**。如果 `fg` 和 `bg` 颜色接近（比如奶白压在沙色上），文字会“消失”，只剩一条条实心色块。改配色时务必让两者有对比。
2. **`blank_box = true`** 时面板是实心的；想让星空透出来就设 `false`，但每个标签格子仍会填 `bg`，所以只会透出标签之间的区域。
3. **kmscon 的字号同时决定动画格数和 UI 文字大小**，两者无法分开调——想要更细的星空就得接受更小的登录字。
4. **Ly 的 `hide_version_string` 在 1.5.0 已废弃**，左下角显示什么由 `corner_bottom_left` 控制（默认 `version`），置空即可隐藏。

## 许可

MIT。生成器和 Ly 配置都是从自己的桌面环境里抽出来整理的；Ly 本身遵循它自己的许可。
