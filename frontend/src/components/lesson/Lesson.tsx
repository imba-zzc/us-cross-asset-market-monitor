'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import { usePathname, useSearchParams } from 'next/navigation';
import { ArrowLeft, ArrowRight, ArrowUpRight, LogOut, ScanLine } from 'lucide-react';
import { caseHome, demoNotice } from '../../lib/lesson';
import { ReplayLink } from '../../lib/replay';
import type { Overview } from '../../lib/overviewApi';
import { scanKeys, type ScanDetail } from '../../types/analytics';
import { useLanguage } from '../LanguageProvider';
import { useTheme } from '../ThemeProvider';
import { LanguageToggle } from '../LanguageToggle';
import { ThemeToggle } from '../ThemeToggle';
import { accent, muted, number, ScanSummary } from '../OverviewPanels';
import { Timeline, useScanLabels } from '../analytics/DivergenceScanner';
import { RadialGauge } from '../RadialGauge';
import lesson from './case.json';
import { Evidence, Comparison, Gaps } from './Readings';

const {symbol, comparison, scan, scan_config: config} = lesson;
const paths = {
  home:caseHome, scan:'/analytics?demo=case', options:'/options?demo=case', credit:'/cds?demo=case',
  compare:'/analytics?demo=case&step=compare', gaps:'/analytics?demo=case&step=gaps',
  liquidity:'/liquidity?demo=case', valuation:'/valuation?demo=case', positioning:'/positioning?demo=case',
};
type Step = keyof typeof paths;
const sequence = Object.keys(paths) as Step[];
const journey: Step[] = ['home','scan','options','credit','compare','gaps'];
const cards = ['options','credit','liquidity','valuation','positioning'] as const;
const panel = 'terminal-panel rounded-xl p-4 sm:p-5';
const button = 'inline-flex items-center gap-2 rounded-md border border-sky-500/40 px-3 py-2 font-semibold hover:bg-sky-500/10';
const primary = button+' bg-sky-700 text-white hover:bg-sky-600 dark:bg-cyan-300 dark:text-slate-950 dark:hover:bg-cyan-200';

function useLabels() {
  const {t} = useLanguage();
  return {
    home:t('发现风险','Spot risk'), scan:t('股债扫描','Scan'), options:t('期权两翼','Option wings'),
    credit:t('信用依据','Credit'), compare:t('对比快照','Compare'), gaps:t('数据缺口','Gaps'),
    liquidity:t('流动性','Liquidity'), valuation:t('估值','Valuation'), positioning:t('仓位','Positioning'),
  };
}

