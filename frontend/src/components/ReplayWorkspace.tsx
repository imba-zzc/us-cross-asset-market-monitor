'use client';

import Link from 'next/link';
import { useContext, useEffect, useState } from 'react';
import { Archive, ChevronRight } from 'lucide-react';
import { HistoricalDashboard } from './ReplayPanels';
import { useLanguage } from './LanguageProvider';
import { control, Navigate } from './ResearchBar';
import { accent, muted, number, PillarGrid, ScanSummary } from './OverviewPanels';
import { ChartWorkbench } from './analytics/ChartWorkbench';
import { DivergenceScanner } from './analytics/DivergenceScanner';
import { NAV_LABELS, OVERVIEW_LABELS } from '../lib/i18n';
import { reasons } from '../lib/pairReasons';
import { Difference, lookup, Module, Projection, Query, Reading, ReplayLink, replayRequest, Snapshot, updateResearch } from '../lib/replay';
import { unitLabels } from '../types/metrics';

const routes: Record<string,Module> = {
  '/options':'options', '/cds':'credit', '/valuation':'valuation', '/liquidity':'liquidity',
  '/positioning':'positioning', '/analytics':'analytics',
};
const messages: Record<string,[string,string]> = {
  ...reasons,
  publication_or_vintage_missing:['仅限有发布与版本证据的宏观输入，缺少证据或样本时为 N/A。','Only versioned releases qualify. Missing release evidence or samples gives N/A.'],
  constituents_prices_fx_not_versioned:['财报可按披露日回放，成分、价格与汇率缺少历史版本，指数估值为 N/A。','Filings are dated. Index valuations lack constituent, price and FX vintages.'],
  tape_and_rate_vintages_missing:['缺少完整的成交发布历史和利率版本。','Tape publication history and rate vintages are incomplete.'],
  quote_release_and_vintage_missing:['期权只有延迟日终观测，缺少逐次发布与修订记录。','Delayed closes lack individual release and revision evidence.'],
  futures_and_report_vintages_missing:['期货和持仓报告均无完整的历史版本。','Futures and position report vintages are incomplete.'],
  joint_vintages_missing:['股债没有可核实的共同历史版本，扫描器已停用。','Scanner disabled because paired vintages cannot be verified.'],
  current_universe:['使用当前研究池，过往结果可能受幸存者偏差影响。','Current universe. Historical results may have survivorship bias.'],
  recomputed_tape_date:['按债市交易日使用当前重算的公开成交结果，文件日无法证明具体发布时间。','Recomputed public tapes on bond sessions. File dates do not establish publication times.'],
  latest_revisions:['按观测日回看当前修订值，可能包含之后公布的数据。','Current revisions by observation date may include later releases.'],
  release_schedule:['优先使用已核实版本。部分发布时间按日程估算，其他无凭据的序列按观测日截断，可能包含事后信息。','Verified releases take priority. Scheduled times are estimates. Other unverified series use observation dates and may include later information.'],
  dated_tape:['过滤已知在截止后披露的日汇总。旧成交文件可能缺少发布时间，利率可能已修订。','Daily aggregates with known late disclosures are withheld. Legacy tapes can lack timestamps and rates may be revised.'],
  current_constituents:['按当时可用的财报及完整周收盘估值。当前成分股有幸存者偏差，价格与汇率可能已修订。','Completed weeks and as-filed accounts. Current constituents introduce survivorship bias. Prices and FX can be revised.'],
  verified_releases_only:['仅含日终 CTA。CFTC 只纳入截至研究时点已核实发布的报告，报告日不代表发布日期。','End-of-day CTA only. CFTC requires a verified release by the cutoff. Report dates differ from publication dates.'],
  report_publication_unverified:['缺少已核实发布的 CFTC 报告','No verified CFTC release'],
  missing_or_rejected:['缺失、过期或未通过质量检查','Missing, expired or rejected'],
  missing_value:['一侧或两侧缺少观测','Missing observation on one or both sides'],
  different_mode:['回放模式不同','Different replay modes'],
  different_method:['来源、单位或方法不同','Different source, unit or method'],
  different_config:['配置或成分不一致','Configuration or roster changed'],
  missing_roster:['缺少成分记录','Missing roster'],
  missing_method:['方法证据不足','Missing method evidence'],
  no_observation:['无观测','No observation'],
  no_baseline_in_window:['窗口内无基准','No baseline in window'],
  missing_prior_bond_session:['前一债市交易日缺失','Missing prior bond session'],
};

