'use client';

import { useEffect, useRef, useState } from 'react';
import { Archive, ArrowDownToLine, Play } from 'lucide-react';
import {
  endpoint,
  eventTypes,
  initialSpec,
  studyRequest,
  type Options,
  type Report,
  type Saved,
  type Spec,
} from '../../lib/eventStudy';
import { scanKeys } from '../../types/analytics';
import { useLanguage } from '../LanguageProvider';
import { EventReport } from './EventReport';

const control =
  'mt-1 block w-full rounded-md border border-terminal-border bg-terminal-bg px-2 py-2 text-slate-900 dark:text-slate-100';
const accent =
  'inline-flex items-center gap-1.5 rounded-md border border-sky-600/40 px-3 py-2 font-semibold text-sky-700 hover:bg-sky-500/10 dark:text-cyan-300';

export function EventStudyPanel({ query }: { query: string }) {
  const { t } = useLanguage();
  const [options, setOptions] = useState<Options>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    studyRequest<Options>('/options', controller.signal)
      .then((o) => {
        if (!controller.signal.aborted) setOptions(o);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, []);
  if (failed) return <p role="alert">{t('无法读取本地研究参数。', 'Unable to load local research settings.')}</p>;
  return options ? (
    <StudyForm options={options} query={new URLSearchParams(query)} />
  ) : (
    <p role="status">{t('读取研究参数…', 'Loading study settings…')}</p>
  );
}

function StudyForm({ options, query }: { options: Options; query: URLSearchParams }) {
  const { t } = useLanguage();
  const [spec, setSpec] = useState(() => initialSpec(options, query));
  const [reports, setReports] = useState(options.reports);
  const [report, setReport] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const pending = useRef<AbortController>();
  const heading = useRef<HTMLHeadingElement>(null);
  const paired = spec.event === 'credit' || spec.event === 'options';
  const names = {
    credit: t('信用压力相对上升', 'Higher relative credit stress'),
    options:
      spec.metric === 'spot'
        ? t('股价压力相对上升', 'Higher relative price stress')
        : t('期权压力相对上升', 'Higher relative option stress'),
    joint: t('高偏度 × 高 IV Rank', 'High skew × high IV Rank'),
    inversion: t('波动率期限倒挂', 'Volatility inversion'),
  };
  const axes = {
    put_25d_iv_pct: '25Δ Put IV',
    atm_iv_pct: 'ATM IV',
    raw_skew_vol: t('原始偏度', 'Raw skew'),
    spot: t('−标的价格', '−Spot'),
  };
  function edit(change: Partial<Spec>) {
    const detached = ['event', 'symbol', 'metric', 'basis', 'lookback_days', 'end'].some((key) => key in change);
    setSpec((s) => ({ ...s, ...change, source_snapshot: detached ? null : s.source_snapshot }));
    setReport(undefined);
    setFailure('');
  }
  async function run(id?: string) {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setFailure('');
    setBusy(true);
    setReport(undefined);
    try {
      const result = await studyRequest<Report>(id ? '/reports/' + id : '', controller.signal, id ? undefined : spec);
      if (!controller.signal.aborted) {
        setSpec(result.parameters);
        setReport(result);
      }
    } catch (error) {
      if (!controller.signal.aborted) setFailure(String(error));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  useEffect(() => {
    if (query.get('symbol')) {
      heading.current?.focus({ preventScroll: true });
      heading.current?.scrollIntoView({ block: 'start' });
      void run();
    }
    return () => pending.current?.abort();
    // Query changes remount the study. Editing the form requires an explicit run.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  async function save(current: Report) {
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setFailure('');
    try {
      const saved = await studyRequest<Saved>(
        '/reports?fingerprint=' + current.fingerprint,
        controller.signal,
        current.parameters,
      );
      if (!controller.signal.aborted) {
        setReports((list) => [saved, ...list]);
        setReport({ ...current, report_id: saved.id, saved_at: saved.saved_at });
      }
    } catch (error) {
      if (!controller.signal.aborted) setFailure(String(error));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  const numberInput = (
    key: 'cost_bps' | 'slippage_bps' | 'train_pct' | 'folds' | 'cooldown' | 'seed' | 'lookback_days',
    label: string,
    min: number,
    max: number,
    step = '1',
  ) => (
    <label key={key}>
      {label}
      <input
        required
        className={control}
        type="number"
        step={step}
        min={min}
        max={max}
        value={Number.isFinite(spec[key]) ? spec[key] : ''}
        onChange={(e) => edit({ [key]: e.target.valueAsNumber })}
      />
    </label>
  );
  const tickers = Array.from(new Set([...options.tickers, ...(spec.symbol ? [spec.symbol] : [])]));
  const origin = query.get('signal');
  const related =
    report &&
    origin &&
    spec.symbol === query.get('symbol') &&
    spec.event === query.get('event') &&
    spec.basis === query.get('basis') &&
    spec.metric === query.get('metric') &&
    String(spec.lookback_days) === query.get('lookback');
  const changed =
    related &&
    (query.get('method') !== report?.rule.method ||
      Object.entries({
        band: report?.rule.threshold,
        window: report?.rule.window,
        minimum: report?.rule.minimum,
        widening: report?.rule.widening_bps,
        rank: report?.rule.rank_below,
      }).some(([k, v]) => query.has(k) && Number(query.get(k)) !== v));
  return (
    <div className="space-y-4 text-xs leading-5 text-slate-700 dark:text-slate-300">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3
            ref={heading}
            tabIndex={-1}
            className="scroll-mt-60 text-base font-bold text-slate-950 focus:outline-sky-500 dark:text-white md:scroll-mt-44"
          >
            {t('事件研究与信号有效性', 'Event study & signal validation')}
          </h3>
          <p className="mt-1 text-sky-700 dark:text-cyan-300">
            {options.version} · THETADATA FREE EOD · 1-DAY DELAYED ·{' '}
            {t('IV 与 Delta 为本地 BSM 估算', 'Local BSM estimates for IV and Delta')}
          </p>
        </div>
        <select
          aria-label={t('本地报告', 'Saved reports')}
          className={control + ' max-w-xs'}
          disabled={busy}
          value={report?.report_id ?? ''}
          onChange={(e) => {
            if (e.target.value) void run(e.target.value);
          }}
        >
          <option value="" disabled>
            {t('已保存报告', 'Saved reports')} ({reports.length})
          </option>
          {reports.map((r) => (
            <option key={r.id} value={r.id}>
              {r.scope} · {names[r.event]} · {r.end} · {r.saved_at.slice(0, 19)} UTC
            </option>
          ))}
        </select>
      </div>
      <p className="rounded-md border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-amber-800 dark:text-amber-300">
        {t(
          '按当前修订值逐日重建。缺少完整历史版本与发布时间，可知时间为日终约定，不能证明当时可交易。现有成分和自选组可能产生幸存者偏差，多规则、多窗口比较会增加偶然发现。',
          'Reconstructed with current revisions. Release times and vintages are incomplete. Estimated availability cannot establish historical tradability. Current membership risks survivorship bias. Multiple rules and horizons increase chance findings.',
        )}
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void run();
        }}
      >
        <fieldset disabled={busy} className="space-y-3">
          <div className="grid grid-cols-2 items-end gap-3 md:grid-cols-4 xl:grid-cols-6">
            <label className="col-span-2">
              {t('事件定义', 'Event definition')}
              <select
                className={control}
                value={spec.event}
                onChange={(e) => edit({ event: e.target.value as Spec['event'] })}
              >
                {eventTypes.map((key) => (
                  <option key={key} value={key}>
                    {names[key]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t('标的或自选组', 'Symbol or watchlist')}
              <select
                required
                className={control}
                value={spec.watchlist ? 'g/' + spec.watchlist : spec.symbol || ''}
                onChange={(e) =>
                  edit(
                    e.target.value.startsWith('g/')
                      ? { watchlist: e.target.value.slice(2), symbol: null }
                      : { symbol: e.target.value, watchlist: null },
                  )
                }
              >
                <option value="" disabled>
                  —
                </option>
                <optgroup label={t('自选组', 'Watchlists')}>
                  {spec.watchlist && !options.groups.some((g) => g.id === spec.watchlist) && (
                    <option disabled value={'g/' + spec.watchlist}>
                      {spec.watchlist} · N/A
                    </option>
                  )}
                  {options.groups.map((g) => (
                    <option disabled={!g.symbols?.length} key={g.id} value={'g/' + g.id}>
                      {g.name} ({g.symbols?.length ?? 'N/A'})
                    </option>
                  ))}
                </optgroup>
                <optgroup label={t('标的', 'Symbols')}>
                  {tickers.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </optgroup>
              </select>
            </label>
            {(['start', 'end'] as const).map((key) => (
              <label key={key}>
                {key === 'start' ? t('信号起始日', 'Signal start') : t('研究截止日 ET', 'Research cutoff ET')}
                <input
                  className={control}
                  required
                  type="date"
                  min={key === 'end' ? spec.start : '1900-01-01'}
                  max={key === 'start' ? spec.end : options.today}
                  value={spec[key]}
                  onChange={(e) => edit({ [key]: e.target.value })}
                />
              </label>
            ))}
            <label>
              {t('基准', 'Benchmark')}
              <select className={control} value={spec.benchmark} onChange={(e) => edit({ benchmark: e.target.value })}>
                {Array.from(new Set(['SPY', 'QQQ', spec.benchmark, ...options.tickers])).map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            {paired && (
              <>
                <label>
                  {t('股债规则', 'Pair rule')}
                  <select
                    className={control}
                    value={spec.basis}
                    onChange={(e) => edit({ basis: e.target.value as Spec['basis'], metric: scanKeys[0] })}
                  >
                    <option value="scanner">{t('扫描器滚动分差', 'Rolling scanner')}</option>
                    <option value="alert">{t('原有股债告警', 'Divergence alert')}</option>
                  </select>
                </label>
                <label>
                  {t('权益轴', 'Equity axis')}
                  <select
                    className={control}
                    disabled={spec.basis === 'alert'}
                    value={spec.metric}
                    onChange={(e) => edit({ metric: e.target.value as Spec['metric'] })}
                  >
                    {scanKeys.map((key) => (
                      <option key={key} value={key}>
                        {axes[key]}
                      </option>
                    ))}
                  </select>
                </label>
                {numberInput('lookback_days', t('回看自然日 · 0 全部', 'Lookback days · 0 all'), 0, 730)}
              </>
            )}
            <label>
              {t('触发方式', 'Occurrence')}
              <select
                className={control}
                value={spec.occurrence}
                onChange={(e) => edit({ occurrence: e.target.value as Spec['occurrence'] })}
              >
                <option value="first">{t('首次出现', 'First onset')}</option>
                <option value="persistent">{t('持续逐日', 'Every hit')}</option>
              </select>
            </label>
            {numberInput('cooldown', t('冷却间隔 · 交易日', 'Spacing · sessions'), 0, 252)}
            {numberInput('train_pct', t('样本内占比 %', 'In-sample %'), 10, 90)}
            {numberInput('folds', t('滚动切分数', 'Rolling folds'), 2, 10)}
            {numberInput('cost_bps', t('单边成本 bp', 'Cost bp / side'), 0, 1000, 'any')}
            {numberInput('slippage_bps', t('单边滑点 bp', 'Slippage bp / side'), 0, 1000, 'any')}
            {numberInput('seed', t('抽样种子', 'Random seed'), 0, 4294967295)}
            <div className="col-span-2">
              {t('入场后交易日', 'Sessions after entry')}
              <div className="mt-1 flex gap-2">
                {[5, 10, 20, 60].map((h) => (
                  <button
                    type="button"
                    key={h}
                    className="flex-1 rounded-md border border-terminal-border py-2 aria-pressed:border-sky-500 aria-pressed:bg-sky-500/10"
                    aria-pressed={spec.horizons.includes(h)}
                    onClick={() =>
                      edit({
                        horizons: spec.horizons.includes(h)
                          ? spec.horizons.filter((v) => v !== h)
                          : [...spec.horizons, h].sort((a, b) => a - b),
                      })
                    }
                  >
                    {h}D
                  </button>
                ))}
              </div>
            </div>
          </div>
          <p>
            {t(
              '首次出现要求前一交易日可判定且未触发。冷却按同一标的事件间距计算。默认在信号日 T 的下一自然日美东日终可知，最早在下一交易日收盘入场，迟发则顺延。价格只用截止日前已可用的记录。',
              'First onset requires a known non-hit on the preceding session. Spacing applies per symbol. Assume availability at the next calendar day’s Eastern close. Enter at the next session close or later for delayed releases. Only available prices before the cutoff qualify.',
            )}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={!spec.horizons.length}
              className="inline-flex items-center gap-2 rounded-md bg-sky-700 px-4 py-2 font-bold text-white hover:bg-sky-600 disabled:opacity-50"
            >
              <Play size={14} /> {t('运行研究', 'Run study')}
            </button>
            <strong>
              {spec.cost_bps || spec.slippage_bps
                ? t('扣费后收益', 'Net returns')
                : t('毛收益 · 未扣成本与滑点', 'Gross returns · zero costs and slippage')}
            </strong>
            {report && !report.report_id && (
              <button type="button" onClick={() => save(report)} className={accent}>
                <Archive size={14} />
                {t('保存报告以导出 CSV', 'Save report for CSV')}
              </button>
            )}
            {report?.report_id && (
              <a href={endpoint + '/export?id=' + report.report_id} className={accent} download>
                <ArrowDownToLine size={14} />
                {t('导出明细 CSV', 'Export details CSV')}
              </a>
            )}
            {!spec.horizons.length && <span role="alert">{t('至少选择一个窗口', 'Choose a horizon')}</span>}
          </div>
        </fieldset>
      </form>
      {busy && <p role="status">{t('正在读取本地研究数据…', 'Reading local study data…')}</p>}
      {failure && (
        <p role="alert" className="text-rose-600 dark:text-rose-300">
          {failure.includes('409')
            ? t(
                '数据、成员或规则已变化，请重新运行再保存。',
                'Inputs, membership or rules changed. Run again before saving.',
              )
            : t(
                '研究请求失败，请检查日期、自选组和参数后重试。',
                'Request failed. Check dates, group and settings and retry.',
              )}
        </p>
      )}
      {related && report && (
        <p className="font-semibold">
          {t('来源信号', 'Source signal')} · {spec.symbol} · {origin} · {query.get('method')} ·{' '}
          {changed
            ? t('规则已变化，以下按当前参数重建', 'Rule changed. Current settings used below')
            : report.events.some((e) => e.signal_date === origin)
              ? t('已在明细定位', 'Found in ledger')
              : t('本次未匹配，请核对数据修订和筛选条件', 'No match. Check revisions and filters.')}
        </p>
      )}
      {report && <EventReport key={report.fingerprint} report={report} origin={related ? origin : null} />}
    </div>
  );
}
