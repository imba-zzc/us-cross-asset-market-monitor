'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import { AlertTriangle, ExternalLink, GitCompare, Info } from 'lucide-react';
import { DivergenceScanner } from './DivergenceScanner';
import { ModelEvidence, PairEvidence, residualTone } from './ModelEvidence';
import { unitLabels, type EquityMetric } from '../../types/metrics';
import { CdsMove } from '../cds/CdsMove';
import { CrossAssetResponse } from '../../types/analytics';
import { fetchCrossAsset } from '../../lib/analyticsApi';
import { studyLink } from '../../lib/eventStudy';
import { useTheme } from '../ThemeProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';

interface CrossAssetPanelProps {
  initialSymbol?: string;
  initialLookback?: number;
  initialMetric?: string;
  configRevision?: number;
}

export const CrossAssetPanel: React.FC<CrossAssetPanelProps> = ({ initialSymbol, initialMetric, initialLookback = 180, configRevision }) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [lookback, changeWindow] = useState(initialLookback);
  const [symbol, setSymbol] = useState<string>(initialSymbol || '');
  const [rightMetric, setRightMetric] = useState<EquityMetric>('put_25d_iv_pct');
  const [data, setData] = useState<CrossAssetResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const { options, cds } = useMarketRefresh();
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchCrossAsset(lookback, symbol || undefined, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setData(res);
        }
      })
      .catch((err) => {
        if (controller.signal.aborted || err?.name === 'AbortError') return;
        setData(null);
        setError(err?.message || '__CROSS_ASSET_ERR__');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [lookback, symbol, options.revision, cds.revision, configRevision]);

  const focus = loading ? null : data?.focus_pair;
  const study = data && focus && studyLink(data, focus);
  const setLookback = (days: number) => {
    if (!symbol && focus) setSymbol(focus.option_symbol);
    changeWindow(days);
  };
  const alertPanel = React.useRef<HTMLElement>(null);
  const opened = React.useRef(false);
  useEffect(() => {
    if (focus && !opened.current && alertPanel.current && window.location.hash === '#alert-evidence') {
      opened.current = true;
      alertPanel.current.focus({preventScroll:true});
      alertPanel.current.scrollIntoView({block:'start'});
    }
  }, [focus]);
  const resolvedError =
    error === '__CROSS_ASSET_ERR__'
      ? t('加载股债跨资产分析数据失败。', 'Failed loading cross-asset analytics.')
      : error;

  const signalBadge = (sig: string) => {
    if (sig === 'credit_leading_stress') {
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800">
          {t('信用相对承压', 'Relative credit stress')}
        </span>
      );
    }
    if (sig === 'options_leading_stress') {
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
          {t('期权相对承压', 'Relative options stress')}
        </span>
      );
    }
    if (sig === 'aligned') {
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border border-emerald-300/70 dark:border-emerald-800/60">
          {t('分类区间内', 'Within class band')}
        </span>
      );
    }
    return (
      <span className="px-2 py-0.5 rounded text-[11px] bg-slate-100 dark:bg-slate-900 text-slate-500 border border-terminal-border">
        N/A
      </span>
    );
  };

  const def = data?.metric_definitions?.[rightMetric];
  const rightLabel = def ? `${t(def.name_zh, def.name_en)} (${unitLabels[def.unit].trim()})` :
    rightMetric === 'put_25d_iv_pct'
      ? t('25Δ 看跌 IV (%)', '25Δ Put IV (%)')
      : rightMetric === 'atm_iv_pct'
      ? t('平值 IV (%)', 'ATM IV (%)')
      : t('原始看跌偏度 (vol)', 'Raw Put Skew (vol)');

  return (
    <div className="space-y-5 font-mono">
      {data?.scan_config && <DivergenceScanner data={data} loading={loading} select={v => {
        if (v !== focus?.option_symbol) setSymbol(v);
      }} initialMetric={initialMetric} initialLookback={initialLookback} lookback={lookback} setLookback={setLookback} />}
      {/* Dual-Axis Divergence Chart */}
      <section id="alert-evidence" ref={alertPanel} tabIndex={-1} className="scroll-mt-20 rounded-xl terminal-panel p-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-4 border-b border-terminal-border">
          <div>
            {data?.scan_config && <p className="mb-1 text-xs font-semibold text-sky-700 dark:text-cyan-300">{t('原有告警与定价证据','Alert and pricing evidence')}</p>}
            <div className="flex flex-wrap items-center gap-2">
              <GitCompare className="w-4 h-4 text-rose-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('权益波动率 × 5年期信用利差 (CDS) 背离分析', 'Equity Volatility × 5Y Credit (CDS) Divergence')}
                {focus ? ` — ${focus.option_symbol} / ${focus.cds_symbol}` : ''}
              </h2>
              {focus && signalBadge(focus.divergence_signal)}
              {study && <Link href={study} className="inline-flex items-center gap-1 text-xs font-semibold text-sky-700 hover:underline dark:text-cyan-300">
                {t('研究此告警','Study this alert')}<ExternalLink size={13}/>
              </Link>}
            </div>
            <p className="text-xs text-slate-500 mt-1">
              {t(
                'ΔZ = Z(CDS) − Z(25Δ 看跌 IV)。正值表示信用相对承压，负值表示期权相对承压。该差值不证明预测领先性。',
                'ΔZ = Z(CDS) − Z(25Δ Put IV). Positive values indicate relative credit stress, negative values relative options stress. This does not establish a predictive lead.'
              )}
            </p>
            <p className="mt-1 text-[11px] text-slate-600 dark:text-slate-400">
              THETADATA FREE EOD · 1-DAY DELAYED · {t('IV 和 Delta 为本地 BSM 估算', 'Local BSM estimates for IV and Delta')}
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2 text-xs lg:max-w-[22rem]">
            <div className="flex flex-wrap items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border">
              {(
                [
                  { id: 'put_25d_iv_pct', zh: '25Δ 看跌 IV', en: '25Δ Put IV' },
                  { id: 'atm_iv_pct', zh: 'ATM IV', en: 'ATM IV' },
                  { id: 'raw_skew_vol', zh: '看跌偏度', en: 'Put Skew' },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setRightMetric(m.id)}
                  className={`px-2.5 py-1 rounded ${
                    rightMetric === m.id
                      ? 'bg-sky-600 text-white font-bold'
                      : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  {isZh ? m.zh : m.en}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border">
              {[
                ...([0, 90, 180, 365].includes(initialLookback) ? [] : [{label: initialLookback + 'D', days: initialLookback}]),
                { label: '3M', days: 90 },
                { label: '6M', days: 180 },
                { label: '1Y', days: 365 },
                { label: t('全部', 'ALL'), days: 0 },
              ].map((opt) => (
                <button
                  key={opt.days}
                  type="button"
                  onClick={() => setLookback(opt.days)}
                  className={`px-2.5 py-1 rounded ${
                    lookback === opt.days
                      ? 'bg-amber-600 text-white font-bold'
                      : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Overlapping Issuer Pills */}
        {data && !data.scan_config && data.pairs.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 py-3">
            {data.pairs.map((p) => {
              const active = focus?.option_symbol === p.option_symbol;
              return (
                <button
                  key={`${p.option_symbol}-${p.cds_symbol}`}
                  type="button"
                  onClick={() => setSymbol(p.option_symbol)}
                  className={`px-2.5 py-1 rounded-full text-xs border transition-all flex items-center gap-1.5 ${
                    active
                      ? 'bg-sky-600 text-white border-sky-500 font-bold shadow'
                      : 'bg-slate-50 dark:bg-[#070c17] border-terminal-border text-slate-700 dark:text-slate-300 hover:border-sky-500'
                  }`}
                >
                  <span>
                    {p.option_symbol === p.cds_symbol
                      ? p.option_symbol
                      : `${p.option_symbol}/${p.cds_symbol}`}
                  </span>
                  {p.divergence_z != null && (
                    <span
                      className={`text-[10px] px-1 rounded ${
                        active
                          ? 'bg-white/20 text-white'
                          : p.divergence?.z_band === 'credit'
                          ? 'bg-rose-100 dark:bg-rose-950 text-rose-700 dark:text-rose-300'
                          : p.divergence?.z_band === 'options'
                          ? 'bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-300'
                          : 'text-slate-500'
                      }`}
                    >
                      ΔZ {p.divergence_z >= 0 ? '+' : ''}
                      {p.divergence_z.toFixed(1)}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        )}

        {resolvedError && (
          <div className="p-4 rounded bg-rose-50 dark:bg-rose-950/30 border border-rose-300 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4" />
            {resolvedError}
          </div>
        )}

        {!loading && data && symbol && !focus && (
          <p className="mt-2 text-xs text-amber-700 dark:text-amber-400">
            {symbol} · N/A · {t('未找到对应的股债配对', 'No matching equity–credit pair')}
          </p>
        )}
        {focus && <PairEvidence pair={focus} metric={rightMetric} label={rightLabel} />}
        {focus && (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 my-3 text-xs">
            <span className="text-sky-700 dark:text-sky-300">{focus.cds_symbol} · {focus.cds_changes?.['5d']?.version ?? 'N/A'}</span>
            {(['1d', '5d', '30d'] as const).map(period =>
              <CdsMove key={period} label={period.toUpperCase()} change={focus.cds_changes?.[period]} />
            )}
          </div>
        )}
        {focus && <ModelEvidence model={focus.merton} threshold={focus.merton_alert_threshold_bps} alert={focus.merton_alert} />}
        <div className="h-[360px] mt-2 rounded-lg bg-white dark:bg-[#070c17] border border-terminal-border p-3">
          {loading ? (
            <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
              {t('正在对齐期权波动率与 DTCC 5Y CDS 时间序列...', 'Aligning Options Volatility & DTCC 5Y CDS time-series...')}
            </div>
          ) : data && data.series.length > 1 ? (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.series} margin={{ top: 10, right: 16, left: 4, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  minTickGap={42}
                  stroke={isDark ? '#475569' : '#94a3b8'}
                />
                <YAxis
                  yAxisId="left"
                  stroke={isDark ? '#fb7185' : '#e11d48'}
                  tick={{ fontSize: 11, fill: isDark ? '#fda4af' : '#be123c' }}
                  tickFormatter={(v) => `${Math.round(v)}bp`}
                  domain={['auto', 'auto']}
                  width={68}
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  stroke={isDark ? '#38bdf8' : '#0284c7'}
                  tick={{ fontSize: 11, fill: isDark ? '#7dd3fc' : '#0369a1' }}
                  tickFormatter={(v) => (rightMetric === 'raw_skew_vol' ? `${v}v` : `${Math.round(v)}%`)}
                  domain={['auto', 'auto']}
                  width={60}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                    borderColor: '#38bdf8',
                    borderRadius: '6px',
                    fontSize: 12,
                  }}
                  formatter={(val: any, name: string) => {
                    if (name.includes('CDS')) return [`${Number(val).toFixed(1)} bps`, name];
                    if (rightMetric === 'raw_skew_vol') return [`${Number(val).toFixed(2)} vol`, name];
                    return [`${Number(val).toFixed(1)}%`, name];
                  }}
                />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="cds_bps"
                  name={`${focus?.cds_symbol || '5Y'} CDS (bps)`}
                  stroke={isDark ? '#fb7185' : '#e11d48'}
                  strokeWidth={2.2}
                  dot={{ r: 1.6 }}
                  connectNulls={false}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="merton_fair_cds_bps"
                  name={t('Merton 理论公允 CDS (bps)', 'Merton Fair CDS (bps)')}
                  stroke="#a855f7"
                  strokeWidth={1.7}
                  strokeDasharray="5 3"
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey={rightMetric}
                  name={`${focus?.option_symbol || 'Opt'} ${rightLabel} · ${t('本地 BSM 估算', 'local BSM estimate')}`}
                  stroke={isDark ? '#38bdf8' : '#0284c7'}
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          ) : (
            <div className="w-full h-full flex flex-col items-center justify-center text-slate-500 text-xs gap-1.5">
              <Info className="w-5 h-5 opacity-60" />
              <span>
                {t(
                  '该发行人的期权与 DTCC CDS 重叠历史日期不足。',
                  'Insufficient overlapping Options & DTCC CDS dates for this issuer.'
                )}
              </span>
            </div>
          )}
        </div>
      </section>

      {/* Full Overlapping Pairs Matrix Table */}
      <section className="rounded-xl terminal-panel overflow-hidden">
        <div className="px-5 py-3.5 border-b border-terminal-border flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 dark:text-white">
            {t('全部股债重叠配对矩阵', 'All Overlapping Equity–Credit Pairs')} ({data?.pairs.length ?? 0})
          </h3>
          <span className="text-[11px] text-slate-500">
            {t('点击行切换叠加图表 · 一键跳转期权或 CDS 审计抽屉', 'Click row to chart · Jump to Options or CDS audit')}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-terminal-border bg-slate-100 dark:bg-[#080d19] text-[11px] uppercase text-slate-500">
                <th className="py-2.5 px-4">{t('标的配对', 'Pair')}</th>
                <th className="py-2.5 px-3 text-right">5Y CDS (bp)</th>
                <th className="py-2.5 px-3 text-right">{t('Merton 公允 / 残差 (bp)', 'Merton Fair / Resid (bp)')}</th>
                <th className="py-2.5 px-3 text-right">{t('CDS 目标 5日 / 30日', 'CDS target 5D / 30D')}</th>
                <th className="py-2.5 px-3 text-right">{t('25Δ 看跌 IV', '25Δ Put IV')}</th>
                <th className="py-2.5 px-3 text-right">{t('IVR / 偏度分', 'IVR / Skew')}</th>
                <th className="py-2.5 px-3 text-right">{t('同日相关 · Put / ATM IV', 'Matched CDS · Put / ATM IV')}</th>
                <th className="py-2.5 px-3 text-right">{t('标准分差 ΔZ', 'Z difference ΔZ')}</th>
                <th className="py-2.5 px-3">{t('信号', 'Signal')}</th>
                <th className="py-2.5 px-4 text-right">{t('跳转', 'Links')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
              {(loading ? [] : data?.pairs || []).map((p) => (
                <tr
                  key={`${p.option_symbol}-${p.cds_symbol}`}
                  onClick={() => setSymbol(p.option_symbol)}
                  className={`cursor-pointer transition-colors ${
                    focus?.option_symbol === p.option_symbol
                      ? 'bg-sky-50/80 dark:bg-sky-950/30'
                      : 'hover:bg-slate-50 dark:hover:bg-[#0f182c]'
                  }`}
                >
                  <td className="py-2.5 px-4">
                    <button type="button" className="font-bold text-slate-900 dark:text-white hover:underline" onClick={() => setSymbol(p.option_symbol)}>
                      {p.option_symbol} <span className="text-slate-400">×</span> {p.cds_symbol}
                    </button>
                    <div className="text-[11px] text-slate-500">{p.subsector}</div>
                  </td>
                  <td className="py-2.5 px-3 text-right font-bold text-rose-600 dark:text-rose-400">
                    {p.cds_5y_bps != null ? `${p.cds_5y_bps.toFixed(1)}` : 'N/A'}
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    {p.merton_fair_cds_bps != null ? (
                      <span>
                        <span className="text-purple-600 dark:text-purple-400">{p.merton_fair_cds_bps.toFixed(0)}</span>
                        {p.merton_residual_bps != null && (
                          <span
                            className={`ml-1 font-bold ${residualTone(p.merton)}`}
                          >
                            ({p.merton_residual_bps >= 0 ? '+' : ''}
                            {p.merton_residual_bps.toFixed(0)})
                          </span>
                        )}
                        {p.merton && <small className="block text-slate-500">{p.merton.sample_end}</small>}
                      </span>
                    ) : (
                      <span className="text-slate-400">N/A</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    <div><CdsMove label="5D" change={p.cds_changes?.['5d']} /></div>
                    <div><CdsMove label="30D" change={p.cds_changes?.['30d']} /></div>
                  </td>
                  <td className="py-2.5 px-3 text-right text-sky-700 dark:text-sky-300 font-semibold">
                    {p.put_25d_iv_pct != null ? `${p.put_25d_iv_pct.toFixed(1)}%` : 'N/A'}
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    {p.iv_rank != null ? Math.round(p.iv_rank) : 'N/A'} /{' '}
                    {p.skew_score != null ? Math.round(p.skew_score) : 'N/A'}
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    {p.corr_cds_put_iv?.toFixed(2) ?? 'N/A'} · n={p.aligned_points}
                    <div>{p.corr_cds_atm_iv?.toFixed(2) ?? 'N/A'} · n={p.atm_aligned_points}</div>
                    {p.cds_stale && <span className="text-amber-500">{t('信用已过期','Stale credit')}</span>}
                  </td>
                  <td className="py-2.5 px-3 text-right font-bold">
                    {p.divergence_z != null ? (
                      <span
                        className={
                          p.divergence?.z_band === 'credit'
                            ? 'text-rose-600 dark:text-rose-400'
                            : p.divergence?.z_band === 'options'
                            ? 'text-amber-600 dark:text-amber-400'
                            : 'text-slate-700 dark:text-slate-300'
                        }
                      >
                        {p.divergence_z >= 0 ? '+' : ''}
                        {p.divergence_z.toFixed(2)}
                        <small className="block text-slate-500">{p.divergence?.last_pair_date}</small>
                      </span>
                    ) : (
                      'N/A'
                    )}
                  </td>
                  <td className="py-2.5 px-3">
                    {signalBadge(p.divergence_signal)}
                    {p.divergence?.severity === 'critical' && <div className="mt-1 text-rose-600 dark:text-rose-400">{t('严重', 'Critical')}</div>}
                    {p.divergence?.triggers.includes('cds_5d_and_iv_rank') && <div className="mt-1">CDS 5D + IV Rank</div>}
                  </td>
                  <td className="py-2.5 px-4 text-right" onClick={(e) => e.stopPropagation()}>
                    <div className="inline-flex items-center gap-1.5">
                      <Link
                        href={`/options?inspect=${encodeURIComponent(p.option_symbol)}`}
                        className="px-2 py-0.5 rounded bg-sky-50 dark:bg-sky-950/60 border border-sky-300 dark:border-sky-800 text-sky-700 dark:text-sky-300 text-[11px] inline-flex items-center gap-0.5"
                      >
                        {t('期权', 'Opt')} <ExternalLink className="w-2.5 h-2.5" />
                      </Link>
                      <Link
                        href={`/cds?inspect=${encodeURIComponent(p.cds_symbol)}`}
                        className="px-2 py-0.5 rounded bg-rose-50 dark:bg-rose-950/60 border border-rose-300 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-[11px] inline-flex items-center gap-0.5"
                      >
                        CDS <ExternalLink className="w-2.5 h-2.5" />
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
