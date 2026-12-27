import React from 'react';
import { Day, Leg, num, pct, reason } from '../../lib/volatilityResearch';
import { useLanguage } from '../LanguageProvider';

export type Evidence = {
  label: string;
  day?: Day;
  legs: Leg[];
  keys: string[];
  iv?: number | null;
  issue?: string | null;
};

export function SurfaceEvidence({ label, day, legs, keys, iv, issue }: Evidence) {
  const { t } = useLanguage();
  const methods = {
    local_bsm: t('合约反推', 'Contract inversion'),
    delta_linear: t('Delta 线性插值', 'Linear in Delta'),
    log_strike: t('对数行权价插值', 'Linear in log strike'),
    snapshot_nearest: t('原快照 · 最近行权价', 'Saved nearest strike'),
  };
  return (
    <article data-evidence-date={day?.date} className="min-w-0 rounded border border-terminal-border p-3 space-y-2">
      <h5 className="font-bold text-sky-800 dark:text-cyan-300">
        {label} · {day?.date ?? 'N/A'} {iv !== undefined && ' · ' + pct(iv)}
      </h5>
      {!!day?.provider && (
        <div className="break-words">
          {day.provider} · S {num(day.spot)} · {day.term_method}
        </div>
      )}
      {iv !== undefined && legs.length > 1 && <p>{t('按总方差插值', 'Total variance interpolation')}</p>}
      {issue && <p className="text-amber-700 dark:text-amber-400">N/A · {reason(issue, t)}</p>}
      {legs.map((leg) => {
        const slice = day?.slices.find((s) => s.expiration === leg.expiration && s.dte === leg.dte);
        if (!slice) return <p key={leg.expiration}>N/A · {reason('missing_expiration', t)}</p>;
        return (
          <div
            key={leg.expiration}
            data-expiration={slice.expiration}
            className="border-t border-terminal-border pt-2 space-y-1.5"
          >
            <div className="font-semibold">
              {slice.expiration} · {slice.dte}D
              {iv !== undefined && (
                <>
                  {' '}
                  · {t('时间权重', 'Time weight')} {pct(leg.weight)}
                </>
              )}
            </div>
            {slice.quality && (
              <>
                <div>
                  F {num(slice.forward, 6)} · q {pct(slice.carry)} · r {pct(slice.rate)} (
                  {day?.rate_source ?? 'N/A'})
                </div>
                <div className="break-words text-slate-600 dark:text-slate-400">
                  {slice.quality} · {slice.verified_quotes} {t('条核验报价', 'verified quotes')} ·{' '}
                  {slice.parity_pairs} {t('组平价配对', 'parity pairs')}
                </div>
                {!!slice.warnings?.length && <p className="text-amber-600">{slice.warnings.join(' · ')}</p>}
              </>
            )}
            {keys.map((key) => {
              const point = slice.points[key];
              return (
                <div key={key} className="space-y-1">
                  <div>
                    {key === 'snapshot_atm' ? 'ATM' : key} · {pct(point.iv)}{' '}
                    {point.method && ' · ' + methods[point.method]}
                    {(point.method === 'delta_linear' || point.method === 'log_strike') && (
                      <>
                        {' '}
                        · {t('模型 K', 'Model K')} {num(point.model_strike)}
                      </>
                    )}
                  </div>
                  {point.diagnostic && (
                    <div className="text-amber-700 dark:text-amber-400">{reason(point.diagnostic, t)}</div>
                  )}
                  {point.quotes.map((q) => (
                    <div
                      key={q.option_type + q.strike}
                      className="rounded bg-slate-100 dark:bg-slate-900 p-2 leading-relaxed break-words"
                    >
                      <div className="font-semibold">
                        {q.option_type.toUpperCase()} · K {q.strike} · {t('IV 权重', 'IV weight')} {pct(q.weight)}
                      </div>
                      <div>
                        {t('实测买 / 卖', 'Observed bid / ask')} {q.bid} / {q.ask}
                      </div>
                      <div>
                        {key === 'snapshot_atm' ? t('存档 Mid', 'Saved mid') : 'Mid'} {num(q.mid, 6)} ·{' '}
                        {t('本地 BSM', 'Local BSM')} IV {pct(q.iv)} · Δ {num(q.delta, 6)}
                      </div>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        );
      })}
    </article>
  );
}
