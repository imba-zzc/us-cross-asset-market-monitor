# 本地只读 MCP 验收记录

## 1. 实现与最快演示

当前工作区提供 16 个本地只读 MCP 工具。验收覆盖 FastAPI 接口、独立安装和两个 stdio 入口。

在项目根目录使用已安装测试依赖的 Python 3.13 运行 `python mcp_server/smoke.py`。脚本会自动建立临时回环服务、复核四条演示、关闭服务和子进程。新环境按[安装与离线验证](mcp.md#offline-verification)准备。使用 Codex 时，按[接入说明](mcp.md)安装后端和独立适配器，第一问可以用“仅使用 Demo 复核 NVDA 在 2025-04-01 的 25Δ 看跌偏度，列出两翼原始报价和本地 IV，再计算严格模式的 put_spread”。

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
| `compare_market_snapshots` | GET `/analytics/research/compare` | 冻结 ID、日期、零差、混合模式、错误单位 | 通过 |
| `scan_divergences` | GET `/analytics/research/scan` | 四种轴、同日配对、错日与覆盖率 | 通过 |
| `explain_signal` | GET `/analytics/research/explain` | 联合规则、反向证据、冻结阈值 | 通过 |
| `get_data_provenance` | GET `/analytics/research/provenance` | 目录单位、实际日期、严格发布时点和未知版本 | 通过 |
| `run_event_study` | POST `/analytics/event-study` | 单标的只读预览、截止日、冻结引用、置信区间 | 通过 |
| `find_similar_regimes` | GET `/analytics/research/similar` | 距离贡献、并列、剔除重叠、低覆盖和未来数据扰动 | 通过 |

## 3. 实测证据

[v0.1.0 自动化检查](https://github.com/imba-zzc/us-cross-asset-market-monitor/actions/runs/51596612290)是发布时的历史记录。新增工具通过本地隔离测试复核，未在这次变更中复跑远程 CI。独立环境使用 Python 3.13，依赖安装步骤见[贡献指南](../CONTRIBUTING.md#upgrade-dependencies)。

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

**D · 仅限隔离合成历史，不代表真实行情。** 按[中英文示例](mcp.md#research-example)调用。两个 stdio 入口均列出 16 个工具。复核时可查[夹具](../mcp_server/tests/synthetic.py)、[客户端契约](../mcp_server/tests/test_mcp_research.py)和[后端独立检验](../backend/tests/test_research.py)。

1. 美东 2024-12-14 查询，合成 AMD 最近同日配对为 12-13。原始 180 天窗口有 124 个样本。`decision.triggers` 包含 `z_credit`、`cds_5d_and_iv_rank` 和 `critical_abs_z`。用 `rules` 逐项核对阈值与实际值，反向触发查 `stance=counter`。本例没有反向触发，独立后端用例另造相反触发来检查优先级。
2. 在相同回放中查看 `options/AMD/put_25d_iv_pct`。核对 12-07 和 12-14 快照两侧实际日期、百分数与百分点差值。再比较 `cross.scan_archive.AMD.cells.put_25d_iv_pct` 的滚动窗口。IV、Delta 为本地 BSM 估算，实际公开时刻没有验证。
3. 使用 `basis=alert` 从 07-01 开始重建。除本次外，合成同类事件在 08-07、09-19、10-31。最新一次尚不能入场，5 个交易日收益为 null。其余 3 个有效样本因合成价格恒定，均值为 0。独立区间不足，95% 区间为 null，原因为 `insufficient_clusters`。缺少基准时也不能判断超额收益。
4. 同样选择 180 天，按距离保留的不重叠近邻终点为 08-07 和 09-19。逐个检查 `start`、`end`、`samples`、`coverage` 和 `contributions`。这份名单与同类触发日不同。二者都无法证明预测能力。

## 4. 只读、来源和隐私

适配器限定单一回环地址和工具请求映射。仅严格策略计算和单标的事件预览使用 POST。拒绝自定义腿、个人分组、写快照、保存报告、同步和通知参数。测试监测 SQL、配置内容、刷新、日历、通知和调度，并在响应内注入敏感标记检查脱敏。观察模式使用 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 属于本地估计。仅 02、03、10 允许明确请求 Demo。缺失值保留 null。

桌面健康就绪后原子写入 `data/quant-terminal-instance.json`，逐次核实随机实例标识，退出只清理自己的记录。端口与文件配置互斥。实例标识只能避免误连。客户端可能把报价和研究参数发往云端，请先核对许可。详见[隐私说明](../SECURITY.md)。

## 5. 验证边界

测试覆盖 macOS arm64 的 Python 路径、包含空格与中文的工作目录、嵌入式 Uvicorn 启停和端口变化。桌面端的构建与启动验证见[双平台报告](desktop-acceptance.zh-CN.md)。测试不连接行情供应商，不读取私人历史，也不需要云端模型账号。
