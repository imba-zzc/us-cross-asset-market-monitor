import type { ContractDetail, TermMethod } from '../types/dashboard';

export type Point = {
  iv: number | null;
  diagnostic: string | null;
  method: 'local_bsm' | 'delta_linear' | 'log_strike' | 'snapshot_nearest' | null;
  model_strike: number | null;
  quotes: (ContractDetail & { weight: number })[];
};
export type Slice = {
  expiration: string;
  dte: number;
  points: Record<string, Point>;
  rate?: number;
  forward?: number;
  carry?: number;
  quality?: string;
  parity_pairs?: number;
  verified_quotes?: number;
  warnings?: string[];
  skew_vol: number | null;
  forward_vol_pct: number | null;
  forward_diagnostic: string | null;
};
export type Day = {
  date: string;
  provider?: string;
  spot?: number;
  rate_source?: string;
  term_method?: TermMethod;
  snapshot_dte?: number;
  snapshot_atm_iv?: number;
  snapshot_legs?: Leg[];
  has_depth?: boolean;
  diagnostic: string | null;
  slices: Slice[];
};
export type Leg = { expiration: string; dte: number; weight: number };
export type Cell = {
  iv_a: number | null;
  iv_b: number | null;
  diagnostic_a: string | null;
  diagnostic_b: string | null;
  change_vol: number | null;
};
export type Row = {
  target: string | number;
  legs_a: Leg[];
  legs_b: Leg[];
  cells: Record<string, Cell>;
};
export type Study = {
  symbol: string;
  version: string;
  data_label: string;
  as_of_date: string;
  archive_dates: string[];
  date_a: string | null;
  date_b: string;
  days: Record<string, Day>;
  axis: Record<string, number | null>;
  diagnostic: string | null;
  fixed_dte: Row[];
  same_expiry: Row[];
};

export async function loadStudy(
  symbol: string,
  cutoff: string,
  a: string,
  b: string,
  signal: AbortSignal,
): Promise<Study> {
  const params = new URLSearchParams({ as_of_date: cutoff, date_b: b });
  if (a) params.set('date_a', a);
  const base = process.env.NEXT_PUBLIC_API_URL || '';
  const res = await fetch(`${base}/api/ticker/${encodeURIComponent(symbol)}/volatility-research?${params}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error('Study unavailable');
  const study: Study = await res.json();
  if (study.symbol !== symbol || study.as_of_date !== cutoff || study.date_b !== b || (a && study.date_a !== a))
    throw new Error('Snapshot mismatch');
  return study;
}

export const num = (x?: number | null, digits = 4) => (x == null ? 'N/A' : x.toFixed(digits));
export const pct = (x?: number | null) => (x == null ? 'N/A' : num(100 * x, 3) + '%');
export const vol = (x: number | null) => (x == null ? 'N/A' : (x > 0 ? '+' : '') + num(x, 2));
export const caption = (target: string | number) => (typeof target === 'string' ? target : target + 'D');

const reasons: Record<string, [string, string]> = {
  missing_chain_archive: ['本日没有存档链', 'No saved chain on this date'],
  unreadable_chain_archive: ['链存档不可读', 'Unreadable chain archive'],
  missing_comparison_date: ['请选择基准日', 'Choose a baseline date'],
  missing_expiration: ['没有同一到期日', 'No matching expiry'],
  missing_delta_bracket: ['缺少合格的 Delta 包络', 'Missing eligible Delta bracket'],
  maturity_extrapolation: ['期限未被包络', 'Outside retained maturities'],
  strike_extrapolation: ['行权价超出包络', 'Outside strike bracket'],
  insufficient_strikes: ['行权价不足', 'Too few strikes'],
  insufficient_call_strikes: ['看涨行权价不足', 'Too few call strikes'],
  insufficient_put_strikes: ['看跌行权价不足', 'Too few put strikes'],
  no_verified_quotes: ['缺少通过核验的报价', 'No verified quotes'],
  calendar_variance_inversion: ['总方差倒挂', 'Total variance inversion'],
  nonpositive_forward_variance: ['远期方差非正', 'Nonpositive forward variance'],
  missing_call_put_pair_for_forward: ['远期平价证据不足', 'Insufficient parity pairs'],
  inconsistent_forward: ['远期与持有率不一致', 'Inconsistent forward and carry'],
  inconsistent_chain: ['切片输入冲突', 'Conflicting slice inputs'],
  invalid_expiration: ['到期日或 DTE 无效', 'Invalid expiry or DTE'],
  missing_pricing_inputs: ['定价输入不足', 'Missing pricing inputs'],
  vertical_spread_failed: ['垂直价差检查未通过', 'Vertical spread check failed'],
  convexity_failed: ['凸性检查未通过', 'Convexity check failed'],
  incompatible_provider: ['来源不一致', 'Different sources'],
  incompatible_term_method: ['快照期限口径不一致', 'Incompatible snapshot tenors'],
  incompatible_model: ['模型口径不一致', 'Incompatible model'],
  not_equity_session: ['非美股交易日', 'Not an equity session'],
  invalid_snapshot: ['快照不可核验', 'Invalid snapshot'],
  invalid_delta: ['Delta 无效', 'Invalid Delta'],
};
export const reason = (code: string | null, t: (zh: string, en: string) => string) =>
  code ? (reasons[code] ? t(...reasons[code]) : code) : '';
