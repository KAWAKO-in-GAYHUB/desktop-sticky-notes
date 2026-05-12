# 桌面便签

一个轻量取向的 Python 桌面便签工具。便签窗口会置顶显示，支持 Markdown 富文本编辑、右键菜单、全局新建快捷键和可持久化的默认设置。

## 功能

- 便签默认置顶，可拖动、可自由调整窗口大小。
- 双击便签会提示确认，确认后关闭当前便签。
- 便签内容使用 Qt 原生 Markdown/富文本能力编辑和保存。
- 已支持的实时 Markdown 输入规则：
  - `# ` 到 `###### ` 标题
  - `- `、`* `、`+ ` 无序列表
  - `1. ` 有序列表
  - `**加粗**`、`*斜体*`、`` `行内代码` ``
- 右键菜单支持：
  - 保存当前便签为 `.md` 文件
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

## 安装与运行

本项目测试环境使用：

```bash
/Users/kawako/opt/anaconda3/envs/note/bin/python --version
```

安装依赖：

```bash
/Users/kawako/opt/anaconda3/envs/note/bin/python -m pip install -r requirements.txt
```

如果默认源下载较慢，可以使用清华源：

```bash
/Users/kawako/opt/anaconda3/envs/note/bin/python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

运行：

```bash
/Users/kawako/opt/anaconda3/envs/note/bin/python -m desktop_sticky_notes
```

也可以运行：

```bash
/Users/kawako/opt/anaconda3/envs/note/bin/python main.py
```

## macOS 全局快捷键权限

macOS 下会优先使用系统原生的 `RegisterEventHotKey` 注册全局快捷键，通常不需要辅助功能权限。若原生注册失败，会回退到 `pynput`。

如果按 `F2` 没有新建便签，请先确认当前键盘是否需要按 `Fn + F2` 才会发送真正的 F2。若仍无效，并且终端里出现权限提示，请到：

系统设置 -> 隐私与安全性 -> 辅助功能

为当前终端、IDE 或打包后的应用授予辅助功能权限，然后重新启动程序。也可以在全局设置里改成带修饰键的快捷键，例如 `Meta+Shift+N`。

## 低占用设计

第一版保留 PySide6 以保证桌面体验，但避免引入高占用组件：

- 不使用 Electron、WebView 或前端运行时。
- 不使用数据库、系统托盘、多进程架构或后台轮询。
- 不自动保存草稿，也不在正常退出后恢复未保存便签。
- 全局快捷键只保留一个监听器；修改快捷键时重建该监听器。
- 设置窗口、颜色选择器和透明度输入框只在需要时创建。
- 虽然依赖声明使用 `PySide6` 元包，程序运行时只导入 `QtCore`、`QtGui` 和 `QtWidgets` 等实际需要的模块。

空闲状态下 CPU 占用目标是接近 0%。内存占用会包含 PySide6 的基础开销。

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
