# 本地只读 MCP 验收记录

## 1. 实现与最快演示

US Cross-Asset Market Monitor v0.1.0 提供 10 个本地只读 MCP 工具。验收覆盖 FastAPI 接口、独立安装和两个 stdio 入口。

在项目根目录使用已安装测试依赖的 Python 3.13 运行 `python mcp_server/smoke.py`。脚本会自动建立临时回环服务、复核三条演示、关闭服务和子进程。新环境按[安装与离线验证](mcp.md#offline-verification)准备。使用 Codex 时，按[接入说明](mcp.md)安装后端和独立适配器，第一问可以用“仅使用 Demo 复核 NVDA 在 2025-04-01 的 25Δ 看跌偏度，列出两翼原始报价和本地 IV，再计算严格模式的 put_spread”。

## 2. 接口与工具覆盖

- [适配器](../mcp_server/src/quant_terminal_mcp/)通过官方 SDK 注册工具。`inputs.py` 负责严格输入和回测分支，`client.py`、`discovery.py` 和 `errors.py` 管理访问范围、来源冲突和错误脱敏，领域模块与 `schemas.py` 负责按字段组装结果。
- [桌面入口](../desktop_app.py)与[健康接口](../backend/app/api/health.py)核对实例。[策略路由](../backend/app/api/ticker.py)补充实际来源。[分析服务](../backend/app/services/analytics_service.py)区分评估日与期权截止日，增加 CDS 有效实体计数。研究请求避开日历和修复状态。[持仓引擎](../backend/app/analytics/positioning_engine.py)提供已有 CTA 分位窗口的有限样本数。定价、评分、收益及交易日方法不变。
- [自动化测试](../mcp_server/tests/)覆盖输入边界、记录请求的 HTTP transport、真实路由和隔离数据库、真实子进程。下列每项均有正常、缺失、错误及真实 stdio 调用。路径相对 `/api`，每次调用先探测 `GET /health`。

| 工具 | 映射 | 实测重点 | 结果 |
|---|---|---|---|
| `get_data_health` | GET `/analytics/data-health` | 空库、指定代码、真实缓存与全局 Mock 分离、内部字段过滤 | 通过 |
| `screen_options` | GET `/dashboard` | 负值和零、缺值、并列排序、限量、60 标的响应 | 通过 |
| `get_ticker_analysis` | GET `/ticker/{symbol}` | 指定日 Demo 与直接 API 的两翼逐项一致、缺证据、失效尾部概率 | 通过 |
| `compare_tickers` | GET `/analytics/compare` | 去重、不同日、缺代码、百分数和波动率点 | 通过 |
| `get_cross_asset_divergence` | GET `/analytics/cross-asset` | 拒绝 ORCL 误回退、股票与指数映射、精确配对 | 通过 |
| `get_macro_regime` | GET `/analytics/tri-pillar` | 周一、耶稣受难日后评估、过期与缺支柱、未来数据隔离 | 通过 |
| `run_signal_backtest` | GET `/analytics/backtest/custom` 和 `/analytics/backtest` | 双分支、下一交易日入场、缺价、零收益、未平仓、资不抵债 | 通过 |
| `get_index_valuation` | GET `/valuation/dashboard` | 指数匹配、六项统计、PIT 和重述分离 | 通过 |
| `get_positioning` | GET `/positioning/dashboard` | CTA 与两种 CFTC 模式、统计单位、同周缺 NQ | 通过 |
| `evaluate_option_strategy` | POST `/ticker/{symbol}/strategy/evaluate` | 六模板严格报价、网格边界、无共同执行价、缺 carry、404 和 422 | 通过 |

## 3. 实测证据

[v0.1.0 自动化检查](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51596612290)分别在 Ubuntu 和 Windows 上运行 MCP 测试。独立环境使用 Python 3.13，依赖安装步骤见[贡献指南](../CONTRIBUTING.md#upgrade-dependencies)。

在项目根目录执行以下命令，检查输入校验、接口映射和两个 stdio 入口。

~~~sh
python -m pytest -q mcp_server/tests
python mcp_server/smoke.py
~~~

**A · DEMO DATA，NVDA，2025-04-01**。下表来自内存合成快照。行权价和报价单位为美元，IV 为本地 BSM 小数。保留后端研究中点的原有精度。

| 方向 | 行权价 | Bid | Ask | Mid | IV | Delta |
|---|---:|---:|---:|---:|---:|---:|
| Put | 170 | 4.92 | 5.17 | 5.04 | 0.449909 | −0.319786 |
| Put | 165 | 3.54 | 3.73 | 3.63 | 0.462819 | −0.245834 |
| Call | 195 | 2.51 | 2.63 | 2.57 | 0.391790 | 0.235081 |
| Call | 190 | 3.85 | 4.05 | 3.95 | 0.402710 | 0.318904 |

年化利率 0.0379，合成远期 178.956796，平价推导 carry 约 0.00008985。两翼都在 Delta 空间插值，目标和有效 Delta 分别为 −0.25 与 +0.25。用未舍入值计算，`100 × (0.4620920597 − 0.3937337030) ≈ 6.8358` 个波动率点。严格看跌价差按独立合约完整买卖中点计算，净支出 546.00 美元，仅供演示。

**B · 隔离合成历史**。2025-05-20 的 IV Rank ≥ 70 筛出 MSFT 和 ORCL。美东 2025-05-21 评估时，MSFT 有当天信用观察，ORCL 缺 CDS，信用状况不可判断。20 个交易日的标的价格回测各有 3 个完成样本，均值均为 18.9%。数据为测试输入，不代表市场表现。未计交易成本、滑点及借券费，未做历史 CDS 联合条件回测。

**C · 隔离合成历史**。期权、信用、估值、CTA、CFTC 分别为 2025-05-20、05-21、05-12、05-20、06-17。流动性缺失，不能判断全面宽松。最新仅期货报告缺 NQ，受影响组别合计和依赖变化量为 null。

## 4. 只读、来源和隐私

适配器限定单一回环地址和工具请求映射。仅严格策略计算用 POST，不发送自定义腿或价格。测试监测 SQL、配置内容、刷新、日历、通知和调度，并在响应内注入敏感标记检查脱敏。观察模式使用 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 属于本地估计。仅 02、03、10 允许明确请求 Demo。缺失值保留 null。

桌面健康就绪后原子写入 `data/quant-terminal-instance.json`，逐次核实随机实例标识，退出只清理自己的记录。端口与文件配置互斥。实例标识只能避免误连。客户端可能把报价和研究参数发往云端，请先核对许可。详见[隐私说明](../SECURITY.md)。

## 5. 验证边界

测试覆盖 macOS arm64 的 Python 路径、包含空格与中文的工作目录、嵌入式 Uvicorn 启停和端口变化。桌面端的构建与启动验证见[双平台报告](desktop-acceptance.zh-CN.md)。测试不连接行情供应商，不读取私人历史，也不需要云端模型账号。