function ColumnValue({item}: {item?: Reading | null}) {
  const {t} = useLanguage();
  const unit = item && unitLabels[item.unit as keyof typeof unitLabels];
  return <div className="whitespace-nowrap text-right font-mono">
    <strong className={item?.value == null ? muted : accent}>{number(item?.value ?? null, unit ?? (item?.unit === 'source' ? '' : ' '+(item?.unit || '')),5)}</strong>
    <div className={muted}>{item?.observation_date ?? '—'} {item?.stale && t('已过期','Stale')}</div>
    {item?.baseline_date && <small>{t('基准','Base')} {item.baseline_date}</small>}
  </div>;
}

function Provenance({row}: {row:Reading}) {
  const {t} = useLanguage();
  return <div className="max-w-sm break-words">
    <p>{row.source} · {row.method_version}</p>
    {row.published_at && <p>{t('发布','Published')} {row.published_at}</p>}
    {row.estimated_release && <p>{t('预计发布（未核实）','Scheduled (unverified)')} {row.estimated_release}</p>}
    {row.metric_id==='input' && !row.published_at && !row.vintage_date && !row.estimated_release &&
      <p>{t('仅有观测日，发布时间未知','Observation date only. Publication unknown.')}</p>}
    {row.vintage_date && <p>{t('版本日','Vintage day')} {row.vintage_date}</p>}
    {row.received_at && <p>{t('接收','Received')} {row.received_at}</p>}
    {row.revision_id && <p className="break-all">{t('修订','Revision')} {row.revision_id}</p>}
    {!!row.basis && <p className="break-all">{String(row.basis)}</p>}
  </div>;
}

function Ledger({data, diff, module, initial}: {data:Projection; diff?:Difference; module?:Module; initial:string}) {
  const {t,locale} = useLanguage();
  const [filter,setFilter] = useState(initial);
  const [available,setAvailable] = useState(false);
  const rows = diff?.readings ?? Object.fromEntries(Object.entries(data.readings).map(([id,a]) =>
    [id,{a,b:null,reason:null,delta:null}]));
  const ordered = Object.entries(rows);
  // Keep the full set of missing observations but put comparable rows first.
  if (diff) ordered.sort(([,x],[,y]) => Number(x.delta == null)-Number(y.delta == null));
  const filtered = ordered.filter(([id,{a,b,delta}]) => {
    const item = (a ?? b)!;
    const name = [id,item.name_zh,item.name_en].join(' ').toLowerCase();
    return (!module || item.module === module) && (!available || (diff ? delta : item.value) != null)
      && name.includes(filter.trim().toLowerCase());
  });
  const explain = (code:string) => messages[code] ? t(...messages[code]) : code;
  const title = (id:Module) => id === 'analytics' ? NAV_LABELS[locale].quantLab : OVERVIEW_LABELS[locale].titles[id];
  return <section className="terminal-panel overflow-hidden rounded-xl">
    <div className="flex flex-wrap items-center gap-3 px-4 py-3">
      <h2 className="text-sm font-semibold">{diff ? t('双日期复核','Date comparison') : t('观测与依据','Observations and evidence')} · {filtered.length}</h2>
      <input type="search" className={control+' sm:ml-auto'} value={filter} onChange={e => setFilter(e.target.value)}
        placeholder={t('标的或指标','Symbol or metric')} aria-label={t('筛选观测','Filter observations')}/>
      <label className="flex gap-2 text-xs"><input type="checkbox" checked={available} onChange={e => setAvailable(e.target.checked)}/>
        {diff ? t('只看可比值','Comparable only') : t('只看有值','Available only')}</label>
    </div>
    <div className="max-h-[65vh] overflow-auto">
      <table className="w-full min-w-[760px] text-left text-xs">
        <thead className={'sticky top-0 bg-terminal-card '+muted}><tr className="[&>th]:px-4 [&>th]:py-2">
          <th>{t('模块 / 指标','Module / metric')}</th>
          <th className="text-right">A · {data.as_of_date}</th>
          {diff && <><th className="text-right">B · {diff.b}</th><th className="text-right">B − A</th></>}
          <th>{t('来源、口径与缺失原因','Source, method and missing evidence')}</th>
        </tr></thead>
        <tbody>{filtered.map(([key,{a,b,reason,delta}]) => {
          const item = (a ?? b)!;
          const problem = reason || item.reason;
          return <tr key={key} className="border-t border-terminal-border hover:bg-sky-500/5 [&>td]:px-4 [&>td]:py-2">
            <td><span className={muted}>{title(item.module)}</span> <b className="font-mono">{item.symbol}</b>
              <div className="mt-0.5 font-medium">{t(item.name_zh,item.name_en)}</div></td>
            <td><ColumnValue item={a}/></td>
            {diff && <><td><ColumnValue item={b}/></td><td className="text-right font-mono font-semibold">{delta != null && delta>0 ? '+' : ''}{number(delta,'',5)}</td></>}
            <td className={muted}>
              {problem && <p className="text-amber-800 dark:text-amber-300">{explain(problem)}</p>}
              <details><summary className="cursor-pointer">{item.method_version} · {item.unit === 'source' ? t('源单位','Source unit') : item.unit}</summary>
                {a && <><b>A</b><Provenance row={a}/>{a.reason && explain(a.reason)}</>}
                {b && <><b>B</b><Provenance row={b}/>{b.reason && explain(b.reason)}</>}
              </details>
            </td>
          </tr>;
        })}</tbody>
      </table>
      {!filtered.length && <p className={'p-5 text-center '+muted}>{t('N/A · 没有匹配的历史观测','N/A · No matching observations')}</p>}
    </div>
  </section>;
}

