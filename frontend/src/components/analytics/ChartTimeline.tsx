'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { control } from '../ResearchBar';
import { accent, muted, number } from '../OverviewPanels';
import { describe, nameOf, optionLabel, plotUnit, reason, requirements, units, type Study } from '../../lib/charts';
import { chartCsv, chartImage, saveChartFile } from '../../lib/chartExport';

const darkInk = ['#38d6ff', '#ffad52', '#c4a1ff', '#60e6a9', '#ff8098', '#f5ed6c'];
const lightInk = ['#006c9a', '#ac4805', '#7435b1', '#057455', '#bd2150', '#766000'];
const patterns = ['', '8 3', '3 3', '11 3 2 3', '6 3 2 3', '2 2 7 2'];
export const ink = (i: number, dark: boolean) => (dark ? darkInk : lightInk)[i];
const letter = (i: number) => String.fromCharCode(65 + i);
const dayMs = 86400000;
const fromMs = (ms: number) => new Date(ms).toISOString().slice(0, 10);
type Line = { id: number; points: { date: string; value: number | null }[] };

function pathFor(line: Line, x: (day: string) => number, y: (value: number) => number) {
  let d = '',
    pen = false;
  for (const pt of line.points) {
    if (pt.value == null) {
      pen = false;
      continue;
    }
    // A tiny round-capped segment keeps an isolated observation visible between gaps.
    d += (pen ? 'L' : 'M') + x(pt.date).toFixed(2) + ' ' + y(pt.value).toFixed(2) + (pen ? '' : 'h0.1');
    pen = true;
  }
  return d;
}

