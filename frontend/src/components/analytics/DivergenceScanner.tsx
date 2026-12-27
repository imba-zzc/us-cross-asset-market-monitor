'use client';

import Link from 'next/link';
import { ReplayLink } from '../../lib/replay';
import { useContext, useEffect, useRef, useState } from 'react';
import { ArrowUpRight, GitCompare } from 'lucide-react';
import { CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CrossAssetPair, CrossAssetResponse, ScanCell, ScanDetail, ScanKey, ScanState, scanKeys } from '../../types/analytics';
import { localizeSector } from '../../lib/i18n';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { reasons } from '../../lib/pairReasons';
import { studyLink } from '../../lib/eventStudy';

const muted = 'text-slate-600 dark:text-slate-400';
const accent = 'text-sky-700 dark:text-cyan-300';
const input = 'rounded-md border border-terminal-border bg-terminal-bg px-2 py-1.5';
const tones: Record<ScanState, string> = {
  credit: 'bg-rose-500/10 text-rose-800 dark:text-rose-300',
  equity: 'bg-amber-500/10 text-amber-800 dark:text-amber-300',
  both_high: 'bg-violet-500/10 text-violet-800 dark:text-violet-300',
  both_low: 'bg-teal-500/10 text-teal-800 dark:text-teal-300',
  neutral: muted,
};

function format(v?: number | null, digits = 2) {
  return v == null ? 'N/A' : v.toFixed(digits);
}
function coverage(c: ScanCell) {
  return c.coverage == null ? 'N/A' : format(100 * c.coverage, 1) + '%';
}

export function useScanLabels() {
  const {t} = useLanguage();
  const states = {credit:t('信用偏高','Credit higher'), equity:t('权益偏高','Equity higher'),
    both_high:t('共同承压','Both high'), both_low:t('共同缓和','Both low'), neutral:t('中性','Neutral')};
  const reason = (id: string | null) => id ? t(...reasons[id] ?? [id,id]) : '';
  return {states, reason};
}

export function Timeline({cell, label, threshold, notice}: {
  cell: ScanDetail; label: string; threshold: number; notice?: string;
}) {
  const dark = useTheme().theme === 'dark';
  const axis = dark ? '#94a3b8' : '#475569';
  const grid = dark ? '#23354d' : '#e2e8f0';
  const {t} = useLanguage();
  // Trim only the empty prefix. Keep every internal gap and the full audit ledger.
  const start = cell.points.findIndex(p => p.cds_bps != null || p.value != null);
  const timeline = cell.points.slice(Math.max(0,start));
  const lines = [
    {keys:['cds_bps','value'], labels:['CDS (bp)',label], colors:dark ? ['#fb7185','#38bdf8'] : ['#be123c','#0369a1']},
    {keys:['gap','correlation'], labels:[t('滚动标准分差','Rolling Z gap'),t('差分相关','Change correlation')], colors:dark ? ['#fbbf24','#2dd4bf'] : ['#b45309','#0f766e']},
  ];
  return <div className="mt-3 rounded-lg border border-terminal-border bg-terminal-bg px-2 py-2">
    {lines.map(({keys,labels,colors}, i) => <div key={keys[0]}>
      {notice && <div className={muted+" px-2 py-1 text-[11px]"}>{notice}</div>}
      <div className="flex justify-between px-2 font-semibold">{labels.map((label,j) => <span key={label} style={{color:colors[j]}}>{label}</span>)}</div>
      <div className={i ? 'h-40' : 'h-52'}>
        <ResponsiveContainer>
          <ComposedChart data={timeline} syncId="scan" margin={{top:10,right:0,bottom:0,left:0}}>
            <CartesianGrid stroke={grid} strokeDasharray="3 3" vertical={false}/>
            <XAxis dataKey="date" tick={{fontSize:11, fill:axis}} minTickGap={45} stroke={axis}/>
            <YAxis yAxisId={0} width={66} domain={['auto','auto']} stroke={colors[0]} tickFormatter={v => format(v,1)}/>
            <YAxis yAxisId={1} width={66} orientation="right" domain={i ? [-1,1] : ['auto','auto']} stroke={colors[1]} tickFormatter={v => format(v,2)}/>
            <Tooltip contentStyle={{background:dark ? '#0b192c' : '#ffffff',borderColor:axis, borderRadius:6}}
              labelFormatter={notice ? day => <div className="max-w-60 whitespace-normal">{notice}<br/>{day}</div> : undefined}
              filterNull={!notice} formatter={v => v == null ? 'N/A' : format(Number(v),3)} />
            {i === 1 && [-threshold,threshold].map(v => <ReferenceLine key={v} yAxisId={0} y={v} stroke={colors[0]} strokeDasharray="5 4" ifOverflow="extendDomain"/>)}
            {keys.map((key,j) => <Line key={key} yAxisId={j} type="linear" name={labels[j]} dataKey={key} stroke={colors[j]}
              strokeWidth={1.7} dot={{r:1.6}} connectNulls={false} isAnimationActive={false}/>)}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>)}
  </div>;
}

