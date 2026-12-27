# US Cross-Asset Market Monitor · 美股跨资产数据看板图集

[English](../README.md) · [简体中文](../README.zh-CN.md) · [v0.1.0](../CHANGELOG.md) · [Setup / 安装](installation.md)

The dashboard brings five markets together in **Overview**. Check dates, movers, calendar events and coverage before opening a detail view. **Cross-Asset → Extended Tools** contains backtests and portfolio risk. The **Strategy Sandbox** is collapsed in each Options detail drawer.

「数据总览」汇总五大市场数据，可先核对观测日、异动、日历和覆盖情况，再进入明细。回测和组合风控在「跨资产对比 → 扩展工具」中。策略损益沙盒位于期权详情抽屉，默认折叠。

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测**

## Offline cross-asset case · 离线跨资产案例

Choose **Try the cross-asset case** in Overview. These six captures use the [fixed LAB-X lesson](methodology.md#cross-asset-lesson-v1) in the static build. No account or sync is required. Use **Exit demo** at any step to return to local data.

在当前源码的「数据总览」选择「体验跨资产案例」。以下六张截图来自同一份虚构样本。按[一分钟脚本和复核路径](first-run.zh-CN.md)操作，随时可从顶部退出。

| Spot risk · 中文深色 | The same inputs · English light |
|:---:|:---:|
| [![五张卡片各自保留观测日期](assets/lesson-home-zh.png)](assets/lesson-home-zh.png) | [![Credit and put IV on matched dates](assets/lesson-home-en.png)](assets/lesson-home-en.png) |

### Scan · 股债扫描

Credit is 3.50 standard deviations above its mean. Put IV is 1.19 above its own. The chart leaves a break on June 4.

最后 30 个共同交易日有 29 个有效配对。6 月 4 日缺少信用成交，图中保留断点。

![DEMO DATA · SYNTHETIC INPUTS ONLY · 同日配对与滚动分差](assets/lesson-scan-zh.png)

### Evidence · 两翼与信用依据

Inspect the two contracts on each side. Put IV minus call IV gives 3.6874 vol points. Open **Credit** to see why a flat day can coexist with a 35 bp rise from the earlier baseline.

先看两翼各两张报价，再看信用基准日。1D 为 0 bp，5D 实际相隔 7 天，增加 35 bp。真实期权口径为 **THETADATA FREE EOD · 1-DAY DELAYED**。IV 和 Delta 均由本地 BSM 估算。

![DEMO DATA · SYNTHETIC INPUTS ONLY · 看跌与看涨插值报价](assets/lesson-wings-zh.png)

### Compare and check gaps · 对比快照与核对缺口

Open any metric to see its inputs. The four positions offset in A. B lacks YM, so the total and change remain unavailable.

逐行核对观测日。A 的仓位合计为零，B 缺 YM，合计与差值均为 N/A。点击缺口可回到对应证据。

| Two snapshots · 两次教学快照 | Missing and zero · 缺失与零值 |
|:---:|:---:|
| [![B minus A by observation date and unit](assets/lesson-compare-en.png)](assets/lesson-compare-en.png) | [![Missing credit print and report versus measured zeros](assets/lesson-gaps-en.png)](assets/lesson-gaps-en.png) |

## Earlier module previews · 原模块图集

**DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测**

The original 12 images below also use isolated synthetic inputs. **Try in-memory options demo** opens the original radar via the local API. The other examples used offline test fixtures. Feed names describe the intended sources.

以下保留原有 12 张离线测试截图，部分旧界面没有新版教学横幅。「体验期权内存 Demo」仍可通过本地 API 打开原雷达。数据源名称说明字段来源，图中数值均为虚构。

[Options / 期权](#options) · [Credit / 信用](#credit) · [Liquidity / 流动性](#liquidity) · [Valuation / 估值](#valuation) · [Positioning / 仓位](#positioning) · [Cross-Asset / 跨资产对比](#cross-asset)

## Options

### Skew radar · 偏度雷达

Scan the 60 symbols by 25Δ put skew. Switch languages without losing the current view.

按 25Δ 看跌偏度查看 60 个标的，切换语言后保留当前视图。

![Skew radar in English with synthetic option quotes](assets/radar.png)

![中文偏度雷达，使用内置演示报价](assets/radar-zh.png)

### IV rank · 隐含波动率排名

Select **IV Rank Radar** to compare local IV estimates against each symbol’s reference range. A baseline is used when rolling history is insufficient.

切换至「IV 分位雷达」，比较各标的本地估算 IV 在参考区间中的位置。历史不足时使用基准区间。

![IV rank gauges using the built-in demo](assets/iv-rank.png)

### IV × skew · 二维矩阵

Filter to **Mag 7** and select a point to open the contract details.

筛选「科技七巨头」，对照偏度排名与 IV 排名。点击散点可查看合约明细。

![Synthetic option ranks in the two-dimensional matrix](assets/matrix.png)

### Quote audit · 报价审计

Open **NVDA** and expand both sides of the 25Δ selection. The displayed skew is the interpolated put IV minus the interpolated call IV.

在 NVDA 详情中展开看跌与看涨两侧的报价，核对插值所用的行权价、买卖价和本地估算的 Delta。两侧 IV 相减得到偏度。

![Demo quotes bracketing the 25-delta put and call](assets/audit.png)

### Strategy sandbox · 策略损益沙盒

Compare a bear put spread at expiry and after seven days. The grid varies the underlying price and volatility independently.

以熊市看跌价差为例，比较到期日和持有七天后的模型损益。矩阵按标的价格和波动率两个维度展开。

![Bear put spread model payoff and scenario grid with synthetic inputs](assets/sandbox.png)

## Credit

### Five-year CDS spreads · 五年期信用利差

Check five-year CDS spreads in basis points and review coverage for each issuer.

查看以基点计量的五年期 CDS 利差，核对每家发行人的数据覆盖情况。

![Five-year CDS spreads from offline tests](assets/credit.png)

## Liquidity

### Funding conditions · 融资环境

Read the composite stress gauge alongside its five components. The two lists show which indicators pull in opposite directions.

将综合压力表与五个分项对照，查看哪些指标指向收紧，哪些指标指向宽松。

![Liquidity gauge with tightening and easing indicators from offline tests](assets/liquidity.png)

## Valuation

### Index multiples · 指数估值

Compare earnings, sales, book value and cash-flow measures across the Nasdaq 100, S&P 500 and Dow Jones Industrial Average.

横向比较纳斯达克 100、标普 500 和道琼斯工业平均指数的盈利、销售、净资产及现金流估值指标。

![Index valuation coverage with a synthetic Nasdaq 100 sample](assets/valuation.png)

## Positioning

### Trend exposure and fund reports · 趋势敞口与基金仓位

The left dial shows modeled CTA exposure. The second dial shows a leveraged-fund positioning percentile. Asset classes missing from the test inputs remain **N/A**.

左表展示 CTA 模型敞口，右表展示杠杆基金仓位百分位。测试未覆盖的资产类别保留 **N/A**。

![Modeled trend exposure and positioning percentiles from offline tests](assets/positioning.png)

<a id="quant-lab"></a>

## Cross-Asset

### Three-pillar overview · 三支柱联动总览

Check the date and coverage of each input. This example shows why stale or missing data prevent a market assessment.

对照流动性压力、期权恐慌广度和信用利差的日期与覆盖率。示例显示，数据过期或缺失时，系统会提示证据不足。

![Three-pillar coverage and freshness with synthetic histories](assets/synthesis.png)

### Equity and credit · 股票波动率与信用利差

Select **Equity vs. credit · Options × CDS**, then an issuer. Compare the issuer’s five-year credit spread with its 25Δ put IV using separate axes.

在「股债数据对比」中选择发行人，对照同一标的五年期信用利差和 25Δ 看跌期权隐含波动率，两个指标分别使用左右纵轴。

![Equity and credit comparison on a synthetic test history](assets/research.png)

[Calculation methods / 计算方法](methodology.md) · [Offline tests / 离线测试](../backend/tests) · [Privacy / 隐私说明](../SECURITY.md)
