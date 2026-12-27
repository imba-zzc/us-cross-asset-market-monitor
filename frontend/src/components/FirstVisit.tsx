'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowUpRight, Database, Play } from 'lucide-react';
import { OVERVIEW_LABELS } from '../lib/i18n';
import { caseHome } from '../lib/lesson';
import { Overview, pillarIds, PillarId } from '../lib/overviewApi';
import { useLanguage } from './LanguageProvider';
import { accent, muted, number } from './OverviewPanels';

interface Setup {
  options: 'configured' | 'unconfigured' | 'mock';
  sec_default_contact: boolean;
  history: {
    option_rank_samples: number; breadth_prior: number; scan_sessions: number; scan_pairs: number;
    liquidity_days: number; valuation_weeks: number; positioning_years: number; cta_warmup: number;
  };
  jobs: Record<PillarId, 'error' | 'running' | 'completed' | 'idle' | null>;
}

function SetupGuide({data}: {data: Overview}) {
  const {locale, t} = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  const [setup, setSetup] = useState<Setup | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    setSetup(null);
    fetch((process.env.NEXT_PUBLIC_API_URL || '') + '/api/overview/setup', {cache:'no-store', signal:controller.signal})
      .then(r => { if (!r.ok) throw Error(); return r.json(); })
      .then(s => { if (!controller.signal.aborted) setSetup(s); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [data]);
  const h = setup?.history;
  const info = {
    options: [
      'THETADATA FREE EOD · 1-DAY DELAYED',
      t('本地 BSM 估算 IV 和 Delta，查看 25Δ 偏度。','Local BSM IV and Delta estimates, 25Δ skew.'),
      h && t(`滚动排名需 ${h.option_rank_samples} 个样本，广度需此前 ${h.breadth_prior} 日。`,
        `Rolling ranks need ${h.option_rank_samples} samples. Breadth needs ${h.breadth_prior} prior sessions.`),
      setup?.options === 'mock' ? t('当前为内存演示。接入时切回 ThetaData。','Mock selected. Switch to ThetaData for observed quotes.')
        : setup?.options === 'unconfigured' ? t('未配置凭据。只在本地配置 ThetaData。','Credentials missing. Configure ThetaData locally.')
        : t('核对已发布的前一交易日、报价和期限。','Check the prior published session, quotes and tenor.'),
    ],
    credit: ['DTCC SEC / CFTC', t('5 年期利差与股债扫描。','5Y spreads and equity–credit scan.'),
      h && t(`扫描窗口 ${h.scan_sessions} 个共同交易日，至少 ${h.scan_pairs} 个配对。`,
        `At least ${h.scan_pairs} pairs over ${h.scan_sessions} joint sessions.`),
      t('检查公开文件、成交置信度和两市日期。','Check tape availability, confidence and date alignment.')],
    liquidity: ['FRED · NY Fed · OFR', t('资金压力与美联储净流动性。','Funding stress and Fed net liquidity.'),
      h && t(`建议准备 ${h.liquidity_days} 天的日、周和月度序列。`,`Plan for ${h.liquidity_days} days of daily, weekly and monthly series.`),
      t('核对各分项发布日期及过期状态。','Check component release dates and expiry.')],
    valuation: ['SEC EDGAR · ETF · Yahoo Finance', t('周度 P/E 和自由现金流收益率。','Weekly P/E and FCF yield.'),
      h && t(`支柱需至少 ${h.valuation_weeks} 周 P/E 和足够成分覆盖。`,`Pillar needs ≥ ${h.valuation_weeks} P/E weeks and constituent coverage.`),
      setup?.sec_default_contact ? t('先在本地填写 VALUATION_SEC_USER_AGENT 联系信息。','Set a local VALUATION_SEC_USER_AGENT contact first.')
        : t('检查成分、周收盘及已披露财报。','Check holdings, weekly closes and filing dates.')],
    positioning: ['CFTC · Yahoo Finance', t('CTA 趋势模型与杠杆基金净额。','CTA model and leveraged fund exposure.'),
      h && t(`默认 ${h.positioning_years} 年。CTA 需 ${h.cta_warmup} 根日线预热，仓位需完整周报。`,`Default ${h.positioning_years} years. CTA uses ${h.cta_warmup} warm-up bars. Use complete weekly reports.`),
      t('检查 ES、NQ、RTY、YM 是否同周、同口径。','Check ES, NQ, RTY and YM share a report week and basis.')],
  };
  return <div id="setup-guide" className="w-full border-t border-terminal-border pt-3 text-xs">
    <p>{t('只读检查。按需在本地 .env 配置并重启后端，再到对应模块手动刷新。无需开启自动同步。',
      'Read-only check. Configure the feeds you need in the local .env, restart the API and refresh each module manually. Auto-sync is optional.')}</p>
    <div className="my-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
      {pillarIds.map(id => {
        const f = data.data_freshness[id];
        const [source, capability, history, check] = info[id];
        const job = setup?.jobs[id];
        return <article key={id} className="space-y-1.5 rounded-lg border border-terminal-border bg-terminal-bg p-3 leading-5">
          <Link href={id === 'credit' ? '/cds' : '/'+id} className={accent+' inline-flex items-center gap-2 text-sm font-bold hover:underline'}>
            {copy.titles[id]} <ArrowUpRight size={14}/>
          </Link>
          <div className="font-mono">{source}</div>
          <p>{capability}</p>
          <p className={muted}>{history ?? (failed ? t('N/A · 无法读取配置','N/A · Setup unavailable') : '…')}</p>
          <p className="border-t border-terminal-border pt-2">{t('最近观测','Latest')} · {f.date ?? 'N/A'}<br/>
            {copy.states[f.is_stale ? 'stale' : f.state]} · {copy.coverage} {number(f.coverage*100,'%')}</p>
          {job === 'running' && <p>{t('同步中','Updating')}</p>}
          {job === 'error' && <p className="font-bold text-rose-700 dark:text-rose-300">{t('上次同步失败，打开模块查看诊断。','Last sync failed. Open the module for diagnostics.')}</p>}
          <p className={muted}>{check}</p>
        </article>;
      })}
    </div>
    <Link className={accent+' hover:underline'} href="/analytics?tab=health">{copy.health} ↗</Link>
  </div>;
}

export function FirstVisit({data}: {data?: Overview}) {
  const {t, locale} = useLanguage();
  const [open, setOpen] = useState(false);
  return <div className="flex flex-wrap items-center gap-3 border-t border-sky-500/15 bg-sky-500/[.035] px-4 py-3 md:px-6">
    <Link data-uqt-case href={caseHome} prefetch={false}
      className="inline-flex items-center gap-2 rounded-md bg-sky-700 px-3 py-2 font-semibold text-white hover:bg-sky-600 dark:bg-cyan-300 dark:text-slate-950 dark:hover:bg-cyan-200">
      <Play size={14}/>{t('体验跨资产案例','Try the cross-asset case')}
    </Link>
    {data && <>
      <button type="button" aria-expanded={open} onClick={() => setOpen(v => !v)}
        className={accent+' inline-flex items-center gap-2 rounded-md border border-sky-500/40 px-3 py-2 font-semibold hover:bg-sky-500/10'}>
        <Database size={14}/>{t('配置自己的数据','Set up my data')} {open ? '−' : '+'}
      </button>
      <Link prefetch={false} href="/options?demo=1" className={accent+' hover:underline'}>{OVERVIEW_LABELS[locale].demo} ↗</Link>
    </>}
    <span className={muted+' text-xs sm:ml-auto'}>{t('两个 Demo 均用虚构数据，无需密钥，不写入行情历史。','Both demos use fictional inputs. No keys or market history writes.')}</span>
    {open && data && <SetupGuide data={data}/>}
  </div>;
}
