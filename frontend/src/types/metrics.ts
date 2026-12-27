export type EquityMetric = 'put_25d_iv_pct' | 'atm_iv_pct' | 'raw_skew_vol';

export interface MetricDefinition {
  id: string;
  name_zh: string;
  name_en: string;
  unit: 'USD' | 'percent' | 'volatility points' | 'bps' | 'difference of z-scores' | '0-100' |
    'USD trillions' | 'USD billions' | 'index points' | 'multiple';
  source: string;
  frequency: 'daily' | 'weekly';
  available_at: string;
  method_version: string;
  missing_policy: string;
  analyses: string[];
}

export const unitLabels: Record<MetricDefinition['unit'], string> = {
  USD: ' USD', percent: '%', 'volatility points': ' vol', bps: ' bp', 'difference of z-scores': ' ΔZ', '0-100': ' / 100',
  'USD trillions': ' T', 'USD billions': ' B', 'index points': ' pts', multiple: '×',
};

export interface Divergence {
  unit: 'difference of z-scores';
  method_version: string;
  evaluated_on: string;
  lookback_days: number;
  sample_count: number;
  last_pair_date: string | null;
  expires_on: string | null;
  reason: string | null;
  z_reason: string | null;
  direction: 'credit' | 'options' | 'neutral' | 'unavailable';
  z_band: Divergence['direction'];
  critical_direction: 'credit' | 'options' | null;
  severity: 'warning' | 'critical' | null;
  triggers: ('z_credit' | 'z_options' | 'cds_5d_and_iv_rank' | 'critical_abs_z')[];
  thresholds: {
    class_abs_z: number;
    critical_abs_z: number;
    min_pairs: number;
    cds_5d_bps: number;
    iv_rank_below: number;
  };
  evidence: {
    cds_zscore: number | null;
    put_iv_zscore: number | null;
    divergence_z: number | null;
    iv_rank: number | null;
    iv_rank_source: string | null;
    cds_change_5d_bps: number | null;
  };
}

export interface MertonAudit {
  method_version: string;
  option_source: string;
  window_start: string | null;
  window_end: string | null;
  sample_count: number;
  sample_start: string | null;
  sample_end: string | null;
  option_date: string | null;
  reference_cds_bps: number | null;
  actual_cds_bps: number | null;
  reference_iv: number | null;
  reference_iv_source: 'paired_atm_median' | 'range_midpoint' | 'snapshot_atm';
  range_source: string | null;
  atm_iv: number | null;
  reference_spot: number | null;
  spot: number | null;
  calibrated_leverage: number | null;
  effective_leverage: number | null;
  risk_free_rate: number | null;
  rate_source: string | null;
  recovery_rate: number;
  fair_cds_bps: number | null;
  residual_bps: number | null;
  color_band: 'wide' | 'tight' | 'neutral' | 'unavailable';
  color_threshold_bps: number;
  reason: string | null;
  expires_on: string | null;
  alert_blocked_by: string | null;
}
