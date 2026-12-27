import Link from 'next/link';
import type { PillarId } from '../../lib/overviewApi';
import { demoNotice } from '../../lib/lesson';
import { useLanguage } from '../LanguageProvider';
import { accent, muted, number } from '../OverviewPanels';
import lesson from './case.json';

const {snapshots, comparison, basket} = lesson;
const {readings} = comparison;
const panel = 'terminal-panel rounded-xl p-4 sm:p-5';
const row = 'flex flex-wrap items-center justify-between gap-2';
const caption = 'text-xs leading-5 '+muted;
const highlight = 'font-mono text-xl font-semibold '+accent;
const link = accent+' font-semibold hover:underline';
type Paths = Record<PillarId | 'scan', string>;
type Sample = typeof snapshots[number];

function Grid({head, body}: {head:string[]; body:React.ReactNode[][]}) {
  return <div className="overflow-auto rounded-lg border border-terminal-border">
    <table className="w-full whitespace-nowrap text-right font-mono text-[13px]">
      <thead className={'bg-terminal-surface text-xs '+muted}><tr>{head.map(h =>
        <th key={h} scope="col" className="px-3 py-3 font-sans font-medium first:text-left">{h}</th>)}</tr></thead>
      <tbody>{body.map((cols,i) => <tr key={i} className="border-t border-terminal-border hover:bg-sky-500/5">
        {cols.map((value,j) => <td key={j} className="px-3 py-3 first:text-left">{value}</td>)}
      </tr>)}</tbody>
    </table>
  </div>;
}

function Wings({o}: {o: Sample['option']}) {
  const {t} = useLanguage();
  return <>
    <div className={row}>
      <span>{lesson.symbol} · {t('到期','Expiry')} {o.expiration} · {o.dte} DTE · {t('单到期日','Single expiry')}</span>
      <strong className={highlight}>{number(o.raw_put_skew_vol_points,' vol',4)}</strong>
    </div>
    <p>{t('原始偏度','Raw put skew')} = 25Δ Put IV − 25Δ Call IV ≈ {number(o.put_25d_iv*100,'%',4)} − {number(o.call_25d_iv*100,'%',4)} ≈ {number(o.raw_put_skew,'',6)}</p>
    <div className="grid gap-3 lg:grid-cols-2">
      {[o.put_contract_details,o.call_contract_details].map(wing => <section key={wing.target_delta} className="min-w-0 space-y-3">
        <h2 className={row+' font-semibold'}>{wing.target_delta<0?t('看跌','Put'):t('看涨','Call')} · Δ {wing.target_delta} · {wing.selection_method==='interpolated'?t('插值','Interpolated'):wing.selection_method}
          <span className={highlight}>{number(wing.iv*100,'%',4)}</span></h2>
        <Grid head={[t('行权价','Strike'),'Bid','Ask','Mid','BSM IV','Delta']}
          body={wing.source_contracts.map(q => [q.strike,q.bid,q.ask,q.mid,number(q.iv*100,'%',3),number(q.delta,'',5)])}/>
      </section>)}
    </div>
    <p className={caption}>{t('标的','Spot')} ${o.underlying_price} · r {number(o.risk_free_rate*100,'%',4)} · F {number(o.implied_forward,'',5)} · q {number(o.implied_carry*100,'%',5)}</p>
    <p>{t('先筛选有效买卖报价，再用中点反解 IV。用合成远期估算持有成本，在两张合约之间插值至目标 Delta。正偏度表示看跌翼的 IV 更高。',
      'Valid bid–ask midpoints feed the IV solver. Parity supplies carry, then each wing is interpolated to the target Delta. A positive skew means higher put IV.')}</p>
  </>;
}

