import { unitLabels, type MetricDefinition } from '../types/metrics';
import type { PillarId } from './overviewApi';
import type { Mode } from './replay';
import type { Locale } from './i18n';

export type ChartParams = {
  version: 'v1';
  series: string[];
  transform: 'raw' | 'base' | 'z' | 'percentile';
  basis: 'level' | 'difference' | 'return';
  window: number;
  lag: number;
  days: number;
  start: string | null;
  end: string | null;
  events: boolean;
  mode: Mode | 'snapshot' | 'latest';
  as_of_date: string | null;
  snapshot_id: string | null;
};
export type SeriesInfo = MetricDefinition & { key: string; module: PillarId; symbol: string; calendar: string };
export type Catalog = {
  items: SeriesInfo[];
  presets: string[][];
  defaults: ChartParams;
  limits: { series: number; window: number; lag: number; minimum: number; days: number };
};
export type Template = { id: string; name: string; favorite: boolean; params: ChartParams | null };
export type Point = { date: string; raw: number | null; value: number | null; n: number | null; reason: string | null };
export type Curve = SeriesInfo & {
  points: Point[];
  base_date: string | null;
  term_method?: string;
  reason?: string;
  warning?: string;
};
type Correlation = { n: number; r: number | null; reason: string | null };
export type Rolling = Correlation & {
  date: string;
  start: string;
  x_date: string;
  y_date: string;
  x_reason: string | null;
  y_reason: string | null;
  x: number | null;
  y: number | null;
};
export type ChartEvent = {
  date: string;
  title: string;
  title_zh: string;
  kind: 'planned' | 'annotation' | 'published';
  stamp?: string;
};
export type Study = {
  series: Curve[];
  version: string;
  params: ChartParams;
  mode: Mode | 'latest';
  start: string;
  end: string;
  as_of_date: string;
  cutoff: string;
  option_cutoff: string;
  minimum: number;
  events: ChartEvent[];
  pair: null | { frequency: 'daily' | 'weekly'; rolling: Rolling[]; lags: (Correlation & { lag: number })[] };
};
export type Translate = (zh: string, en: string) => string;

