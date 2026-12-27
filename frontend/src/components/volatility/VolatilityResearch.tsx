import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronRight, Grid3X3 } from 'lucide-react';
import type { HistoricalSkewPoint } from '../../types/dashboard';
import { caption, loadStudy, pct, reason, Row, Study, vol } from '../../lib/volatilityResearch';
import { useLanguage } from '../LanguageProvider';
import { Evidence, SurfaceEvidence } from './SurfaceEvidence';
import { SliceCharts } from './SliceCharts';

type Props = { symbol: string; asOf: string; history: HistoricalSkewPoint[] };
type Mode = 'fixed_dte' | 'same_expiry';
export type View = 'heat' | 'smile' | 'term' | 'history';
export type Selection = { title: string; panels: Evidence[] };
const selectClass = 'rounded border border-terminal-border bg-white dark:bg-slate-900 px-2 py-1.5';
const buttonClass =
  'px-2.5 py-1.5 rounded border border-terminal-border hover:border-cyan-500 aria-pressed:bg-sky-100 dark:aria-pressed:bg-cyan-950 aria-pressed:text-sky-800 dark:aria-pressed:text-cyan-300';
const rowHeading = 'sticky left-0 bg-slate-50 dark:bg-[#0b1424]';

function Heatmap({
  study,
  mode,
  inspect,
  active,
}: {
  study: Study;
  mode: Mode;
  inspect: (selection: Selection) => void;
  active?: string;
}) {
  const { t } = useLanguage();
  const rows = study[mode];
  const columns = Object.keys(study.axis);
  const max = Math.max(
    0,
    ...rows.flatMap((row) =>
      Object.values(row.cells).map((cell) => (cell.change_vol == null ? 0 : Math.abs(cell.change_vol))),
    ),
  );
  const dayA = study.date_a ? study.days[study.date_a] : undefined;
  const dayB = study.days[study.date_b];
  const cellButton = (row: Row, key: string) => {
    const cell = row.cells[key];
    const x = cell.change_vol;
    const title = [caption(row.target), key, vol(x) + ' vol'].join(' · ');
    const hint = [
      title,
      'A ' + (study.date_a ?? 'N/A') + ' ' + (reason(cell.diagnostic_a, t) || pct(cell.iv_a)),
      'B ' + study.date_b + ' ' + (reason(cell.diagnostic_b, t) || pct(cell.iv_b)),
      reason(study.diagnostic, t),
      t('本地 BSM 估算 IV / Δ', 'Local BSM IV / Δ'),
    ]
      .filter(Boolean)
      .join(' · ');
    const tint =
      x == null || x === 0
        ? undefined
        : {
            backgroundColor: `rgba(${x > 0 ? '244,63,94' : '14,165,233'},${0.09 + (0.37 * Math.abs(x)) / max})`,
          };
    return (
      <td key={key}>
        <button
          type="button"
          title={hint}
          aria-label={hint}
          aria-pressed={active === title}
          data-coordinate={caption(row.target) + '/' + key}
          style={tint}
          className={`w-full rounded px-1 py-2.5 border border-transparent hover:border-cyan-500 aria-pressed:border-cyan-500
          ${
            x == null
              ? 'border-dashed !border-slate-300 dark:!border-slate-700 text-slate-500 dark:text-slate-400'
              : 'bg-slate-200 dark:bg-slate-700 text-slate-950 dark:text-white font-bold'
          }`}
          onClick={() =>
            inspect({
              title,
              panels: [
                { label: 'A', day: dayA, legs: row.legs_a, keys: [key], iv: cell.iv_a, issue: cell.diagnostic_a },
                { label: 'B', day: dayB, legs: row.legs_b, keys: [key], iv: cell.iv_b, issue: cell.diagnostic_b },
              ],
            })
          }
        >
          {vol(x)}
        </button>
      </td>
    );
  };

  return (
    <>
      <div className="flex flex-wrap justify-between gap-2">
        <span>{t('变化 = 100 × (IV B − IV A) · 波动率点', 'Change = 100 × (IV B − IV A) · vol points')}</span>
        <span className="flex gap-2 items-center">
          <span className="text-sky-700 dark:text-sky-300">− {t('下降', 'Lower')}</span>
          <span className="w-24 h-2 rounded bg-gradient-to-r from-sky-500 via-slate-400 to-rose-500" />
          <span className="text-rose-700 dark:text-rose-300">+ {t('上升', 'Higher')}</span>
          {max > 0 && '±' + vol(max).slice(1)}
        </span>
      </div>
      {study.diagnostic && (
        <div role="status" className="text-amber-700 dark:text-amber-400">
          N/A · {reason(study.diagnostic, t)}
        </div>
      )}
      {!dayA && (
        <p>
          {t(
            '缺少更早存档。可手动选择同日核对零变化。',
            'No earlier archive. Select the same date to verify a zero change.',
          )}
        </p>
      )}
      {rows.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[540px] table-fixed text-center border-separate border-spacing-1 tabular-nums">
            <thead>
              <tr>
                <th className={rowHeading + (mode === 'fixed_dte' ? ' w-16' : ' w-[110px]')}>
                  {mode === 'fixed_dte' ? 'DTE' : t('到期日', 'Expiry')}
                </th>
                {columns.map((key) => (
                  <th key={key} className="py-1">
                    {key}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.target}>
                  <th scope="row" className={rowHeading + ' font-normal'}>
                    {caption(row.target)}
                    {mode === 'same_expiry' && (
                      <span className="block text-[11px] text-slate-500 dark:text-slate-400">
                        A {row.legs_a[0]?.dte ?? '–'} / B {row.legs_b[0]?.dte ?? '–'} D
                      </span>
                    )}
                  </th>
                  {columns.map((key) => cellButton(row, key))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>N/A · {reason('missing_expiration', t)}</p>
      )}
      <p>
        {t(
          '点选任意格查看两日报价。虚线 N/A 表示证据不足，灰色 0.00 表示有效零变化。',
          'Select a cell for both quote sets. Dashed N/A means unavailable. Gray 0.00 is a measured zero.',
        )}
      </p>
    </>
  );
}

export function VolatilityResearch({ symbol, asOf, history }: Props) {
  const { t } = useLanguage();
  const [open, setOpen] = useState(false);
  const [dates, setDates] = useState({ a: '', b: asOf });
  const [study, setStudy] = useState<Study | null>(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState<View>('heat');
  const [mode, setMode] = useState<Mode>('fixed_dte');
  const [selection, setSelection] = useState<Selection | null>(null);
  const audit = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setFailed(false);
    loadStudy(symbol, asOf, dates.a, dates.b, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setStudy(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [open, symbol, asOf, dates]);
  useEffect(() => {
    if (selection) audit.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [selection]);
  const changeDates = (a: string, b: string) => {
    setSelection(null);
    setStudy(null);
    setDates({ a, b });
  };
  const views: [View, string][] = [
    ['heat', t('双日热图', 'IV change')],
    ['smile', t('多期限微笑', 'Smiles')],
    ['term', t('期限结构', 'Term structure')],
    ['history', t('IV 与已实现波动率', 'IV vs realized')],
  ];
  const choices = Array.from(new Set([asOf, ...(study?.archive_dates ?? [])]))
    .sort()
    .reverse();
  const dayB = study?.days[study.date_b];
  const picker = (field: 'A' | 'B') => {
    if (!study) return null;
    const value = field === 'A' ? study.date_a : study.date_b;
    const issue = value && study.days[value]?.diagnostic;
    return (
      <label className="flex flex-wrap items-center gap-2">
        {field}
        <select
          className={selectClass}
          aria-label={t('估值日 ', 'Observation ') + field}
          value={value ?? ''}
          onChange={(e) =>
            field === 'A'
              ? changeDates(e.target.value, study.date_b)
              : changeDates(study.date_a ?? '', e.target.value)
          }
        >
          {!value && (
            <option disabled value="">
              N/A
            </option>
          )}
          {choices.map((d) => (
            <option key={d} value={d}>
              {d}
              {study.archive_dates.includes(d) ? '' : ' · N/A'}
            </option>
          ))}
        </select>
        {issue && <span className="text-amber-700 dark:text-amber-400">{reason(issue, t)}</span>}
      </label>
    );
  };
  return (
    <section className="rounded-lg bg-slate-50 dark:bg-[#0b1424] border border-sky-300 dark:border-cyan-900/80 text-xs">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
          setSelection(null);
          setStudy(null);
        }}
        className="w-full p-3.5 flex items-center gap-2 font-semibold text-sm text-sky-800 dark:text-cyan-300"
      >
        <Grid3X3 size={16} />
        {t('波动率研究', 'Volatility research')}
        <span className="ml-auto text-xs font-normal">{t('双日 IV 变化', 'Two-date IV change')}</span>
        {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
      </button>
      {open && (
        <div className="px-3.5 pb-4 space-y-3">
          {failed ? (
            <button type="button" className={buttonClass} onClick={() => changeDates(dates.a, dates.b)}>
              {t('研究数据读取失败，点击重试', 'Study unavailable. Retry')}
            </button>
          ) : !study || !dayB ? (
            <p role="status">{t('正在核验本地报价…', 'Checking saved quotes…')}</p>
          ) : (
            <>
              <div className="flex justify-between flex-wrap gap-2 text-slate-600 dark:text-slate-400">
                <span>
                  {study.data_label} · {t('本地 BSM 估算 IV / Δ', 'Local BSM IV / Δ')}
                </span>
                <span>
                  {study.version} · {study.archive_dates.length} {t('个存档日', 'archived dates')}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {views.map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className={buttonClass}
                    aria-pressed={view === id}
                    onClick={() => {
                      setView(id);
                      setSelection(null);
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-3 items-center">
                {view === 'heat' && picker('A')}
                {picker('B')}
                {view === 'heat' && (
                  <select
                    aria-label={t('到期规则', 'Expiry rule')}
                    className={selectClass}
                    value={mode}
                    onChange={(e) => {
                      setMode(e.target.value as Mode);
                      setSelection(null);
                    }}
                  >
                    <option value="fixed_dte">{t('固定剩余期限', 'Fixed DTE')}</option>
                    <option value="same_expiry">{t('相同真实到期日', 'Same listed expiry')}</option>
                  </select>
                )}
              </div>
              {view !== 'history' && (
                <div className="leading-relaxed text-slate-600 dark:text-slate-400">
                  {t(
                    'P / C 为看跌 / 看涨现货 |Δ| × 100，ATM 取 K = F。',
                    'P / C = put / call spot |Δ| × 100. ATM uses K = F. ',
                  )}
                  {view === 'heat' &&
                    (mode === 'fixed_dte'
                      ? t(
                          '两日分别按相同 DTE 对总方差做时间插值，禁止外推。',
                          'Interpolate total variance to the same DTE on each day. No extrapolation.',
                        )
                      : t(
                          '仅匹配相同到期日，剩余天数随日期变化。',
                          'Match the listed expiry exactly. Remaining days roll.',
                        ))}
                </div>
              )}
              {view === 'heat' ? (
                <Heatmap study={study} mode={mode} inspect={setSelection} active={selection?.title} />
              ) : (
                <SliceCharts
                  key={view}
                  view={view}
                  study={study}
                  day={dayB}
                  history={history}
                  inspect={setSelection}
                />
              )}
              {selection && (
                <div ref={audit} className="space-y-2 scroll-mt-32" aria-live="polite">
                  <h4 className="font-bold text-sm">
                    {t('报价回查', 'Quote evidence')} · {selection.title}
                  </h4>
                  <div className={selection.panels.length > 1 ? 'grid sm:grid-cols-2 gap-2' : ''}>
                    {selection.panels.map((panel) => (
                      <SurfaceEvidence key={panel.label} {...panel} />
                    ))}
                  </div>
                </div>
              )}
              <p className="text-slate-600 dark:text-slate-400">
                {t(
                  '报价、局部价差、凸性与日历检查仅覆盖所用邻域，不保证整张曲面无套利。',
                  'Quote, vertical, convexity and calendar checks are local. They do not certify an arbitrage-free surface.',
                )}
              </p>
            </>
          )}
        </div>
      )}
    </section>
  );
}