export function Evidence({module, index, href}: {module:PillarId; index:0|1; href:string}) {
  const {t} = useLanguage();
  const sample = snapshots[index];
  const side = index===0?'a':'b';
  const value = readings.cftc_net_notional_b[side];
  const l = sample.liquidity, v = sample.valuation, p = sample.positioning;
  return <section className={panel+' space-y-5'}>
    <div className={row+' border-b border-terminal-border pb-3'}>
      <div className="flex flex-wrap gap-2">
        {(['a','b'] as const).map(k => <Link prefetch={false} key={k} scroll={false} href={href+'&sample='+k}
          aria-current={side===k?'true':undefined}
          className="rounded-md border border-terminal-border px-3 py-2 font-mono text-xs aria-[current=true]:border-sky-500 aria-[current=true]:bg-sky-500/10">
          {k.toUpperCase()} · {comparison[k]}</Link>)}
      </div>
      <span className={caption}>{demoNotice}</span>
    </div>
    {module==='options' && <><div className={caption}>{t('观测日','Observation')} {sample.day} · {t('本地 BSM 估算 IV 和 Delta','Local BSM estimates for IV and Delta')}</div><Wings o={sample.option}/></>}
    {module==='credit' && <>
      <h2 className={highlight}>{lesson.symbol} · 5Y CDS · {number(readings.cds_5y_bps[side].value,' bp')} · {sample.day}</h2>
      <Grid head={[t('目标','Target'),t('基准日','Baseline'),t('末日','End'),t('实际间隔','Elapsed'),t('变化','Change')]}
        body={sample.credit.map(c => [c.target_days+'D', c.baseline_date, c.end_date, c.actual_days+'d', number(c.change_bps,' bp')])}/>
      <p>{t('100 bp 等于 1 个百分点。1D 只和前一债市交易日比较。5D 与 30D 在允许窗口内找最接近的基准。两个端点相同，变化就是 0。',
        '100 bp is one percentage point. 1D uses the preceding bond session. 5D and 30D use the nearest eligible baseline within their windows. Equal spreads give zero change.')}</p>
      <p className={caption}>{sample.credit[0].version} · {t('本例直接给定虚构利差。5D 是目标日数，请核对实际间隔。','Spreads are fictional inputs. Compare the target 5D with actual elapsed days.')}</p>
    </>}
    {module==='liquidity' && <>
      <h2 className={highlight}>{t('美联储净流动性','Fed net liquidity')} · {readings.fed_net_liquidity_t[side].observation_date}</h2>
      <Grid head={['WALCL · T','TGA · B','ON RRP · B',t('净额 · T','Net · T')]} body={[[l.walcl_t,l.tga_b,l.rrp_b,readings.fed_net_liquidity_t[side].value]]}/>
      <p>WALCL − (TGA + ON RRP) / 1,000 = {number(readings.fed_net_liquidity_t[side].value,' T')}</p>
      <p>{t('同一周三的资产减去财政部存款与隔夜逆回购。B 的逆回购确为零，抵消了另两项变化，所以净额不变。',
        'Subtract Treasury cash and overnight reverse repos from assets on the same Wednesday. Zero reverse repos in B offset the other changes, leaving net liquidity flat.')}</p>
    </>}
    {module==='valuation' && <>
      <h2 className={highlight}>{t('虚构篮子','Fictional basket')} · P/E {v.latest}× · P{v.percentile}</h2>
      <Grid head={[t('周收盘','Weekly close'),'P/E TTM']} body={basket.slice(0,v.sample_count).map(b => [b.day,b.pe+'×'])}/>
      <p>{t('以给定周度市盈率为输入。历史分位 = 100 ×（低于当前的周数 + 并列周数的一半）÷ 样本数。样本很短，不能据此判断整个市场的估值。',
        'Using the supplied weekly multiples, percentile = 100 × (weeks below + half of tied weeks) / sample size. This short history cannot establish broad market valuation.')}</p>
    </>}
    {module==='positioning' && <>
      <h2 className={highlight}>{t('杠杆基金净额','Leveraged net')} · {number(value.value,' B')} · {value.observation_date}</h2>
      <Grid head={['ES','NQ','RTY','YM',t('合计','Total')]}
        body={[[p.es_net_b,p.nq_net_b,p.rty_net_b,p.ym_net_b,value.value].map(v => number(v,' B'))]}/>
      <p>{p.lev_missing.length ? t('缺少 YM，不能把三项之和当四项合计，也不能沿用上周仓位。',
        'YM is missing. Neither the three-contract subtotal nor last week’s figure can stand in for a complete total.')
        : t('同周四份期货报告齐全，多空恰好相抵，合计 0 有效。','All four same-week futures reports are present. Longs and shorts offset, so zero is valid.')}</p>
      <p className={caption}>{t('单位为十亿美元。采用仅期货口径，日期为持仓报告日，不代表公布时间。','USD billions, futures only. The report date describes holdings and does not establish publication time.')}</p>
    </>}
  </section>;
}

