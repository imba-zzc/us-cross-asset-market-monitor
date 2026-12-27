'use client';

import type { CrossAssetPair } from '../../types/analytics';
import type { EquityMetric, MertonAudit } from '../../types/metrics';
import { useLanguage } from '../LanguageProvider';
import { reasons } from '../../lib/pairReasons';

function fixed(value: number | null, suffix = '') {
  return value == null ? 'N/A' : value.toFixed(2) + suffix;
}

function pct(value: number | null) {
  return value == null ? 'N/A' : (value * 100).toFixed(3) + '%';
}

const muted = 'text-slate-600 dark:text-slate-400';
const highlight = 'font-semibold text-sky-800 dark:text-cyan-300';

export function PairEvidence({ pair, metric, label }: { pair: CrossAssetPair; metric: EquityMetric; label: string }) {
  const { t } = useLanguage();
  const chart = pair.paired_samples?.[metric];
  const d = pair.divergence;
  if (!d) return <p className="text-xs">CDS × 25Δ Put IV n={pair.aligned_points} · CDS × ATM IV n={pair.atm_aligned_points}</p>;
  const { thresholds: limits, evidence: e } = d;
  const rankHit = d.triggers.includes('cds_5d_and_iv_rank');
  const zHit = d.triggers.includes('z_credit') || d.triggers.includes('z_options');
  return (
    <div className={`grid gap-2 rounded-lg border border-terminal-border bg-sky-500/[0.03] p-3 text-xs leading-5 lg:grid-cols-2 ${muted}`}>
      <div>
        <div className={highlight} data-metric="chart">
          {t('图线', 'Chart')} · CDS × {label} · n={chart?.count ?? 'N/A'} · {chart?.last_date ?? 'N/A'}
        </div>
        <div data-metric="alert">
          {t('背离告警', 'Divergence alert')} · CDS × 25Δ Put IV · n={d.sample_count} · {d.last_pair_date ?? 'N/A'}
        </div>
        <div>{t('以上为同日配对数和末日。最新观测', 'Exact counts and last paired dates above. Latest observations')}
          {' · '}CDS {pair.latest_cds_date ?? 'N/A'} · {t('期权', 'Options')} {pair.latest_option_date ?? 'N/A'}
        </div>
        <div>{t('评估日', 'Evaluated')} {d.evaluated_on} · {t('自该日起失效', 'Expires on')} {d.expires_on ?? 'N/A'}
          {d.reason && <span className="ml-2 text-amber-700 dark:text-amber-300">{t(...reasons[d.reason] ?? [d.reason, d.reason])}</span>}
        </div>
      </div>
      <div>
        <div className={zHit ? highlight : ''}>
          ΔZ = {fixed(e.cds_zscore)} − ({fixed(e.put_iv_zscore)}) = {fixed(e.divergence_z)}
          {d.z_reason && ` · ${t(...reasons[d.z_reason] ?? [d.z_reason, d.z_reason])}`}
          {' · '}n ≥ {limits.min_pairs} · {t('分类', 'Class')} ±{limits.class_abs_z}
        </div>
        <div className={rankHit ? highlight : ''}>
          {rankHit && t('已触发 · ', 'Triggered · ')}
          CDS 5D {fixed(e.cds_change_5d_bps, ' bp')} (≥ {limits.cds_5d_bps} bp)
          {' + '}IV Rank {fixed(e.iv_rank)} (&lt; {limits.iv_rank_below}) · {e.iv_rank_source ?? 'N/A'}
        </div>
        <div>{t('严重告警', 'Critical')} |ΔZ| ≥ {limits.critical_abs_z} · {d.method_version}</div>
        <div className={d.severity ? 'font-semibold text-rose-700 dark:text-rose-300' : ''}>
          {d.severity === 'critical' ? t('严重', 'Critical') : d.severity === 'warning' ? t('预警', 'Warning')
            : d.reason ? 'N/A' : t('未触发', 'No alert')}
          {d.critical_direction && (d.critical_direction === 'credit' ? t(' · 信用侧', ' · Credit side') : t(' · 期权侧', ' · Options side'))}
          {zHit && t(' · 标准分差越界', ' · Z difference outside class band')}
          {rankHit && ' · CDS 5D + IV Rank'}
        </div>
      </div>
    </div>
  );
}