const prefix = (process.env.NEXT_PUBLIC_API_URL || '') + '/api';
export const library = '/workspace/charts';
export const studyPath = '/analytics/charts';
export async function chartRequest<T>(path: string, signal?: AbortSignal, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(prefix + path, {
    cache: 'no-store',
    signal,
    method,
    ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}
export function chartUrl(params: ChartParams) {
  const url = new URLSearchParams();
  for (const [key, v] of Object.entries(params)) {
    if (Array.isArray(v)) v.forEach((s) => url.append(key, s));
    else if (v != null) url.set(key, String(v));
  }
  return studyPath + '?' + url;
}
export function templateLink(item: Template) {
  const query = new URLSearchParams({ tab: 'charts', template: item.id });
  const params = item.params;
  if (params?.as_of_date) {
    query.set('as_of_date', params.as_of_date);
    query.set('replay', params.mode);
    if (params.snapshot_id) query.set('snapshot', params.snapshot_id);
  }
  return '/analytics?' + query;
}

export const methods = {
  raw: ['原值', 'Raw'],
  base: ['基期变化 %', 'Change from base %'],
  z: ['滚动标准分', 'Rolling Z'],
  percentile: ['滚动历史分位', 'Historical percentile'],
  level: ['水平', 'Levels'],
  difference: ['一阶差分', 'Differences'],
  return: ['简单收益率', 'Simple returns'],
  planned: ['计划日', 'Scheduled'],
  annotation: ['注释', 'Annotation'],
  published: ['实际公布', 'Published'],
  daily: ['日频', 'Daily'],
  weekly: ['周频', 'Weekly'],
  latest: ['最新缓存', 'Latest cache'],
  revised: ['当前修订', 'Current revisions'],
  strict: ['当时可知', 'As known'],
  snapshot: ['本机快照', 'Local snapshot'],
} as const;
export const describe = (t: Translate, k: keyof typeof methods) => t(methods[k][0], methods[k][1]);
export const nameOf = (s: SeriesInfo, locale: Locale) => {
  const label = locale === 'zh' ? s.name_zh : s.name_en;
  return label.startsWith(s.symbol) ? label : s.symbol + ' · ' + label;
};
export const units = Object.fromEntries(
  Object.entries(unitLabels).map(([unit, label]) => [unit, unit.startsWith('USD ') ? 'USD' + label : label.trim()]),
) as Record<SeriesInfo['unit'], string>;
export function plotUnit(item: SeriesInfo, params: ChartParams) {
  return params.transform === 'raw' ? units[item.unit] : params.transform === 'z' ? 'Z' : '%';
}
export function reason(t: Translate, code?: string | null) {
  const reasons: Record<string, [string, string]> = {
    missing_previous: ['缺相邻前期观测', 'Previous period missing'],
    zero_previous: ['前期值为零', 'Zero prior value'],
    zero_base: ['基期为零', 'Zero base'],
    zero_variance: ['方差为零', 'Zero variance'],
    no_observation: ['该日无合格观测', 'No eligible observation'],
    nonfinite: ['非有限值', 'Nonfinite result'],
    missing_or_rejected: ['区间内缺少合格数据', 'No eligible data in range'],
    insufficient_pairs: ['窗口未满或配对不足', 'Incomplete window or too few pairs'],
    insufficient_history: ['观察窗未满或样本不足', 'Incomplete window or insufficient history'],
    different_term_method: ['已排除不同期限口径', 'Other term methods excluded'],
    report_date_only: ['按报告日绘制，部分公布日未核实', 'Report dates, some releases unverified'],
    report_publication_unverified: ['需要核实 CFTC 公布时间', 'Verified CFTC publication required'],
    snapshot_missing: ['快照缺少可核实的序列', 'Verified series absent from snapshot'],
    snapshot_partial: ['仅含快照已留存的观测', 'Retained snapshot observations only'],
    publication_or_vintage_missing: ['缺发布或修订证据', 'Release or vintage missing'],
    quote_release_and_vintage_missing: ['期权无完整发布与版本记录', 'Option releases and vintages incomplete'],
    constituents_prices_fx_not_versioned: ['成分、价格与汇率缺少历史版本', 'Basket, prices and FX lack vintages'],
    tape_and_rate_vintages_missing: ['成交或利率缺少历史版本', 'Tape and rate vintages missing'],
    futures_and_report_vintages_missing: ['期货和报告缺少历史版本', 'Futures and reports lack vintages'],
  };
  return code ? (reasons[code] ? t(...reasons[code]) : code) : '';
}
export const optionLabel = (t: Translate) =>
  'THETADATA FREE EOD · 1-DAY DELAYED · ' + t('IV 和 Delta 为本地 BSM 估算', 'Local BSM IV / Delta estimates');

export function requirements(s: SeriesInfo, t: Translate) {
  if (s.calendar === 'fed')
    return t('需要同日 WALCL、WTREGEN 和 RRPONTSYD', 'Requires same-day WALCL, WTREGEN and RRPONTSYD');
  if (s.calendar === 'cftc')
    return t(
      '需要 ES、NQ、RTY、YM 同期纯期货报告和匹配收盘价',
      'Requires matching ES, NQ, RTY and YM futures-only reports and closes',
    );
  if (s.module === 'credit')
    return t(
      '需要该发行人中高置信度的 5Y CDS 成交',
      'Requires a medium or high confidence 5Y CDS print for this issuer',
    );
  if (s.module === 'options')
    return t('需要该标的有效的延迟日终记录', 'Requires an eligible delayed close for this symbol');
  if (s.module === 'valuation')
    return t('需要估值库中该指数的完整周记录', 'Requires a completed week for this index in Valuation');
  if (s.id === 'cta_position_pct')
    return t('需要美股综合 CTA 日终模型值', 'Requires US equity composite CTA model closes');
  return t('需要 MOVE 日收盘', 'Requires daily MOVE closes');
}
