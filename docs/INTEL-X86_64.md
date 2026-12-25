# Intel Mac（x86_64）构建说明

上游官方只为 macOS 发布 arm64 包（要求 Apple 芯片）。本说明记录在 Intel Mac 上从 v1.9.0
官方源码构建 x86_64 版本的步骤和与官方构建的差异。实测环境：macOS 26.7.4，Intel Core i7-1068NG7。

## 1. 源码与输入材料

本仓库就是官方 `XiaofanPDF-1.9.0-macOS-source.zip` 的快照（含 `editor/`、`Info.plist`、
`launcher.c`、`requirements-mac.txt`、官方 arm64 脚本），已合入本文的 x86_64 改动。

另需从上游 v1.9.0 发布页取得：

- `XiaofanPDF-1.9.0-macOS-third-party-source.zip`，用于取出：
  - `inputs/migan_pipeline_v2.onnx` → 复制到 `editor/`
  - `inputs/opencv-python-4.12.0.88.tar.gz` → 放到本仓库 `inputs/`
- 按 `INPUTS.tsv` 从 PyPI 取得 `cmake-3.31.6-py3-none-macosx_10_10_universal2.whl` → `inputs/`
  （对应 SHA-256 见 `INPUTS.tsv`）。
- x86_64 CPython 3.12 运行时，本次使用 python-build-standalone
  `cpython-3.12.16+20261215-x86_64-apple-darwin-install_only.tar.gz`，解压后得到本仓库顶层的
  `python/bin/python3.12`（带头文件和 pip 的 install_only 版本）。

把 Python 解压到仓库根目录的 `python/`，然后安装依赖（不要安装在系统 Python）：

```sh
python/bin/python3.12 -I -m pip install --only-binary=:all: --no-deps \
  -r requirements-mac-x86_64.txt
```

与官方 `requirements-mac.txt` 的两处差异：

- `cryptography==51.0.1` → `==48.0.1`（51.0.1 无 macOS x86_64 wheel）
- `pypdfium2==5.16.0` → `==5.9.0`（5.16.0 无 macOS x86_64 wheel）

其余版本与官方一致：onnxruntime 1.23.2、PySide6_Essentials 6.8.3、PyMuPDF 1.26.7、
numpy 2.2.6 等。PyPI 上这些都是 x86_64 / universal2 wheel。

## 2. 编译 OpenCV 扩展

把 `opencv-python-4.12.0.88.tar.gz` 放进 `inputs/` 后运行：

```sh
bash build-cv-x86_64.sh
```

它和官方 `build-cv.sh` 的差异只有：

- `-DCMAKE_OSX_ARCHITECTURES=x86_64`（官方是 arm64）
- 并行度 `--parallel 8`（可选）

仍然关闭 IPP、FFmpeg、videoio、highgui 等，只构建
core/imgproc/imgcodecs/photo/objdetect/python3。脚本会自检导入并输出 `cv2.so` 到
`python/lib/python3.12/site-packages/cv2.so`。

## 3. 自测

```sh
python/bin/python3.12 -IB editor/app.py --self-test
XF_QA_LANGUAGES=1  python/bin/python3.12 -IB editor/app.py --self-test
XF_QA_REPAIR=1     python/bin/python3.12 -IB editor/app.py --self-test
XF_QA_PERMISSIONS=1 python/bin/python3.12 -IB editor/app.py --self-test
```

打包前还可以运行：

```sh
QT_QPA_PLATFORM=offscreen python/bin/python3.12 -IB editor/app.py --verify-install
python/bin/python3.12 -IB editor/app.py --mac-check
QT_QPA_PLATFORM=offscreen python/bin/python3.12 -IB editor/app.py --qt-link-test 6.8.3
```

## 4. 打包

```sh
bash bundle-x86_64.sh
```

脚本用 `launcher.c` 生成 x86_64 主程序、把 `python/` 与 `editor/` 复制进 App、生成图标、
ad-hoc 签名，再运行 verify-install / mac-check / qt-link-test，最后生成
`Xiaofan-PDF-Editor-1.9.0-macOS-x86_64.dmg`。`hdiutil create` 在受限沙箱里可能失败，
需要常规终端权限。

## 5. 源码改动

相对官方 v1.9.0 macOS 源码，全部改动（含新增的 Intel 版功能）见
`docs/x86_64-changes.patch`，主要有：