function Summary({data}: {data: Projection}) {
  const {t} = useLanguage();
  const link = useContext(ReplayLink)!;
  const overview = data.overview;
  const clock = overview.regime_clock;
  return <>
    <section className="terminal-panel flex flex-wrap items-center justify-between gap-2 rounded-xl p-4">
      <h2 className={'text-lg font-semibold '+accent}>{t(clock.label_zh,clock.label_en)}</h2>
      <span>{t('有效支柱','Valid pillars')} {overview.valid_pillar_count}/5 · {t('覆盖率','Coverage')} {number(overview.overall_coverage*100,'%',1)}</span>
    </section>
    <PillarGrid data={overview}/>
    {data.mode === 'revised' && <ScanSummary data={overview}/>}
    <section className="terminal-panel rounded-xl p-4">
      <h2 className="mb-2 font-semibold">{t('按研究日重算的信号','Signals at the research date')} · {overview.signals.length}</h2>
      {!overview.signals.length && <p className={muted}>{t('没有满足数据和阈值要求的信号。','No signals meet the data and threshold requirements.')}</p>}
      <div className="grid max-h-64 gap-2 overflow-auto md:grid-cols-2">
        {overview.signals.map(s => <Link key={s.id} href={link(s.href)}
          className="flex items-center gap-2 rounded-lg bg-sky-500/5 px-3 py-2 text-xs hover:bg-sky-500/10">
          <strong>{s.symbol}</strong>{t(s.title_zh,s.title_en)}
          <span className={'ml-auto font-mono '+accent}>{number(s.metric_value,'',4)} {s.metric_label}</span>
          <time className={muted}>{s.as_of_date}</time><ChevronRight size={14}/>
        </Link>)}
      </div>
    </section>
  </>;
}

