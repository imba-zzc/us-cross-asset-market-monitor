import { scanKeys, type CrossAssetPair, type CrossAssetResponse, type ScanKey } from '../types/analytics';

export const endpoint = (process.env.NEXT_PUBLIC_API_URL || '') + '/api/analytics/event-study';
export const eventTypes = ['credit', 'options', 'joint', 'inversion'] as const;
export type EventType = (typeof eventTypes)[number];
export type Spec = {
  event: EventType;
  symbol: string | null;
  watchlist: string | null;
  start: string;
  end: string;
  basis: 'scanner' | 'alert';
  metric: ScanKey;
  lookback_days: number;
  occurrence: 'first' | 'persistent';
  cooldown: number;
  horizons: number[];
  benchmark: string;
  cost_bps: number;
  slippage_bps: number;
  seed: number;
  train_pct: number;
  folds: number;
  release_floors: Record<string, string>;
  source_snapshot: string | null;
};
export type Saved = { id: string; event: EventType; scope: string; end: string; saved_at: string };
export type Options = {
  today: string;
  seed: number;
  version: string;
  tickers: string[];
  max_days: number;
  groups: NonNullable<CrossAssetResponse['watchlists']>;
  reports: Saved[];
};
type Counts = Record<string, number>;
export type Stats = {
  horizon: number;
  events: number;
  samples: number;
  mean_pct: number | null;
  median_pct: number | null;
  down_pct: number | null;
  mean_drawdown_pct: number | null;
  drawdown_samples: number;
  mean_excess_pct: number | null;
  clusters: number;
  mean_ci95: number[] | null;
  excess_samples: number;
  excess_clusters: number;
  excess_ci95: number[] | null;
  skipped: Counts;
  diagnostics: Counts;
};
type Segment = { start: string; end: string; windows: Stats[] };
type Split = { train: Segment; test: Segment };
type Outcome = {
  reason: string | null;
  exit_date: string;
  exit_price: number | null;
  exit_source: string | null;
  gross_pct: number | null;
  return_pct: number | null;
  benchmark_pct: number | null;
  benchmark_reason: string | null;
  excess_pct: number | null;
  gap_date: string | null;
  benchmark_entry: number | null;
  benchmark_exit: number | null;
  drawdown_pct: number | null;
};
export type Report = {
  parameters: Spec;
  report_id?: string;
  saved_at?: string;
  fingerprint: string;
  symbols: string[];
  rule: {
    version: string;
    method: string;
    minimum?: number;
    window?: number;
    threshold?: number;
    rank_below?: number;
    widening_bps?: number;
    skew_method?: string;
    skew_min?: number;
    iv_min?: number;
    term_min?: number;
    term_max?: number;
  };
  sampling: { method: string; seed: number; draws: number; min_clusters: number };
  returns: 'gross' | 'net';
  round_trip_pct: number;
  clock_version: string;
  cutoff: string;
  price_cutoff: string | null;
  source?: { signal_date: string; snapshot_id: string; saved_at: string; gap: number; method: string } | null;
  windows: Stats[];
  validation: (Split & { rolling: Split[] }) | null;
  exclusions: Record<string, Counts>;
  path: { offset: number; mean_pct: number | null; samples: number }[];
  events: {
    symbol: string;
    signal_date: string;
    first_known_at: string;
    entry_date: string;
    entry_at: string;
    evidence: Record<string, unknown>;
    signal_price: number | null;
    entry_price: number | null;
    entry_source: string | null;
    term_method: string;
    outcomes: Record<string, Outcome>;
  }[];
};

export async function studyRequest<T>(path: string, signal: AbortSignal, spec?: Spec): Promise<T> {
  const response = await fetch(endpoint + path, {
    cache: 'no-store',
    signal,
    ...(spec && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(spec),
    }),
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

export function studyLink(data: CrossAssetResponse, pair: CrossAssetPair, metric?: ScanKey) {
  const cell = metric ? data.scan_detail?.cells[metric] : undefined;
  const direction = metric ? cell?.state : pair.divergence?.direction;
  if (direction !== 'credit' && direction !== 'equity' && direction !== 'options') return null;
  const params = new URLSearchParams({
    tab: 'backtest',
    mode: 'events',
    symbol: pair.option_symbol,
    event: direction === 'credit' ? 'credit' : 'options',
    basis: metric ? 'scanner' : 'alert',
    metric: metric ?? 'put_25d_iv_pct',
    lookback: String(data.lookback_days),
    through: data.evaluated_on ?? '',
    signal: cell?.last_date ?? pair.divergence?.last_pair_date ?? '',
    method: cell?.method_version ?? pair.divergence?.method_version ?? '',
  });
  if (metric && data.scan_config) {
    const { threshold, minimum, window } = data.scan_config;
    params.set('band', String(threshold));
    params.set('minimum', String(minimum));
    params.set('window', String(window));
  } else if (pair.divergence?.thresholds) {
    params.set('band', String(pair.divergence.thresholds.class_abs_z));
    params.set('minimum', String(pair.divergence.thresholds.min_pairs));
    params.set('widening', String(pair.divergence.thresholds.cds_5d_bps));
    params.set('rank', String(pair.divergence.thresholds.iv_rank_below));
  }
  return '/analytics?' + params.toString();
}

export function initialSpec(options: Options, query: URLSearchParams): Spec {
  const end = query.get('through') || options.today;
  const date = new Date(end + 'T00:00:00Z');
  date.setUTCDate(date.getUTCDate() - Math.min(options.max_days - 1, 365));
  const start = Number.isFinite(date.getTime()) ? date.toISOString().slice(0, 10) : '';
  const days = query.get('lookback');
  const basis = query.get('basis') === 'alert' ? 'alert' : 'scanner';
  return {
    start,
    end,
    event: eventTypes.find((k) => k === query.get('event')) ?? 'credit',
    symbol: query.get('symbol') || options.tickers[0] || null,
    watchlist: null,
    metric: (basis === 'scanner' && scanKeys.find((k) => k === query.get('metric'))) || scanKeys[0],
    basis,
    lookback_days: days && /^\d+$/.test(days) ? Number(days) : 180,
    benchmark: 'SPY',
    occurrence: 'persistent',
    cooldown: 0,
    horizons: [5, 10, 20, 60],
    cost_bps: 0,
    slippage_bps: 0,
    seed: options.seed,
    train_pct: 70,
    folds: 3,
    release_floors: {},
    source_snapshot: query.get('source_snapshot'),
  };
}
