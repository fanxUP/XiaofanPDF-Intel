# Xiaofan PDF Editor · macOS x86_64（Intel，非官方构建）

这是 [小范 PDF 编辑器](https://github.com/heroterryvan/XiaofanPDF) v1.9.0 的 **Intel Mac（x86_64）** 源码与构建版本。
上游官方只发布 Apple 芯片（arm64）的 macOS 包；这个仓库是社区在本机从官方源码编译的 Intel 版，
**不是官方发行版，也不受上游支持**。原始应用代码 © 小范共享，按 AGPL-3.0-only 授权。

## 下载与安装

- 最新安装包：[Releases](https://github.com/fanxUP/XiaofanPDF-Intel/releases/latest)
- 当前 DMG：`Xiaofan-PDF-Editor-1.9.0-macOS-x86_64.dmg`（约 278 MB）
- SHA-256：`c0fb34eed0f06ae09b978cb14e8b0fdc89e4511716a9304874330f1faddf76b1`
  （同 `SHA256SUMS-x86_64.txt`）

安装步骤：

1. 打开 DMG，把 **Xiaofan PDF Editor.app** 拖进“应用程序”。
2. 这是本地 ad-hoc 签名、未经 Apple 公证的包。若 macOS 提示“无法验证开发者”，请先取消，
   再到 **系统设置 → 隐私与安全性 → 安全性** 里对该 App 点“仍要打开”。
   只在信任构建来源时这样做，不要关闭系统安全保护。
3. 要求 macOS 15 或更高（实测环境：Intel Core i7-1068NG7，macOS 26.7.4）。

## 这里有什么

| 路径 | 内容 |
| --- | --- |
| `editor/` | 官方 v1.9.0 macOS 源码（应用源码、OCR 模型、MI-GAN 权重、手册与许可） |
| `build-cv.sh` / `bundle.sh` | 官方 arm64 构建脚本（原样保留） |
| `build-cv-x86_64.sh` / `bundle-x86_64.sh` | 本次 Intel 构建使用的脚本 |
| `requirements-mac.txt` / `requirements-mac-x86_64.txt` | 官方依赖锁定 / 本次实际使用的依赖 |
| `docs/INTEL-X86_64.md` | Intel 版构建步骤与差异说明 |
| `docs/VERIFICATION.md` | 自动化与功能验证记录 |
| `docs/x86_64-changes.patch` | 应用源码的唯一改动（诊断日志后缀 arm64 → x86_64） |

## 与官方 1.9.0 的差异

- Python：CPython 3.12.16 x86_64 standalone（官方为 3.12.13 arm64）。
- `cryptography` 51.0.1 → **48.0.1**、`pypdfium2` 5.16.0 → **5.9.0**：上游锁定版本没有
  macOS x86_64 wheel，改用最后提供 x86_64 wheel 的兼容版本。
- OpenCV 4.12.0.88 用官方构建脚本的 x86_64 变体从源码编译（无 IPP、无 FFmpeg）。
- 其余依赖版本与官方一致；MI-GAN 模型与 OCR 模型来自官方发布包。
- 应用源码仅改了一行诊断日志的架构后缀；完整 diff 见 `docs/x86_64-changes.patch`。

## 验证概况

- `--self-test` 及 `XF_QA_LANGUAGES` / `XF_QA_REPAIR` / `XF_QA_PERMISSIONS` 自测全部通过。
- `--verify-install`、`--qt-link-test 6.8.3`、`--mac-check` 通过；GUI 实际启动、打开、编辑并另存成功。
- 实际验证过 OCR、可搜索 PDF、PDF→Word/Excel/PPT、Word→PDF、压缩、水印/页码、合并拆分、
  批注、图片签名、只读签名文档、本地“打印到 PDF”。
- 使用私人合同副本测试，测试文档与结果未包含在该仓库内。
- 未验证：真实打印机输出、证书验签（App 本身不做）、AI 助手（需配置本地 Ollama 或远程模型服务）。

详见 [`docs/VERIFICATION.md`](docs/VERIFICATION.md)。

## 重新构建

见 [`docs/INTEL-X86_64.md`](docs/INTEL-X86_64.md)。需要 Intel Mac、macOS 15+、Xcode Command Line Tools、
官方 macOS 第三方源码包、x86_64 CPython 3.12 运行时，以及按 `INPUTS.tsv` 准备的输入文件。

## License

原始应用及本仓库包含的源码按 **AGPL-3.0-only** 授权，详见 `editor/LICENSE`、`editor/NOTICE.md`
与 `editor/THIRD_PARTY.md`。本仓库与上游作者无隶属关系；问题请提交到本仓库的 Issues。
