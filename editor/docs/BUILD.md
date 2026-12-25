# macOS · Apple Silicon · 本地构建 / Local build

1. Extract the companion inputs under inputs/. Verify SHA256SUMS.txt. Use a private clean build directory on arm64 macOS 15 with Apple Command Line Tools and a relocatable CPython 3.12.13 under python/ including headers and pip. Keep the runtime license texts. The interpreter is a build prerequisite.
2. Use python/bin/python3.12 -I -m pip install --only-binary=:all: --no-deps -r requirements-mac.txt with matching arm64 wheels. Use the macOS 14 Accelerate wheel for NumPy 2.2.6. Do not let the OCR package auto-install opencv-python. Verify every dependency against its wheel metadata. Install the OpenCV extension separately via bash build-cv.sh. Inspect the extension with otool -L. Reject IPP, FFmpeg, x264, videoio and external absolute library paths.
3. Copy inputs/migan_pipeline_v2.onnx to editor/. The three OCR recognition files are under editor/ocr_models. To reproduce those, run quantize.py in a scratch folder with the three original recognition models. See editor/LICENSES/models/UPSTREAM.txt.
4. Run python/bin/python3.12 -IB editor/app.py --self-test and repeat with XF_QA_LANGUAGES=1, XF_QA_REPAIR=1, and XF_QA_PERMISSIONS=1 separately. The installed source and application must include all notices. Build with bash bundle.sh on a clean machine. Inspect all dynamic dependencies before distribution. This script uses ad hoc signing only. A release intended for broad distribution requires separate review of signing and notarization.
5. In a writable copy, replace compatible Qt frameworks in Contents/Resources/python/lib/python3.12/site-packages/PySide6/Qt/lib and replace bindings and plugins as required. GEOS is under shapely/.dylibs. Preserve the ABI, install names and architecture. Re-sign changed inner components first and the outer bundle last with your own identity. Do not modify the original installation. Debugging modified LGPL components and reverse engineering for that purpose are permitted.

将配套材料解压至 inputs，核对 SHA-256。使用独立的 arm64 Python 3.12.13，按照锁定版本安装依赖，单独编译不含视频组件的 OpenCV。复制 MI-GAN 权重后先跑自检，再打包。Qt、GEOS 可在独立副本中替换为 ABI 兼容版本，先签内部组件，再签外层应用，允许为调试修改后的 LGPL 组件进行逆向工程。测试签名不等于 Apple 公证。

## 依赖与本地测试 / Inputs and local checks

WHEELS.txt 按安装元数据列出匹配的 PyPI 文件、下载地址和上游 SHA-256，供重建核对。它不代表所有上游文件都曾逐字节比对。INPUTS.tsv 另列已下载的构建材料，按文件名放入 inputs。CMake 和 NumPy 的 wheel 需按清单另取。构建使用的可迁移 Python 归档 SHA-256 为 55bc1a5edbc8ac4da0081f4f5731ed2d1ed10c57cb37a820b2a0dbc7cad742e9。Python 源码包不含该运行时的打包配置。
WHEELS.txt lists PyPI filenames and upstream SHA-256 values matched to installed wheel metadata, not a byte-for-byte attestation. Obtain CMake and NumPy wheels listed in INPUTS.tsv separately. The Python source tarball does not include portable runtime packaging settings. The build uses Python with headers and pip. Exclude headers, pip code and caches from the runtime copy. Retain license files.
Qt source tree notices under LICENSES/Qt may include components omitted from this build. The packaging filter omits QML tools, designer tools, SQL drivers and unused Qt frameworks. In a separate local copy with compatible Qt frameworks, run the following test to check loaded libraries and widget rendering. Replace 6.8.3 with the loaded version if needed.
~~~sh
QT_QPA_PLATFORM=offscreen "Xiaofan PDF Editor.app/Contents/MacOS/XiaofanPDF" --qt-link-test 6.8.3
~~~
