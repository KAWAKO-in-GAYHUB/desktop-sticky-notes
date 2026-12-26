# 桌面便签

一个轻量取向的 Python 桌面便签工具。便签窗口会置顶显示，支持纯文本编辑、右键菜单、全局新建快捷键和可持久化的默认设置。内容按原样输入和显示，保存为 UTF-8 编码的 `.txt` 文件。

## 下载安装

- [下载 macOS 安装包（v0.1.0，Apple Silicon / M 系列芯片）](https://github.com/KAWAKO-in-GAYHUB/desktop-sticky-notes/releases/download/v0.1.0/DesktopStickyNotes-0.1.0.dmg)
- [下载 Windows 可执行文件（v0.1.1，64 位）](https://github.com/KAWAKO-in-GAYHUB/desktop-sticky-notes/releases/download/v0.1.1/DesktopStickyNotes-0.1.1.exe)
- [查看发布版本](https://github.com/KAWAKO-in-GAYHUB/desktop-sticky-notes/releases/latest)

- **macOS**：打开 DMG，将 `DesktopStickyNotes.app` 拖入 `Applications` 后启动。更新时先退出旧版，再替换应用。应用使用本地 ad-hoc 签名，未经 Apple Developer ID 公证；若首次打开被系统拦截，请在确认下载来源可信后，到“系统设置 -> 隐私与安全性”中允许运行。
- **Windows**：直接双击 `DesktopStickyNotes-0.1.1.exe` 即可运行，程序会在任务栏右下角系统托盘中显示图标（支持右键菜单新建便签、全局设置与退出程序）。

其他平台请从源码运行或自行打包。

## 功能

- 便签默认置顶，可拖动、可自由调整窗口大小。
- 双击便签会提示确认，确认后关闭当前便签。
- 便签内容使用基础纯文本编辑和保存。
- 右键菜单支持：
  - 保存当前便签为 `.txt` 文件
  - 修改当前便签颜色
  - 修改当前便签透明度
  - 新建便签
  - 全局设置
  - 退出便签程序
- 全局设置支持：
  - 默认保存位置
  - 默认便签颜色
  - 默认便签大小
  - 默认透明度
  - 默认新建便签快捷键，初始值为 `F2`
  - 恢复初始化设置
- 退出程序前会提醒所有现有便签将消失，并要求确认。

## 源码运行

建议先创建并激活虚拟环境：

```bash
python -m venv .venv
source .venv/bin/activate
```

安装依赖：

```bash
python -m pip install -r requirements.txt
```

如果默认源下载较慢，可以使用清华源：

```bash
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

运行：

```bash
python -m desktop_sticky_notes
```

也可以运行：

```bash
python main.py
```

## macOS 打包为 DMG

打包使用固定的 conda 环境：

```bash
/Users/kawako/opt/anaconda3/envs/note/bin/python -m pip install -r requirements-build.txt
/Users/kawako/opt/anaconda3/envs/note/bin/python scripts/build_macos_dmg.py
```

构建完成后会生成：

```text
dist/DesktopStickyNotes.app
dist/DesktopStickyNotes-0.1.1.dmg
```

`img.png` 会被转换为 macOS `.icns` 图标，并同时用于 Python 直接运行、`.app` 和 DMG 内的应用图标。DMG 默认只做本地 ad-hoc 签名，不做 Apple Developer ID 公证；在其他 Mac 首次打开时，可能需要在系统安全设置里允许运行。

## macOS 全局快捷键权限

macOS 下会优先使用系统原生的 `RegisterEventHotKey` 注册全局快捷键，通常不需要辅助功能权限。若原生注册失败，会回退到 `pynput`。

如果按 `F2` 没有新建便签，请先确认当前键盘是否需要按 `Fn + F2` 才会发送真正的 F2。若仍无效，并且终端里出现权限提示，请到：

系统设置 -> 隐私与安全性 -> 辅助功能

为当前终端、IDE 或打包后的应用授予辅助功能权限，然后重新启动程序。也可以在全局设置里改成带修饰键的快捷键，例如 `Meta+Shift+N`。

## 使用说明

- 启动后会自动创建一个便签。
- 按 `F2` 可新建便签。
- 右键点击便签可打开功能菜单。
- 双击便签可关闭当前便签，关闭前会二次确认。
- 如果所有便签都被关闭，程序仍会在后台保留全局快捷键监听；可以按 `F2` 重新创建便签，或通过 macOS 的退出命令结束程序。
- 退出程序不会自动恢复未保存便签，请先通过右键菜单保存重要内容。

## 配置文件

配置会保存到用户配置目录下的 `settings.json`。主要字段包括：

- `save_dir`
- `note_color`
- `note_size`
- `opacity`
- `new_note_hotkey`

在 macOS 上默认位置为：

```text
~/Library/Application Support/DesktopStickyNotes/settings.json
```

## License

MIT
