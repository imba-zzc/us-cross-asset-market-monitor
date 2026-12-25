# 美股跨资产数据看板 v0.1.0 · macOS 验收报告

[下载 DMG](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/USCrossAssetMarketMonitor-v0.1.0-macos-arm64.dmg) · [SHA-256](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/SHA256-macos-arm64.txt) · [验证报告 JSON](https://github.com/imba-zzc/us-cross-asset-market-monitor/releases/download/v0.1.0/verification-macos-arm64.json) · [构建记录](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51733362028/job/159927289621)

**运行要求**　Apple Silicon，macOS 15 或更高版本。安装包使用 ad-hoc 签名，未经 Developer ID 签名或 Apple 公证。若 Gatekeeper 阻止启动，请保留系统安全设置。

## 构建与安装

| 项目 | 结果 |
|---|---|
| 版本与源码 | v0.1.0 · [15f32a7](https://github.com/imba-zzc/us-cross-asset-market-monitor/commit/15f32a7aabbeba0e60ead11e93ddf5137cd3eb15) · 工作树干净 |
| 验证环境 | macOS 15.8.3，arm64 |
| 镜像 | `USCrossAssetMarketMonitor-v0.1.0-macos-arm64.dmg`，120,115,028 字节 |
| SHA-256 | `4f3db2f6c1fb4df720b69e3798805e03aedb8fd3498ab3ac6945ab107c757960` |
| 文件与签名 | 检查 233 个原生文件，校验应用架构、依赖、版本及签名完整性。 |
| 安装副本 | 只读挂载 DMG，复制应用并卸载镜像。在复制件上完成启动、运行和退出验证。 |

## 应用检查

- **无窗口检查 32 项通过。** 覆盖本地 API、七个页面、静态资源、演示行情与退出清理。
- **窗口检查 31 项通过。** 通过 LaunchServices 启动应用，验证 WKWebView、语言与主题切换、搜索、自选组、NVDA 演示报价明细和文件导出。
- **重启检查通过。** 验证重复启动、端口变化、数据与设置持久化、MCP 实例发现，以及演示刷新期间退出。

测试使用隔离目录与演示输入，未连接真实行情账户。未验证 Intel Mac、所有系统小版本或 Apple 公证流程。JSON 的 `ok` 字段表示上述构建和运行检查通过。

## 下载后复核

将镜像和校验文件放在同一目录，在该目录运行以下命令。

```sh
shasum -a 256 -c SHA256-macos-arm64.txt
hdiutil verify USCrossAssetMarketMonitor-v0.1.0-macos-arm64.dmg
```

[安装与备份](macos.md) · [构建与测试](macos.md#build-and-verify) · [双平台验收报告](desktop-acceptance.zh-CN.md)
