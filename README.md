# Prism Dark for PotPlayer

![PotPlayer](https://img.shields.io/badge/PotPlayer-64--bit-00AEEC?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Windows-2B2F3A?style=flat-square)
![Accent](https://img.shields.io/badge/Accent-%2300AEEC-00AEEC?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-363A46?style=flat-square)

一款为 **PotPlayer** 设计的极简深色天蓝（`#00AEEC`）皮肤，拥有原创 **Prism** 几何棱镜图标、极简底栏以及 5 张互不重复的浮动控制卡片。

![Prism Dark Overview](docs/images/preview-overview.png)

## 特色亮点

- **原创 Prism 视觉标识**：全新绘制的圆角方框 + 双面播放棱镜图标与 4 态顶部品牌按钮，统一深灰蓝（`#181A1F` / `#1C1E24`）底色与 `#00AEEC` 天蓝高亮。
- **极简底栏**：左侧仅保留 `上一集 / 播放 / 下一集`、时间进度与实时下载速率（`MB/s`，播放流媒体 / WebDAV 时自动显示），告别底部堆满小标签。
- **5 张职责分离的浮动卡片**：
  - **画质**：分辨率与「原画」徽章、视频编码、像素着色器、硬件解码状态、HDR 模式、以及**内嵌一键画面比例按钮**（`源` / `16:9` / `4:3` / `2.35`），点击即切、不关闭卡片、不溢出窗口。
  - **倍速**：竖向滑块（`0.5x` ～ `2.0x`，带线性刻度）+ `-` / `1.0` / `+` 微调按钮。
  - **字幕**：紧凑 6 行常用菜单（显隐、选轨、次字幕、样式、同步、打开字幕），避免多轨视频直接展开撑满屏幕。
  - **音量**：竖向天蓝/白色对比滑块 + 顶部实时音量数字。
  - **快捷设置**：循环/播放模式、音频与均衡器（右侧实时显示编码如 `DD+`）、声道输出（实时显示如 `2.0`）、视频渲染与画面、控制面板（`F7`）、参数选项（`F5`）。
- **统一深色右键菜单**：自定义 `CustomPopupMenuDef / Alt` 框架、勾选/单选图标与悬停高亮色，和浮动卡片视觉保持一致。

## 更多预览

| 顶部品牌按钮（4 态放大） | 空闲状态 Logo |
| :---: | :---: |
| ![Prism Brand Button](docs/images/preview-brand.png) | ![Prism Idle Logo](docs/images/preview-idle.png) |

## 安装步骤

1. 从 [Releases](https://github.com/RNYTime/Prism-Dark-PotPlayer/releases/latest)（或仓库根目录的 `Prism_Dark.dsf`）下载 **`Prism_Dark.dsf`**。
2. 将 `Prism_Dark.dsf` 复制到 PotPlayer 安装目录下的 `Skins\` 文件夹（例如 `C:\Program Files\DAUM\PotPlayer\Skins\`）。
3. 打开 PotPlayer，依次点击 **`右键` → `皮肤` → `Prism_Dark.dsf`** 即可启用。

> [!TIP]
> 建议同时在 **`右键` → `皮肤` → `自动隐藏`** 中开启自动隐藏，并在 `F5` → **`基本` → `皮肤`** 中按需调整全屏/窗口显示方式，观影时更加沉浸。

## 鼠标与右键快捷操作

| 控件 | 左键点击 | 右键点击 |
| --- | --- | --- |
| `上一集` (`\|<`) | 上一集 | 后退 5 秒 |
| `下一集` (`>\|`) | 下一集 | 前进 5 秒 |
| `画质` | 打开「画质」卡片 | 打开详细媒体信息 |
| `画面比例` 行 | 循环切换下一比例 | 恢复自动比例 |
| `源` / `16:9` / `4:3` / `2.35` | 一键切换（卡片保持打开） | — |
| `倍速` | 打开「倍速」卡片 | 立即恢复 `1.0x` |
| `字幕` | 打开紧凑「字幕」卡片 | 直接弹出字幕选轨菜单 |
| `音量` | 打开竖向音量卡片 | 静音 / 取消静音 |
| `设置`（齿轮） | 打开「快捷设置」卡片 | 弹出主菜单 |

## 从源码重新构建

仓库内已包含完整的构建脚本，可基于你本地 PotPlayer 的 `Default.dsf` 重新生成 `Prism_Dark.dsf`：

```powershell
pip install -r requirements.txt
python scripts/build_prism_dark.py
```

常用参数：

```powershell
python scripts/build_prism_dark.py `
  --default-dsf "D:\Program Files\PotPlayer\Skins\Default.dsf" `
  --output ".\Prism_Dark.dsf" `
  --preview-dir ".\docs\images"
```

- `--default-dsf`：PotPlayer 原版 `Default.dsf` 路径（省略时自动探测常见安装位置）。
- `--output`：输出的 `.dsf` 文件路径（默认仓库根目录 `Prism_Dark.dsf`）。
- `--preview-dir`：可选，导出预览图（`preview-overview.png`、`preview-brand.png`、`preview-idle.png`）。

## 说明与已知限制（PotPlayer 皮肤引擎机制）

- **悬停无法直接展开浮动卡片**：PotPlayer 的 `CMD_POPUP_WINDOW` 与菜单控件仅响应**点击**打开，不支持纯悬停弹出。
- **进度条悬停预览帧**：预览缩略图框由 PotPlayer 原生绘制，皮肤 XML 无法自定义样式；另外对于部分 `http://` / WebDAV 远程链接，PotPlayer 会原生禁用缩略图取帧，仅显示文字时间提示（本地文件可正常显示）。
- **按钮图片要求**：脚本使用与控件尺寸严格 1:1 的 4 态横排精灵图，以避免 PotPlayer `Alignment='5'` 对宽按钮文字造成裁剪。

---

## English Summary

**Prism Dark** is a minimal dark-slate PotPlayer skin with `#00AEEC` sky-blue accents, an original geometric **Prism** play icon, a distraction-free bottom bar (playback controls, timestamp, and live streaming download rate), and **5 zero-duplication floating popup cards**:

- **Quality** (`画质`): resolution + source badge, video codec, pixel shader, H/W decoding, HDR badge, and **inline 1-click aspect-ratio chips** (`Source` / `16:9` / `4:3` / `2.35`).
- **Speed** (`倍速`): vertical slider (`0.5x`–`2.0x`) with linear tick marks and `-` / `1.0` / `+` buttons.
- **Subtitle** (`字幕`): compact 6-row menu (toggle, track select, secondary subtitle, style, sync, open file).
- **Volume** (`音量`): vertical high-contrast slider with live volume readout.
- **Quick Settings** (`快捷设置`): repeat mode, audio & live codec badge (e.g. `DD+`), channel output (e.g. `2.0`), video renderer, Control Box (`F7`), and Preferences (`F5`).

### Quick Install

1. Download `Prism_Dark.dsf` from [Releases](https://github.com/RNYTime/Prism-Dark-PotPlayer/releases/latest) or the repository root.
2. Copy it into your PotPlayer `Skins\` directory.
3. Right-click inside PotPlayer → **Skins** → **Prism_Dark.dsf**.

### Build from Source

```powershell
pip install -r requirements.txt
python scripts/build_prism_dark.py --default-dsf "C:\Program Files\DAUM\PotPlayer\Skins\Default.dsf"
```

---

## License & Disclaimer

- This repository's custom build script (`scripts/build_prism_dark.py`), original **Prism** icon and custom sprite sheets, XML layout overrides, and documentation are released under the [MIT License](LICENSE).
- To remain compatible with PotPlayer's skin structure, the packaged `Prism_Dark.dsf` includes recolored base UI assets derived from PotPlayer's `Default.dsf` (© Kakao Corp.). This is an unofficial, non-commercial community theme and is not affiliated with or endorsed by Kakao Corp.
