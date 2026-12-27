'use client';

import { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { Report, Stats } from '../../lib/eventStudy';
import { reasons } from '../../lib/pairReasons';
import { useLanguage } from '../LanguageProvider';
import { useTheme } from '../ThemeProvider';

const highlight = 'text-sky-700 dark:text-cyan-300';
const heading = 'text-sm font-bold text-slate-900 dark:text-slate-100';
const table =
  'w-full text-right whitespace-nowrap [&_td]:px-2 [&_td]:py-2 [&_th]:px-2 [&_th]:py-2 [&_tr]:border-b [&_tr]:border-terminal-border';
const frame = 'rounded-lg border border-terminal-border bg-terminal-bg p-3';
const pct = (v: number | null) => (v == null ? 'N/A' : v.toFixed(2) + '%');
const interval = (values: number[] | null) => (values ? values.map(pct).join(' … ') : 'N/A');
const labels: Record<string, [string, string]> = {
  ...reasons,
  no_hit: ['未触发', 'No hit'],
  unknown_prior: ['前一日不可判定', 'Unknown prior state'],
  continuing: ['持续触发', 'Continuing'],
  cooldown: ['冷却期', 'Cooldown'],
  invalid_term: ['期限证据不足', 'Invalid tenors'],
  missing_rank: ['排名不可用', 'Missing rank'],
  unmapped_issuer: ['无发行人映射', 'No issuer mapping'],
  path_gap: ['路径缺价', 'Path gap'],
  missing_entry: ['缺入场价', 'Missing entry'],
  missing_exit: ['缺退出价', 'Missing exit'],
  missing_benchmark_entry: ['缺基准入场价', 'Benchmark entry missing'],
  missing_benchmark_exit: ['缺基准退出价', 'Benchmark exit missing'],
  entry_after_cutoff: ['入场超截止', 'Entry beyond cutoff'],
  exit_after_cutoff: ['退出超截止', 'Exit beyond cutoff'],
  cross_boundary: ['跨边界剔除', 'Purged at boundary'],
};
function useReasons() {
  const { t } = useLanguage();
  const reason = (key: string) => t(...(labels[key] ?? [key, key]));
  const counts = (items: Record<string, number>) =>
    Object.entries(items)
      .map(([k, n]) => reason(k) + ' × ' + n)
      .join(' · ');
  return { reason, counts };
}

function Metrics({ rows, benchmark }: { rows: { label: string; range?: string; stats: Stats }[]; benchmark: string }) {
  const { t } = useLanguage();
  const { counts } = useReasons();
  return (
    <div className="overflow-x-auto" tabIndex={0}>
      <table className={table + ' [&_th]:whitespace-normal [&_th]:min-w-20 [&_th:first-child]:text-left'}>
        <thead className="bg-terminal-bg">
          <tr>
            {[
              t('窗口', 'Window'),
              t('有效 / 事件', 'Valid / events'),
              t('均值', 'Mean'),
              t('95% 区间 · 组数', '95% CI · clusters'),
              t('中位数', 'Median'),
              t('下跌占比', 'Down share'),
              t('超额', 'Excess') + ' vs ' + benchmark + ' · n',
              t('超额 95% 区间 · 组数', 'Excess 95% CI · clusters'),
              t('平均最大回撤', 'Mean max DD') + ' · n',
              t('跳过与缺口', 'Skips and gaps'),
            ].map((v) => (
              <th key={v}>{v}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ label, range, stats: s }) => (
            <tr key={label}>
              <td className="text-left font-semibold">
                {label}
                {range && (
                  <span className="block max-w-32 whitespace-normal text-[11px] font-normal text-slate-600 dark:text-slate-400 md:max-w-none">
                    {range}
                  </span>
                )}
              </td>
              <td>
                {s.samples} / {s.events}
              </td>
              <td className={highlight + ' font-bold'}>{pct(s.mean_pct)}</td>
              <td>
                {interval(s.mean_ci95)} · {s.clusters}
              </td>
              <td>{pct(s.median_pct)}</td>
              <td>{pct(s.down_pct)}</td>
              <td>
                {pct(s.mean_excess_pct)} · {s.excess_samples}
              </td>
              <td>
                {interval(s.excess_ci95)} · {s.excess_clusters}
              </td>
              <td>
                {pct(s.mean_drawdown_pct)} · {s.drawdown_samples}
              </td>
              <td className="min-w-48 max-w-xs whitespace-normal text-left text-amber-800 dark:text-amber-300">
                {counts({ ...s.skipped, ...s.diagnostics }) || '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function histogram(report: Report, h: number) {
  const values = report.events.map((e) => e.outcomes[h].return_pct).filter((v): v is number => v != null);
  if (!values.length) return [];
  const lo = values.reduce((a, b) => Math.min(a, b)),
    hi = values.reduce((a, b) => Math.max(a, b));
  if (lo === hi) return [{ label: pct(lo), n: values.length }];
  const count = Math.min(12, Math.ceil(Math.sqrt(values.length)));
  const width = (hi - lo) / count;
  const bins = Array.from({ length: count }, (_, i) => ({
    label: pct(lo + i * width) + ' … ' + pct(lo + (i + 1) * width),
    n: 0,
  }));
  values.forEach((x) => {
    bins[Math.min(count - 1, Math.floor((x - lo) / width))].n++;
  });
  return bins;
}

function Charts({ report, h }: { report: Report; h: number }) {
  const { t } = useLanguage();
  const dark = useTheme().theme === 'dark';
  const axis = dark ? '#94a3b8' : '#475569',
    grid = dark ? '#24364c' : '#dbe4ee',
    cyan = dark ? '#22d3ee' : '#0369a1';
  const style = { backgroundColor: dark ? '#091122' : '#fff', borderColor: axis, borderRadius: 6 };
  const bins = useMemo(() => histogram(report, h), [report, h]);
  const path = report.path.filter((p) => Math.abs(p.offset) <= h);
  const empty = (
    <p className="grid h-52 place-items-center">N/A · {t('没有可计算的价格样本', 'No eligible price samples')}</p>
  );
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <section className={frame + ' min-w-0'}>
        <h4 className={heading}>{t('事件前后累计收益 · T = 0', 'Cumulative returns around event · T = 0')}</h4>
        <p>
          {t(
            '相对信号日收盘的均值，仅描述走势。每侧止于首个缺口，样本数随日期变化。',
            'Mean relative to the signal close, descriptive only. Each side stops at a gap. Counts vary by offset.',
          )}
        </p>
        {path.some((p) => p.samples) ? (
          <div className="h-56">
            <ResponsiveContainer>
              <LineChart data={path} margin={{ top: 14, right: 15, bottom: 0, left: 0 }}>
                <CartesianGrid vertical={false} stroke={grid} />
                <XAxis dataKey="offset" stroke={axis} tickFormatter={(x) => (x === 0 ? 'T' : String(x))} />
                <YAxis stroke={axis} unit="%" width={64} tickFormatter={(x) => x.toFixed(1)} />
                <ReferenceLine x={0} stroke={axis} strokeDasharray="4 4" />
                <ReferenceLine y={0} stroke={axis} />
                <Tooltip
                  contentStyle={style}
                  formatter={(value, _name, item) => [
                    pct(Number(value)) + ' · n=' + item.payload.samples,
                    t('描述均值', 'Mean path'),
                  ]}
                />
                <Line
                  type="linear"
                  dataKey="mean_pct"
                  stroke={cyan}
                  dot={{ r: 1.7 }}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          empty
        )}
      </section>
      <section className={frame + ' min-w-0'}>
        <h4 className={heading}>
          {t('入场后收益分布', 'Post-entry return distribution')} · {h}D
        </h4>
        <p>
          {t(
            '横轴为收益区间下限，纵轴为事件数。仅纳入两端都有价格的窗口。',
            'Bins start at the labeled return. Counts include only events with both endpoint prices.',
          )}
        </p>
        {bins.length ? (
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={bins} margin={{ top: 14, right: 15, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={grid} />
                <XAxis dataKey="label" stroke={axis} tickFormatter={(s) => s.split(' ')[0]} />
                <YAxis stroke={axis} allowDecimals={false} width={45} />
                <Tooltip contentStyle={style} cursor={{ fill: grid }} />
                <Bar
                  dataKey="n"
                  name={t('事件数', 'Events')}
                  maxBarSize={60}
                  fill={cyan}
                  radius={[3, 3, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          empty
        )}
      </section>
    </div>
  );
}

function Ledger({ report, h, origin }: { report: Report; h: number; origin: string | null }) {
  const { t } = useLanguage();
  const { reason } = useReasons();
  const [page, setPage] = useState(0);
  const events = useMemo(
    () =>
      report.events
        .slice()
        .reverse()
        .sort((a, b) => Number(b.signal_date === origin) - Number(a.signal_date === origin)),
    [report.events, origin],
  );
  const size = 50;
  return (
    <section>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h4 className={heading}>
          {t('事件明细', 'Event ledger')} · {h}D · {events.length}
        </h4>
        {events.length > size && (
          <div className="flex gap-3">
            <button disabled={!page} className="disabled:opacity-40" onClick={() => setPage(page - 1)}>
              ← {t('上一页', 'Previous')}
            </button>
            {page + 1} / {Math.ceil(events.length / size)}
            <button
              disabled={(page + 1) * size >= events.length}
              className="disabled:opacity-40"
              onClick={() => setPage(page + 1)}
            >
              {t('下一页', 'Next')} →
            </button>
          </div>
        )}
      </div>
      <div className="mt-2 max-h-96 overflow-auto" tabIndex={0}>
        <table className={table}>
          <thead className="sticky top-0 bg-terminal-bg">
            <tr>
              {[
                t('标的', 'Symbol'),
                t('信号日', 'Signal date'),
                t('估计首次可知 ET', 'First known ET · est.'),
                t('计划入场 ET', 'Entry ET'),
                t('计划退出', 'Exit date'),
                t('入场 → 退出', 'Entry → exit'),
                t('毛收益', 'Gross'),
                t('报告收益', 'Reported'),
                report.parameters.benchmark,
                t('超额', 'Excess'),
                t('最大回撤', 'Max DD'),
                t('缺口与跳过原因', 'Gaps and skips'),
                t('计算证据', 'Inputs'),
              ].map((name, i) => (
                <th key={i}>{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {events.slice(page * size, (page + 1) * size).map((e) => {
              const o = e.outcomes[h];
              return (
                <tr key={e.symbol + e.signal_date} className={e.signal_date === origin ? 'bg-sky-500/10' : ''}>
                  <td>{e.symbol}</td>
                  <td>{e.signal_date}</td>
                  <td>{e.first_known_at}</td>
                  <td>{e.entry_at}</td>
                  <td>{o.exit_date}</td>
                  <td>
                    {e.entry_price ?? 'N/A'} → {o.exit_price ?? 'N/A'}
                  </td>
                  <td>{pct(o.gross_pct)}</td>
                  <td className={highlight}>{pct(o.return_pct)}</td>
                  <td>{pct(o.benchmark_pct)}</td>
                  <td>{pct(o.excess_pct)}</td>
                  <td>{pct(o.drawdown_pct)}</td>
                  <td>
                    {[
                      o.reason && reason(o.reason),
                      o.gap_date && reason('path_gap') + ' ' + o.gap_date,
                      o.benchmark_reason && reason(o.benchmark_reason),
                    ]
                      .filter(Boolean)
                      .join(' · ') || '—'}
                  </td>
                  <td>
                    <details>
                      <summary className={'cursor-pointer ' + highlight}>{t('查看', 'Inspect')}</summary>
                      <pre className="text-left">
                        {JSON.stringify(
                          {
                            ...e.evidence,
                            term_method: e.term_method,
                            signal_price: e.signal_price,
                            entry_source: e.entry_source,
                            exit_source: o.exit_source,
                            benchmark_entry: o.benchmark_entry,
                            benchmark_exit: o.benchmark_exit,
                          },
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function EventReport({ report: r, origin }: { report: Report; origin: string | null }) {
  const { t } = useLanguage();
  const { counts } = useReasons();
  const [h, setH] = useState(r.windows[0].horizon);
  const { parameters: p, rule, sampling, validation: v } = r;
  const splitRows = v
    ? [v, ...v.rolling].flatMap((fold, i) =>
        (['train', 'test'] as const).map((key) => {
          const part = fold[key];
          const title = i ? t('滚动', 'Fold') + ' ' + i : t('顺序', 'Holdout');
          return {
            label: title + ' · ' + (key === 'train' ? t('样本内', 'In sample') : t('样本外', 'Out of sample')),
            range: part.start + ' → ' + part.end,
            stats: part.windows.find((s) => s.horizon === h)!,
          };
        }),
      )
    : [];
  const expression =
    p.event === 'joint'
      ? 'Skew (' + rule.skew_method + ') ≥ ' + rule.skew_min + ' × IV Rank ≥ ' + rule.iv_min
      : p.event === 'inversion'
        ? 'IV30 − IV90 > 0 vol · DTE ' + rule.term_min + '–' + rule.term_max
        : 'Z(CDS) − Z(' +
          (p.metric === 'spot' ? '−' : '') +
          {
            spot: t('标的价格', 'Spot'),
            put_25d_iv_pct: '25Δ Put IV',
            atm_iv_pct: 'ATM IV',
            raw_skew_vol: t('原始偏度', 'Raw skew'),
          }[p.metric] +
          ') ' +
          (p.event === 'credit' ? '≥ ' : '≤ −') +
          rule.threshold +
          ' · n ≥ ' +
          rule.minimum +
          (p.basis === 'scanner'
            ? ' · ' + rule.window + t(' 个共同交易日', ' joint sessions')
            : t(' · 信用优先条件', ' · Credit override') +
              ' 5D ≥ ' +
              rule.widening_bps +
              ' bp × IV Rank < ' +
              rule.rank_below);
  return (
    <div className="space-y-4 border-t border-terminal-border pt-4">
      <div className={frame}>
        <h4 className={heading}>
          {r.returns === 'gross'
            ? t('入场后毛收益', 'Post-entry gross returns')
            : t('入场后净收益', 'Post-entry net returns')}
          {' · '}
          {r.events.length} {t('个事件', 'events')} · {r.symbols.join(', ')}
        </h4>
        <p className={highlight}>
          {expression} · {rule.version} · {rule.method}
        </p>
        <p>
          {t('截止', 'Cutoff')} {r.cutoff} · {t('价格截至', 'Prices through')} {r.price_cutoff ?? 'N/A'} · {r.clock_version}{' '}
          · {t('往返扣减', 'Round trip')} {pct(r.round_trip_pct)}
        </p>
        {r.source && (
          <p className="break-all">
            {t('来源快照仅供比对', 'Source snapshot for comparison only')} · {r.source.snapshot_id} · {r.source.saved_at} ·{' '}
            {r.source.signal_date}
            {' · ΔZ '}
            {r.source.gap} →{' '}
            {r.events.find((e) => e.signal_date === r.source?.signal_date)?.evidence.gap?.toString() ?? 'N/A'}
          </p>
        )}
        {r.report_id && (
          <p className="break-all">
            {t('已冻结报告', 'Frozen report')} · {r.saved_at} · {r.report_id}
          </p>
        )}
        <details>
          <summary className={'cursor-pointer ' + highlight}>
            {t('参数、规则与逐标的信号排除', 'Parameters, rule and exclusions by symbol')}
          </summary>
          {Object.entries(r.exclusions).map(([s, items]) => (
            <p key={s}>
              {s} · {counts(items) || '—'}
            </p>
          ))}
          <pre className="mt-2 max-h-60 overflow-auto">
            {JSON.stringify({ parameters: p, rule, sampling, source: r.source }, null, 2)}
          </pre>
        </details>
      </div>
      {!r.events.length && (
        <div role="status">
          <strong>N/A · {t('无匹配事件', 'No matching events')}</strong>
          {Object.entries(r.exclusions).map(([s, c]) => (
            <p key={s}>
              {s} · {counts(c) || t('无可用交易日', 'No eligible sessions')}
            </p>
          ))}
        </div>
      )}
      <p className="text-slate-600 dark:text-slate-400 lg:hidden">
        {t('横向滑动表格查看区间、回撤和跳过原因。', 'Scroll tables horizontally for intervals, drawdown and exclusions.')}
      </p>
      <Metrics rows={r.windows.map((stats) => ({ label: stats.horizon + 'D', stats }))} benchmark={p.benchmark} />
      <p>
        {t(
          '同日或持有期相交的事件整组有放回抽样，95% 区间针对均值。收益只用两端价格，路径缺口使回撤不可用，缺基准仅排除超额。',
          'Whole clusters of same-day or overlapping holdings are sampled with replacement for 95% mean intervals. Endpoint returns survive path gaps. Drawdown requires a full path. Missing benchmark prices affect excess only.',
        )}{' '}
        {sampling.method} · {t('抽样次数', 'Draws')} {sampling.draws} · {t('种子', 'Seed')} {sampling.seed}
      </p>
      <p className="text-amber-800 dark:text-amber-300">
        {t('不重叠的时间组少于', 'With fewer than')} {sampling.min_clusters}{' '}
        {t('组时样本过少，置信区间为 N/A。', 'non-overlapping clusters, confidence intervals are unavailable (N/A).')}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <h4 className={heading}>{t('图表、验证与明细', 'Charts, validation and ledger')}</h4>
        {r.windows.map((w) => (
          <button
            key={w.horizon}
            aria-pressed={h === w.horizon}
            onClick={() => setH(w.horizon)}
            className="rounded-md border border-terminal-border px-3 py-1 aria-pressed:border-sky-500 aria-pressed:bg-sky-500/10"
          >
            {w.horizon}D
          </button>
        ))}
      </div>
      <Charts report={r} h={h} />
      <section className="space-y-2">
        <h4 className={heading}>
          {t('时间顺序样本外验证', 'Chronological out-of-sample validation')} · {h}D
        </h4>
        <p>
          {t(
            '固定规则，不调参。按信号日划分，计划退出跨界的事件从该段剔除。滚动测试段互不重叠，与总留出样本重复，不可相加。',
            'Rules are fixed. Split by signal date and purge exits beyond each boundary. Rolling tests are disjoint subdivisions of the holdout. Do not add them to it.',
          )}
        </p>
        {!v?.rolling.length && <p>N/A · {t('交易日不足以滚动切分', 'Too few sessions for rolling splits')}</p>}
        {v && <Metrics rows={splitRows} benchmark={p.benchmark} />}
      </section>
      {!!r.events.length && <Ledger key={h} report={r} h={h} origin={origin} />}
    </div>
  );
}
