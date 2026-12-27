"""Public metric definitions. Only normalized output fields and public provenance belong here."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..config import CDS_CHANGE_VERSION

OPTION_SOURCE = "THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Delta estimates"
CREDIT = "DTCC SEC/CFTC daily tape"
JOINT = CREDIT + " × " + OPTION_SOURCE
DELAY = "prior US equity session"
EXACT = "same-day eligible print and delayed option close"
TAPE = "public tape date"
PIT = "completed week and filings available by the close"
VALUATION = "SEC filings and weekly equity closes · ex-financials cash flows"
CFTC = "CFTC futures-only and matched closes"
Unit = Literal["USD", "percent", "volatility points", "bps", "difference of z-scores", "0-100",
               "USD trillions", "USD billions", "index points", "multiple"]
Analysis = Literal["overview", "chart", "alert", "correlation", "divergence", "calibration"]


class Metric(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str = Field(pattern=r"^[a-z][a-z0-9_]+$")
    name_zh: str
    name_en: str
    unit: Unit
    source: str
    frequency: Literal["daily", "weekly"]
    available_at: str
    missing_policy: str
    method_version: str
    analyses: tuple[Analysis, ...]


def metric(key: str, zh: str, en: str, unit: Unit, source: str, available: str, version: str,
           analyses: tuple[Analysis, ...] = ("overview", "chart"), *, weekly: bool = False,
           missing: str = "missing or invalid inputs") -> Metric:
    return Metric(id=key, name_zh=zh, name_en=en, unit=unit, source=source,
                  frequency="weekly" if weekly else "daily", available_at=available,
                  missing_policy=f"null on {missing}. No zero substitution.", method_version=version,
                  analyses=analyses)


SCAN_METRICS = {
    "put_25d_iv_pct": "scan_cds_put_z",
    "atm_iv_pct": "scan_cds_atm_z",
    "raw_skew_vol": "scan_cds_skew_z",
    "spot": "scan_cds_inverse_spot_z",
}

METRICS = (
    metric("spot", "标的日终价", "Underlying EOD price", "USD", OPTION_SOURCE, DELAY, "eod-mark-v1",
           ("chart", "correlation", "divergence"), missing="missing or nonpositive mark"),
    *(metric(key, "滚动标准分差 · " + name, "Rolling Z gap · " + name,
             "difference of z-scores", JOINT, EXACT, "joint-session-gap-v1",
             ("chart", "divergence", "correlation"),
             missing="insufficient same-method common sessions or zero variance")
      for key, name in zip(SCAN_METRICS.values(), ("CDS × Put IV", "CDS × ATM IV", "CDS × Skew", "CDS × −Spot"), strict=True)),

    *(metric(f"{sym.lower()}_{suffix}", f"{sym} {zh}", f"{sym} {en}", unit, OPTION_SOURCE, DELAY, version)
      for suffix, zh, en, unit, version in (
          ("atm_iv_pct", "平值 IV", "ATM IV", "percent", "atm-bsm-v1"),
          ("vrp_vol", "波动率风险溢价", "VRP", "volatility points", "vrp-v1"),
          ("term_slope_30_90", "30日 − 90日 IV", "30D − 90D IV", "volatility points", "term-v1"),
      ) for sym in ("SPY", "QQQ")),
    metric("implied_correlation_pct", "SPY 隐含相关性", "SPY implied correlation", "percent", OPTION_SOURCE,
           DELAY, "basket-v1", missing="insufficient or infeasible basket"),
    metric("dispersion_vol_points", "SPY 离散度", "SPY dispersion", "volatility points", OPTION_SOURCE, DELAY, "basket-v1"),
    metric("cdx_ig_bps", "投资级 CDX", "CDX IG", "bps", CREDIT, TAPE, "cds-v2"),
    metric("cdx_hy_bps", "高收益 CDX", "CDX HY", "bps", CREDIT, TAPE, "cds-v2", missing="missing or stale print"),
    metric("fed_net_liquidity_t", "美联储净流动性", "Fed net liquidity", "USD trillions", "FRED / H.4.1",
           "weekly release with reverse repo data", "fed-net-v1", weekly=True, missing="missing or stale release"),
    metric("move_index", "MOVE 美债波动率指数", "MOVE", "index points", "ICE BofA / Yahoo Finance",
           "daily close", "move-v1", missing="missing or stale close"),
    metric("cta_position_pct", "美股 CTA 仓位", "US equity CTA", "percent", "Model from futures closes",
           "daily close", "cta-v1"),
    metric("liquidity_stress", "流动性压力", "Liquidity stress", "0-100", "FRED / NY Fed / OFR and market data",
           "latest available releases", "liquidity-v1"),
    metric("high_skew_pct", "高偏度占比", "High skew share", "percent", OPTION_SOURCE, DELAY, "breadth-v1"),
    metric("high_iv_pct", "高 IV 占比", "High IV share", "percent", OPTION_SOURCE, DELAY, "breadth-v1"),
    metric("big_tech_cds_median_bps", "科技巨头 CDS 中位数", "Big Tech median CDS", "bps", CREDIT, TAPE, "cds-v2"),
    *(metric(f"{symbol.lower()}_{suffix}", f"{symbol} {zh}", f"{symbol} {en}", unit, VALUATION, PIT, "pit2", weekly=True)
      for symbol in ("SPX", "NDX", "DJI") for suffix, zh, en, unit in (
          ("pe", "滚动市盈率", "P/E TTM", "multiple"),
          ("pe_percentile", "市盈率分位", "P/E percentile", "percent"),
          ("fcf_yield_pct", "自由现金流收益率", "FCF yield", "percent"),
      )),
    *(metric(f"{symbol.lower()}_index_price", f"{symbol} 指数周收盘", f"{symbol} weekly close",
             "index points", "Yahoo Finance · weekly benchmark close", "completed equity week",
             "benchmark-close-v1", ("chart", "correlation"), weekly=True) for symbol in ("SPX", "NDX", "DJI")),
    metric("cftc_net_notional_b", "杠杆基金净额", "Leveraged net", "USD billions", CFTC,
           "published weekly report", "cftc-v1", weekly=True, missing="incomplete report"),
    metric("cftc_percentile_3y", "CFTC 三年分位", "CFTC 3Y percentile", "percent", CFTC,
           "published weekly report", "cftc-v1", weekly=True, missing="incomplete report or short history"),
    metric("cds_5y_bps", "五年期 CDS", "5Y CDS", "bps", CREDIT, TAPE, "cds-v2",
           ("chart", "correlation", "divergence", "alert", "calibration"), missing="no eligible print"),
    *(metric(f"cds_change_{d}d_bps", f"CDS 目标 {d} 日变化", f"CDS target {d}D change", "bps", CREDIT, TAPE,
             CDS_CHANGE_VERSION, ("alert",), missing="no eligible endpoint or baseline") for d in (1, 5, 30)),
    metric("put_25d_iv_pct", "25Δ 看跌 IV", "25Δ Put IV", "percent", OPTION_SOURCE, DELAY,
           "put25-bsm-v1", ("chart", "correlation", "divergence"), missing="invalid or nonpositive IV"),
    metric("atm_iv_pct", "平值 IV", "ATM IV", "percent", OPTION_SOURCE, DELAY, "atm-bsm-v1",
           ("chart", "correlation", "calibration", "alert"), missing="invalid or nonpositive IV"),
    metric("raw_skew_vol", "原始看跌偏度", "Raw put skew", "volatility points", OPTION_SOURCE, DELAY,
           "put25-minus-call25-v1", ("chart", "alert"), missing="missing or invalid wing"),
    metric("iv_rank", "IV 区间排名", "IV Rank", "0-100", OPTION_SOURCE, DELAY, "iv-range-v1", ("alert", "divergence")),
    metric("divergence_z", "股债标准分差", "Z(CDS) − Z(25Δ Put IV)", "difference of z-scores", JOINT, EXACT,
           "cds-put-z-diff-v1", ("divergence", "alert"), missing="insufficient pairs or zero variance"),
    metric("merton_residual_bps", "跨资产 Merton 残差", "Cross-asset CDS − Merton", "bps", JOINT, EXACT,
           "merton-paired-v1", ("chart", "alert"), missing="no matched ATM sample or failed calibration"),
    metric("credit_merton_residual_bps", "信用页 Merton 残差", "Credit snapshot CDS − Merton", "bps", JOINT,
           "latest eligible CDS and latest delayed option snapshot, dates may differ", "merton-snapshot-v1",
           ("alert",), missing="missing rate, CDS, ATM IV or failed calibration"),
)
BY_ID = {item.id: item for item in METRICS}
