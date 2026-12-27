import React, { useEffect, useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Day, loadStudy, num, pct, reason, Slice, Study, vol } from '../../lib/volatilityResearch';
import { SurfaceEvidence } from './SurfaceEvidence';
import type { HistoricalSkewPoint } from '../../types/dashboard';
import { useLanguage } from '../LanguageProvider';
import { useTheme } from '../ThemeProvider';
import type { Selection, View } from './VolatilityResearch';

type Props = {
  view: Exclude<View, 'heat'>;
  study: Study;
  day: Day;
  history: HistoricalSkewPoint[];
  inspect: (s: Selection) => void;
};
type Series = { name: string; values: (number | null)[] };
const percent = (iv: number | null | undefined) => (iv == null ? null : iv * 100);
const action = 'py-1.5 px-2 underline decoration-dotted underline-offset-4 hover:text-sky-500 focus:ring-1';
const leg = (s: Slice) => ({ expiration: s.expiration, dte: s.dte, weight: 1 });

function Plot({
  labels,
  series,
  unit,
  positions,
  depths,
  pick,
}: {
  labels: string[];
  series: Series[];
  unit: string;
  positions?: number[];
  depths?: number[];
  pick: (line: number, index: number) => void;
}) {
  const { t } = useLanguage();
  const { theme } = useTheme();
  const colors =
    theme === 'dark'
      ? ['#38d5ee', '#fbad42', '#a78bfa', '#34d399', '#f472b6']
      : ['#0369a1', '#b45309', '#7c3aed', '#047857', '#be185d'];
  const values = series.flatMap((s) => s.values.filter((v): v is number => v != null));
  if (!values.length) return <p>N/A · {t('没有合格的切片点', 'No eligible slice points')}</p>;
  const lo = Math.min(...values),
    hi = Math.max(...values);
  const fraction = (v: number, a: number, b: number) => (b === a ? 0.5 : (v - a) / (b - a));
  const xs = positions ?? labels.map((_, i) => i);
  const depth = (line: number) => (depths ? fraction(depths[line], depths[0], depths[depths.length - 1]) : 0);
  const x = (i: number, line = 0) =>
    62 + (depths ? 452 : 554) * fraction(xs[i], xs[0], xs[xs.length - 1]) + depth(line) * 95;
  const y = (v: number, line = 0) => 192 - (depths ? 103 : 162) * fraction(v, lo, hi) - depth(line) * 65;
  return (
    <div>
      <div className="flex gap-x-4 flex-wrap">
        {series.map((s, i) => (
          <span key={s.name} style={{ color: colors[i % colors.length] }}>
            ● {s.name} ({unit})
          </span>
        ))}
      </div>
      <div className="overflow-x-auto">
        <svg
          viewBox="0 0 660 225"
          className="w-full min-w-[490px] max-h-64"
          aria-label={series.map((s) => s.name).join(' / ')}
        >
          {(lo === hi ? [lo] : [lo, (hi + lo) / 2, hi]).map((v) => (
            <g key={v}>
              <path
                d={`M52 ${y(v)}H${depths ? 525 : 632}`}
                stroke="currentColor"
                opacity=".18"
                strokeDasharray="4 4"
              />
              <text x="46" textAnchor="end" y={y(v) + 4} fill="currentColor">
                {num(v, 2)}
              </text>
            </g>
          ))}
          {labels.map((label, i) => (
            <text key={label} x={x(i)} textAnchor="middle" y={215} fill="currentColor">
              {label}
            </text>
          ))}
          {series.map((s, line) => {
            const color = colors[line % colors.length];
            return (
              <g key={s.name}>
                {depths && (
                  <text x={x(labels.length - 1, line) + 4} y={y(lo, line)} fill={color}>
                    {depths[line]}D
                  </text>
                )}
                {s.values.map((v, i) => {
                  if (v == null) return null;
                  const prev = s.values[i - 1],
                    back = depths && series[line - 1]?.values[i];
                  const title = [
                    s.name,
                    labels[i],
                    num(v, 3) + ' ' + unit,
                    t('本地 BSM 估算 IV / Δ', 'Local BSM IV / Δ'),
                  ].join(' · ');
                  return (
                    <g key={i}>
                      {prev != null && (
                        <line
                          x1={x(i - 1, line)}
                          y1={y(prev, line)}
                          x2={x(i, line)}
                          y2={y(v, line)}
                          stroke={color}
                          strokeWidth={2}
                        />
                      )}
                      {back != null && (
                        <line
                          x1={x(i, line - 1)}
                          y1={y(back, line - 1)}
                          x2={x(i, line)}
                          y2={y(v, line)}
                          stroke={color}
                          opacity=".45"
                        />
                      )}
                      <circle
                        cx={x(i, line)}
                        cy={y(v, line)}
                        r="4"
                        fill={color}
                        stroke="transparent"
                        strokeWidth="8"
                        role="button"
                        tabIndex={0}
                        className="cursor-pointer hover:stroke-sky-500/30"
                        aria-label={title}
                        onClick={() => pick(line, i)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            pick(line, i);
                          }
                        }}
                      >
                        <title>{title}</title>
                      </circle>
                    </g>
                  );
                })}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

function SnapshotAudit({ study, focus }: { study: Study; focus: HistoricalSkewPoint }) {
  const { t } = useLanguage();
  const date = focus.valuation_date;
  const [open, setOpen] = useState(false);
  const [archive, setArchive] = useState<Day | null | undefined>(study.days[date]);
  useEffect(() => {
    if (!open || archive !== undefined) return;
    const controller = new AbortController();
    loadStudy(study.symbol, study.as_of_date, date, date, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setArchive(data.days[date] ?? null);
      })
      .catch(() => {
        if (!controller.signal.aborted) setArchive(null);
      });
    return () => controller.abort();
  }, [archive, date, open, study]);
  if (!study.archive_dates.includes(date)) return <p>N/A · {reason('missing_chain_archive', t)}</p>;
  return (
    <>
      <button type="button" className={action} aria-expanded={open} onClick={() => setOpen(!open)}>
        {t('核对快照 ATM 报价', 'Check snapshot ATM quotes')}
      </button>
      {open &&
        (archive === undefined ? (
          <p>{t('正在核验…', 'Verifying…')}</p>
        ) : archive?.snapshot_legs?.length &&
          archive.snapshot_atm_iv === focus.atm_iv &&
          archive.term_method === focus.term_method &&
          archive.snapshot_dte === focus.dte &&
          (!focus.expiration || archive.snapshot_legs[0].expiration === focus.expiration) ? (
          <SurfaceEvidence
            label="ATM IV"
            day={archive}
            legs={archive.snapshot_legs}
            keys={['snapshot_atm']}
            iv={focus.atm_iv}
          />
        ) : (
          <p>
            N/A ·{' '}
            {reason(archive?.diagnostic ?? null, t) ||
              t('无法从存档报价核实原快照', 'Saved quotes cannot verify the original snapshot')}
          </p>
        ))}
    </>
  );
}

function History({ study, day, history }: Pick<Props, 'study' | 'day' | 'history'>) {
  const { t } = useLanguage();
  const { theme } = useTheme();
  const [selected, setSelected] = useState('');
  const points = history.filter((h) => h.valuation_date <= day.date);
  const last = points[points.length - 1];
  const method = day.term_method ?? last?.term_method;
  const tenor = day.snapshot_dte ?? last?.dte;
  const rows = points.map((h) => {
    const compatible =
      !!method &&
      h.term_method === method &&
      (method !== 'constant_maturity_total_variance' || (tenor != null && h.dte === tenor));
    return { ...h, iv: compatible ? percent(h.atm_iv) : null, hv: percent(h.hv20), compatible };
  });
  const focus = rows.find((r) => r.valuation_date === selected) ?? rows[rows.length - 1];
  if (!focus) return <p>N/A · {t('未保存本地历史', 'No saved history')}</p>;
  const ivLabel = t('快照 ATM IV（本地 BSM）', 'Snapshot ATM IV (local BSM)');
  return (
    <>
      <div>
        {t(
          '截至 B 日，使用存档快照的 ATM IV 与同期 HV20。不同期限口径的 IV 留空。',
          'Through B, saved snapshot ATM IV and trailing HV20. Different term methods leave gaps in IV.',
        )}{' '}
        · {method ?? 'N/A'}
      </div>
      <p>
        <span className="text-sky-700 dark:text-sky-300">● {ivLabel} %</span>　
        <span className="text-amber-700 dark:text-amber-400">● HV20 %</span>
      </p>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={rows}
            margin={{ top: 8, right: 18, left: -14, bottom: 0 }}
            onClick={(s) => {
              if (s?.activeLabel) setSelected(String(s.activeLabel));
            }}
          >
            <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
            <XAxis dataKey="valuation_date" tick={{ fontSize: 11, fill: 'currentColor' }} minTickGap={24} />
            <YAxis unit="%" domain={['auto', 'auto']} tick={{ fontSize: 11, fill: 'currentColor' }} />
            <Tooltip
              contentStyle={{ backgroundColor: theme === 'dark' ? '#0b1424' : '#fff' }}
              formatter={(v) => num(Number(v), 2) + '%'}
            />
            <Line
              dataKey="iv"
              name={ivLabel}
              type="linear"
              stroke={theme === 'dark' ? '#38d5ee' : '#0369a1'}
              dot={{ r: 1.6 }}
              isAnimationActive={false}
            />
            <Line
              dataKey="hv"
              name="HV20"
              type="linear"
              stroke={theme === 'dark' ? '#fbad42' : '#b45309'}
              dot={{ r: 1.6 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="flex flex-wrap gap-2 items-center">
        <select
          aria-label={t('历史观测日', 'History date')}
          className="bg-white dark:bg-slate-900 border border-terminal-border p-1 rounded"
          value={focus.valuation_date}
          onChange={(e) => setSelected(e.target.value)}
        >
          {rows.map((r) => (
            <option key={r.valuation_date}>{r.valuation_date}</option>
          ))}
        </select>
        <span>
          {focus.expiration ?? focus.term_method} · {focus.dte ?? 'N/A'}D · IV{' '}
          {focus.iv == null ? 'N/A' : pct(focus.atm_iv)} · HV20 {pct(focus.hv20)} · VRP{' '}
          {vol(focus.compatible ? (focus.vrp_vol_points ?? null) : null)} vol
        </span>
        <a
          className={action}
          href={`/options?inspect=${encodeURIComponent(study.symbol)}&date=${focus.valuation_date}`}
        >
          {t('回到当日审计', 'Open dated audit')}
        </a>
      </div>
      {!focus.compatible && <p>{reason('incompatible_term_method', t)}</p>}
      {focus.hv == null && <p>HV20 N/A · {t('连续收盘价不足', 'Insufficient consecutive closes')}</p>}
      {focus.iv != null && <SnapshotAudit key={focus.valuation_date} study={study} focus={focus} />}
    </>
  );
}

export function SliceCharts({ view, study, day, history, inspect }: Props) {
  const [depth, setDepth] = useState(false);
  const { t } = useLanguage();
  if (view === 'history') return <History study={study} day={day} history={history} />;
  const slices = day.slices;
  if (!slices.length) return <p>N/A · {reason(day.diagnostic, t)}</p>;
  const keys = Object.keys(study.axis);
  const select = (s: Slice, cols: string[], prev?: Slice) => {
    const title = prev ? `${prev.dte}D → ${s.dte}D` : s.expiration;
    inspect({
      title,
      panels: [{ label: cols.join(' / '), day, legs: prev ? [leg(prev), leg(s)] : [leg(s)], keys: cols }],
    });
  };
  const dtes = slices.map((s) => s.dte);
  const labels = dtes.map((d) => d + 'D');
  const atm = slices.map((s) => percent(s.points.ATM.iv));
  if (view === 'smile') {
    const lines = slices.map((s) => ({
      name: `${s.expiration} · ${s.dte}D`,
      values: keys.map((k) => percent(s.points[k].iv)),
    }));
    const hasDepth = day.has_depth;
    return (
      <>
        <div className="flex justify-between items-center">
          <p>
            {t(
              '点击曲线点或表格数值回查合约。连线只用于阅读。',
              'Select a point or value to inspect quotes. Lines guide the eye.',
            )}
          </p>
          {hasDepth && (
            <button type="button" className={action} aria-pressed={depth} onClick={() => setDepth(!depth)}>
              {depth ? '2D' : '3D'}
            </button>
          )}
        </div>
        <Plot
          labels={keys}
          series={lines}
          unit="%"
          depths={depth && hasDepth ? dtes : undefined}
          pick={(line, i) => select(slices[line], [keys[i]])}
        />
        <div className="overflow-x-auto">
          <table className="w-full text-center whitespace-nowrap">
            <thead>
              <tr>
                <th>DTE</th>
                {keys.map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {slices.map((s) => (
                <tr key={s.expiration}>
                  <th>{s.dte}D</th>
                  {keys.map((k) => (
                    <td key={k}>
                      <button type="button" className={action} onClick={() => select(s, [k])}>
                        {pct(s.points[k].iv)}
                      </button>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </>
    );
  }
  return (
    <>
      <p>
        {t(
          '偏度 = 25Δ 看跌 IV − 25Δ 看涨 IV。远期波动率从上一个真实到期日起算。',
          'Skew = 25Δ put IV − 25Δ call IV. Forward IV starts at the preceding expiry.',
        )}
      </p>
      <Plot
        labels={labels}
        positions={dtes}
        unit="%"
        series={[
          { name: 'ATM IV', values: atm },
          { name: t('远期波动率', 'Forward IV'), values: slices.map((s) => s.forward_vol_pct) },
        ]}
        pick={(line, i) => select(slices[i], ['ATM'], line ? slices[i - 1] : undefined)}
      />
      <Plot
        labels={labels}
        positions={dtes}
        unit="vol"
        series={[{ name: t('25Δ 偏度', '25Δ skew'), values: slices.map((s) => s.skew_vol) }]}
        pick={(_, i) => select(slices[i], ['P25', 'C25'])}
      />
      <div className="overflow-x-auto">
        <table className="w-full text-center whitespace-nowrap">
          <thead>
            <tr>
              <th>{t('到期日', 'Expiry')}</th>
              <th>ATM IV</th>
              <th>25Δ · vol</th>
              <th>{t('区间远期', 'Forward IV')} %</th>
            </tr>
          </thead>
          <tbody>
            {slices.map((s, i) => (
              <tr key={s.expiration}>
                <th>
                  {s.expiration} · {s.dte}D
                </th>
                <td>
                  <button type="button" className={action} onClick={() => select(s, ['ATM'])}>
                    {pct(s.points.ATM.iv)}
                  </button>
                </td>
                <td>
                  <button type="button" className={action} onClick={() => select(s, ['P25', 'C25'])}>
                    {vol(s.skew_vol)}
                  </button>
                </td>
                <td>
                  {i === 0 ? (
                    '–'
                  ) : (
                    <button type="button" className={action} onClick={() => select(s, ['ATM'], slices[i - 1])}>
                      {slices[i - 1].dte}→{s.dte}D · {num(s.forward_vol_pct, 2)} {reason(s.forward_diagnostic, t)}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
