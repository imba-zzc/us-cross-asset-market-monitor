'use client';

import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { Module, ReplayPanels } from '../lib/replay';
import type { TickerSkewRecord } from '../types/dashboard';
import type { CdsEntityOverview, CdsSeriesPoint } from '../types/cds';
import type { LiquidityIndicatorCard } from '../types/liquidity';
import { localizeSector } from '../lib/i18n';
import { useLanguage } from './LanguageProvider';
import { accent, muted, number } from './OverviewPanels';
import { control } from './ResearchBar';
import { SummaryCards } from './SummaryCards';
import { TickerGrid } from './TickerGrid';
import { UniverseMatrixView } from './UniverseMatrixView';
import { CdsSummaryBar } from './cds/CdsSummaryBar';
import { CdsTrendChart, type ScaleMode } from './cds/CdsTrendChart';
import { CdsEntityTable } from './cds/CdsEntityTable';
import { CdsAudit } from './cds/CdsMove';
import { LiquidityHeroSummary } from './liquidity/LiquidityHeroSummary';
import { LiquidityIndicatorGrid } from './liquidity/LiquidityIndicatorGrid';
import { LiquidityChartsPanel } from './liquidity/LiquidityChartsPanel';
import { LiquidityDetailDrawer } from './liquidity/LiquidityDetailDrawer';
import { IndexSummaryCards, type ActiveMetricTab } from './valuation/IndexSummaryCards';
import { ValuationChartsPanel } from './valuation/ValuationChartsPanel';
import { PositioningHeroSummary } from './positioning/PositioningHeroSummary';
import { CtaPositioningPanel } from './positioning/CtaPositioningPanel';
import { LeveragedFundsPanel } from './positioning/LeveragedFundsPanel';

function Detail({title, close, children}: {title:string; close:()=>void; children:ReactNode}) {
  const ref = useRef<HTMLDialogElement>(null);
  const {t} = useLanguage();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return <dialog ref={ref} onCancel={close} aria-label={title}
    className="terminal-panel w-[min(94vw,700px)] space-y-4 rounded-xl p-5 text-slate-800 backdrop:bg-black/60 dark:text-slate-100">
    <div className="flex items-center justify-between">
      <h2 className={'font-mono text-lg font-bold '+accent}>{title}</h2>
      <button className={control} onClick={close}>{t('关闭','Close')}</button>
    </div>
    {children}
  </dialog>;
}

const pct = (x?:number|null) => x == null ? 'N/A' : number(x*100,'%');
function OptionDetail({row,close}: {row:TickerSkewRecord; close:()=>void}) {
  const {t} = useLanguage();
  const values = [
    [t('标的收盘','Close'),number(row.underlying_price ?? null)],
    [t('远期价格','Forward'),number(row.implied_forward ?? null)],
    [t('无风险利率','Risk-free rate'),pct(row.risk_free_rate)],
    [t('持有成本 q','Carry q'),pct(row.implied_carry)],
    ['ATM IV',pct(row.atm_iv)],['90D IV',pct(row.iv_90d)],
    ['25Δ Put IV',pct(row.put_25d_iv)],['25Δ Call IV',pct(row.call_25d_iv)],
    [t('原始偏度','Raw skew'),number(row.raw_put_skew_vol_points ?? null,' vol')],
    [t('偏度评分','Skew score'),number(row.skew_score ?? null)],
    ['IV Rank',number(row.iv_rank ?? null)],['HV20',pct(row.hv20)],
    ['VRP',number(row.vrp_vol_points ?? null,' vol')],['30D − 90D',number(row.term_slope_30_90 ?? null,' vol')],
  ];
  return <Detail title={row.symbol+' · '+row.valuation_date} close={close}>
    <p className={muted}>THETADATA FREE EOD · 1-DAY DELAYED · {t('IV、Δ 为本地 BSM 估算','Local BSM IV and delta estimates')}</p>
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">{values.map(([name,value]) =>
      <div key={name} className="rounded-lg border border-terminal-border p-3">
        <div className={muted}>{name}</div><b className="font-mono text-base">{value}</b>
      </div>)}</div>
    <p className="break-words font-mono text-xs">{[row.status,row.term_method,row.skew_range_source,row.range_source,...row.warnings].filter(Boolean).join(' · ')}</p>
    <details><summary className="cursor-pointer">{t('计算依据与合约报价','Inputs and contract quotes')}</summary>
      <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-terminal-bg p-3 text-xs">{JSON.stringify({
        expiry:row.expiration, rate_source:row.rate_source, term_inputs:row.term_inputs,
        put:row.put_contract_details, call:row.call_contract_details,
      },null,2)}</pre>
    </details>
  </Detail>;
}