export function Comparison({paths}: {paths: Paths}) {
  const {t} = useLanguage();
  const rows = [
    ['put_25d_iv_pct','25Δ Put IV','%',t(' 个百分点',' pp')],
    ['raw_skew_vol',t('原始看跌偏度','Raw put skew'),' vol',' vol'],
    ['cds_5y_bps','5Y CDS',' bp',' bp'],
    ['fed_net_liquidity_t',t('美联储净流动性','Fed net liquidity'),' T',' T'],
    ['lab_pe',t('篮子 P/E','Basket P/E'),'×','×'],
    ['cftc_net_notional_b',t('杠杆基金净额','Leveraged net'),' B',' B'],
  ] as const;
  return <section className={panel+' space-y-4'}>
    <p>{t('点击指标核对输入。A 和 B 为教学快照日，下方小字是实际观测日。只对同口径的有效值做减法。',
      'Open a metric to check inputs. A and B are lesson dates. Small dates mark observations. Subtract only comparable readings.')}</p>
    <Grid head={[t('指标','Metric'),'A · '+comparison.a,'B · '+comparison.b,'B − A']}
      body={rows.map(([id,name,unit,diff]) => {
        const r = readings[id];
        return [<Link prefetch={false} className={link} href={paths[r.b.module as PillarId]} key={id}>{name} ↗</Link>,
          ...[r.a,r.b].map(m => <div key={m.observation_date}>{number(m.value,unit,4)}<div className={caption}>{m.observation_date}</div></div>),
          <span key="delta" className={r.reason?'text-amber-700 dark:text-amber-300':accent}>
            {r.reason?t('N/A · 缺 YM','N/A · Missing YM'):number(r.delta,diff,4)}</span>];
      })}/>
    <p className={caption}>{comparison.version} · {t('信用走阔与看跌 IV 上升的单位不同，强弱请回到扫描器看标准分。','CDS and put IV moved in different units. Return to the scanner for standardized comparisons.')}</p>
  </section>;
}

export function Gaps({paths}: {paths: Paths}) {
  const {t} = useLanguage();
  const rows = [
    ['scan',lesson.gap_day,'CDS · N/A',t('缺少当天信用成交。扫描器保留空位，相邻变化也会中断。','No credit print. The empty slot also breaks consecutive changes.')],
    ['positioning',readings.cftc_net_notional_b.b.observation_date,'YM · N/A',t('少一份报告，四项合计和快照差均不可算。','One missing report blocks the aggregate and the snapshot difference.')],
    ['credit',snapshots[1].day,'1D · '+number(snapshots[1].credit[0].change_bps,' bp'),t('两个交易日利差相同。零是已观测的变化。','Two equal spreads. Zero is a measured change.')],
    ['liquidity',readings.fed_net_liquidity_t.b.observation_date,'ON RRP · '+number(snapshots[1].liquidity.rrp_b,' B'),t('周度观测和期权日终错日。零可以参与计算，不能把日期移到周五。','Weekly data and option closes differ in date. Use zero and keep the Wednesday date.')],
  ] as const;
  return <section className={panel+' space-y-4'}>
    <h2 className="text-lg font-semibold">{t('哪几个零可以保留？','Which zeros can you keep?')}</h2>
    {rows.map(([key,date,name,why]) => <div key={key} className="grid gap-2 border-t border-terminal-border pt-4 sm:grid-cols-[8rem_12rem_1fr]">
      <time className={muted}>{date}</time><Link prefetch={false} className={link} href={paths[key]}>{name} ↗</Link><span>{why}</span>
    </div>)}
    <p className={caption}>{t('退出后在总览选择「配置自己的数据」检查本机数据源。案例不会写入本机历史。','Exit to Overview and choose Set up my data to check your own feeds. No lesson values enter local history.')}</p>
  </section>;
}