```diff
-        log=home/(version+'-arm64'+'.log')
+        log=home/(version+'-x86_64'+'.log')
```

1. **原 PDF 图片对象编辑**（新增 `editor/image_objects.py`；`editor/engine.py` 的
   `Page.objects` 字段、`export()` 与 `render()`；`editor/app.py` 的 `Paper` 选择逻辑）。
   在“选择”模式下可点选页面中已有的图片对象（扫描件里的印章、logo 等），
   拖动移动、拖 8 个手柄缩放、拖旋转手柄任意角度旋转，也可以用工具条删除。
   它把完整仿射变换写回原页面内容流里的图像 `cm` 矩阵，不重采样、不重排页面；
   支持带旋转的 CTM，只处理直接绘制在页面上且面积小于整页 90% 的图片（整页扫描底图跳过）。
2. **插入的图片/签名可保留为可编辑对象**（`editor/review_pdf.py`）。
   `picture` / `pen` 两种 Mark 另存时写入 `/XFReview` Stamp 批注（图片值做 base64），
   重新打开时由 `restore_reviews()` 还原，因此在“选择”模式下仍可移动/缩放/旋转/删除。
   （PDF 原生批注、文字等其它类型的处理与官方一致。）
3. **图片编辑交互**（`editor/app.py`）：选中图片后的工具条（尺寸…、左转/右转 90°、
   复制、粘贴、导出图片…、删除）、8 个缩放手柄与旋转手柄、尺寸/角度对话框、
   复制/粘贴的剪贴板 MIME 数据，以及导出 PNG/JPEG/WebP（原始像素或按 DPI 的当前外观）。
   `editor/engine.py` 的 `Mark.box()` 现在支持任意角度；`review_pdf.py` 的 angle
   校验放宽为 0–359。`editor/pdfops.py` 在裁剪后清空图片对象选择状态。

另新增了本次构建用的脚本与依赖清单。旋转页面或裁剪后，原图对象的选择状态会被清空
（重新打开文件即可重新识别）。

## 6. 已知边界

- 官方不支持 Intel Mac；本仓库是未获官方背书的社区构建。
- 应用不做数字证书验签；带签名元数据的文件会以只读保护阅读窗口打开。
- AI 助手需要自行配置本地 Ollama 或远程模型服务，本构建不改这部分。
- 真实打印机输出未验证；本地“保存打印版 PDF”路径已验证。

## 7. intel.4：独立文档窗口与速度优化

- `editor/documents_ui.py` 去掉 `Shell`/标签条/`QStackedWidget`，改为顶层窗口管理器；
  每个文档与首页都是独立的 `Window`；现有 `Window` 的编辑状态本来就是 per-window，
  页面/撤销栈/图片编辑/OCR 不需要重写。
- `editor/app.py`：`WindowActivate` 同步 `app.mainWin`；文件/窗口/帮助菜单；`⌘W/⌘N/⌘⇧T/⌘Q`；
  文件选择、拖入、Finder `FileOpen`、单实例转交统一走新窗口或前置已有窗口；
  会话读取/保存移到 `documents_ui.py`（`startup/windows-v2` + geometry，保留 v1 迁移）。
  新增 `--window-test`/`editor/window_check.py`。
- `editor/continuous.py`：低清预览 → 高清补渲染；每窗口 64 MiB 位图 LRU；
  相邻页预取；后台窗口暂缓高清；激活时 `wake()`；缩略图缓存（`app.py`）。
- 启动懒加载：`app.py` 用 `_LazyModule`/`_LazyValue` 代理，首次使用才加载 Toolbox/Office/Review/
  AI 面板等；可选 AI 同步/离线/备份服务由 `Documents` 属性第一次访问时才建；
  `Window(light=True)` 只建首页，编辑器 UI 延迟；首页显示后 `warm_after_start()` 分批预热。
- OCR：`editor/office_ui.py` 增加“快速模式”复选框，`office_worker.py` 把 `fast` 传入
  `ocr_local.Reader`，后者在 `Frame` 中把取样比例 `k` 乘 0.6；标准模式保持不变。
- 相关交叉引用：`recent_files.py`、`protected_reader.py`、`scan_edit.py`、`single_instance.py`
  改用 `documents.current()` 或明确传入窗口，不再通过 `shell.pages.currentWidget()`。
- 源码改动全量见 `docs/x86_64-changes.patch`。实测数据、做法与边界见 `docs/PERFORMANCE.md`。