export function ChartTimeline({ data, range }: { data: Study; range: (start: string, end: string) => void }) {
  const { t, locale } = useLanguage();
  const dark = useTheme().theme === 'dark';
  const svg = useRef<SVGSVGElement>(null);
  const [width, setWidth] = useState(960);
  const [hover, setHover] = useState('');
  const [drag, setDrag] = useState('');
  const [failed, setFailed] = useState(false);
  const { params, pair } = data;
  const fg = dark ? '#a5b9d1' : '#3b5269',
    bg = dark ? '#070e1b' : '#fff',
    grid = dark ? '#23344b' : '#dbe5ee';
  const start = Date.parse(data.start),
    end = Date.parse(data.end),
    span = Math.max(dayMs, end - start);
  const left = 64,
    right = width - 16,
    plot = right - left;
  const x = (d: string) => left + ((Date.parse(d) - start) / span) * plot;
  const color = (id: number) => (id < 0 ? (dark ? '#7dd3fc' : '#0369a1') : ink(id, dark));
  const eventColor = {
    planned: dark ? '#fbbf24' : '#a16207',
    published: dark ? '#34d399' : '#047857',
    annotation: dark ? '#d8b4fe' : '#7e22ce',
  };
  const [auditOpen, setAuditOpen] = useState(false);
  const latest = useMemo(
    () =>
      data.series.reduce((last, s) => {
        const point = s.points
          .slice()
          .reverse()
          .find((p) => p.raw != null);
        return point && point.date > last ? point.date : last;
      }, ''),
    [data],
  );
  const cursor = hover || latest || data.end;
  const stats = pair?.rolling.find((p) => p.date === cursor);
  const events = data.events.filter((e) => e.date === cursor);
  useEffect(() => {
    const el = svg.current?.parentElement;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(230, Math.floor(entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const panels = useMemo(() => {
    const groups = new Map<string, Line[]>();
    data.series.forEach((s, id) => {
      const unit = plotUnit(s, data.params);
      if (!groups.has(unit)) groups.set(unit, []);
      groups.get(unit)!.push({ id, points: s.points });
    });
    if (data.pair) groups.set('r', [{ id: -1, points: data.pair.rolling.map((p) => ({ date: p.date, value: p.r })) }]);
    return Array.from(groups, ([unit, lines]) => {
      const vals = lines.flatMap((line) => line.points.flatMap((p) => (p.value == null ? [] : [p.value])));
      const min = vals.length ? Math.min(...vals) : 0,
        max = vals.length ? Math.max(...vals) : 0;
      const pad = (max - min) * 0.07 || Math.abs(min) * 0.05 || 1;
      const lo = unit === 'r' ? -1 : min - pad,
        hi = unit === 'r' ? 1 : max + pad;
      return { unit, lines, lo, hi, empty: !vals.length };
    });
  }, [data]);
  const band = panels.length === 1 ? 260 : 166;
  const height = panels.length * band + 58;
  const position = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = (((e.clientX - rect.left) * width) / rect.width - left) / plot;
    return fromMs(start + Math.round((Math.max(0, Math.min(1, ratio)) * (end - start)) / dayMs) * dayMs);
  };
  const download = async (format: 'png' | 'csv') => {
    setFailed(false);
    try {
      const file =
        format === 'csv'
          ? new Blob([chartCsv(data, locale)], { type: 'text/csv;charset=utf-8' })
          : await chartImage(svg.current!, data, locale);
      await saveChartFile(file, format);
    } catch {
      setFailed(true);
    }
  };
  const axis = (n: number) =>
    Math.abs(n) >= 1e5 || (n && Math.abs(n) < 0.001) ? n.toExponential(1) : String(Number(n.toPrecision(4)));
  return (
    <>
      <section className="terminal-panel min-w-0 rounded-xl p-3">
        <div className="flex flex-wrap items-center gap-2">
          <time className={'font-mono text-sm font-bold ' + accent}>{cursor}</time>
          <span className={muted}>{t('拖动选区 · 方向键逐日查看', 'Drag to zoom · Arrow keys move one day')}</span>
          <div className="ml-auto flex gap-2">
            {(['csv', 'png'] as const).map((f) => (
              <button className={control + ' hover:border-sky-500'} key={f} onClick={() => download(f)}>
                {t('导出', 'Export')} {f.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        {failed && <p role="alert">{t('无法生成导出文件', 'Unable to export file')}</p>}
        <div className="my-2 flex flex-wrap gap-x-4 gap-y-1 font-mono">
          {data.series.map((s, i) => {
            const p = s.points.find((pt) => pt.date === cursor);
            return (
              <span key={s.key} style={{ color: color(i) }} title={s.source}>
                <b>{letter(i)}</b> {s.symbol} {number(p?.value ?? null, ' ' + plotUnit(s, params), 4)}
                {p?.n != null && ' n=' + p.n} {reason(t, p?.reason)}
              </span>
            );
          })}
          {pair && (
            <span>
              r {number(stats?.r ?? null, '', 3)} · n={stats?.n ?? 'N/A'} {reason(t, stats?.reason)}
            </span>
          )}
        </div>
        <div className="min-w-0 overflow-hidden rounded-md border border-terminal-border">
          <svg
            ref={svg}
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            tabIndex={0}
            role="img"
            aria-label={t('共享时间轴与滚动相关', 'Shared timeline and rolling correlation')}
            style={{
              touchAction: 'pan-y',
              cursor: 'crosshair',
              fontFamily: 'monospace',
              fontSize: 11,
              display: 'block',
            }}
            onPointerDown={(e) => {
              e.currentTarget.setPointerCapture(e.pointerId);
              setDrag(position(e));
              setHover(position(e));
            }}
            onPointerMove={(e) => setHover(position(e))}
            onPointerCancel={() => setDrag('')}
            onPointerUp={(e) => {
              const d = position(e);
              if (drag && drag !== d) range(drag < d ? drag : d, drag < d ? d : drag);
              setDrag('');
            }}
            onKeyDown={(e) => {
              if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
                e.preventDefault();
                setHover(
                  fromMs(Math.min(end, Math.max(start, Date.parse(cursor) + (e.key === 'ArrowLeft' ? -dayMs : dayMs)))),
                );
              }
            }}
          >
            <rect width="100%" height="100%" fill={bg} />
            {data.events.map((e, i) => (
              <g key={i}>
                <line
                  x1={x(e.date)}
                  x2={x(e.date)}
                  y1={20}
                  y2={height - 30}
                  stroke={eventColor[e.kind]}
                  opacity=".21"
                  strokeDasharray="3 5"
                />
                <circle
                  cx={x(e.date)}
                  cy={e.kind === 'planned' ? 6 : e.kind === 'published' ? 13 : 20}
                  r="3"
                  fill={eventColor[e.kind]}
                />
              </g>
            ))}
            {panels.map(({ unit, lo, hi, lines, empty }, idx) => {
              const top = 42 + idx * band,
                h = band - 36;
              const y = (n: number) => top + ((hi - n) / (hi - lo)) * h;
              return (
                <g key={unit}>
                  <text x="8" y={top - 10} fill={fg}>
                    {unit}
                  </text>
                  {lines.map(({ id }, i) => (
                    <g key={id}>
                      <line
                        x1={left + i * 36}
                        x2={left + 16 + i * 36}
                        y1={top - 13}
                        y2={top - 13}
                        stroke={color(id)}
                        strokeWidth={2}
                        strokeDasharray={patterns[id]}
                      />
                      <text fill={color(id)} x={left + 19 + i * 36} y={top - 9}>
                        {id < 0 ? 'r' : letter(id)}
                      </text>
                    </g>
                  ))}
                  {[0, 0.5, 1].map((frac) => (
                    <g key={frac}>
                      <line x1={left} x2={right} y1={top + frac * h} y2={top + frac * h} stroke={grid} />
                      {!empty && (
                        <text x={left - 6} y={top + frac * h + 4} textAnchor="end" fill={fg}>
                          {axis(hi - (hi - lo) * frac)}
                        </text>
                      )}
                    </g>
                  ))}
                  {empty && (
                    <text x={left + plot / 2} y={top + h * 0.5 - 8} textAnchor="middle" fill={fg}>
                      N/A
                    </text>
                  )}
                  {lines.map((line) => {
                    const v = line.points.find((p) => p.date === cursor)?.value;
                    return (
                      <g key={line.id}>
                        <path
                          data-curve={line.id}
                          d={pathFor(line, x, y)}
                          stroke={color(line.id)}
                          fill="none"
                          strokeWidth="2.2"
                          strokeLinecap="round"
                          strokeDasharray={patterns[line.id]}
                        />
                        {v != null && <circle r={4} cx={x(cursor)} cy={y(v)} stroke={bg} fill={color(line.id)} />}
                      </g>
                    );
                  })}
                </g>
              );
            })}
            {drag && (
              <rect
                x={Math.min(x(drag), x(cursor))}
                y="0"
                height={height - 28}
                width={Math.abs(x(cursor) - x(drag))}
                fill="#38bdf8"
                opacity=".16"
              />
            )}
            <line x1={x(cursor)} x2={x(cursor)} y1="19" y2={height - 25} stroke={fg} strokeDasharray="4 3" />
            <text x={left} y={height - 8} fill={fg}>
              {data.start}
            </text>
            {width > 530 && (
              <text x={left + plot / 2} y={height - 8} textAnchor="middle" fill={fg}>
                {fromMs((start + end) / 2)}
              </text>
            )}
            {data.end !== data.start && (
              <text x={right} y={height - 8} textAnchor="end" fill={fg}>
                {data.end}
              </text>
            )}
          </svg>
        </div>
        {params.events && (
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
            {(['planned', 'published', 'annotation'] as const).map((kind) => (
              <span key={kind} style={{ color: eventColor[kind] }}>
                ● {describe(t, kind)}
              </span>
            ))}
            {events.map((e, i) => (
              <b key={i}>
                {t(e.title_zh, e.title)} {e.stamp}
              </b>
            ))}
            <details className="w-full">
              <summary className={'cursor-pointer ' + muted}>
                {t('区间事件', 'Range events')} ({data.events.length}) ·{' '}
                {data.mode === 'latest'
                  ? t('计划日不代表公布，缺少公布证据时为 N/A', 'Schedule only. Unverified publication dates are N/A')
                  : t('历史模式不载入当前日历与注释', 'Current schedules and notes excluded from history')}
              </summary>
              <div className="max-h-44 overflow-auto">
                {data.events.map((e, i) => (
                  <button
                    key={i}
                    className="block py-1 text-left hover:underline"
                    onClick={() => setHover(e.date)}
                    style={{ color: eventColor[e.kind] }}
                  >
                    {e.date} · {describe(t, e.kind)} · {t(e.title_zh, e.title)} {e.stamp}
                  </button>
                ))}
              </div>
            </details>
          </div>
        )}
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {data.series.map((s, i) => {
            const valid = s.points.filter((p) => p.value != null);
            const last = valid[valid.length - 1];
            const problem = s.reason || (!last && s.points.find((p) => p.raw != null)?.reason);
            return (
              <div key={s.key} className="rounded border border-terminal-border p-2 leading-5">
                <div className="flex flex-wrap justify-between gap-x-2 font-semibold" style={{ color: color(i) }}>
                  <span>
                    {letter(i)} · {nameOf(s, locale)} · {describe(t, s.frequency)} · {units[s.unit]}
                  </span>
                  <span>
                    {last?.date} {number(last?.value ?? null, ' ' + plotUnit(s, params), 4)}
                  </span>
                </div>
                <p className={muted}>
                  {s.method_version} {s.term_method} · {s.module === 'options' ? optionLabel(t) : s.source} · n=
                  {valid.length}/{s.points.length}
                  {s.base_date && ' · ' + t('基期 ', 'Base ') + s.base_date}
                </p>
                {problem && (
                  <p className="text-amber-800 dark:text-amber-300">
                    N/A · {reason(t, problem)}
                    {s.reason && ' · ' + requirements(s, t)}
                  </p>
                )}
                {s.warning && s.warning !== problem && <p>{reason(t, s.warning)}</p>}
              </div>
            );
          })}
        </div>
      </section>
      {pair && (
        <section className="terminal-panel rounded-xl p-3">
          <h3 className="text-sm font-semibold">
            {t('滚动相关与领先滞后', 'Rolling correlation and lead–lag')} · {describe(t, params.basis)} ·{' '}
            {describe(t, pair.frequency)}
          </h3>
          <p className={'my-1 leading-5 ' + muted}>
            X = A · Y = B · r(Xₜ, Yₜ₊ₖ) ·{' '}
            {t(
              '正值 k 表示 X 领先，负值表示 Y 领先。按原序列配对，无填充或插值。相关不代表因果。',
              'Positive k means X leads, negative k means Y leads. Raw inputs only, no fill or interpolation. Correlation is not causation.',
            )}
          </p>
          <p className={muted}>
            {t('滚动窗', 'Window')} {params.window} · min n={data.minimum} ·{' '}
            {pair.frequency === 'daily'
              ? t('共同交易日', 'Common sessions')
              : data.series.slice(0, 2).every((s) => s.frequency === 'weekly')
                ? t('同一 ISO 周，保留各自观测日', 'Same ISO week, actual dates retained')
                : t('日频仅在周度观测当日取值', 'Daily sampled on the weekly observation date')}
            {params.basis === 'return' && t(' · 前值为零时收益率 N/A', ' · Returns after zero are N/A')}
          </p>
          <div className="my-3 flex gap-1.5 overflow-x-auto pb-1">
            {pair.lags.map((p) => (
              <div
                key={p.lag}
                className="min-w-[76px] flex-1 rounded border border-terminal-border bg-terminal-bg p-2 text-center font-mono"
                title={reason(t, p.reason)}
              >
                <div className={muted}>
                  k={p.lag > 0 ? '+' : ''}
                  {p.lag}
                </div>
                <div className="relative my-2 h-8 border-b border-terminal-border">
                  <div className="absolute left-0 top-1/2 h-px w-full bg-slate-500/40" />
                  {p.r != null && (
                    <div
                      className={'absolute inset-x-2 ' + (p.r < 0 ? 'top-1/2 bg-amber-500' : 'bottom-1/2 bg-sky-500')}
                      style={{ height: Math.abs(p.r) * 50 + '%' }}
                    />
                  )}
                </div>
                <b>{number(p.r, '', 3)}</b>
                <div className={muted}>n={p.n}</div>
              </div>
            ))}
          </div>
          <div className={muted}>
            {Array.from(new Set(pair.lags.map((l) => l.reason).filter(Boolean)))
              .map((r) => reason(t, r))
              .join(' · ')}
          </div>
          <details onToggle={(e) => setAuditOpen(e.currentTarget.open)}>
            <summary className={'cursor-pointer py-1 ' + accent}>
              {t('逐窗复核', 'Window audit')} · {pair.rolling.length}
            </summary>
            {auditOpen && (
              <div className="max-h-64 overflow-auto">
                <table className="w-full whitespace-nowrap text-right font-mono">
                  <thead className="sticky top-0 bg-terminal-card">
                    <tr>
                      {[t('窗口', 'Window'), 'X', 'Y', 'r', 'n', t('状态', 'Status')].map((c) => (
                        <th className="p-2" key={c}>
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {pair.rolling
                      .slice()
                      .reverse()
                      .map((r) => (
                        <tr key={r.date} className="border-t border-terminal-border [&>td]:p-2">
                          <td>
                            <button className={accent} onClick={() => setHover(r.date)}>
                              {r.start} → {r.date}
                            </button>
                          </td>
                          <td>
                            {r.x_date} · {number(r.x, '', 5)} {reason(t, r.x_reason)}
                          </td>
                          <td>
                            {r.y_date} · {number(r.y, '', 5)} {reason(t, r.y_reason)}
                          </td>
                          <td>{number(r.r, '', 3)}</td>
                          <td>{r.n}</td>
                          <td>{reason(t, r.reason) || '✓'}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            )}
          </details>
        </section>
      )}
    </>
  );
}
