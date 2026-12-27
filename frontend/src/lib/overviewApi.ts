export const pillarIds = ['liquidity', 'options', 'credit', 'valuation', 'positioning'] as const;
export type PillarId = typeof pillarIds[number];
export type PillarState = 'normal' | 'stressed' | 'stale' | 'insufficient_data' | 'unavailable';
export type Severity = 'critical' | 'warning' | 'info';
type Value = number | null;

interface Observation {
  date: string | null;
  coverage: number;
  state: PillarState;
}

export interface Pillar extends Observation {
  trend?: {
    metric_id: string; method_version: string; term_method: string | null;
    date: string | null; start: string; end: string;
    samples: number; minimum: number; percentile: Value; reason: string | null;
    points: {date: string; value: number}[];
  };
  metrics: Record<string, Value>;
  indicators: (Observation & {
    metric: string;
    age_sessions?: Value;
    max_sessions?: number;
    age_days?: Value;
    max_days?: number;
    missing?: string[];
  })[];
}

export const changes = ['new', 'ongoing', 'resolved', 'insufficient_data'] as const;
export type Change = typeof changes[number];

export interface RadarSignal {
  change?: Change;
  business_key?: string;
  previous_date?: string | null;
  previous_evaluation?: string | null;
  previous_value?: Value;
  previous_metric_label?: string | null;
  gap_days?: Value;
  active?: boolean;
  comparison_reason?: string | null;
  id: string;
  pillar: PillarId;
  symbol: string;
  signal_type: string;
  severity: Severity;
  title_zh: string;
  title_en: string;
  metric_label: string;
  metric_value: Value;
  reference_note: string;
  as_of_date: string | null;
  source_label: string;
  href: string;
}

interface ScanGroup {
  count: number;
  examples: {symbol: string; issuer: string; metric: string; gap: number; date: string;
    mapping: 'issuer' | 'etf_proxy'; state: 'credit' | 'equity' | 'both_high' | 'both_low'}[];
}

export interface Overview {
  lookback_days: number;
  scan_summary?: {total: number; available: number; divergent: ScanGroup; confirmed: ScanGroup};
  radar?: {
    counts: Record<Change, number>; saved_on: string | null; eligible: number;
    items: RadarSignal[]; total: number; limit: number; offset: number;
  };
  evaluated_on: string;
  valid_pillar_count: number;
  stressed_pillars: PillarId[];
  stale_pillars: PillarId[];
  missing_pillars: PillarId[];
  overall_coverage: number;
  confidence: 'high' | 'medium' | 'low';
  regime_clock: { regime: string; label_zh: string; label_en: string; summary_zh: string; summary_en: string };
  pillars: Record<PillarId, Pillar>;
  data_freshness: Record<PillarId, Observation & { is_stale: boolean }>;
  signals: RadarSignal[];
  option_source: string;
  metric_definitions?: Record<string, import('../types/metrics').MetricDefinition>;
  market_pulse: Record<string, Value>;
  market_pulse_dates: Record<string, string | null>;
  portfolio_summary: {
    position_count: number;
    priced_count: number;
    warning_count: number;
    valuation_date: string | null;
    totals: Record<string, Value>;
  };
  upcoming_catalysts: {
    event_date: string; event_type: string; title: string; title_zh: string;
    symbol: string | null; source: string; scheduled: boolean;
  }[];
}

export async function fetchOverview(days: number, pillar: string, severity: string, signal: AbortSignal, change = '', offset = 0): Promise<Overview> {
  const query = new URLSearchParams({ lookback_days: String(days) });
  if (change) query.set('change', change);
  if (offset) query.set('offset', String(offset));
  if (pillar) query.set('pillar', pillar);
  if (severity) query.set('severity', severity);
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || ''}/api/overview/command-center?${query}`,
    { cache: 'no-store', signal });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

export async function saveEvaluation(days: number): Promise<{saved: number}> {
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || ''}/api/overview/evaluations?lookback_days=${days}`,
    {method: 'POST'});
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}