function Options({data,initial}: {data:ReplayPanels['options']; initial:string}) {
  const {t,locale} = useLanguage();
  const [view,setView] = useState<'skew'|'iv_rank'|'matrix'>('skew');
  const [filter,setFilter] = useState('all');
  const [search,setSearch] = useState('');
  const [sector,setSector] = useState('');
  const [sort,setSort] = useState('desc');
  const [selected,select] = useState(() => data.items.find(r => r.symbol===initial.toUpperCase()));
  const {items,score_thresholds:skew,iv_rank_thresholds:iv} = data;
  if (!items.length) return <p>N/A · {t('截止日前没有合格的期权收盘记录。','No option close by the cutoff.')}</p>;
  const sectors = Array.from(new Set(items.flatMap(r => r.sector ? [r.sector] : [])));
  const rank = (r:TickerSkewRecord) => view==='iv_rank' ? r.iv_rank : r.skew_score;
  const filtered = items.filter(r => (!sector || r.sector===sector) && r.symbol.includes(search.trim().toUpperCase())
    && (filter==='all' || filter===(view==='iv_rank' ? r.iv_classification : r.classification)))
    .sort((a,b) => {
      const x=rank(a), y=rank(b);
      if (sort==='symbol' || x===y) return a.symbol.localeCompare(b.symbol);
      return x==null ? 1 : y==null ? -1 : sort==='asc' ? x-y : y-x;
    });
  return <>
    <div className="flex flex-wrap items-center gap-2">
      {(['skew','iv_rank','matrix'] as const).map((key,i) => <button key={key} aria-pressed={view===key}
        className={view===key ? 'rounded-md bg-sky-600 px-3 py-1.5 font-semibold text-white' : control}
        onClick={() => {setView(key); setFilter('all');}}>
        {[t('偏度雷达','Skew radar'),t('IV 分位雷达','IV rank radar'),t('二维矩阵','Matrix')][i]}
      </button>)}
      <span className={'font-mono sm:ml-auto '+accent}>{t('估值日','Valuation')} {data.valuation_date} · {t('有效标的','Valid')} {items.filter(r => r.status==='valid').length}/{items.length}</span>
    </div>
    {view!=='matrix' && <SummaryCards summary={data.summary} activeFilter={filter} onSelectFilter={setFilter} viewMode={view} config={data}/>}
    <div className="terminal-panel flex flex-wrap items-center gap-2 rounded-xl p-3">
      <input className={control} type="search" aria-label={t('搜索股票代码','Search tickers')} placeholder={t('搜索股票代码','Search tickers')}
        value={search} onChange={e=>setSearch(e.target.value)}/>
      <select className={control} aria-label={t('板块','Sector')} value={sector} onChange={e=>setSector(e.target.value)}>
        <option value="">{t('全部板块','All sectors')}</option>
        {sectors.map(id=><option key={id} value={id}>{localizeSector(id,locale)}</option>)}
      </select>
      {view!=='matrix' && <>
        <select className={control} aria-label={t('排序','Sort')} value={sort} onChange={e=>setSort(e.target.value)}>
          <option value="desc">{t('评分从高到低','Score ↓')}</option><option value="asc">{t('评分从低到高','Score ↑')}</option>
          <option value="symbol">{t('股票代码','Ticker')}</option>
        </select>
        <button className={control} aria-pressed={filter==='unavailable'} onClick={()=>setFilter(filter==='unavailable'?'all':'unavailable')}>
          N/A ({view==='iv_rank'?data.summary.iv_unavailable:data.summary.unavailable})
        </button>
      </>}
      <button className={accent+' hover:underline'} onClick={()=>{setFilter('all');setSearch('');setSector('');setSort('desc');}}>{t('重置筛选','Reset filters')}</button>
      <span className={'ml-auto font-mono '+muted}>{filtered.length} / {items.length}</span>
    </div>
    {view==='matrix' ? <UniverseMatrixView archived records={filtered} onSelectTicker={select}
      skewLowMax={skew.low_max} skewHighMin={skew.high_min} ivLowMax={iv.low_max} ivHighMin={iv.high_min}/>
      : <TickerGrid records={filtered} onSelectTicker={select} viewMode={view} scoreMethod={data.skew_score_method}
        ivLowMax={iv.low_max} ivHighMin={iv.high_min}/>}
    {selected && <OptionDetail row={selected} close={()=>select(undefined)}/>}
  </>;
}

