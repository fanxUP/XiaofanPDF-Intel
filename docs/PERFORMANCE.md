# intel.4：多窗口与速度优化记录

日期：2026-12-26　机器：MacBook Pro（Intel Core i7-1068NG7，macOS 26.7.4，x86_64）
环境：仓库内 CPython 3.12.16 + PySide6 6.8.3；`QT_QPA_PLATFORM=offscreen` 下的同机配对测量。

## 1. 多窗口（SDI）

`editor/documents_ui.py` 从“一个 Shell + 标签条 + QStackedWidget”重写为窗口管理器：

- 每个文档都是一个独立的顶层 `Window`（`QMainWindow`），首页也是独立窗口；不再创建
  `QTabBar`/标签栈。每个窗口有自己的标题、工具栏、缩略图列表和状态栏。
- `Documents.windows` 是所有顶层窗口，`Documents.current()` 是当前窗口；
  `QEvent.WindowActivate` 让 `app.mainWin` 跟随用户点击的窗口（`Documents.eventFilter`）。
- 打开 PDF 默认新开窗口；同一路径已打开则前置已有窗口；从空窗口（如命令行带文件启动）
  打开时复用该空窗口。首页窗口保留在后台。
- 窗口几何：新窗口按当前窗口位置 **28px 级联**，不超出屏幕。工具栏/菜单均按窗口生效。
- `⌘W` 只关当前；`⌘N` 显示首页；`⌘⇧T` 重新打开关闭的窗口；`⌘Q` 逐个检查所有脏窗口。
  关闭最后一个窗口退出应用。`QEvent.Quit` 与菜单“退出”走同一个 `Documents.request_quit()`。
- 每个窗口有“文件 / 窗口 / 帮助”菜单：“窗口”菜单在 `aboutToShow` 时按当前窗口列表重建，
  可切换到任意文档、最小化、缩放、前置全部窗口。
- 会话键升级为 `startup/windows-v2`（每个窗口的 path/page/zoom/y/x + `saveGeometry`
  的十六进制）。仍在写旧的 `startup/tabs` 供回滚；启动时优先读 v2，没有则读 v1 迁移。
  支持“只恢复了首页”的情况（保存其几何但照常走首次欢迎/引导）。
- 拖入、Finder 的 `QEvent.FileOpen`、单实例第二进程全部走新窗口/已有窗口前置；
  非 PDF（图片、Office）从文件选择器或拖入时也先在独立窗口里走原来的转换流程。
- 关闭窗口时仍使用原有的 `Window.ok()` 询问单个脏文档；取消则关闭中止。
  `EditorSession.dispatch`、`recent_files`、`protected_reader`、`scan_edit` 中原来从
  `shell.pages.currentWidget()` 取当前窗口的地方改为 `documents.current()`；
  ProtectedReader 对话框父窗口改成打开它的文档窗口。

回归：新增 `editor/window_check.py`（`app.py --window-test`，offscreen、临时配置）：
首页 + 两个文档窗口同时存在；窗口去重/前置；标题脏标记；独立尺寸；返回首页；`WindowActivate`
跟随；关闭一个不关其余；重开关闭窗口；关首页不关文档；重建首页；窗口菜单；会话 JSON
两窗口/首页/几何字段；`request_quit()` 取消与确认；退出后窗口列表清空。

## 2. 速度优化

### 2.1 启动与按需加载

- `app.py` 里的 `toolbox`、`office_ui`、`review`、`continuous`、`find_pdf`、`ai_library`、
  `scan_edit`、`fontbar`、`inline_ui` 改成 `_LazyModule` / `_LazyValue` 代理，第一次使用才导入。
  `ai_folders.Sync` / `ai_offline.Manager` / `ai_versions.Scheduler` 由 `Documents` 的属性
  第一次访问时创建（不再在启动时为每个窗口创建三个后台服务）。