export default function ReplayWorkspace({path,params,navigate}: {path:string;params:Query;navigate:Navigate}) {
  const {t, locale} = useLanguage();
  const request = lookup(params);
  const day = params.get('as_of_date');
  const compare = params.get('compare');
  const [data,setData] = useState<Projection>();
  const [diff,setDiff] = useState<Difference>();
  const [failure,setFailure] = useState(false);
  const [status,setStatus] = useState('');
  const moduleId = routes[path];
  const charts = moduleId==='analytics' && params.get('tab')==='charts';
  const symbol = params.get('symbol') || params.get('inspect') || '';
  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    async function load() {
      if (!request) throw new Error('invalid_query');
      const result = await replayRequest<Projection>(request,signal);
      if (signal.aborted) return;
      if (day && day !== result.as_of_date) throw new Error('wrong_snapshot_date');
      if (compare) {
        const q = new URLSearchParams({a:result.snapshot_id || result.as_of_date,b:compare,
          lookback_days:String(result.overview.lookback_days),mode:result.mode});
        const comparison = await replayRequest<Difference>('/compare?'+q,signal);
        if (signal.aborted) return;
        if (comparison.fingerprint_a !== result.fingerprint) throw new Error('changed_during_read');
        setDiff(comparison);
      }
      setData(result);
    }
    load().catch(() => {if (!signal.aborted) setFailure(true);});
    return () => controller.abort();
  }, [request,day,compare]);

  async function save() {
    if (!data || data.snapshot_id) return;
    setStatus('saving');
    const q = new URLSearchParams({as_of_date:data.as_of_date,mode:data.mode,
      lookback_days:String(data.overview.lookback_days),fingerprint:data.fingerprint});
    try {
      const item = await replayRequest<Snapshot>('/snapshots?'+q,undefined,'POST');
      navigate({snapshot:item.id, replay:'snapshot', compare:''});
    } catch (e) { setStatus(e instanceof Error && e.message==='409' ? 'changed' : 'error'); }
  }

  if (failure || !data) return <div className="mx-auto max-w-[1600px] px-5 py-8" role={failure?'alert':'status'}>
    {failure ? t('回放不可用。请核对日期和快照，数据有变时请重新读取。','Replay unavailable. Check dates and snapshots, or reload if the inputs changed.')
      : t('正在读取历史观测…','Reading historical observations…')}
  </div>;
  const {cross,mode} = data;
  const stored = !!data.snapshot_id;
  const dashboard = !diff && moduleId && moduleId!=='analytics' && mode==='revised' && data.panels;
  const ledger = <Ledger key={path+symbol+params.get('indicator')} data={data} diff={diff} module={moduleId}
    initial={moduleId==='analytics' || !moduleId ? '' : symbol || params.get('indicator') || ''}/>;
  const focus = cross?.pairs.find(p => symbol && [p.option_symbol,p.cds_symbol].includes(symbol.toUpperCase())) ?? cross?.focus_pair;
  const title = !moduleId ? NAV_LABELS[locale].overview : moduleId === 'analytics' ? NAV_LABELS[locale].quantLab : OVERVIEW_LABELS[locale].titles[moduleId];
  const explain = (code:string) => messages[code] ? t(...messages[code]) : code;
  return <main data-uqt-replay className="mx-auto max-w-[1600px] space-y-3 px-3 pb-16 pt-4 text-[13px] sm:px-5">
    <section className="terminal-panel rounded-xl p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="flex flex-wrap items-center gap-2 text-lg font-bold">{title} <span className={'font-mono '+accent}>A · {data.as_of_date}</span>
          <span className="rounded border border-amber-500/40 px-2 py-1 text-xs text-amber-800 dark:text-amber-300">
            {stored && t('本机留存 · ','Frozen · ')}{mode==='strict' ? t('严格回放','Strict replay') : t('历史回看','History')}
          </span>
        </h1>
        {stored ? <strong className="break-all font-mono text-xs">{t('本机保存于','Saved locally')} {data.saved_at} · {data.snapshot_id?.slice(0,6)}</strong>
          : <button disabled={status==='saving'} onClick={save} className={'flex items-center gap-2 border-sky-500/50 hover:bg-sky-500/10 '+control}>
            <Archive size={15}/>{status==='saving'? t('正在保存…','Saving…') : t('保存本机快照 A','Save local snapshot A')}
          </button>}
      </div>
      {status && status!=='saving' && <p role="alert">{status==='changed' ? t('预览后数据有变，请重新读取。','Inputs changed since preview. Reload to review.')
        : t('保存失败','Snapshot save failed')}</p>}
      <div className={'mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs '+muted}>
        <span title={data.cutoff}>ET · {data.cutoff.slice(0,19).replace('T',' ')}</span><span>{t('期权截止','Options through')} {data.option_cutoff}</span>
        <span>{t('债市截止','Bonds through')} {data.bond_cutoff}</span>
        <span>{data.option_source.replace('Local BSM IV / Delta estimates',t('IV 和 Delta 为本地 BSM 估算','Local BSM IV / Delta estimates'))}</span>
      </div>
      <div className="mt-3 space-y-1 border-t border-terminal-border pt-2 text-xs leading-5">
        <p>{mode==='strict' ? t('以美东截止时刻可核实的发布版本为准，缺少证据的指标显示 N/A。','Only releases verifiable by the Eastern cutoff qualify. Missing evidence gives N/A.')
          : t('历史数据可能包含后续修订或补录，当前成分股存在幸存者偏差。','History may include revisions and backfills. Current constituents introduce survivorship bias.')}</p>
        {mode==='strict' && <button className={accent+' hover:underline'}
          onClick={()=>navigate({replay:'revised',as_of_date:data.as_of_date,snapshot:'',compare:''})}>
          {t('按此日期查看历史看板','Open historical dashboard for this date')} →
        </button>}
        {stored && mode==='revised' && !data.panels && <p>{t('此旧快照仅保存读数，不用当前数据补图。','This older snapshot contains readings only. Charts are not reconstructed.')}</p>}
        {moduleId && <p className={accent}>{explain(data.warnings[moduleId])}</p>}
        <details className={muted}><summary className="cursor-pointer">{t('口径、配置与停用项目','Methods, configuration and disabled features')} · {data.version}</summary>
          <p>{t('历史只读。刷新、编辑、日历、组合、自选和未留存的明细停用。','Read only. Refresh, editing, calendar, portfolio, watchlists and unarchived details are disabled.')}</p>
          {Object.entries(data.warnings).map(([id,code]) => <p key={id}>{id==='analytics'? NAV_LABELS[locale].quantLab : OVERVIEW_LABELS[locale].titles[id as Exclude<Module,'analytics'>]} · {explain(code)}</p>)}
          <pre className="mt-2 max-h-48 overflow-auto rounded bg-terminal-bg p-2">{JSON.stringify(data.config,null,2)}</pre>
        </details>
      </div>
    </section>
    {dashboard && <HistoricalDashboard key={path+symbol+params.get('indicator')} module={moduleId}
      panels={dashboard} initial={symbol || params.get('indicator') || ''}/>}
    {diff && <p className={'terminal-panel rounded-lg p-3 font-mono '+accent}>
      B · {diff.b} · {diff.saved_at_b ? t('本机保存于 ','Saved locally ')+diff.saved_at_b : t('重新计算','Recomputed')}
      {' · '}{diff.mode_b === 'strict' ? t('严格回放','Strict replay') : t('历史回看','History')}
    </p>}
    {moduleId==='analytics' && <Link className={accent+' inline-block hover:underline'}
      href={updateResearch(path,params,{tab:charts?'cross-asset':'charts'})}>
      {charts?t('返回股债扫描器','Back to scanner'):t('自定义图表','Custom charts')} ↗
    </Link>}
    {charts && <ChartWorkbench template={params.get('template')} replay={data}/>}
    {!charts && moduleId==='analytics' && params.has('tab') && params.get('tab')!=='cross-asset' &&
      <p className={muted}>{t('此标签无历史版本，以下仅显示股债扫描器的回放。','This tab has no archived version. Only the equity–credit scanner is available in replay.')}</p>}
    {!moduleId && !diff && <Summary data={data}/>}
    {!charts && moduleId==='analytics' && !diff && (cross?.pairs.length ?
      <DivergenceScanner data={{...cross,focus_pair:focus,scan_detail:focus ? cross.scan_archive[focus.cds_symbol] : undefined}}
        initialMetric={params.get('metric') || undefined} select={(s,metric) => navigate({symbol:s,metric})} loading={false}
        lookback={cross.lookback_days} initialLookback={cross.lookback_days} setLookback={stored ? undefined : days => navigate({lookback:String(days)})}/>
      : <div role="status" className="terminal-panel rounded-lg p-5">N/A · {mode==='strict' ? explain(data.warnings.analytics) : t('无同日期权和信用数据','No paired option and credit data')}</div>)}
    {(!charts || diff) && (moduleId!=='analytics' || cross || diff) && (dashboard
      ? <details className="space-y-2"><summary className={'cursor-pointer py-2 '+accent}>
          {t('观测、来源与缺失原因','Observations, sources and missing data')}</summary>{ledger}</details>
      : ledger)}
  </main>;
}
