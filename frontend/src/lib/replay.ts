import { createContext } from 'react';
import type { Overview, PillarId } from './overviewApi';
import type { CrossAssetResponse } from '../types/analytics';
import type { DashboardResponse, PublicConfig } from '../types/dashboard';
import type { CdsDashboardResponse } from '../types/cds';
import type { LiquidityDashboardResponse } from '../types/liquidity';
import type { PositioningDashboardResponse } from '../types/positioning';
import type { ValuationDashboardResponse } from '../types/valuation';

export type Mode = 'strict' | 'revised';
export type Module = PillarId | 'analytics';
export type Snapshot = { id: string; saved_at: string; mode: Mode; as_of_date: string };
export type ReplayPanels = {
  options: Pick<DashboardResponse, 'items' | 'valuation_date' | 'summary' | 'skew_score_method'>
    & Pick<PublicConfig, 'score_thresholds' | 'iv_rank_thresholds'>;
  credit: CdsDashboardResponse;
  liquidity: LiquidityDashboardResponse;
  positioning: PositioningDashboardResponse;
  valuation: ValuationDashboardResponse;
};
export type Reading = {
  module: Module; metric_id: string; symbol: string; name_zh: string; name_en: string;
  unit: string; method_version: string; source: string; observation_date: string | null;
  published_at?: string; estimated_release?: string; received_at?: string; vintage_date?: string; revision_id?: string;
  baseline_date?: string; reason: string | null; value: number | null; stale?: boolean; basis?: unknown;
};
export type Projection = {
  as_of_date: string; mode: Mode; version: string; fingerprint: string; snapshot_id?: string;
  saved_at?: string; cutoff: string; option_cutoff: string; bond_cutoff: string; equity_cutoff: string;
  option_source: string; warnings: Record<Module, string>; config: Record<string, unknown>;
  overview: Overview; readings: Record<string, Reading>;
  panels?: ReplayPanels;
  cross: (CrossAssetResponse & {scan_archive: Record<string, CrossAssetResponse['scan_detail']>}) | null;
};
export type Difference = {fingerprint_a: string; saved_at_b?: string; mode_b: Mode; a: string; b: string; readings: Record<string, {
  a: Reading | null; b: Reading | null; delta: number | null; reason: string | null;
}>};
export type Query = Pick<URLSearchParams, 'get' | 'has' | 'toString'>;
export const ReplayLink = createContext<null | ((path: string) => string)>(null);
const replayKeys = ['as_of_date', 'replay', 'snapshot', 'compare'];
export const historical = (params: Query) => replayKeys.some(k => params.has(k));
export function researchLink(path: string, params: Query) {
  if (!historical(params)) return path;
  const url = new URL(path, 'http://localhost');
  for (const key of [...replayKeys, 'lookback']) {
    const value = params.get(key);
    if (value != null) url.searchParams.set(key, value);
  }
  return url.pathname + url.search + url.hash;
}

export function updateResearch(path: string, params: Query, changes: Record<string,string> | null) {
  const next = new URLSearchParams(params.toString());
  // Legacy option observation dates and demo requests cannot select a global research clock.
  for (const key of ['date','demo','openSettings']) next.delete(key);
  if (changes) {
    for (const [key,value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
  } else {
    for (const key of replayKeys) next.delete(key);
  }
  return path + (next.size ? '?' + next : '');
}

export const lookup = (params: Query) => {
  const day = params.get('as_of_date') ?? '';
  const mode = params.get('replay') ?? 'revised';
  const id = params.get('snapshot');
  const days = Number(params.get('lookback')) > 0 ? params.get('lookback')! : '180';
  if (mode === 'snapshot' || id != null) {
    return mode === 'snapshot' && id && /^[a-f0-9]{32}$/.test(id) ? '/snapshots/'+id : '';
  }
  if (!day || !['strict','revised'].includes(mode)) return '';
  return '?' + new URLSearchParams({as_of_date:day, mode, lookback_days:days});
};

export async function replayRequest<T>(path: string, signal?: AbortSignal, method = 'GET'): Promise<T> {
  const res = await fetch((process.env.NEXT_PUBLIC_API_URL || '') + '/api/replay' + path,
    {cache:'no-store', signal, method});
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}

export const researchToday = () => new Intl.DateTimeFormat('sv-SE', {
  timeZone:'America/New_York', year:'numeric', month:'2-digit', day:'2-digit',
}).format(new Date());
