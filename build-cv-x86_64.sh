#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(uname -m)" = x86_64
xcrun --sdk macosx --show-sdk-path
export MACOSX_DEPLOYMENT_TARGET=15.0
base="$PWD"
src="$base/inputs"
py="$base/python/bin/python3.12"
test -x "$py"
sp="$base/python/lib/python3.12/site-packages"
test ! -d "$sp/cv2"
mkdir -p build
test -d build/opencv-python-4.12.0.88 || tar -xzf "$src/opencv-python-4.12.0.88.tar.gz" -C build
export PYTHONNOUSERSITE=1
test -x build/tools/cmake/data/bin/cmake || "$py" -I -m pip install --no-deps --no-index --target "$base/build/tools" "$src"/cmake-*.whl
cm="$base/build/tools/cmake/data/bin/cmake"
np="$("$py" -I -c 'import numpy;print(numpy.get_include())')"
"$cm" -S build/opencv-python-4.12.0.88/opencv -B build/native \
 -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_OSX_ARCHITECTURES=x86_64 -DCMAKE_BUILD_TYPE=Release \
 "-DCMAKE_C_FLAGS=-ffile-prefix-map=$base=." "-DCMAKE_CXX_FLAGS=-ffile-prefix-map=$base=." \
 -DCMAKE_INSTALL_PREFIX="$base/build/install" -DBUILD_LIST=core,imgproc,imgcodecs,photo,objdetect,python3 \
 -DPYTHON3_EXECUTABLE="$py" -DPYTHON3_INCLUDE_DIR="$base/python/include/python3.12" \
 -DPYTHON3_LIBRARY="$base/python/lib/libpython3.12.dylib" -DPYTHON3_NUMPY_INCLUDE_DIRS="$np" \
 -DPYTHON3_PACKAGES_PATH="$base/build/install/python" -DPYTHON3_LIMITED_API=OFF \
 -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF -DBUILD_EXAMPLES=OFF \
 -DBUILD_opencv_apps=OFF -DBUILD_opencv_videoio=OFF -DBUILD_opencv_highgui=OFF -DWITH_FFMPEG=OFF \
 -DWITH_AVFOUNDATION=OFF -DWITH_GSTREAMER=OFF -DWITH_IPP=OFF -DWITH_OPENCL=OFF -DWITH_ITT=OFF \
 -DWITH_OPENEXR=OFF -DWITH_JASPER=OFF -DWITH_TIFF=OFF -DWITH_WEBP=OFF -DWITH_OPENJPEG=OFF \
 -DWITH_AVIF=OFF -DWITH_QT=OFF -DWITH_TBB=OFF -DWITH_LAPACK=OFF -DBUILD_JPEG=ON -DBUILD_PNG=ON \
 -DBUILD_ZLIB=ON -DBUILD_JAVA=OFF -DWITH_ADE=OFF -DWITH_PROTOBUF=OFF -DWITH_QUIRC=ON
"$py" -I - "$base" <<'PY'
from pathlib import Path
import sys
for f in ('build/native/modules/core/version_string.inc','build/native/version_string.tmp','build/native/opencv_data_config.hpp'):
 p=Path(f)
 if p.exists():p.write_text(p.read_text().replace(sys.argv[1],'.'))
PY
"$cm" --build build/native --target opencv_python3 --parallel 8
p="$(find build/native/lib -name 'cv2*.so' -type f -print -quit)"
test -s "$p"
otool -L "$p"
if otool -L "$p" | tail -n +2 |grep -Ev '^[[:space:]]+(/System/Library/|/usr/lib/)';then exit 1;fi
cp "$p" "$sp/cv2.so"
strip -x "$sp/cv2.so"
if LC_ALL=C grep -aqF "$base" "$sp/cv2.so";then echo "Build directory in extension";exit 2;fi
codesign --force --sign - "$sp/cv2.so"
"$py" -I - <<'PY'
import cv2,numpy as np
assert cv2.__version__=='4.12.0'
for feature in ['QRCodeEncoder_create','QRCodeDetector','inpaint','imencode','warpAffine']:assert hasattr(cv2,feature)
img=np.zeros((32,32,3),np.uint8)
assert cv2.imencode('.png',img)[0]
assert cv2.imencode('.jpg',img)[0]
print(cv2.getBuildInformation())
PY