function Credit({data,initial}: {data:ReplayPanels['credit']; initial:string}) {
  const {t}=useLanguage();
  const [category,filter]=useState('all');
  const [search,setSearch]=useState('');
  const [sort,setSort]=useState('spread_desc');
  const [scale,setScale]=useState<ScaleMode>('dual');
  const [days,setDays]=useState(data.lookback_days);
  const [selected,select]=useState<CdsEntityOverview|undefined>(()=>data.entities.find(e=>e.symbol===initial.toUpperCase()));
  const [symbols,setSymbols]=useState(()=>data.entities.filter(e=>e.latest_date && e.category==='big_tech').map(e=>e.symbol));
  const toggle=(s:string)=>setSymbols(prev=>prev.includes(s)?prev.filter(v=>v!==s):[...prev,s]);
  if (!data.as_of_date) return <p>N/A · {t('截止日前无信用成交记录','No credit tape by cutoff')}</p>;
  const start = Date.parse(data.as_of_date)-days*86400000;
  const inRange=(p:CdsSeriesPoint)=>Date.parse(p.date)>=start;
  return <>
    <CdsSummaryBar summary={data.summary} entities={data.entities} onSelectCategory={filter}/>
    <CdsTrendChart archivedDays={data.lookback_days} entities={data.entities} selectedSymbols={symbols} onToggleSymbol={toggle} onApplyPreset={setSymbols}
      series={data.series.filter(inRange)} basisSeries={data.basis_series?.filter(inRange)} scaleMode={scale} onScaleModeChange={setScale}
      lookbackDays={days} onLookbackChange={setDays} onSelectEntityForAudit={select}/>
    <CdsEntityTable entities={data.entities} selectedChartSymbols={symbols} onToggleChartSymbol={toggle} onInspectEntity={select}
      categoryFilter={category} onCategoryFilterChange={filter} search={search} onSearchChange={setSearch} sortBy={sort} onSortChange={setSort}/>
    {selected && <Detail title={selected.symbol+' · '+(selected.latest_date || 'N/A')} close={()=>select(undefined)}>
      <p>{selected.name} · 5Y {number(selected.par_spread_bps ?? null,' bps')}</p>
      <CdsAudit changes={selected.cds_changes}/>
      <p className={muted}>{selected.coverage_note}</p>
    </Detail>}
  </>;
}

function Liquidity({data,initial}: {data:ReplayPanels['liquidity']; initial:string}) {
  const [scope,setScope]=useState<'all'|'core'>('all');
  const [pillar,setPillar]=useState('all');
  const [status,setStatus]=useState('all');
  const [search,setSearch]=useState('');
  const [selected,select]=useState<LiquidityIndicatorCard|null>(()=>data.indicators.find(i=>i.id===initial) || null);
  return <>
    <LiquidityHeroSummary diagnosis={data.diagnosis} pillars={data.pillars} activePillar={pillar} onSelectPillar={setPillar}/>
    <LiquidityIndicatorGrid indicators={data.indicators} scopeFilter={scope} onScopeFilterChange={setScope}
      pillarFilter={pillar} onPillarFilterChange={setPillar} statusFilter={status} onStatusFilterChange={setStatus}
      search={search} onSearchChange={setSearch} onInspectIndicator={select}/>
    <LiquidityChartsPanel structural={data.structural}/>
    <LiquidityDetailDrawer archived indicator={selected} onClose={()=>select(null)}/>
  </>;
}

function Valuation({data}: {data:ReplayPanels['valuation']}) {
  const [metric,setMetric]=useState<ActiveMetricTab>('pe');
  const shared={indices:data.indices,years:data.years,activeMetric:metric,onSelectMetric:setMetric};
  return <>
    <IndexSummaryCards {...shared}/>
    <ValuationChartsPanel {...shared} charts={data.charts} basis={data.basis}/>
  </>;
}

function Positioning({data}: {data:ReplayPanels['positioning']}) {
  const {t}=useLanguage();
  const [asset,setAsset]=useState('all');
  const shared={archived:true,lookbackDays:730,reportMode:data.metadata.cftc_report_mode,assetFilter:asset,onAssetFilterChange:setAsset};
  return <>
    <PositioningHeroSummary diagnosis={data.diagnosis} assetClasses={data.asset_classes} metadata={data.metadata}
      activeAssetFilter={asset} onSelectAssetFilter={setAsset}/>
    {data.metadata.cta_as_of_date && <CtaPositioningPanel {...shared} compositeCard={data.cta_composite_card} contracts={data.cta_contracts}
      defaultHistory={data.cta_default_history} simplifyBook={null} benchmarkEtfs={[]}/>}
    {data.metadata.cftc_as_of_date ? <LeveragedFundsPanel {...shared} contracts={data.cftc_contracts}
      equityAggregate={data.cftc_equity_aggregate} defaultHistory={data.cftc_default_history}/>
      : <p className={muted}>CFTC · N/A · {t('没有已核实发布时间的持仓报告。','No report with a verified release by the cutoff.')}</p>}
  </>;
}

export function HistoricalDashboard({module,panels,initial}: {module:Module; panels:ReplayPanels; initial:string}) {
  const {t}=useLanguage();
  if ((module==='valuation' && !panels.valuation.as_of_date)
    || (module==='liquidity' && !panels.liquidity.as_of_date)
    || (module==='positioning' && !panels.positioning.metadata.cta_as_of_date && !panels.positioning.metadata.cftc_as_of_date)) {
    return <div role="status" className="terminal-panel rounded-xl p-5">
      N/A · {t('研究截止时点前没有可用记录。展开下方观测表可查看缺失原因。','No observations available by the cutoff. Expand the evidence below for details.')}
    </div>;
  }
  switch(module) {
    case 'options': return <Options data={panels.options} initial={initial}/>;
    case 'credit': return <Credit data={panels.credit} initial={initial}/>;
    case 'liquidity': return <Liquidity data={panels.liquidity} initial={initial}/>;
    case 'valuation': return <Valuation data={panels.valuation}/>;
    case 'positioning': return <Positioning data={panels.positioning}/>;
    default: return null;
  }
}
