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

相对官方 v1.9.0 macOS 源码，应用代码只改了一行（见 `docs/x86_64-changes.patch`）：

```diff
-        log=home/(version+'-arm64'+'.log')
+        log=home/(version+'-x86_64'+'.log')
```

另新增了本次构建用的脚本与依赖清单，未改动应用逻辑。

## 6. 已知边界

- 官方不支持 Intel Mac；本仓库是未获官方背书的社区构建。
- 应用不做数字证书验签；带签名元数据的文件会以只读保护阅读窗口打开。
- AI 助手需要自行配置本地 Ollama 或远程模型服务，本构建不改这部分。
- 真实打印机输出未验证；本地“保存打印版 PDF”路径已验证。