- `Documents` 不再创建空的 `Shell`；`Documents` 本身只做窗口列表/当前窗口/会话。
- 启动窗口一律 `Window(light=True)`：只建首页 UI。`ensure_editor()` 在第一次真正需要时
  才创建完整编辑器工具栏/缩略图/画布（`load()` 开头调用）。
- 首页可见、`ready` 已经记录之后，`warm_after_start()` 每 25ms 导入一个编辑器模块，
  屏幕不冻结地在空闲时分批做好首次打开准备。
- 大窗口构造/首页的 `ribbon_ui` 仍用原有布局；没有为了“快”删功能、缩略图或校验。

### 2.2 打开 / 翻页 / 缩放

`continuous.Canvas` 新增：

- **渐进渲染**：`showpage()` 默认先 `preview=True`（约 0.55 倍像素的预览），150ms 空闲后
  `refine()` 在原位置换成高清（原有的 1.25×/devicePixelRatio 采样不变）。
  原实现是一次性同步渲染高清。
- **位图 LRU**：每窗口 `CACHE_LIMIT = 64 MiB`，按 `(page 对象 id, 当前逻辑页宽)` 做键；
  `Page` 是 frozen dataclass，编辑产生新 Page 对象自动不会命中旧图。缩放 / 翻回来 /
  再次打开可复用 QPixmap，避免重新 pypdfium 解码。
- **相邻页预取**：`refine()` 后 450ms 空闲时预取上/下各 1 页的当前缩放高清图。
  预取和补高清都在 UI 线程，用 single-shot QTimer 让出事件循环；不是线程池。
- **后台窗口暂停**：`refine()` 时若 `QApplication.activeWindow()` 不是自己且可见，
  先不做高清；`Window.changeEvent` 的 `ActivationChange` → `Canvas.wake()` 立刻补。
  （`scan_edit` 的本地识别也改为后台窗口暂缓，切回来再继续。）
- **缩略图缓存**：`Window._thumb_cache`（160 页上限）避免 refresh/编辑后整列重渲染；
  换文档/追加时缓存按 Page 对象自动失效。
- 避免无效工作：`Canvas.ensure()` 同页同宽已经高清时不重新渲染；缓存命中直接套用。

### 2.3 OCR 快速模式

`office_ui.Convert` 新增 “快速模式：较低分辨率，适合预览” 复选框（默认关闭）。
仅在 OCR 会执行时显示（OCR 入口，或 PDF→Word/Excel 的可编辑模式且自动识别已勾选）。
选项写入 worker 的 `opts['fast']`，`ocr_local.Reader(fast=...)` → `Frame(..., fast=...)`
把取样比例 `k` 乘 0.6，模型、后处理和标准模式都不变。范围里的“当前页”本来就存在；
逐页进度、取消按钮也沿用 `process()` 原有实现。

## 3. 同机实测（offscreen，安全模式空配置）

### 3.1 启动 `boot → ready`

用 `XF_TIMING=1` 的 `startup_health` 计时（`--safe-mode`、空配置、`QT_QPA_PLATFORM=offscreen`），
旧 intel.3 与新版交替跑，每组独立进程。每行是 `ready` 行里的毫秒：

| 第几次 | intel.3 基线 | intel.4 | 变化 |
| --- | ---: | ---: | ---: |
| 1 | 1202 | 1062 | −11.6% |
| 2 | 1217 | 1070 | −12.1% |
| 3 | 1234 | 1100 | −10.9% |

中位数 1217 → 1070 ms（−12.1%）。换一个系统负载更高的时段复测 3 组（2188→1866、
2119→1853、2493→2222）仍是 **−10.9% 到 −14.7%**。绝对值随机器/缓存变化，比例稳定在
约 **−11% 到 −15%**；原始初稿说的 30–50% 没有达到，这里如实记录。

### 3.2 从首页首次打开（2 页、约 12MB 的扫描 PDF 副本）

