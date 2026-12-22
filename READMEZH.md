# hyprtack

[English](README.md) | **简体中文**

[Hyprland](https://hypr.land) 上的 Snipaste 风格截图工具：冻结屏幕、框选区域，然后复制、保存，
或者**把截图钉在桌面上**，变成一个悬浮窗口。

![框选区域，下方是工具条](docs/toolbar.png)

| 选取窗口或颜色 | 把截图钉在最上层 |
|---|---|
| ![指针下的窗口高亮，旁边是放大镜](docs/hover.png) | ![打开了右键菜单的贴图](docs/pin.png) |

## 功能

- **同时冻结所有显示器。** 可以在一台显示器上触发，到另一台上框选；支持不同缩放、旋转和负坐标布局。
- **自动吸附窗口和状态栏。** 悬停高亮，单击选中，也可以自己拖选区域。
- **放大镜**显示像素坐标和颜色，按 `C` 复制十六进制色值。
- **贴图是真正的窗口。** 可以移动、缩放、旋转、调透明度，Super+拖动也和普通窗口一样。
- **响应快。** 程序常驻后台，双显示器下从按键到画面冻结约 140 毫秒。

程序界面为英文。

## 依赖

- 使用 **Lua 配置**（`hyprland.lua`）的 Hyprland，在 0.57 上开发。不支持旧的 `hyprland.conf` 语法，
  因为贴图定位和隐藏指针依赖 Lua 调度器。
- Python 3、PyGObject、pycairo、GTK 4、gtk4-layer-shell、grim、wl-clipboard、libnotify
- JetBrainsMono Nerd Font，用于显示工具条图标

目前只在 Arch Linux 上测试过：

```sh
sudo pacman -S --needed python-gobject python-cairo gtk4 gtk4-layer-shell grim wl-clipboard libnotify ttf-jetbrains-mono-nerd
```

## 安装

```sh
git clone https://github.com/7yrv0id/hyprtack.git
cd hyprtack
./install.sh
```

改动 `~/.local` 以外的内容前，脚本都会先询问。它会检查依赖（在 Arch 上可以代为安装），把程序装到 `~/.local`，
添加 `~/.config/hypr/hyprtack.lua`，备份 `hyprland.lua` 后加入一行来加载它，最后启动 hyprtack。

- **更新：** `git pull && ./install.sh`，改过的按键会保留。
- **卸载：** `./install.sh --uninstall`

<details>
<summary>手动安装或系统级安装</summary>

执行 `make install`，或 `sudo make install PREFIX=/usr/local`。然后把
[`examples/hyprland.lua`](examples/hyprland.lua) 的内容加入 `~/.config/hypr/hyprland.lua`，再重新登录。
卸载时用相同的 `PREFIX` 执行 `make uninstall`。

</details>

## 使用

| 按键 | 模式 | 效果 |
|---|---|---|
| `Super+Shift+S` | full | 冻结、框选、调整，然后选择 Pin（贴图）/ Save（保存）/ Copy（复制） |
| `Print` | quick | 冻结、框选，松开鼠标即复制**并**保存，不再弹出界面 |

截图保存在 `~/Pictures/Screenshots/YYYYmmdd-HHMMSS.png`。

### 修改快捷键

按键写在 `~/.config/hypr/hyprtack.lua` 最上面。改掉引号里的内容并保存，Hyprland 会立即生效。

```lua
local key_full  = "SUPER + SHIFT + S"
local key_quick = "Print"
```

### 框选时

| 操作 | 效果 |
|---|---|
| 单击 / 拖动 | 选中高亮的窗口 / 框选区域 |
| 拖动控制点 / 选区内部 | 调整大小 / 移动选区 |
| 方向键、`Shift`+方向键 | 移动 / 调整 1 像素 |
| `Enter`、`Ctrl+C`、双击 | 复制 |
| `Ctrl+S` | 保存 |
| `C` | 复制指针处的颜色 |
| 右键 | 清除选区；没有选区时退出 |
| `Esc` | 退出 |

### 贴图上

| 操作 | 效果 |
|---|---|
| 拖动 | 移动，可以跨显示器 |
| 滚轮 / `Ctrl`+滚轮 | 以指针为中心缩放 / 调整透明度 |
| `R` / `1` | 旋转 90° / 恢复原始大小 |
| `Ctrl+C` / `Ctrl+S` | 复制 / 保存 |
| 右键 | 菜单 |
| 双击、`Esc` | 关闭 |

hyprtack 进程退出后，贴图也会消失。

### 命令与设置

以下命令都可以绑定到按键：

```sh
hyprtack full         # 框选，然后贴图 / 保存 / 复制
hyprtack quick        # 框选，松开鼠标即复制并保存
hyprtack close-pins   # 关闭所有贴图
hyprtack quit         # 停止后台进程
```

环境变量（启动时读取）：

- `HYPRTACK_DIR`：截图保存目录
- `HYPRTACK_DEBUG=1`：在 stderr 输出截图耗时

## 开发

`bin/hyprtack` 可以直接在源码目录中运行。`make test` 运行单元测试，不需要图形环境。

几个不太直观的设计：

- 启用 `cursor.no_hardware_cursors` 时，Hyprland 会把指针画进截取的画面。hyprtack 会短暂移开指针，
  重新截取那一小块并补回去。
- 启动脚本会预加载 gtk4-layer-shell，它必须先于 libwayland 加载。子进程不会继承它，否则 grim 会明显变慢。
- 贴图通过 Hyprland IPC 定位，就位之前保持透明。

计划中：标注功能（矩形、箭头、画笔、文字、马赛克）。

## 许可证

[MIT](LICENSE) © 7yrv0id。灵感来自 [Snipaste](https://www.snipaste.com)，与其无关联。
