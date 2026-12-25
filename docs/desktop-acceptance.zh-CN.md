# 美股跨资产数据看板 v0.1.0 桌面客户端验收报告

2026-12-24 · [发布页](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/tag/v0.1.0) · [源码 dab490a](https://github.com/imba-zzc/us-cross-asset-market-monitor/commit/dab490ac930c227a8d8c2a658c9e63d2ad715244) · [双平台构建记录](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51600081841)

Windows x64 便携包和 Apple Silicon 安装镜像均由同一份源码构建。下载后的两个文件通过了 SHA-256 校验，摘要与构建日志及发布页的校验文件一致。

## 下载与校验

| 平台 | 安装包 | 字节数 | 校验文件 |
|---|---|---:|---|
| Windows x64 | [便携版 ZIP](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USQuantTerminal-v0.1.0-windows-x64.zip) | 140,225,807 | [SHA256.txt](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256.txt) |
| macOS 15 及以上，Apple Silicon | [安装镜像 DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USQuantTerminal-v0.1.0-macos-arm64.dmg) | 120,122,885 | [SHA256-macos-arm64.txt](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256-macos-arm64.txt) |

- Windows 在 PowerShell 中运行 `Get-FileHash .\USQuantTerminal-v0.1.0-windows-x64.zip -Algorithm SHA256`，与校验文件对照。完整解压后运行 `USQuantTerminal.exe`。客户端未签名，需要 Microsoft Edge WebView2。
- Mac 在下载目录执行 `shasum -a 256 -c SHA256-macos-arm64.txt`。确认显示 `OK` 后按[安装指南](macos.md)操作。应用只有 ad-hoc 签名，未经 Apple 公证，可能受到 Gatekeeper 拦截。

## 验证结果

| 验证环境 | 结果 |
|---|---|
| [Windows 构建](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51600081841/job/159486398913) | 后端测试 491 项通过，1 项跳过。解压后校验默认配置、可执行文件版本及内置版本，启动测试通过 WebView 依赖和 27 项本地检查。 |
| [macOS 构建](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51600081841/job/159486399267) | 后端测试 492 项通过。完成 233 个原生文件检查、32 项无窗口检查与 31 项窗口检查。详见 [Mac 验收报告](macos-acceptance.zh-CN.md)。 |
| [发布检查](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51600081841/job/159489096519) | 校验两个安装包、Mac 验证报告、源码提交及版本标签。 |
| 发布后复核 | Windows ZIP 的 1,149 个条目通过完整性检查，主程序为 x64，公开配置与源码一致。Mac 镜像通过 `hdiutil verify`。 |

## 适用范围

测试使用隔离环境，未接入个人行情账户或持仓。Windows 采用无窗口启动验证。Mac 窗口验证涵盖语言、主题、导出和重启。可在「数据总览」选择「体验期权内存 Demo」，通过 NVDA 详情核对合成报价。

ThetaData 免费期权数据标注 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 由本地模型估算。[只读 MCP](mcp.md) 需单独安装。
