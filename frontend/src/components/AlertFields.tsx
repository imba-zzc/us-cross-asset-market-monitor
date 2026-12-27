'use client';

import React from 'react';
import { AlertDiagnostic, AlertOptions, AlertRule } from '../types/analytics';
import { useLanguage } from './LanguageProvider';

const metrics: Record<string, [string, string]> = {
  vrp_vol_points: ['VRP（波动率点）', 'VRP (vol)'],
  skew_score: ['偏度分', 'Skew score'],
  iv_rank: ['IV 排名', 'IV rank'],
  term_slope_30_90: ['期限斜率 30−90D', 'Term slope 30−90D'],
  raw_put_skew_vol_points: ['原始偏度（波动率点）', 'Raw skew (vol)'],
  atm_iv_pct: ['平值 IV (%)', 'ATM IV (%)'],
  butterfly_25d_vol_points: ['25Δ 蝶式', '25Δ butterfly'],
  skew_score_chg_1d: ['偏度分 1D Δ', 'Skew score 1D Δ'],
  iv_rank_chg_1d: ['IV 排名 1D Δ', 'IV rank 1D Δ'],
  volume_spike_ratio: ['成交量倍数', 'Volume ratio'],
  cds_5y_bps: ['5Y CDS (bp)', '5Y CDS (bp)'],
  cds_change_1d_bps: ['CDS 1D Δ (bp)', 'CDS 1D Δ (bp)'],
  cds_change_5d_bps: ['CDS 5D Δ (bp)', 'CDS 5D Δ (bp)'],
  cds_change_30d_bps: ['CDS 30D Δ (bp)', 'CDS 30D Δ (bp)'],
  slope_1s5s_bps: ['1s5s 斜率 (bp)', '1s5s (bp)'],
  spread_vs_ig_bps: ['相对 IG (bp)', 'vs IG (bp)'],
  merton_residual_bps: ['信用快照 Merton 残差 (bp)', 'Credit snapshot Merton residual (bp)'],
  composite_stress: ['综合流动性压力', 'Composite stress'],
  indicator_value: ['单项指标值', 'Indicator value'],
};

const statuses: Record<AlertDiagnostic['status'], [string, string]> = {
  triggered: ['已触发', 'Triggered'],
  not_triggered: ['未触发', 'Not triggered'],
  no_data: ['无可用数据', 'No data'],
  stale: ['数据过期', 'Stale'],
  query_failed: ['查询失败', 'Query failed'],
};

const diagnosticReasons: Record<string, [string, string]> = {
  unknown_target: ['目标不存在', 'Unknown target'],
  target_required: ['缺少目标', 'Target required'],
  unreadable_watchlist: ['无法读取自选组', 'Unreadable watchlist'],
  no_observation: ['无合格观测', 'No eligible observation'],
  no_baseline_in_window: ['窗口内无基准', 'No eligible baseline'],
  missing_prior_bond_session: ['上一债券交易日无成交', 'Missing prior bond session'],
  expired_observation: ['超过有效期', 'Outside freshness limit'],
  low_confidence: ['低置信度', 'Low confidence'],
  invalid_scope_metric: ['指标不适用于此范围', 'Metric outside scope'],
  missing_rate: ['缺少利率', 'Missing rate'],
  date_mismatch: ['股债观测错日', 'Different latest dates'],
  missing_atm_iv: ['缺少平值 IV', 'Missing ATM IV'],
  expired: ['超过有效期', 'Outside freshness limit'],
  calibration_failed: ['校准失败', 'Calibration failed'],
  pricing_failed: ['定价失败', 'Pricing failed'],
  missing_metric: ['指标无法计算', 'Metric unavailable'],
};

export function AlertResult({ result }: { result: AlertDiagnostic }) {
  const { t } = useLanguage();
  const unavailable = result.status !== 'triggered' && result.status !== 'not_triggered';
  const reason = diagnosticReasons[result.reason];
  return (
    <div className={unavailable ? 'text-amber-700 dark:text-amber-400' : 'text-sky-700 dark:text-sky-300'}>
      {t(...statuses[result.status])} · {unavailable ? 'N/A · ' + (reason ? t(...reason) : result.reason) : result.count}
    </div>
  );
}

export function AlertFields({ options, scope, metric, target, changeScope, changeMetric, changeTarget }: {
  options?: AlertOptions;
  scope: AlertRule['scope'];
  metric: string;
  target: string;
  changeScope: (value: AlertRule['scope']) => void;
  changeMetric: (value: string) => void;
  changeTarget: (value: string) => void;
}) {
  const { isZh, t } = useLanguage();
  const control = 'min-w-0 px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-800 dark:text-slate-200';
  const fixed = scope === 'universe' || metric === 'composite_stress';
  const placeholder = scope === 'watchlist' ? t('全部自选组', 'All watchlists')
    : scope === 'universe' ? t('整个期权池', 'Entire universe')
    : metric === 'composite_stress' ? t('综合压力', 'Composite stress')
    : t('请选择目标', 'Choose target');
  return (
    <>
      <select aria-label={t('范围', 'Scope')} className={control} value={scope} disabled={!options}
        onChange={e => changeScope(e.target.value as AlertRule['scope'])}>
        <option value="watchlist">{t('自选股', 'Watchlist')}</option>
        <option value="universe">{t('全市场池', 'Universe')}</option>
        <option value="symbol">{t('指定个股', 'Symbol')}</option>
        <option value="cds">5Y CDS</option>
        <option value="liquidity">{t('流动性指标', 'Liquidity')}</option>
      </select>
      <select aria-label={t('指标', 'Metric')} className={control} value={metric}
        onChange={e => changeMetric(e.target.value)}>
        {options?.metrics[scope].map(id =>
          <option key={id} value={id}>{metrics[id] ? t(...metrics[id]) : id}</option>)}
      </select>
      <select aria-label={t('目标', 'Target')} className={control} value={target}
        disabled={fixed} required={!fixed && scope !== 'watchlist'} onChange={e => changeTarget(e.target.value)}>
        <option value="">{placeholder}</option>
        {scope === 'cds' && <option value="*">{t('所有公司（不含基准）', 'All issuers (excl. benchmarks)')}</option>}
        {(scope === 'cds' || scope === 'symbol') && options?.[scope].map(id =>
          <option key={id} value={id}>{id}</option>)}
        {scope === 'watchlist' && options?.watchlist.map(g =>
          <option key={g.id} value={g.id}>{g.name}</option>)}
        {metric === 'indicator_value' && options?.liquidity.map(i =>
          <option key={i.id} value={i.id}>{isZh ? i.zh : i.en} · {i.id}</option>)}
      </select>
    </>
  );
}
