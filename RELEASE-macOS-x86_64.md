# 小范 PDF 编辑器 1.9.0 · macOS x86_64（Intel，非官方构建）

本包由 [heroterryvan/XiaofanPDF](https://github.com/heroterryvan/XiaofanPDF) v1.9.0 的官方 macOS 源码在
Intel Mac（macOS 26.7.4，x86_64）上编译。上游官方只发布 Apple 芯片版，**这个 Intel 版不是官方
发行版，上游不支持它**。

## 安装

1. 打开 DMG，把 “Xiaofan PDF Editor.app” 拖进“应用程序”。
2. 这是本地 ad-hoc 签名、未经 Apple 公证的包。若 macOS 提示“无法验证开发者”，请先取消，
   再到 系统设置 → 隐私与安全性 → 安全性 里对该 App 点“仍要打开”。
   只在信任构建来源时这样做，不要关闭系统安全保护。
3. 要求 macOS 15 或更高。

## intel.4 更新：独立多窗口 + 速度

- **真正的多窗口**：每个 PDF 都是独立顶层窗口，可并排、分别移动/缩放/最小化/全屏，
  首页也是独立窗口；不再有顶部标签条。窗口菜单列出所有文档；打开已开文件会前置已有窗口。
- ⌘W 只关当前窗口，⌘N 显示首页，⌘⇧T 重新打开，⌘Q 逐个询问所有未保存文档；
  会话恢复多窗口的路径、页码、缩放和窗口位置/大小（旧标签会话自动迁移）。
- **速度**：可选模块按需加载，首页先显示再分批预热；首次打开文档的编辑器 UI 延迟创建。
  缩放/翻页先显示低清预览，约 0.15 秒后换高清；位图缓存 64MB/窗口、相邻页预取、
  后台窗口暂停高清重绘、缩略图缓存。OCR 新增“快速模式：较低分辨率，适合预览”。
- 本机配对实测（offscreen，安全模式空配置）：启动 1.217 → 1.070 秒（约 −12%）；
  首页预热后首次打开 1.47 → 0.99 秒（约 −33%）；缩放/翻页的同步阻塞减半左右，
  低清先出后约 0.25 秒补高清。数据是单机样本，完整做法与边界见 `docs/PERFORMANCE.md`。

## 与官方 1.9.0 的差异

- 运行时：CPython 3.12.16 x86_64 standalone（官方用 3.12.13 arm64）。
- `cryptography` 51.0.1 → 48.0.1、`pypdfium2` 5.16.0 → 5.9.0：这两个上游锁定版本没有
  macOS x86_64 wheel，改用提供 x86_64/universal2 wheel 的兼容版本。
- OpenCV 4.12.0.88 用官方 `build-cv.sh` 的 x86_64 变体从源码编译（无 IPP、无 FFmpeg）。
- 其余依赖版本与官方一致；MI-GAN 权重与 OCR 模型来自官方发布包。
- 诊断日志后缀改为 `x86_64`。
- **图片对象编辑**：在“选择”模式点击原 PDF 的图片（如扫描合同里的印章）会出现
  8 个缩放手柄和旋转手柄。可**修改大小（角手柄保持比例；Shift 自由）、任意角度旋转
  （另有左/右转 90° 按钮）、复制/粘贴/剪切、导出 PNG/JPEG/WebP、删除**，全部可撤销。
  用“图片/签名”工具插入并另存的图片重新打开后仍可这样编辑。
  完整 diff 在仓库 `docs/x86_64-changes.patch`。

## 已验证

- `--self-test` 默认、`XF_QA_LANGUAGES=1`、`XF_QA_REPAIR=1`、`XF_QA_PERMISSIONS=1` 全部通过。
- `--window-test` 独立窗口回归（新增）通过：两个文档 + 首页、去重前置、窗口菜单、单独关闭、
  重开、会话字段、取消/确认退出。
- `--verify-install`、`--qt-link-test 6.8.3`、`--mac-check`（cocoa，2 页）通过。
- 实际启动 GUI，打开 3 页合同副本、搜索文字、编辑并另存成功。
- 扫描合同第 3 页的原始印章可选中、拖动、缩放、旋转，另存后重新打开位置/大小/角度保持。
- 复制/粘贴生成独立图片 Mark；导出原始像素 PNG 与 300 DPI 当前外观 PNG 均通过。
- 图片/签名插入后另存，重新打开仍能还原为可编辑 Mark（移动、改宽、删除）。
- OCR、可搜索 PDF、PDF→Word/Excel/PPT、Word→PDF、压缩、水印/页码、合并拆分、批注、
  图片签名、本地打印到 PDF 均已在本机验证。

详细记录见仓库 [`docs/VERIFICATION.md`](https://github.com/fanxUP/XiaofanPDF-Intel/blob/main/docs/VERIFICATION.md)
与 [`docs/INTEL-X86_64.md`](https://github.com/fanxUP/XiaofanPDF-Intel/blob/main/docs/INTEL-X86_64.md)。

## 校验

`Xiaofan-PDF-Editor-1.9.0-macOS-x86_64.dmg` 的 SHA-256 以 GitHub Release 附带的
`SHA256SUMS-x86_64.txt` 为准（本文件也被放进 DMG，所以不能在自身里写自身的哈希）。
