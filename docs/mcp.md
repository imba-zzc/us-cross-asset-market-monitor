# US Cross-Asset Market Monitor · 本地只读 MCP

[Home](../README.md) · [中文首页](../README.zh-CN.md) · [Research methods](methodology.md) · [Privacy](../SECURITY.md)

## Quick start · 快速开始

A stdio client launches the installed adapter. The adapter connects to **one running dashboard backend** at `127.0.0.1`. Use Python 3.13 from a fresh checkout. No frontend, Node, account or key is needed for the options demo. For a self-contained check with no Codex configuration, go straight to [Offline verification](#offline-verification).

客户端负责启动 stdio 子进程。使用 Python 3.13，从干净仓库根目录运行。下面分别安装后端和适配器。只用 MCP 时无需启动网页，也无需密钥或模型账号。想先直接复现四条演示，请跳到文末的离线验证。

### Windows PowerShell

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
py -3.13 -m venv mcp_server/.venv
.\mcp_server\.venv\Scripts\python.exe -m pip install ./mcp_server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
~~~

### macOS / Linux

~~~sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
python3.13 -m venv mcp_server/.venv
mcp_server/.venv/bin/python -m pip install ./mcp_server
.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
~~~

Keep the backend running. In a second shell at the repository root, choose **one** configuration below. These registration commands change your own client settings. The adapter does not edit them. It does not start FastAPI, request vendor data, refresh the cache or create a scheduler. Normal backend startup and separately enabled sync settings still apply. Leave sync disabled for offline use.

保持后端运行，另开一个终端进入项目根目录。从以下方式中任选一种。注册命令会修改你自己的客户端配置。适配器不会代为修改。后端原有的启动初始化和独立调度设置仍生效，离线使用请关闭自动同步。已有桌面实例时只安装 MCP 环境，跳过单独后端。

### Codex CLI

PowerShell

~~~powershell
$PythonMcp = (Resolve-Path .\mcp_server\.venv\Scripts\python.exe).Path
codex mcp add quant_terminal --env UQT_MCP_PORT=8000 -- "$PythonMcp" -m quant_terminal_mcp
codex mcp list
~~~

macOS / Linux

~~~sh
codex mcp add quant_terminal --env UQT_MCP_PORT=8000 -- "$PWD/mcp_server/.venv/bin/python" -m quant_terminal_mcp
codex mcp list
~~~

Open a new Codex session and use `/mcp` to inspect `quant_terminal`. A general MCP client can call `tools/list`. Expect 16 tools even with FastAPI stopped. Start with “Using Demo only, audit NVDA’s 25-delta put skew on 2025-04-01. Show the source bid/ask pairs and both local IVs.”

重新开启 Codex 会话，输入 `/mcp` 查看服务和工具。通用客户端可用 `tools/list`。即使后端尚未打开，也能列出 16 个工具。第一问可以用“仅使用 Demo，复核 NVDA 在 2025-04-01 的 25Δ 看跌偏度，列出两翼报价和本地 IV”。

### Codex config.toml

Use an absolute interpreter path. Replace the example with your own installation. For Windows, single-quoted TOML strings preserve backslashes. For macOS/Linux use a path such as `/absolute/repo/mcp_server/.venv/bin/python`. The package also installs `quant-terminal-mcp`. Both entry points work from an unrelated directory.

请替换为安装后解释器的绝对路径。不要把行情凭据复制到 MCP 配置。TOML 单引号保留 Windows 反斜杠，JSON 需写双反斜杠。无需配置工作目录。配置语法参见 [Codex MCP](https://developers.openai.com/codex/mcp/)。

~~~toml
[mcp_servers.quant_terminal]
command = 'C:\Market Monitor\mcp_server\.venv\Scripts\python.exe'
args = ["-m", "quant_terminal_mcp"]
startup_timeout_sec = 20
tool_timeout_sec = 45

[mcp_servers.quant_terminal.env]
UQT_MCP_PORT = "8000"
~~~

### Generic stdio client · 通用客户端

~~~json
{
  "mcpServers": {
    "quant_terminal": {
      "command": "C:\\Market Monitor\\mcp_server\\.venv\\Scripts\\python.exe",
      "args": ["-m", "quant_terminal_mcp"],
      "env": {"UQT_MCP_PORT": "8000"}
    }
  }
}
~~~

### Desktop discovery · 桌面端口发现

On Apple Silicon use the absolute user path shown in [Mac MCP](macos.md#mac-mcp). The following example is for Windows.

On Windows, open the desktop app and wait for the dashboard to load. In the TOML environment block replace the port line with the following single line, adapted to the app’s actual data directory.

~~~toml
UQT_MCP_DISCOVERY_FILE = 'C:\Market Monitor\data\quant-terminal-instance.json'
~~~

For CLI registration, use the same PowerShell interpreter variable as above. Remove the existing entry if switching configurations.

~~~powershell
codex mcp remove quant_terminal
codex mcp add quant_terminal --env "UQT_MCP_DISCOVERY_FILE=C:\Market Monitor\data\quant-terminal-instance.json" -- "$PythonMcp" -m quant_terminal_mcp
~~~

- Choose one variable. Neither means port 8000. Fixed ports must be decimal 1–65535. Discovery requires an absolute local file with the exact name above, up to 512 bytes. Use the physical path without symlinks, junctions, URLs, network drives or parent traversal.
- The desktop writes a private version-1 record with port and random instance ID after matching the embedded health response. Each invocation rechecks the record and health. Closing the window stops the backend and removes its own record. After restart the same adapter reads the new port. A stale record cannot authorize calls to a mismatched instance. The identifier prevents accidental connections, with no authentication guarantee.
- To connect by port, set `UQT_MCP_PORT` to the current backend port and remove `UQT_MCP_DISCOVERY_FILE`. Check the port again after a restart.
- To disconnect, stop the client or remove the entry with `codex mcp remove quant_terminal`. Close the desktop or use Ctrl+C in the standalone backend shell. To uninstall, run `mcp_server/.venv/bin/python -m pip uninstall quant-terminal-mcp` or `.\mcp_server\.venv\Scripts\python.exe -m pip uninstall quant-terminal-mcp`. Local history stays in place.

Windows 运行信息位于实际应用根目录的 `data` 下。Mac 使用用户根目录的 `run` 子目录，见 [macOS 指南](macos.md#mac-mcp)。便携版可能使用可执行文件目录，在源码树中也可能共用仓库的数据目录。请把端口变量整行换成上述发现文件变量，两者互斥。也可指定实际端口连接，每次重启后核实端口。退出桌面会停服，重新打开后可重试。发现失败不会扫描端口或回退。关闭客户端或移除注册即可断开，上述卸载命令保留历史库。

## Tool contract · 工具契约

All dates use `YYYY-MM-DD`. EOD denotes a closing observation. An Eastern evaluation and an inclusive backtest cutoff have different meanings. The adapter passes dates unchanged. The backend owns trading calendars, return accounting, pricing and scores. Source interfaces below are relative to `/api`. Every call first checks `GET /health`.

所有工具输出同一安全对象的 JSON 文本和 `structuredContent`。`request` 展示生效参数。`provenance` 区分查询时间、观察日、方法和来源。`units`、`coverage`、`warnings` 用于解释计算条件。`returned_count`、`total_count` 和 `truncated` 描述排序后限量的结果。`ok` 可表示有效筛选零命中。`partial` 表示数据不齐或陈旧，`no_data` 表示没有适用数据。缺失数值用 `null`，0 和负数原样保留。输入和输出 Schema 可通过 `tools/list` 获取。

**THETADATA FREE EOD · 1-DAY DELAYED** applies to observed options and dependent analyses. IV and Delta are local BSM estimates with put-call parity carry. Only tools 02, 03 and 10 accept `data_mode`, default `observed`. Explicit `demo` uses the original in-memory options snapshot. Global Mock blocks observed options and dependent histories. Health still reports persistent coverage. Independent valuation and positioning query their own caches.

The [offline LAB-X lesson](architecture.md#offline-lesson) is available only in the frontend. Neither MCP mode can access its synthetic series or comparison. Opening `/?demo=case` leaves MCP defaults and the saved snapshot list unchanged.

真实模式不会自动转 Demo。演示不补历史、信用、宏观、估值或持仓。旧工具的历史计算使用当前缓存和设置。下方研究工具另行区分严格时点、当前修订和已保存快照。`config_baseline` 是固定配置区间，`db_rolling_52w` 是滚动极差排名。`52w_rank` 与同日平均并列秩的 `cross_sectional_percentile` 分开显示。完整计算口径见[方法说明](methodology.md)。

| # | Tool / endpoint | Parameters, defaults and limits · 参数与限制 |
|---|---|---|
| 01 | `get_data_health` GET `/analytics/data-health` | 可选 `symbols` 1–8。摘要包含预期和实际交易日、缺失和异常、Skew 滚动准备度、CDS 最新有效实体数、流动性陈旧数。无法证明估值与 CFTC 已更新。 |
| 02 | `screen_options` GET `/dashboard` | 可选 `valuation_date`、`data_mode`、`symbols` 1–100、`sector`、下述筛选上下界。`sort_by=iv_rank`，`order=desc` 或 `asc`，`limit=10`，范围 1–50。只取一次截面。 |
| 03 | `get_ticker_analysis` GET `/ticker/{symbol}` | 必填 `symbol`。可选 `valuation_date`、`data_mode`、`include_evidence=false`。`data.evidence` 保留两翼来源、利率、远期和 carry。IV、HV 和原始偏度为小数，尾部概率为百分数。 |
| 04 | `compare_tickers` GET `/analytics/compare` | `symbols` 原始和去重后均须 2–8，`lookback_days=180`，1–730。例 `{"symbols":["BRK.B","MSFT"]}`。逐标的最新日可能不同。ATM IV 已是百分数，VRP 已是波动率点。 |
| 05 | `get_cross_asset_divergence` GET `/analytics/cross-asset` | 可选 `symbol`、`as_of_date`，`lookback_days=180`，1–730。省略代码时最多 10 对。严格匹配后端股票或 CDS 代码，含 `CDX_IG`、`CDX_HY`。信用到美东评估日，期权到上一交易日。CDS 为基点，补齐点不进入精确配对。每对的 `cds_changes` 给出目标周期、实际日期和间隔、缺失原因及有差异的旧口径，详见[比较字段](api.md#cds-comparison-fields)。 `divergence_z` 为两个标准分之差，详见[配对与模型证据](#equity-credit-evidence)。 |
| 06 | `get_macro_regime` GET `/analytics/tri-pillar` | 可选 `as_of_date`，`lookback_days=365`，1–730。美东评估日和前一交易日期权。覆盖率 0–1。检查每项年龄和置信度，缺项不能说明风险解除。 |
| 07 | `run_signal_backtest` GET `/analytics/backtest/custom` 或 `/analytics/backtest` | 必填 `symbol` 或显式 `ALL`。`study=custom` 或 `regime`。可选含当日的 `as_of_date`，`lookback_days=365`，1–730 自然日。`cooldown_days` 0–60 交易日。`liquidity_filter` 默认 `all`，另有 `loose_normal`、`caution_stress`。 |
| 08 | `get_index_valuation` GET `/valuation/dashboard` | `index_id` 必填 NDX、SPX 或 DJI。`years=5`，1–10。`basis=ex_financials` 或 `all`，`mode=point_in_time` 或 `restated`。倍数、FCF 收益率百分数、窗口百分位及样本数。固定当前成分股有幸存者偏差。事后重述禁用于时点回测。 |
| 09 | `get_positioning` GET `/positioning/dashboard` | `symbols` 默认 ES、NQ、RTY、YM，最多 8 个配置合约。`report_mode=futures_only` 或 `combined`。`lookback_days=730`，1–3650，影响看板历史窗口。CTA 是趋势模型估算，CFTC 报告日早于公布日。检查 `stat_unit`、样本量、组别缺项和日期。 |
| 10 | `evaluate_option_strategy` POST `/ticker/{symbol}/strategy/evaluate` | 必填 `symbol`。可选 `valuation_date`、`data_mode`，`days_elapsed=0`，0–180。`template_id` 默认 `put_spread`，还支持 `put_backspread`、`risk_reversal`、`short_strangle`、`iron_condor`、`calendar_spread`。只接受严格模板。 |
| 11 | `compare_market_snapshots` GET `/analytics/research/compare` | `a`, `b` each accept a date or 32 lowercase hex snapshot ID. Dates default to `mode=strict`, `lookback_days=180`. Optional `metric_id`, `symbol`, `limit=10` (1–20). 对比可比读数 B − A，保留两边时点。 |
| 12 | `scan_divergences` GET `/analytics/research/scan` | Selection below, optional `symbol`, `metric=put_25d_iv_pct`, `limit=10` (1–20). 按当前标准分差绝对值降序，缺失排末尾。 |
| 13 | `explain_signal` GET `/analytics/research/explain` | Selection and required `symbol`. Original equity–credit alert with thresholds, evidence and audit pointers. 检查 5D 与 Rank 的联合触发和反向证据。 |
| 14 | `get_data_provenance` GET `/analytics/research/provenance` | Selection and [catalog](api.md#metric-catalog) `metric_id`. Omit `symbol` for overview fields. 指标与代码必须匹配，扫描器读数用信用代码。 |
| 15 | `run_event_study` POST `/analytics/event-study` | Preview only. Required `symbol`, `start`, `end`, `event`. See study limits below. 仅预览单标的，不读取自选组或保存报告。 |
| 16 | `find_similar_regimes` GET `/analytics/research/similar` | Selection and required `symbol`. Same axes as 12. `lookback_days=730`, `limit=5` (1–10). [同标的双特征距离](methodology.md#joint-regime-distance-v1)，无收益筛选。 |

**Selection · 研究时点**. For 12–14 and 16 pass `as_of_date` or `snapshot_id`. For a date, 14 defaults to `strict`, 12, 13 and 16 to `revised`. Lookback is 1–730 calendar days, default 180 except 16. Optional date, mode and window must agree with a supplied ID. Dates run from 1900-01-01 through Eastern today. The axes are `put_25d_iv_pct`, `atm_iv_pct`, `raw_skew_vol` and `spot`. Spot displays USD and compares inverse pressure using −S.

严格模式只采用有版本证据的输入。股债联合数据缺历史版本，返回 `joint_vintages_missing`。当前修订模式不能证明当时已发布。冻结快照保留保存时的研究口径，ID 可在本地回放页查看。对比时，模式与窗口只作用于日期端。工具不创建快照。查原始预警的指标来源用 `divergence_z`，对比工具仅支持回放表内的目录读数。未存入回放的指标返回 `not_in_projection` 或版本缺失原因。

**Event preview · 事件研究**. Use `event=credit|options` with `basis=scanner` (default) or `alert` (original put rule). Scanner accepts the axes above and an optional matching `source_snapshot` as a frozen reference. The other events are `joint` and `inversion`. Parameters include `occurrence=persistent|first`, `cooldown=0` (0–252 sessions), `lookback_days=180` (1–730 for paired events), `benchmark=SPY`, unique `horizons=[5,10,20,60]` or a nonempty subset, `cost_bps` and `slippage_bps` (0–1000 per side, default zero), and optional unsigned 32-bit `seed`. The study covers up to 3653 calendar days inclusive, subject to the backend limit. `limit=5` (1–8) displays the newest hits. All eligible events contribute to [per-horizon summaries](methodology.md#event-study-v1).

旧工具 04 对比最新标的，11 对比研究时点。05 仍查原始全窗口判定与 Merton 模型，12 查独立滚动扫描，13 解释原始判定。07 回测策略收益，15 按事件统计标的价格收益和重叠区间。16 只比较压力环境。只有 10 和 15 可用 POST，路径固定，均为只读计算。

股票代码去首尾空格并转大写，首字符为字母或数字，其后可含点、连字符，总长 1–10。代码列表先限长后按顺序去重。只有回测接受 `ALL`。拒绝未知字段、布尔代替数字、非有限值和反向区间。`compare_tickers`、仓位、估值工具都不接受历史截止日。端口、路径和 SQL 永远不是工具参数。

**筛选与回测**。`iv_rank`、`skew_score`、`vrp`、`term_slope` 各有独立的 `min_` 和 `max_` 参数，含上下界。前两项 0–100。后两项为波动率点，自定义回测限定 −100 至 100。筛选只保留有效记录，活动条件缺值即剔除。排序键可用 `atm_iv`、`iv_rank`、`raw_put_skew`、`raw_put_skew_vol_points`、`skew_score`、`vrp_vol_points`、`term_slope_30_90`。同值按代码升序，缺失排末尾。行业只匹配看板分类 `mag7`、`ai_semis`、`cloud_tech`、`crypto_fintech`、`space_defense`、`broad_etf`、`value_health`、`other`。自由填写的分类不输出。

- `custom` 支持上述筛选参数，`horizon=10`，1–60 个交易日，`direction=long` 或 `short`，默认冷却 5 个交易日。多个自定义期限请分别调用。上游缺完整样本起止日时保留 null。最近一笔仅用于核对入场。
- `regime` 默认冷却 0，`horizons=[5,10,20]`，1–5 个不同期限，每项 1–60。`transitions_only=false`。例 `{"symbol":"ALL","study":"regime","horizons":[5,20],"transitions_only":true}`。查看九个状态的实际阈值和各期限样本。禁止混用分支参数。
- 收益为信号后下一交易日收盘入场的**标的价格收益率**，不含期权权利金、交易成本、滑点和借券费。不得解读为卖 Put 收益。当前 CDS 复核独立于历史回测。关注缺入场、路径中断、未平仓和净值状态。
- 策略按有正负号的合约数和可核验买卖中点计算。净入场正为支出，负为收入。中点不保证成交。极值仅限返回的现货网格，卖出宽跨式在网格外可能无限亏损。日历价差保留不同到期日，近月到期时的根和极值为数值估计。不存在下单接口。

## Four checks · 四条复现路径

### A · NVDA

“请用演示数据解释 NVDA 在 2025-04-01 的 25Δ Put Skew，并列出用于计算的报价，再按严格模式计算看跌价差。”

“Use synthetic NVDA quotes for 2025-04-01 to audit put skew, then evaluate the strict put spread.”

~~~json
[
  {"name":"get_ticker_analysis","arguments":{"symbol":"NVDA","valuation_date":"2025-04-01","data_mode":"demo","include_evidence":true}},
  {"name":"evaluate_option_strategy","arguments":{"symbol":"NVDA","valuation_date":"2025-04-01","data_mode":"demo","template_id":"put_spread"}}
]
~~~

Check **DEMO DATA** and `evidence.put_contract_details.source_contracts` plus the call side. Compare against `GET /api/ticker/NVDA?valuation_date=2025-04-01&force_mock=true`. 波动率点约等于 `100 × (put_25d_iv − call_25d_iv)`。研究插值与单腿中点应分别审计。若严格定价失败，查看安全业务码，禁止补造价格。

### B · Cache, credit and forward returns

“先核对缓存，在 MSFT、NVDA、ORCL 里筛出 IV Rank 至少 70 的股票，逐一复核 CDS，再检查相同条件下未来 20 个交易日标的收益。”

“Check cache health, screen these three names at IV Rank 70 or higher, verify credit for each hit, then measure subsequent 20-session underlying returns.”

The dates below belong to the isolated synthetic test only. For your cache replace the dates, use each hit's observed session for the backtest cutoff and choose a separate Eastern evaluation date for credit. 仅对命中标的重复后两步。独立选择评估日并核对两边实际日期，不要把期权日当成评估日再滞后一次。

~~~json
[
  {"name":"get_data_health","arguments":{}},
  {"name":"screen_options","arguments":{"symbols":["MSFT","NVDA","ORCL"],"valuation_date":"2025-05-20","min_iv_rank":70}},
  {"name":"get_cross_asset_divergence","arguments":{"symbol":"MSFT","as_of_date":"2025-05-21"}},
  {"name":"run_signal_backtest","arguments":{"symbol":"MSFT","as_of_date":"2025-05-20","study":"custom","min_iv_rank":70,"horizon":20,"direction":"long","lookback_days":365,"cooldown_days":5,"liquidity_filter":"all"}}
]
~~~

The smoke fixture also matches ORCL with no usable CDS. Report credit as unknown. An empty installation has no historical samples. 缺数据时定位到具体环节，不得把两次研究拼成联合条件回测。

### C · Different observation dates

“对照三支柱、NDX 估值和美国股指期货仓位，列出各自日期和缺失项。”

“Compare the three pillars, Nasdaq 100 valuation and equity futures positioning. List observation dates and gaps.”

~~~json
[
  {"name":"get_macro_regime","arguments":{"as_of_date":"2025-05-21"}},
  {"name":"get_index_valuation","arguments":{"index_id":"NDX"}},
  {"name":"get_positioning","arguments":{"report_mode":"futures_only"}}
]
~~~

The isolated fixture omits NQ in the latest futures-only week. Check `lev_missing`, `asset_mgr_missing` and `dealer_missing`. Affected totals and changes must be null. 旧周和另一报告模式不能补缺。各模块观察日分别报告，不能假定统一历史截面。

<a id="research-example"></a>

### D · Audit an equity–credit alert · 股债异动、历史同类事件与不确定性

“只使用隔离合成夹具，解释 AMD 在美东 2024-12-14 可见的股债异动，列出支持与反向证据、历史同类事件和不确定性。单独报告相似环境。”

“Using only the isolated synthetic fixture, explain the AMD equity–credit alert as of 2024-12-14 Eastern. Show supporting and opposing evidence, prior events and uncertainty. List similar environments separately.”

The following inputs correspond to [the in-memory fixture](../mcp_server/tests/synthetic.py) in `python mcp_server/smoke.py`. They do not describe real markets. On a personal installation these calls would query that installation’s cache. No synthetic history is installed by the adapter.

~~~json
[
  {"name":"explain_signal","arguments":{"symbol":"AMD","as_of_date":"2024-12-14","lookback_days":180}},
  {"name":"scan_divergences","arguments":{"symbol":"AMD","as_of_date":"2024-12-14","lookback_days":180}},
  {"name":"get_data_provenance","arguments":{"symbol":"AMD","metric_id":"put_25d_iv_pct","as_of_date":"2024-12-14","mode":"revised"}},
  {"name":"compare_market_snapshots","arguments":{"symbol":"AMD","metric_id":"put_25d_iv_pct","a":"2024-12-07","b":"2024-12-14","mode":"revised"}},
  {"name":"run_event_study","arguments":{"symbol":"AMD","event":"credit","basis":"alert","start":"2024-07-01","end":"2024-12-14","horizons":[5,20]}},
  {"name":"find_similar_regimes","arguments":{"symbol":"AMD","as_of_date":"2024-12-14","lookback_days":180}}
]
~~~

| Evidence | How to verify · 复核方式 |
|---|---|
| Decision | Check `audit`, `decision.last_pair_date`, `expires_on`, `thresholds`, `evidence` and `rules[].stance`. 两行 `cds_5d_and_iv_rank` 共享联合规则的触发结果。反向触发为 `counter`，未触发与未知分开。 |
| Scan | In revised replay, open `cross.scan_archive.AMD.cells.put_25d_iv_pct.points`. Check exact pairs, count and Z terms against `cells[0]`. 期权与信用最新日期不一致时，只保留有日期的历史证据。 |
| Reading and difference | Check `options/AMD/put_25d_iv_pct` in both views, method, unit, actual dates and `delta_unit`. 读数为百分数，差值为百分点。只有留存的发布时间才填 `known_at`。 |
| Events | Match `rule.method`, `signal_date` and `first_known_at`. Compare outcomes to `price_cutoff` and review `windows[].samples`, `skipped`, `clusters` and `ci_reason`. 跨截止日仅列计划日期，收益为 null。当前修订系列与冻结参考不会拼接。 |
| Neighbours | Compare `matches.target` and `neighbours` dates, samples and coverage. Take the square root of the sum of `contributions`. 相似窗口不要求触发同一事件，不得用后续涨跌筛选。 |

The isolated [acceptance record](mcp-acceptance.zh-CN.md) lists the observed synthetic dates. `interpretation` identifies facts, model estimates, statistical inferences and unknowns. These results are descriptive and depend on coverage, revisions and current membership.

## Errors and limits · 错误与边界

Tool failures return `isError=true`, `error.code`, `reason`, `retryable` and `suggestion`. Strategy failures may include `detail.http_status`, `code`, `leg` and `reason`. A known missing ticker snapshot returns `no_data`. Stopping the backend has no effect on discovery. Restart it and retry the same client.

| Code | Action · 排障 |
|---|---|
| `INVALID_INPUT` | Check schema, date, distinct symbols and study branch. 检查分支和类型。 |
| `INVALID_CONFIG` | Use one port or one physical discovery path. 移除冲突变量。 |
| `BACKEND_UNAVAILABLE` | Open the local dashboard or check the port. 启动后重试。 |
| `BACKEND_MISMATCH` | Check that `/api/health` reports a healthy Market Monitor 0.2.x backend. The adapter accepts 0.1.x for earlier tools. Upgrade both components for all 16 tools. 旧版 0.1.x 后端仅支持原有工具，请同步升级后端与适配器。 |
| `INSTANCE_EXPIRED` | Reopen desktop and check the file location. 检查残留、损坏或错误实例。 |
| `TIMEOUT` | Retry a smaller window. 检查后端是否繁忙。 |
| `SOURCE_MISMATCH` | Check Mock, source proof, date and symbol. 不会自动切源。 |
| `INVALID_RESPONSE` | Check API compatibility and local data quality. 不返回原始错误正文。 |
| `RESPONSE_TOO_LARGE` | Reduce lookback or rows. 看板请求总是读取整个截面，缩小输出行数无法缩小上游截面。 |
| `STRATEGY_UNAVAILABLE` | 404 missing snapshot or 422 invalid evidence. 复核报价、远月、共同执行价及 carry。 |

Four in-flight calls, one connection each. The HTTP budget is 30 seconds including queueing, with a 2-second connection timeout and 25-second read timeout. Health is limited to 64 KiB and research responses to 16 MiB on the wire and after gzip decoding. Output JSON is limited to 64 KiB before its equivalent text copy. Oversized messages fail as a whole. The adapter caches no results.

本地 stdio 只约束客户端到适配器的连接。模型客户端仍可能把研究参数和报价发往云端。评估客户端日志、保留策略和数据许可后再分享。公开演示只使用内置 Demo，勿共享个人缓存、凭据或发现文件。

## Offline verification

These commands install dependencies first. Tests then use temporary public defaults, isolated in-memory SQLite and temporary loopback services. The script runs the same real SDK subprocess checks as pytest, including recovery, the four paths above and EOF. No running dashboard, account or real quote history is required. The first environment verifies independent backend operation.

以下命令从干净仓库根目录运行。测试环境单独装两套依赖，正常使用时 MCP 只需自身依赖。脚本在临时环境里注入合成历史，检查四条路径，绝不注入真实库。

macOS / Linux

~~~sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
(cd backend && ../.venv/bin/python -m pytest -q)
python3.13 -m venv mcp_server/tests/.venv
P="$PWD/mcp_server/tests/.venv/bin/python"
"$P" -m pip install -r backend/requirements.txt
"$P" -m pip install -e "./mcp_server[test]"
"$P" -m pip check
"$P" -m pytest -q mcp_server/tests
"$P" mcp_server/smoke.py
git diff --check
"$P" scripts/check_public_files.py
git status --short
~~~

Windows PowerShell

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Push-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Pop-Location
py -3.13 -m venv mcp_server/tests/.venv
$P = (Resolve-Path .\mcp_server\tests\.venv\Scripts\python.exe).Path
& $P -m pip install -r backend/requirements.txt
& $P -m pip install -e "./mcp_server[test]"
& $P -m pip check
& $P -m pytest -q mcp_server/tests
& $P mcp_server/smoke.py
git diff --check
& $P scripts/check_public_files.py
git status --short
~~~

The adapter uses the [official Python SDK v2](https://py.sdk.modelcontextprotocol.io/v2/), [tool schemas](https://modelcontextprotocol.io/specification/latest/server/tools) and [stdio transport](https://modelcontextprotocol.io/specification/latest/basic/transports/stdio). Tests pin SDK 2.4.1 for both ends. Linux and Windows CI run the adapter suite separately from the original backend and frontend jobs.


## Equity credit evidence

`get_cross_asset_divergence` 直接投影本地 API 的[判定与版本](api.md#metric-catalog)。`units.divergence_z` 为 `difference of z-scores`，计算 Z(CDS) − Z(25Δ Put IV)。旧枚举中的 leading 只表示相对压力，不能据此推断预测能力。期权为 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 和 Delta 均由本地 BSM 估算。配对层 IV 使用百分数，原始偏度使用波动率点。

- `paired_samples` 分别提供看跌 IV、平值 IV 和原始偏度的同日样本数与最近日期。`provenance.dates` 的键如 `put_25d_iv_pct.MSFT`、`merton.MSFT` 指向实际样本截止日。
- `divergence` 保留分类、严重程度、方向、触发条件、阈值、有效期与证据。`cds_5d_and_iv_rank` 可独立触发，日期和间隔来自 `cds-change-v2`。对照日报时用 `lookback_days=120`。错日或过期时保留已计算的历史值，当前告警为空。
- `merton` 使用 `merton-paired-v1`。利率、回收率、IV 和杠杆使用小数，股价使用美元，残差为实际 CDS 减模型值，单位 bp。信用页的快照模型单独标识为 `merton-snapshot-v1`。
- 旧后端缺失审计字段时，客户端保留空值。超出日期边界或自相矛盾的配对日期返回 `SOURCE_MISMATCH`。工具仍只读同一路由，无新增权限。