function Discovery() {
  const {t} = useLanguage();
  const {theme} = useTheme();
  const labels = useLabels();
  const dark = theme === 'dark';
  const put = scan.cells.put_25d_iv_pct;
  const r = comparison.readings;
  const metrics = {
    options: [r.put_25d_iv_pct.b,'25Δ Put IV','%'],
    credit: [r.cds_5y_bps.b,'5Y CDS',' bp'],
    liquidity: [r.fed_net_liquidity_t.b,t('美联储净流动性','Fed net liquidity'),' T'],
    valuation: [r.lab_pe.b,t('虚构篮子 P/E','Fictional basket P/E'),'×'],
    positioning: [r.cftc_net_notional_b.b,t('杠杆基金净额','Leveraged net'),' B'],
  } as const;
  return <>
    <section className="flex flex-col items-center justify-between gap-3 rounded-xl sm:flex-row border border-sky-500/40 bg-gradient-to-r from-sky-500/10 to-terminal-card px-5 py-3 sm:px-8">
      <div className="max-w-4xl flex-1 space-y-3">
        <p className={'font-mono text-xs font-semibold '+accent}>{symbol} · 5Y CDS × 25Δ PUT IV · {put.last_date}</p>
        <h2 className="text-xl font-semibold sm:text-2xl">{t('信用利差扩大，期权也同样紧张吗？','Credit spreads widened. Did options show the same stress?')}</h2>
        <p className="leading-6">{t('同日配对中，利差比自身均值高','On matched dates, credit stands')} <b className="text-rose-700 dark:text-rose-300">{put.last.cds_z} σ</b>{t('，看跌 IV 高',' above its mean and put IV stands')} <b className={accent}>{put.last.pressure_z} σ</b>{t('。σ 表示样本标准差。',' above its own. σ denotes a sample standard deviation.')}</p>
        <Link prefetch={false} href={paths.scan} className={primary}>{t('查看标准分差','Inspect Z gap')} · {number(put.current_gap)} <ArrowRight size={15}/></Link>
      </div>
      <div className="mx-auto flex max-w-56 flex-col items-center text-xs sm:mx-3">
        <RadialGauge idPrefix="lesson" symbol={symbol} label={t('分差','Gap')}
          value={put.percentile} isUnavailable={put.percentile == null} isDark={dark}
          color={dark?'#22d3ee':'#0369a1'} glowColor="#0891b2" displayText={'P'+number(put.percentile)}/>
        <span className={muted}>{t('分差历史分位','Gap percentile')} · n={put.percentile_samples}</span>
        <span className="mt-1 text-center text-[10px] text-amber-700 dark:text-amber-300">{demoNotice}</span>
      </div>
    </section>
    <div className="grid gap-3 min-[380px]:grid-cols-2 lg:grid-cols-5">
      {cards.map(key => {
        const [row, name, unit] = metrics[key];
        return <Link prefetch={false} key={key} className="terminal-card rounded-xl p-4 hover:border-sky-500" href={paths[key]}>
          <div className={'flex items-center justify-between font-semibold '+accent}>{labels[key]} <ArrowUpRight size={16}/></div>
          <div className={'mt-4 text-xs '+muted}>{name}</div>
          <div className="my-1 font-mono text-xl font-bold">{number(row.value,unit,3)}</div>
          <time className={'font-mono text-xs '+muted}>{row.observation_date}</time>
          {row.value == null && <span className="ml-2 text-amber-700 dark:text-amber-300">{t('缺 YM','YM missing')}</span>}
        </Link>;
      })}
    </div>
    <ReplayLink.Provider value={() => paths.scan}>
      <ScanSummary notice={demoNotice} data={{lookback_days:0, scan_summary:lesson.scan_summary as Overview['scan_summary']}}/>
    </ReplayLink.Provider>
    <p className={muted}>{t('这五张卡片的观测日不同。点击任一张查看输入。T 表示万亿美元，B 表示十亿美元。历史分位只描述本案例，不能预测违约。','The cards use different observation dates. Open any card to audit inputs. T and B denote USD trillions and billions. The percentile describes this sample only and cannot predict default.')}</p>
  </>;
}

function Scanner({axis}: {axis:string | null}) {
  const {t} = useLanguage();
  const {states,reason} = useScanLabels();
  const metric = scanKeys.find(k => k === axis) ?? scanKeys[0];
  const cell = scan.cells[metric] as ScanDetail;
  const labels = {put_25d_iv_pct:'25Δ Put IV (%)', atm_iv_pct:'ATM IV (%)', raw_skew_vol:t('偏度 (vol)','Skew (vol)'), spot:t('股价 (USD)','Spot (USD)')};
  const last = cell.last;
  return <section className={panel+' text-xs'}>
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {scanKeys.map(k => {
        const c = scan.cells[k] as ScanDetail;
        return <Link prefetch={false} key={k} href={paths.scan+'&metric='+k} scroll={false} aria-current={k===metric?'true':undefined}
          className="rounded-lg border border-terminal-border p-3 hover:border-sky-500 aria-[current=true]:border-sky-500 aria-[current=true]:bg-sky-500/10">
          <span className={muted}>{k==='spot'?'−':''}{labels[k]}</span>
          <div className={'mt-1 font-mono text-base font-bold '+accent}>{number(c.current_gap)} · {c.state ? states[c.state] : reason(c.reason)}</div>
        </Link>;
      })}
    </div>
    <p className="mt-4 text-sm font-medium">{symbol} · {cell.last_date} · Z(CDS) − Z({metric==='spot'?'−':''}{labels[metric]}) = {number(last?.cds_z ?? null)} − ({number(last?.pressure_z ?? null)}) = <strong className={accent}>{number(cell.current_gap)}</strong></p>
    <p className={'mt-1 leading-5 '+muted}>{t('共同交易日窗口','Joint sessions')} {config.window} · n={last?.count ?? 'N/A'} ≥ {config.minimum} · {t('背离边界','Gap band')} ±{config.threshold} · {t('正值表示信用相对压力更高。相关系数使用相邻交易日变化。股价图展示原价。','A positive gap means greater relative credit pressure. Correlation uses adjacent changes. Spot is plotted without inversion.')}</p>
    <Timeline cell={cell} label={labels[metric]} threshold={config.threshold}
      notice={demoNotice+' · '+t('IV 和 Delta 为本地 BSM 估算','Local BSM IV and Delta estimates')}/>
    <p className={'mt-2 '+muted}>{cell.method_version} · {cell.count}/{cell.sessions} {t('同日配对','matched sessions')} · {lesson.gap_day} {reason('missing_cds')} · {t('缺口不补值，窗口未积累足够配对时分差为 N/A。','Gaps stay open. A short window leaves the gap N/A.')}</p>
  </section>;
}

