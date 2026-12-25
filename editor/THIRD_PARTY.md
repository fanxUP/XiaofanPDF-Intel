# macOS 组件与许可 / Components and licenses
Qt 6.8.3, PySide6 Essentials and Shiboken6 use the LGPL-3.0-only option. Keep the frameworks replaceable. See LICENSES/LGPL-3.0-only.txt and LICENSES/GPL-3.0-only.txt.
PyMuPDF 1.26.7 and MuPDF 1.26.12 use AGPLv3. Shapely uses GEOS 3.14.1 (LGPL). PDFium 8216 uses the pypdfium2 5.16.0 toolchained build, commit 5f9b5daac01fad24c0d6604d120922ce10a7b910. Its build licenses are in pypdfium2-5.16.0.dist-info/licenses.
CPython 3.12.13 and dependencies include license texts in Contents/Resources/python/lib/python3.12 and the site-packages distribution directories. Additional notices are under LICENSES.
MI-GAN weights use MIT (https://github.com/Picsart-AI-Research/MI-GAN/blob/main/LICENSE-WEIGHTS). RapidOCR/PaddleOCR models use Apache 2.0. See LICENSES/models for sources and changes. ko, ru and multi are quantized. The wheel also contains the original PP-OCRv4 recognition model.
程序包内 Python 依赖的许可见相应 dist-info 目录和 LICENSES。替换动态库的步骤见 docs/BUILD.md。

- cffi==2.1.1
- charset-normalizer==3.5.3
- coloredlogs==15.0.1
- cryptography==51.0.1
- et_xmlfile==2.0.0
- filelock==4.7.0
- flatbuffers==26.12.11
- humanfriendly==10.1
- Jinja2==3.1.6
- lxml==6.2.1
- MarkupSafe==3.0.4
- mpmath==1.3.0
- numpy==2.2.6
- onnxruntime==1.23.2
- openpyxl==3.1.5
- packaging==26.4
- pillow==13.0.0
- protobuf==7.37.1
- pyclipper==1.4.0
- pycparser==3.12
- PyMuPDF==1.26.7
- pypdf==7.4.2
- pypdfium2==5.16.0
- PySide6_Essentials==6.8.3
- python-docx==1.2.0
- python-pptx==1.0.2
- PyYAML==6.0.5
- rapidocr-onnxruntime==1.4.4
- reportlab==5.2.0
- setuptools==80.10.2
- shapely==2.2.0
- shiboken6==6.8.3
- six==1.17.0
- sympy==1.14.0
- tqdm==4.70.2
- typing_extensions==4.16.0
- xlsxwriter==3.3.7

## OpenCV 4.12.0 (Apache-2.0)
Custom arm64 build from opencv-python 4.12.0.88 source. See build-cv.sh and LICENSES/opencv. Video I/O, FFmpeg and Intel IPP disabled. This software is based in part on the work of the Independent JPEG Group.
本版使用自行编译的 OpenCV，禁用视频输入输出、FFmpeg 和 IPP。许可和致谢见 LICENSES/opencv。

523b703e0649c981f9d2d1371c69cb0af6efac5520a9a6ec7bc32f9cc756ad18  ko.onnx

187569b7d600fb70fc04e95be646419e3bf3cc3c70a52dcb95d87e16764dbd44  multi.onnx

7ead3a9e65fca1924cb4614129ae328f7375702af11d8cb785c30c9426a3ab73  ru.onnx