export function residualTone(model?: MertonAudit | null) {
  if (model?.color_band === 'wide') return 'text-rose-600 dark:text-rose-400';
  if (model?.color_band === 'tight') return 'text-emerald-700 dark:text-emerald-400';
  return 'text-slate-700 dark:text-slate-300';
}

export function ModelEvidence({ model: m, threshold, alert }: { model?: MertonAudit | null; threshold?: number; alert?: boolean }) {
  const { t } = useLanguage();
  if (!m) return null;
  const paired = m.reference_iv_source === 'paired_atm_median';
  const anchor = paired ? t('同日 ATM IV 中位数', 'Matched median ATM IV')
    : m.reference_iv_source === 'range_midpoint' ? t('52 周区间中点', '52W range midpoint') : t('当前 ATM IV', 'Snapshot ATM IV');
  const rateSource = m.rate_source === 'configured_flat' ? t('配置的固定利率', 'Configured flat rate') : m.rate_source;
  return (
    <details className={`my-2 rounded-lg border border-terminal-border px-3 py-2 text-xs leading-5 ${muted}`}>
      <summary className="cursor-pointer">
        <span className="font-semibold text-purple-700 dark:text-purple-300">{m.method_version}</span>
        {' · '}{paired ? t('同日扩展窗口', 'Expanding pairs') : t('信用快照', 'Credit snapshot')}
        {' · '}n={m.sample_count} · CDS {m.sample_end ?? 'N/A'} · ATM IV {m.option_date ?? 'N/A'}
        <span className={residualTone(m)}> · {t('实际 − 模型', 'Actual − fair')} {fixed(m.residual_bps, ' bp')}</span>
        {alert && t(' · 残差预警', ' · Residual warning')}
        {m.reason && ` · ${t(...reasons[m.reason] ?? [m.reason, m.reason])}`}
      </summary>
      <div className="mt-2 grid gap-x-4 border-t border-terminal-border pt-2 sm:grid-cols-2">
        <div>{t('校准窗口', 'Window')} {m.window_start ?? t('全部', 'All')} → {m.window_end ?? 'N/A'}</div>
        <div>{t('实际样本', 'Sample')} {m.sample_start ?? 'N/A'} → {m.sample_end ?? 'N/A'}</div>
        <div>{t('参考 IV', 'Reference IV')} {pct(m.reference_iv)} · {anchor} {m.range_source}</div>
        <div>{t('参考 CDS 中位数', 'Median CDS')} {fixed(m.reference_cds_bps, ' bp')} · ATM IV {pct(m.atm_iv)}</div>
        <div>{t('校准 / 有效杠杆', 'Calibrated / effective leverage')} {pct(m.calibrated_leverage)} / {pct(m.effective_leverage)}</div>
        {paired && <div>{t('参考 / 当日股价', 'Median / current spot')} {fixed(m.reference_spot)} / {fixed(m.spot)} USD</div>}
        <div>{t('无风险利率', 'Rate')} {pct(m.risk_free_rate)} · {rateSource ?? 'N/A'}</div>
        <div>{t('回收率', 'Recovery')} {pct(m.recovery_rate)} · 5Y</div>
        <div>CDS {fixed(m.actual_cds_bps)} − Merton {fixed(m.fair_cds_bps)} = {fixed(m.residual_bps, ' bp')}</div>
        <div>{t('着色', 'Color')} |Δ| &gt; {m.color_threshold_bps} bp
          {threshold != null && <> · {t('预警', 'Warning')} |Δ| ≥ {threshold} bp</>}
        </div>
        <div>{t('告警失效日', 'Alert expires on')} {m.expires_on ?? 'N/A'}
          {m.alert_blocked_by && ` · ${t(...reasons[m.alert_blocked_by] ?? [m.alert_blocked_by, m.alert_blocked_by])}`}
        </div>
      </div>
      <div>{m.option_source}</div>
    </details>
  );
}
