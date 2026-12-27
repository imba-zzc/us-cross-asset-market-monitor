'use client';

import { useContext, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { ChartNoAxesCombined, Plus, Search, X } from 'lucide-react';
import { useLanguage } from '../LanguageProvider';
import { useTheme } from '../ThemeProvider';
import { control } from '../ResearchBar';
import { accent, muted } from '../OverviewPanels';
import { OVERVIEW_LABELS } from '../../lib/i18n';
import { researchToday, type Projection } from '../../lib/replay';
import {
  chartRequest,
  chartUrl,
  describe,
  library,
  nameOf,
  optionLabel,
  studyPath,
  templateLink,
  units,
  type Catalog,
  type ChartParams,
  type Study,
  type Template,
} from '../../lib/charts';
import { ChartDraft, useChartLibrary } from '../ChartLibrary';
import { ChartTimeline, ink } from './ChartTimeline';

const box = 'terminal-panel rounded-xl p-3';
const action = control + ' inline-flex items-center justify-center gap-1 hover:border-sky-500 disabled:opacity-50';
const warn = 'text-amber-800 dark:text-amber-300';

type Props = { template?: string | null; replay?: Projection; revision?: number };
export function ChartWorkbench({ template, replay, revision }: Props) {
  const { t } = useLanguage();
  const [catalog, setCatalog] = useState<Catalog>();
  const [failed, setFailed] = useState(false);
  const list = useChartLibrary();
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    chartRequest<Catalog>(studyPath + '/catalog', controller.signal)
      .then((v) => {
        if (!controller.signal.aborted) setCatalog(v);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [revision]);
  if (failed)
    return (
      <p className={box} role="alert">
        N/A · {t('无法读取指标目录', 'Metric catalog unavailable')}
      </p>
    );
  if (!catalog || !list.loaded)
    return (
      <p className={box} role="status">
        {t('读取图表目录…', 'Reading chart catalog…')}
      </p>
    );
  return <Editor key={template || ''} template={template} replay={replay} catalog={catalog} list={list} />;
}

function Editor({
  catalog,
  list,
  template,
  replay,
}: Props & { catalog: Catalog; list: ReturnType<typeof useChartLibrary> }) {
  const { t, locale } = useLanguage();
  const dark = useTheme().theme === 'dark';
  const { items, setItems } = list;
  const draft = useContext(ChartDraft);
  const initial = items.find((s) => s.id === template);
  const [active, setActive] = useState(template || '');
  const saved = items.find((s) => s.id === active);
  const [name, setName] = useState(initial?.name || '');
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState('');
  const [picker, setPicker] = useState(false);
  const [params, setParams] = useState<ChartParams>(() => {
    const last = draft?.current;
    const base = (last && last.id === (template || '') ? last.params : initial?.params) ?? catalog.defaults;
    const changed = base.end && replay && base.end > replay.as_of_date;
    return {
      ...base,
      mode: replay?.snapshot_id ? 'snapshot' : replay?.mode || 'latest',
      as_of_date: replay?.as_of_date || null,
      snapshot_id: replay?.snapshot_id || null,
      ...(changed ? { start: null, end: null } : {}),
    };
  });
  useEffect(() => {
    if (draft) draft.current = { id: template || '', params };
  }, [params, draft, template]);
  const [result, setResult] = useState<{ url: string; data?: Study }>();
  const { limits } = catalog;
  const byKey = useMemo(() => new Map(catalog.items.map((i) => [i.key, i])), [catalog]);
  const invalid = !!active && !saved?.params;
  const validRange =
    (!params.start && !params.end) ||
    !!(
      params.start &&
      params.end &&
      params.start <= params.end &&
      params.end <= (params.as_of_date || researchToday()) &&
      Date.parse(params.end) - Date.parse(params.start) < limits.days * 86400000
    );
  const validWindow =
    Number.isInteger(params.window) &&
    params.window >= 2 &&
    params.window <= limits.window &&
    Number.isInteger(params.lag) &&
    params.lag >= 0 &&
    params.lag <= limits.lag;
  const canRead =
    validWindow && !invalid && params.series.length > 0 && validRange && params.series.every((s) => byKey.has(s));
  const url = canRead ? chartUrl(params) : '';
  const data = result?.url === url ? result.data : undefined;
  useEffect(() => {
    setResult(undefined);
    if (!url) return;
    const controller = new AbortController();
    chartRequest<Study>(url, controller.signal)
      .then((v) => {
        if (!controller.signal.aborted) setResult({ url, data: v });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ url });
      });
    return () => controller.abort();
  }, [url]);
  const change = (update: Partial<ChartParams>) => {
    setStatus('');
    setParams({ ...params, ...update });
  };
  const select = (series: string[]) => {
    change({ series });
    setPicker(false);
    setSearch('');
  };
  const presets = [
    t('CDS × 本地 25Δ 看跌 IV', 'CDS × Local 25Δ Put IV'),
    t('美元净流动性 × SPX', 'Fed net liquidity × SPX'),
    'CTA × CFTC',
  ];
  function startNew() {
    setActive('');
    setName('');
    setStatus('');
    setPicker(true);
    setSearch('');
    const next = {
      ...catalog.defaults,
      series: [],
      mode: params.mode,
      as_of_date: params.as_of_date,
      snapshot_id: params.snapshot_id,
    };
    setParams(next);
    if (draft) draft.current = { id: '', params: next };
    window.history.replaceState(null, '', '/analytics?' + removeTemplate());
  }
  const matches = useMemo(() => {
    const terms = search.toLowerCase().trim().split(/\s+/);
    return catalog.items.filter((s) => {
      const hay = [
        s.key,
        s.name_zh,
        s.name_en,
        s.unit,
        units[s.unit],
        (
          {
            bps: '基点',
            percent: '百分比',
            multiple: '倍数',
            'index points': '指数点',
            'USD billions': '十亿美元',
            'USD trillions': '万亿美元',
            'volatility points': '波动率点',
          } as Record<string, string>
        )[s.unit],
        s.module,
        OVERVIEW_LABELS.zh.titles[s.module],
        OVERVIEW_LABELS.en.titles[s.module],
        s.frequency,
        s.source,
      ]
        .join(' ')
        .toLowerCase();
      return terms.every((q) => hay.includes(q));
    });
  }, [catalog, search]);

  async function save(kind: 'save' | 'copy' | 'favorite' | 'delete') {
    if (kind === 'delete' && !window.confirm(t('删除本机模板', 'Delete local template') + ' “' + saved?.name + '”?'))
      return;
    setBusy(true);
    setStatus('');
    try {
      if (kind === 'delete') {
        await chartRequest(library + '/' + active, undefined, 'DELETE');
        setItems(items.filter((s) => s.id !== active));
        setName('');
        setActive('');
        if (draft) draft.current = null;
        window.history.replaceState(null, '', '/analytics?' + removeTemplate());
      } else {
        const create = !saved || kind === 'copy';
        const payload =
          kind === 'favorite' && saved
            ? { name: saved.name, favorite: !saved.favorite, params: saved.params }
            : {
                name: kind === 'copy' ? name.trim().slice(0, 72) + t(' 副本', ' copy') : name.trim(),
                params,
                favorite: kind === 'favorite' || (!create && !!saved?.favorite),
              };
        const item = await chartRequest<Template>(
          library + (create ? '' : '/' + active),
          undefined,
          create ? 'POST' : 'PUT',
          payload,
        );
        setItems(
          [item, ...items.filter((s) => s.id !== item.id)].sort((a, b) => Number(b.favorite) - Number(a.favorite)),
        );
        if (kind !== 'favorite' || !saved) {
          setName(item.name);
          setActive(item.id);
        }
        if (create && typeof window !== 'undefined') {
          if (draft) draft.current = { id: item.id, params };
          window.history.replaceState(null, '', templateLink(item));
        }
      }
      setStatus(kind === 'delete' ? 'deleted' : 'saved');
    } catch {
      setStatus('error');
    } finally {
      setBusy(false);
    }
  }
  function removeTemplate() {
    const query = new URLSearchParams(window.location.search);
    query.delete('template');
    return query;
  }
  const ready = !!data && !!name.trim() && !busy && !list.error;
  const today = params.as_of_date || researchToday();
  return (
    <div className="min-w-0 space-y-3 text-xs" data-uqt-charts>
      <section className={box + ' space-y-3'}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-2 flex items-center gap-2 text-base font-semibold">
            <ChartNoAxesCombined className={accent} size={18} />
            {t('自定义图表', 'Custom charts')}
          </h2>
          {catalog.presets.map((preset, i) => (
            <button
              key={i}
              className={action + ' aria-pressed:border-sky-500 aria-pressed:bg-sky-500/10'}
              disabled={invalid}
              aria-pressed={params.series.join() === preset.join()}
              onClick={() => select(preset)}
            >
              {presets[i]}
            </button>
          ))}
          <button className={action + ' sm:ml-auto'} disabled={busy} onClick={startNew}>
            {t('新建', 'New')}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <input
            aria-label={t('模板名称', 'Template name')}
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
            placeholder={t('本机模板名称', 'Local template name')}
            className={control + ' w-48 max-w-full'}
          />
          <button className={action} disabled={!ready} onClick={() => save('save')}>
            {saved ? t('保存修改', 'Update') : t('保存模板', 'Save template')}
          </button>
          <button className={action} disabled={!ready} onClick={() => save('copy')}>
            {t('复制', 'Duplicate')}
          </button>
          <button
            className={action}
            disabled={!ready}
            aria-pressed={saved?.favorite || false}
            onClick={() => save('favorite')}
          >
            {saved?.favorite ? '★ ' + t('取消收藏', 'Unstar') : '☆ ' + t('收藏', 'Favorite')}
          </button>
          {saved && (
            <button className={action} disabled={busy} onClick={() => save('delete')}>
              {t('删除', 'Delete')}
            </button>
          )}
          {status && (
            <span role="status">
              {status === 'error'
                ? t('操作失败，未确认保存', 'Could not confirm change')
                : status === 'saved'
                  ? t('已保存', 'Saved')
                  : t('已删除', 'Deleted')}
            </span>
          )}
          {list.error && <span className={warn}>{t('本机模板不可用', 'Local templates unavailable')}</span>}
        </div>
        {!!items.length && (
          <div className="flex max-h-24 flex-wrap gap-2 overflow-auto">
            {items.map((s) => (
              <Link
                className={action + ' max-w-full ' + (s.id === active ? 'border-sky-500' : '')}
                key={s.id}
                href={templateLink(s)}
              >
                <span className="truncate">
                  {s.favorite ? '★ ' : ''}
                  {s.name}
                  {s.params ? '' : ' · N/A'}
                </span>
              </Link>
            ))}
          </div>
        )}
        {invalid ? (
          <p className={warn}>
            N/A ·{' '}
            {t(
              '模板不存在、版本过旧或指标已移除。请新建模板。',
              'Missing template, incompatible version or removed metric. Start a new chart.',
            )}
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2 border-t border-terminal-border pt-3">
              {params.series.map((key, i) => {
                const item = byKey.get(key);
                return (
                  <div
                    key={key}
                    className="flex max-w-full items-center rounded-md border border-terminal-border bg-terminal-bg"
                    style={{ color: ink(i, dark) }}
                  >
                    <button
                      className="truncate px-2 py-2 text-left font-semibold"
                      title={t('移到第一位，设为 X', 'Move to first position as X')}
                      onClick={() => select([key, ...params.series.filter((s) => s !== key)])}
                    >
                      {String.fromCharCode(65 + i)} · {item ? nameOf(item, locale) : key}
                    </button>
                    <button
                      className="p-1.5"
                      aria-label={t('移除 ', 'Remove ') + key}
                      onClick={() => select(params.series.filter((s) => s !== key))}
                    >
                      <X size={14} />
                    </button>
                  </div>
                );
              })}
              <button
                className={action}
                disabled={params.series.length >= limits.series}
                aria-expanded={picker}
                onClick={() => setPicker(!picker)}
              >
                <Plus size={14} />
                {t('添加指标', 'Add series')} {params.series.length}/{limits.series}
              </button>
              {!!params.series.length && (
                <button
                  className={muted + ' hover:underline'}
                  onClick={() => {
                    select([]);
                    setPicker(true);
                  }}
                >
                  {t('清空', 'Clear')}
                </button>
              )}
              <span className={muted}>
                {t('点选序列置顶，前两项用于配对', 'Click a series to move it first. A and B form the pair.')}
              </span>
            </div>
            {picker && (
              <div className="rounded-lg border border-sky-500/40 p-2">
                <label className="flex items-center gap-2">
                  <Search size={15} />
                  <input
                    type="search"
                    autoFocus
                    className={control + ' flex-1'}
                    value={search}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') setPicker(false);
                    }}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder={t('搜索模块、代码、中英文指标或单位', 'Search module, symbol, EN / 中文 name or unit')}
                  />
                  {matches.length}
                </label>
                <div className="mt-2 grid max-h-52 overflow-y-auto sm:grid-cols-2 xl:grid-cols-3">
                  {matches.map((s) => (
                    <button
                      className="flex items-center justify-between gap-1 rounded p-2 text-left hover:bg-sky-500/10 disabled:opacity-40"
                      key={s.key}
                      disabled={params.series.includes(s.key) || params.series.length >= limits.series}
                      title={s.source}
                      onClick={() => select([...params.series, s.key])}
                    >
                      <span>
                        <span className={muted}>{OVERVIEW_LABELS[locale].titles[s.module]} · </span>
                        {nameOf(s, locale)}
                      </span>
                      <span className={accent}>{units[s.unit]}</span>
                    </button>
                  ))}
                  {!matches.length && <p>{t('无匹配指标', 'No matching series')}</p>}
                </div>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <label>
                {t('显示', 'Display')}{' '}
                <select
                  className={control}
                  value={params.transform}
                  onChange={(e) => change({ transform: e.target.value as ChartParams['transform'] })}
                >
                  {(['raw', 'base', 'z', 'percentile'] as const).map((k) => (
                    <option key={k} value={k}>
                      {describe(t, k)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t('配对输入', 'Pair input')}{' '}
                <select
                  className={control}
                  value={params.basis}
                  onChange={(e) => change({ basis: e.target.value as ChartParams['basis'] })}
                >
                  {(['level', 'difference', 'return'] as const).map((k) => (
                    <option key={k} value={k}>
                      {describe(t, k)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t('观察窗', 'Window')}{' '}
                <input
                  className={control + ' w-16'}
                  type="number"
                  min={2}
                  max={limits.window}
                  value={params.window || ''}
                  onChange={(e) => change({ window: Number(e.target.value) })}
                />
              </label>
              <label>
                {t('滞后', 'Lag')} ±{' '}
                <input
                  className={control + ' w-16'}
                  type="number"
                  min={0}
                  max={limits.lag}
                  value={params.lag}
                  onChange={(e) => change({ lag: Number(e.target.value) })}
                />
              </label>
              <label className="flex items-center gap-1">
                <input type="checkbox" checked={params.events} onChange={(e) => change({ events: e.target.checked })} />
                {t('日历与注释', 'Events and notes')}
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {[90, 180, 365, 1095, 1825].map((days) => (
                <button
                  className={action + ' aria-pressed:bg-sky-500/15 aria-pressed:border-sky-500'}
                  key={days}
                  aria-pressed={!params.start && days === params.days}
                  onClick={() => change({ days, start: null, end: null })}
                >
                  {days + 'D'}
                </button>
              ))}
              <label>
                {t('起', 'From')}{' '}
                <input
                  className={control}
                  type="date"
                  max={today}
                  value={params.start || data?.start || ''}
                  onChange={(e) => change({ start: e.target.value, end: params.end || data?.end || today })}
                />
              </label>
              <label>
                {t('止', 'To')}{' '}
                <input
                  className={control}
                  type="date"
                  max={today}
                  value={params.end || data?.end || today}
                  onChange={(e) =>
                    change({ start: params.start || data?.start || e.target.value, end: e.target.value })
                  }
                />
              </label>
              <span className={muted}>
                min n={limits.minimum} · {t('各序列按原频率计算', 'Each series uses its native frequency')}
              </span>
            </div>
            {!validWindow && (
              <p role="alert">
                {t('观察窗', 'Window')} 2–{limits.window} · {t('最大滞后', 'Max lag')} {limits.lag}
              </p>
            )}
            {validWindow && params.window < limits.minimum && (
              <p className={warn}>
                {t(
                  '观察窗小于最低样本数，滚动统计为 N/A',
                  'Window shorter than the minimum sample count. Rolling statistics are N/A.',
                )}
              </p>
            )}
            {!validRange && (
              <p role="alert">
                {t('请检查日期范围，最长天数', 'Check dates. Maximum days')} {limits.days}
              </p>
            )}
            {data && (
              <p className={muted + ' break-words leading-5'}>
                {data.version} · {describe(t, data.mode)} · ET {data.cutoff} · {optionLabel(t)} ≤ {data.option_cutoff}
                {params.mode === 'strict' &&
                  t(
                    ' · 使用截止日的一组可核实版本，不代表每个观测日当时已知。',
                    ' · One verified vintage at the cutoff. Earlier bars are not knowledge dates.',
                  )}
                {params.mode === 'snapshot' && t(' · 仅使用快照留存值。', ' · Retained snapshot values only.')}
                {params.transform === 'base' &&
                  t(' · 基期取区间内首个有效值。', ' · Base is the first eligible value in range.')}
              </p>
            )}
          </>
        )}
      </section>
      {data ? (
        <ChartTimeline key={url} data={data} range={(start, end) => change({ start, end })} />
      ) : (
        !invalid &&
        validRange &&
        validWindow && (
          <p role="status" className={box}>
            {!params.series.length
              ? t('请选择指标', 'Choose a series')
              : !canRead || result?.url === url
                ? t('N/A · 请检查指标、窗口和本机服务', 'N/A · Check series, window and local API')
                : t('读取历史数据…', 'Reading history…')}
          </p>
        )
      )}
    </div>
  );
}