| 场景 | 旧 intel.3 | 新 intel.4 |
| --- | ---: | ---: |
| 启动后立即点打开（还没预热） | 1468 / 1473 ms | 1671 / 1782 ms |
| 首页停留约 1.2 秒后打开 | 1468 / 1473 ms | **985 / 1004 ms** |

新版本每份文档有自己的一整套窗口/编辑器 UI，所以“立即打开”会多出约 0.2 秒建窗；
首页显示后的后台预热把首次打开降到约 **1.0 秒**，比旧版约快 **33%**。这也是计划里
“首页先显示，再做后台准备”的实际收益。编辑/拖动缩略图等其它窗口功能不变。

### 3.3 缩放 / 翻页 / 缓存（同一份扫描 PDF）

| 操作 | 旧 intel.3 | intel.4 |
| --- | ---: | ---: |
| 点一次放大，调用同步返回 | 63–64 ms | **36–47 ms**（低清预览） |
| 放大后画面变清晰 | 同步已完成 | 约 **250–269 ms**（150ms 空闲 + 高清渲染） |
| 翻到下一页，调用同步返回 | 83–87 ms | **27–56 ms**（低清预览） |
| 翻页后画面变清晰 | 同步已完成 | 约 **241–270 ms** |
| 停留 0.8 秒再翻下一页（预取成功） | — | **31 ms 且已高清** |
| 翻回看过的页（LRU 命中） | 约 11 ms | **2 ms** |

（表中“调用返回”是点下按钮/翻页后 UI 重新响应的时间；原版返回时已高清，新版是
预览先到、空闲后补齐。连续滚轮缩放时每一下都不再被高清渲染卡住，停手后约 0.15 秒
补高清。缓存一次缩放/翻页序列约 6.9 MiB，远低于每窗口 64 MiB 上限。）

### 3.4 OCR 快速模式

同一张扫描合同第 1 页、同机、可搜索 PDF 流程：
标准模式 **25.19 s**（pages=1, lines=49, low=1，输出 325,005 字节）；
快速模式 **22.0 s**（pages=1, lines=50, low=1，输出 324,973 字节），约 −13%。
快速模式是明确的可选项，默认关闭；统计/识别结果基本一致，但细字与复杂表格仍建议用标准
模式核对。OCR 页码范围“当前页”和取消流程仍是原有的。

## 4. 边界（不在这一版里）

- PDF 文件解析、`Source` 构造和首屏布局仍在 Qt 主线程；新版通过**低清预览 + 定时让出**
  改善交互延迟，但没有引入线程池或完全后台解析。
- 高清补渲染/相邻页预取也在 UI 线程（QTimer 分时），不是真正并行渲染；好处是无需
  跨线程访问 pypdfium，不会和 Qt 对象抢状态。
- 没有新增 OCR 结果缓存；同一页重复 OCR 仍需重新识别。
- 这些取舍是为了不在同一版里引入线程安全和撤销/编辑状态的更多不确定性。

## 5. 复现

```sh
# 独立窗口回归（自动设置 offscreen/临时配置）
python/bin/python3 editor/app.py --window-test

# 四组原有自测
python/bin/python3 editor/app.py --self-test
XF_QA_LANGUAGES=1 python/bin/python3 editor/app.py --self-test
XF_QA_REPAIR=1 python/bin/python3 editor/app.py --self-test
XF_QA_PERMISSIONS=1 python/bin/python3 editor/app.py --self-test

# 启动计时（每个进程一份空安全配置）
QT_QPA_PLATFORM=offscreen XF_TIMING=1 XF_TEST_LANG=zh \
  python/bin/python3 editor/app.py --safe-mode
# 看 ~/Library/Application Support/XiaofanPDF-OSS/Diagnostics/1.9.0-x86_64.timing
# 看到 ready 后结束进程；重复多组，旧/新源码交替跑。
```

`--window-test` 全程不触碰用户文档/配置；打开/缩放数据用工作目录里的私人合同副本测量，
未提交到本仓库。