function Evidence({data, pair, metric, cell, label}: {
  data: CrossAssetResponse; pair: CrossAssetPair; metric: ScanKey; cell: ScanDetail; label: string;
}) {
  const {t} = useLanguage();
  const {reason, states} = useScanLabels();
  const {window, minimum, threshold} = data.scan_config!;
  const last = cell.last;
  const unit = metric === 'spot' ? ' USD' : metric === 'raw_skew_vol' ? ' vol' : '%';
  const link = useContext(ReplayLink);
  const audit = '/options?inspect=' + encodeURIComponent(pair.option_symbol);
  const study = studyLink(data, pair, metric);
  const snapshot = link && new URL(link(audit),'http://localhost').searchParams.get('snapshot');
  const correlationReason = last?.correlation != null ? '' : reason((last?.change_count ?? 0) < minimum ? 'insufficient_pairs' : 'zero_variance');
  const metrics = [
    [t('回看期配对','Window pairs'), cell.count + ' / ' + cell.sessions, coverage(cell)],
    [t('末次标准分差','Last Z gap'), format(last?.gap), format(last?.cds_z)+' − ('+format(last?.pressure_z)+') · n='+(last?.count ?? 0)],
    [t('末次差分相关','Last change correlation'), format(last?.correlation,3), 'n='+(last?.change_count ?? 0)+' '+correlationReason],
    [t('分差历史分位','Gap percentile'), cell.percentile == null ? 'N/A' : 'P'+format(cell.percentile,1),
      'n='+cell.percentile_samples+' '+ (cell.percentile == null ? t('历史不足','Short history') : '')],
  ];
  return <>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="flex flex-wrap items-center gap-2 text-base font-semibold">
        {pair.cds_symbol} CDS × {pair.option_symbol} {label}
        <span className={`rounded px-2 py-1 text-xs ${cell.state ? tones[cell.state] : muted}`}>
          {cell.state ? states[cell.state] : 'N/A · '+reason(cell.reason)}
        </span>
      </h3>
      <div className={`flex flex-wrap gap-4 font-semibold ${accent}`}>
        {study && <Link href={study+(snapshot ? '&source_snapshot='+encodeURIComponent(snapshot) : '')} className="flex hover:underline">
          {link ? t('用修订数据研究此事件','Study with revised data') : t('研究此事件','Study this event')}<ArrowUpRight size={14}/>
        </Link>}
        <Link href={link ? link('/cds?inspect='+encodeURIComponent(pair.cds_symbol)) : '/cds?inspect='+encodeURIComponent(pair.cds_symbol)+'&lookback='+data.lookback_days} className="flex hover:underline">{t('CDS 审计','CDS audit')}<ArrowUpRight size={14}/></Link>
        <Link href={link ? link(audit) : audit+(last ? '&date='+last.date : '')} className="flex hover:underline">{t('期权审计','Options audit')}<ArrowUpRight size={14}/></Link>
      </div>
    </div>
    <p className={`my-2 ${muted}`}>{pair.entity_name} · {pair.subsector} · {pair.mapping === 'etf_proxy' ? t('ETF 代理','ETF proxy') : t('同发行人','Same issuer')}
      {' · '}{t('末次配对','Last pair')} {cell.last_date ?? 'N/A'} · CDS {pair.latest_cds_date ?? 'N/A'} · {t('权益','Equity')} {pair.latest_option_date ?? 'N/A'}
      {' · '}{t('失效日','Expires')} {data.scan_detail?.expires_on ?? 'N/A'}</p>
    <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
      {metrics.map(([name,value,note]) => <div key={name} className="rounded-md border border-terminal-border px-3 py-2">
        <span className={muted}>{name}</span><strong className="my-1 block text-base">{value}</strong><span className={muted}>{note}</span>
      </div>)}
    </div>
    <p className={`mt-3 leading-5 ${muted}`}>
      {data.lookback_days ? data.lookback_days+'D' : t('全部历史','All history')} · {cell.method_version} · {window} {t('共同交易日','joint sessions')} · n ≥ {minimum} ·
      {' '}Z(CDS) − Z({metric === 'spot' ? '−' : ''}{label}) · ±{threshold} · {t('相关使用相邻交易日变化。分位按回看期有效分差计算。','Correlation uses consecutive session changes. Rank uses valid gaps in this view.')}
      {metric === 'spot' ? t(' 股价按反向压力计算，图示原价。末次价格来源 ',' Price pressure uses the negative EOD mark. Last price source ')+(last?.price_source ?? 'N/A') : ' '+(cell.term_method ?? '')}
      {' '}{t('独立比较，不触发下方告警。','Separate from the alert below.')}
      <br/>THETADATA FREE EOD · 1-DAY DELAYED · {t('IV 和 Delta 为本地 BSM 估算','Local BSM estimates for IV and Delta')}
    </p>
    {cell.points.some(p => p.cds_bps != null || p.value != null) && <Timeline cell={cell} label={label+' ('+unit.trim()+')'} threshold={threshold}/>}
    <div className={`mt-2 flex flex-wrap gap-x-3 gap-y-1 ${muted}`}>
      {t('排除原因','Exclusions')} · {Object.keys(cell.exclusions).length === 0 && t('无','None')}
      {Object.entries(cell.exclusions).map(([id,n]) => <span key={id}>{reason(id)} × {n}</span>)}
    </div>
    <details className="mt-3">
      <summary className={`cursor-pointer font-semibold ${accent}`}>{t('逐日配对与排除明细','Daily pairs and exclusions')} · {cell.points.length}</summary>
      <div className="mt-2 max-h-72 overflow-auto" tabIndex={0}>
        <table className="w-full whitespace-nowrap text-right">
          <thead className="sticky top-0 bg-terminal-card"><tr>{[t('观测日','Date'),'CDS bp',label+unit,'ΔZ · n','ρ · n',t('状态 / 差分','Status / changes')].map(v => <th key={v} className="px-3 py-2">{v}</th>)}</tr></thead>
          <tbody>{cell.points.slice().reverse().map(p => <tr key={p.date} className="border-t border-terminal-border [&>td]:px-3 [&>td]:py-1.5">
            <td>{link || p.value == null ? p.date : <Link className={accent+' hover:underline'} href={audit+'&date='+p.date}>{p.date} ↗</Link>}</td>
            <td>{format(p.cds_bps,4)}</td><td>{format(p.value,4)}{metric === 'spot' && <span className={muted}> · {p.price_source ?? 'N/A'}</span>}</td>
            <td>{format(p.gap)} · {p.count ?? '–'}</td><td>{format(p.correlation,3)} · {p.change_count ?? '–'}</td>
            <td className={p.exclusion ? muted : accent}>{reason(p.exclusion) || t('配对','Paired')} {reason(p.difference_reason)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>
  </>;
}

export function DivergenceScanner({data, select, initialMetric, loading, lookback, setLookback, initialLookback}: {
  data: CrossAssetResponse; select: (symbol: string, metric: ScanKey) => void; initialMetric?: string; loading: boolean;
  lookback: number; setLookback?: (days: number) => void; initialLookback: number;
}) {
  const {t, locale} = useLanguage();
  const {states, reason} = useScanLabels();
  const replay = useContext(ReplayLink);
  const selected = scanKeys.find(k => k === initialMetric) ?? scanKeys[0];
  const [localMetric,setMetric] = useState<ScanKey>(selected);
  const metric = replay ? selected : localMetric;
  const [sector,setSector] = useState('');
  const [topic,setTopic] = useState('');
  const [group,setGroup] = useState('');
  const [minimum,setMinimum] = useState('');
  const [gap,setGap] = useState('');
  const target = useRef<HTMLDivElement>(null);
  const origin = useRef<string>('');
  const [jump,setJump] = useState(!!initialMetric);
  const pair = data.focus_pair;
  const cell = data.scan_detail?.cells[metric];
  useEffect(() => {
    if (jump && !loading && target.current) {
      target.current.focus({preventScroll:true});
      target.current.scrollIntoView({block:'start'});
      setJump(false);
    }
  }, [jump,loading,cell]);
  function back() {
    const button = document.getElementById(origin.current || 'scan-'+pair?.cds_symbol+'-'+metric);
    const destination = button ?? document.getElementById('scanner-title');
    destination?.focus({preventScroll:true});
    destination?.scrollIntoView({block:'center'});
  }
  const sectors = Array.from(new Set(data.pairs.flatMap(p => p.sector ? [p.sector] : []))).sort();
  const symbols = data.watchlists?.find(g => g.id === group)?.symbols;
  const label = (key: ScanKey) => {
    const def = data.metric_definitions?.[key];
    return def ? t(def.name_zh,def.name_en) : key;
  };
  const visible = (c: ScanCell) => (!minimum || (c.coverage != null && 100*c.coverage >= Number(minimum))) &&
    (!gap || (c.current_gap != null && Math.abs(c.current_gap) >= Number(gap)));
  const periods: [number,string][] = [[90,'3M'],[180,'6M'],[365,'1Y'],[0,t('全部','All')]];
  if (!periods.some(([d]) => d === initialLookback)) periods.unshift([initialLookback,initialLookback+'D']);
  const rows = data.pairs.filter(p => (!sector || p.sector === sector) &&
    (!group || symbols?.includes(p.cds_symbol) || symbols?.includes(p.option_symbol)) &&
    (!topic || (topic === 'ai' ? p.category === 'neocloud' || /\bAI\b/i.test(p.subsector) : topic === p.category || topic === p.mapping)) &&
    p.scan && scanKeys.some(k => visible(p.scan![k])));
  return <>
    <section className="terminal-panel rounded-xl p-4 text-xs" aria-busy={loading}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="scanner-title" tabIndex={-1} className="flex items-center gap-2 text-base font-semibold">
          <GitCompare size={17} className={accent}/>{t('跨资产背离扫描器','Cross-asset divergence scanner')}
          <span className={`text-xs ${muted}`}>{rows.length}/{data.pairs.length}</span>
        </h2>
        <div className="flex gap-1 rounded-lg border border-terminal-border bg-terminal-bg p-0.5">
          {periods.filter(([days]) => !replay || (setLookback && days > 0) || days === lookback).map(([days,name]) =>
              <button key={days} disabled={!setLookback} aria-pressed={days === lookback} onClick={() => setLookback?.(days)}
                className={`rounded-md px-3 py-1.5 ${days === lookback ? 'bg-sky-700 text-white dark:bg-sky-400/20 dark:text-cyan-200' : muted}`}>{name}</button>)}
        </div>
      </div>
      <p className={`mt-1 leading-5 ${muted}`}>{t('评估日','Evaluated')} {data.evaluated_on} ET · {t('权益截止','Equity cutoff')} {data.option_cutoff} ·
        {' '}{t('选择单元格对比两条序列。上行为滚动标准分差，下行为配对覆盖率。','Select a cell to compare series. Rolling Z gap above, pair coverage below.')}
        {' '}{t('背离','Divergence')} |ΔZ| ≥ {data.scan_config?.threshold} · {t('同向且在区间内表示确认。','Same side inside the band confirms.')}</p>
      <div className="my-3 flex flex-wrap items-end gap-2.5">
        <select className={input} aria-label={t('专题','Theme filter')} value={topic} onChange={e => setTopic(e.target.value)}>
          <option value="">{t('全部专题','All themes')}</option>
          <option value="ai">{t('AI 基础设施','AI infrastructure')}</option>
          <option value="big_tech">{t('科技公司','Big Tech')}</option>
          <option value="issuer">{t('同发行人','Same issuer')}</option>
          <option value="etf_proxy">{t('ETF 代理','ETF proxies')}</option>
        </select>
        <select className={input} aria-label={t('行业','Sector')} value={sector} onChange={e => setSector(e.target.value)}>
          <option value="">{t('全部行业','All sectors')}</option>
          {sectors.map(s => <option key={s} value={s}>{localizeSector(s,locale)}</option>)}
        </select>
        {!replay && <select className={input} aria-label={t('自选组','Watchlist')} value={group} onChange={e => setGroup(e.target.value)}>
          <option value="">{t('全部自选组','All watchlists')}</option>
          {data.watchlists?.map(g => <option key={g.id} disabled={!g.symbols} value={g.id}>{g.name}{!g.symbols && ' · N/A'}</option>)}
        </select>}
        <label>{t('覆盖率','Coverage')} ≥ <input type="number" min="0" max="100" step="any" className={input+' w-16'} value={minimum} onChange={e => setMinimum(e.target.value)}/> %</label>
        <label>|ΔZ| ≥ <input type="number" min="0" step="any" className={input+' w-16'} value={gap} onChange={e => setGap(e.target.value)}/></label>
        <button className={accent+' py-1.5 hover:underline'} onClick={() => {setTopic('');setSector('');setGroup('');setMinimum('');setGap('');}}>{t('重置','Reset')}</button>
      </div>
      {topic === 'ai' && <p className={muted}>{t('范围为 Neocloud 或细分行业标有 AI 的公司。','Neocloud or issuers with AI in the subsector label.')}</p>}
      <div className="max-h-[415px] overflow-auto rounded-lg border border-terminal-border">
        <table className="w-full min-w-[840px] table-fixed border-collapse text-center">
          <thead className="sticky top-0 z-[1] bg-terminal-card"><tr>
            <th className="w-[25%] px-3 py-2 text-left">{t('CDS × 权益','CDS × Equity')}</th>
            {scanKeys.map(k => <th key={k} className="px-1 py-2">{label(k)}{k === 'spot' && ' (−)'}</th>)}
          </tr></thead>
          <tbody>{!loading && rows.map(p => <tr key={p.cds_symbol} className="border-t border-terminal-border hover:bg-sky-500/5">
            <td className="px-3 py-1 text-left">
              <strong>{p.cds_symbol} × {p.option_symbol}</strong> <span className={accent}>{p.mapping === 'etf_proxy' ? t('ETF 代理','ETF proxy') : t('同发行人','Issuer')}</span>
              <p className={`mt-1 text-[11px] ${muted}`}>{p.subsector}</p>
            </td>
            {scanKeys.map(k => {
              const c = p.scan![k];
              return <td key={k} className="p-1">{visible(c) ? <button
                id={'scan-'+p.cds_symbol+'-'+k}
                aria-pressed={p.cds_symbol === pair?.cds_symbol && k === metric}
                aria-label={p.cds_symbol+' × '+p.option_symbol+' · '+label(k)+' · '+format(c.current_gap)+' · '+(c.state ? states[c.state] : reason(c.reason))}
                title={[c.last_date, reason(c.reason)].filter(Boolean).join(' · ')} onClick={e => {origin.current=e.currentTarget.id; setMetric(k); select(p.option_symbol,k); setJump(true);}}
                className={`w-full rounded-md border py-1 hover:border-sky-500 focus-visible:outline-sky-500 aria-pressed:border-sky-500 border-transparent ${c.state ? tones[c.state] : muted}`}>
                <strong className="text-sm">{format(c.current_gap)}</strong> {c.state && states[c.state]}
                <span className="block text-[11px]">{coverage(c)} · {c.count}/{c.sessions}</span>
              </button> : '–'}</td>;
            })}
          </tr>)}</tbody>
        </table>
        {loading || !rows.length ? <p role="status" className={`py-5 text-center ${muted}`}>{loading ? t('读取中…','Loading…') :
          data.pairs.length ? t('无符合条件的配对','No matching pairs') : t('暂无本地配对数据','No local pair history')}</p> : null}
      </div>
    </section>
    {!loading && pair && cell && rows.some(row => row.cds_symbol === pair.cds_symbol) && <div ref={target} tabIndex={-1} onKeyDown={e => {if (e.key === 'Escape') back();}}
      className="terminal-panel scroll-mt-40 rounded-xl border-sky-500/30 p-4 text-xs focus:outline-sky-500">
      <div className="mb-3 flex flex-wrap items-center gap-1">
        {scanKeys.map(k => <button key={k} aria-pressed={metric === k} className={input+' aria-pressed:border-sky-500 aria-pressed:text-sky-700 dark:aria-pressed:text-cyan-300'}
          onClick={() => {setMetric(k); if (replay) select(pair.option_symbol,k);}}>{label(k)}</button>)}
        <button className={accent+' ml-auto hover:underline'} onClick={back}>↑ {t('返回矩阵','Back to matrix')} · Esc</button>
      </div>
      <Evidence data={data} pair={pair} metric={metric} label={label(metric)} cell={cell}/>
    </div>}
  </>;
}