export function LessonView({path, step, metric, snapshot}: {
  path:string; step:string | null; metric:string | null; snapshot:string | null;
}) {
  const {t} = useLanguage();
  const labels = useLabels();
  const active: Step = path === '/analytics' ? (step==='compare' || step==='gaps' ? step : 'scan')
    : cards.find(k => paths[k].split('?')[0] === path) ?? 'home';
  const index = journey.indexOf(active);
  const next = index >= 0 ? journey[index+1] : null;
  const previousStep = journey[index-1] ?? 'home';
  const evidence = cards.find(k => k === active);
  const title = labels[active];
  useEffect(() => {
    const previous = document.title;
    document.title = title+' · '+demoNotice;
    return () => {document.title = previous;};
  }, [title]);
  return <div data-uqt-lesson={active}>
    <header className="sticky top-0 z-30 border-b border-amber-500/40 bg-terminal-surface text-xs">
      <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-2 px-4 py-2 sm:px-6">
        <strong className="flex items-center gap-2 text-amber-800 dark:text-amber-300"><ScanLine size={18} className="shrink-0"/>{demoNotice}</strong>
        <div className="flex flex-wrap items-center gap-1.5">
          <LanguageToggle/><ThemeToggle/>
          <Link data-uqt-exit replace href="/" prefetch={false} className={button}><LogOut size={14}/>{t('退出 Demo','Exit demo')}</Link>
        </div>
      </div>
    </header>
    <main className="mx-auto max-w-[1360px] space-y-4 px-4 py-5 text-sm sm:px-6">
      <nav className="flex flex-wrap gap-1.5 text-xs" aria-label={t('教学步骤','Lesson navigation')}>
        {sequence.map((key,i) => <Link prefetch={false} key={key} href={paths[key]} aria-current={key===active?'page':undefined}
          className="rounded-md border border-terminal-border bg-terminal-surface px-2.5 py-2 font-semibold hover:border-sky-500 aria-[current=page]:border-sky-500 aria-[current=page]:bg-sky-500/15 aria-[current=page]:text-sky-700 dark:aria-[current=page]:text-cyan-300">
          {i<journey.length && <span className="mr-1.5 font-mono opacity-75">0{i+1}</span>}{labels[key]}
        </Link>)}
      </nav>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className={'mb-1 text-xs '+muted}>{t('离线案例 · 虚构发行人','Offline case · fictional issuer')} {symbol} · {comparison.a} → {comparison.b} ET</div>
          <h1 className="text-2xl font-bold">{title}</h1>
        </div>
        {index>0 && next && <Link prefetch={false} className={primary} href={paths[next]}>{labels[next]} <ArrowRight size={16}/></Link>}
      </div>
      <p className={'text-xs '+muted}>{t('真实期权口径','Real option feed convention')} · THETADATA FREE EOD · 1-DAY DELAYED · {t('IV 和 Delta 均为本地 BSM 估算。只读，不同步、不保存、不发通知。','IV and Delta are local BSM estimates. Read only. No sync, saves or notifications.')}</p>
      {active==='home' && <Discovery/>}
      {active==='scan' && <Scanner axis={metric}/>}
      {evidence && <Evidence module={evidence} index={snapshot==='a'?0:1} href={paths[evidence]}/>}
      {active==='compare' && <Comparison paths={paths}/>}
      {active==='gaps' && <Gaps paths={paths}/>}
      <div className="flex flex-wrap justify-between gap-2 border-t border-terminal-border pt-4 text-xs">
        {index !== 0 && <Link prefetch={false} href={paths[previousStep]} className={button}><ArrowLeft size={14}/>{labels[previousStep]}</Link>}
        <span className={muted+' self-center'}>{lesson.version}</span>
        {index<0 ? <Link prefetch={false} className={button} href={paths.compare}>{labels.compare} →</Link>
          : next ? <Link prefetch={false} data-uqt-next href={paths[next]} className={button}>{labels[next]} →</Link>
          : <Link replace href="/" prefetch={false} className={primary}>{t('退出 Demo，返回总览','Exit demo to overview')} <LogOut size={14}/></Link>}
      </div>
    </main>
  </div>;
}

export default function Lesson() {
  const params = useSearchParams();
  const path = usePathname().replace(/\/$/, '') || '/';
  return <LessonView path={path} step={params.get('step')} metric={params.get('metric')} snapshot={params.get('sample')}/>;
}
