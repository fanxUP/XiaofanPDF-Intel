# Xiaofan PDF Editor 1.9.0 · macOS 15+ · Apple Silicon

**普通用户只需下载一个 DMG。仅适用于 Apple 芯片。Download just the DMG for Apple silicon.**

## 中文
适用于 Apple 芯片的 Mac，不支持 Intel Mac。将 DMG 中的应用拖到“应用程序”，退出旧版后再替换。更新前请备份文件和用户数据。当前测试包未经 Apple 公证。若系统拦截，不要关闭系统安全保护。

- 新首页与功能区支持拖入文件，F1 可进入新版向导。
- 可见和隐藏数字签名的样本均可只读打开。若设置了打开密码，仍需输入。保存原件副本不改写内容。显示印章不表示已验证证书。
- 支持本地 OCR、可搜索 PDF、扫描表格及 Word、Excel、PowerPoint 双向转换。复杂版式请复核。Office 文件转 PDF 可使用内置引擎或选装的 LibreOffice。
- 擦除使用本机 CPU 和 MI-GAN，支持画笔、缩放及撤销。AI 修复仅估算被遮挡的内容，不能用于安全脱敏。在线 AI 需单独配置。
- 使用“终端”运行下文的命令，对照随附校验表。应用源码按 AGPL-3.0-only 发布，第三方组件适用各自条款。

## English
For Apple silicon on macOS 15 or later. Intel Macs are unsupported. Back up your files and app data. Quit the editor, open the DMG and drag the app to Applications. This test build has not been notarized by Apple. Keep system security protections enabled.

- Drop files onto the redesigned home screen or use the ribbon. Press F1 for guided practice.
- Tested PDFs with visible and invisible digital signatures open read-only. Opening passwords still apply. Saving an original copy preserves the file byte for byte. Displaying a signature does not validate a certificate.
- Offline OCR, searchable PDFs, scanned tables and conversions between PDF and Word, Excel or PowerPoint. Check complex layouts. For Office to PDF, use the built-in engine or optional LibreOffice.
- Local CPU image repair with MI-GAN includes a brush, zoom and undo. Reconstructed details are estimates. Do not use image repair for secure redaction. Online AI requires separate configuration.
- Compare the Terminal output below with the supplied checksums. Application code is licensed under AGPL-3.0-only. Third-party components retain their own terms.

~~~sh
shasum -a 256 Xiaofan-PDF-Editor-1.9.0-macOS-arm64.dmg
~~~

反馈 / Feedback · xf@fanjunjie.cn

应用源码 / Application source · XiaofanPDF-1.9.0-macOS-source.zip

第三方源码与权重 / Third-party source and weights · XiaofanPDF-1.9.0-macOS-third-party-source.zip

校验清单 / Checksums · SHA256SUMS-macOS.txt
