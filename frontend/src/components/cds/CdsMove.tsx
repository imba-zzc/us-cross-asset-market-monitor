'use client';

import React from 'react';
import type { CdsComparison, CdsChanges } from '../../types/cds';
import { useLanguage } from '../LanguageProvider';

const reasons: Record<string, [string, string]> = {
  no_observation: ['无成交', 'No print'],
  low_confidence: ['低置信度', 'Low confidence'],
  unknown_confidence: ['置信度未知', 'Unknown confidence'],
  invalid_status: ['无效观测', 'Invalid observation'],
  missing_spread: ['缺失利差', 'Missing spread'],
  closed_bond_session: ['债市休市', 'Bond market closed'],
  missing_prior_bond_session: ['上一债券交易日无成交', 'Missing prior bond session'],
  no_baseline_in_window: ['窗口内无基准', 'No eligible baseline'],
};

export function CdsInterval({ change }: { change?: CdsComparison }) {
  const { t } = useLanguage();
  const reason = change?.reason && reasons[change.reason];
  if (!change?.baseline_date || !change.end_date || change.actual_days == null) {
    return <>{reason ? t(...reason) : t('无比较日期', 'Dates unavailable')}</>;
  }
  return <>{change.baseline_date} → {change.end_date} · {change.actual_days}{t('天', 'd')}</>;
}

export function CdsMove({ change, label }: { change?: CdsComparison; label?: string }) {
  const value = change?.baseline_date && change.end_date && change.actual_days != null
    ? change.change_bps : null;
  const color = value == null || value === 0 ? 'text-slate-600 dark:text-slate-300'
    : value > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-700 dark:text-emerald-400';
  return (
    <span className="inline-flex flex-col font-mono tabular-nums" title={change?.version}>
      <span className={`font-semibold ${color}`}>
        {label && label + ' '}{value == null ? 'N/A' : (value > 0 ? '+' : '') + value.toFixed(2) + ' bp'}
      </span>
      <span className="whitespace-nowrap text-[10px] leading-4 text-slate-600 dark:text-slate-400">
        <CdsInterval change={change} />
      </span>
    </span>
  );
}

export function CdsAudit({ changes }: { changes?: CdsChanges }) {
  const { t } = useLanguage();
  return (
    <section className="rounded-lg border border-terminal-border bg-slate-50 dark:bg-[#0d1424] p-3 text-xs">
      <h3 className="mb-2 font-bold text-sky-800 dark:text-sky-300">
        {t('成交日比较', 'Observed dates')} · {changes?.['5d']?.version ?? 'N/A'}
      </h3>
      <div className="flex flex-wrap justify-between gap-3">
        {(['1d', '5d', '30d'] as const).map(period => (
          <div key={period}>
            <CdsMove label={period.toUpperCase()} change={changes?.[period]} />
            {Object.values(changes?.[period]?.legacy ?? {}).map(old => (
              <div key={old.version} className="mt-1 text-[11px]">
                {t('旧口径', 'Legacy')} <CdsMove label={old.version} change={old} />
              </div>
            ))}
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-slate-600 dark:text-slate-400">
        {t('1D 仅对比上一债券交易日。5D 和 30D 取窗口内最接近目标的真实成交，间隔按日历日计。',
          '1D requires the prior bond session. 5D and 30D use the closest eligible print. Gaps are calendar days.')}
      </p>
    </section>
  );
}
