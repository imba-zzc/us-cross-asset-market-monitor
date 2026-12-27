'use client';

import { useEffect, useState } from 'react';
import { History, RotateCcw, Columns2 } from 'lucide-react';
import { historical, Query, replayRequest, researchToday, Snapshot } from '../lib/replay';
import { useLanguage } from './LanguageProvider';

export type Navigate = (changes: Record<string,string> | null) => void;
export const control = 'min-w-0 rounded-md border border-terminal-border bg-terminal-bg px-2 py-1.5 text-xs text-slate-800 dark:text-slate-100';
const label = 'flex min-w-0 items-center gap-1.5';
export function ResearchBar({params, navigate}: {params: Query; navigate: Navigate}) {
  const {t} = useLanguage();
  const active = historical(params);
  const saved = params.get('snapshot') || '';
  const mode = params.get('replay') || 'strict';
  const day = params.get('as_of_date') || '';
  const other = params.get('compare') || '';
  const [list, setList] = useState<Snapshot[]>([]);
  const [failed, setFailed] = useState(false);
  const [today, setToday] = useState('');
  useEffect(() => {
    setToday(researchToday());
    const controller = new AbortController();
    setFailed(false);
    replayRequest<Snapshot[]>('/snapshots', controller.signal).then(items => {
      if (!controller.signal.aborted) setList(items);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [saved,active]);
  const describe = (v: string) => v === 'strict' ? t('当时可知','As known') : t('当前修订','Revised today');
  const options = list.map(s => <option key={s.id} value={s.id}>
    {s.as_of_date} · {describe(s.mode)} · {s.saved_at.slice(0,19).replace('T',' ')} UTC · {s.id.slice(0,6)}
  </option>);
  const choose = (id: string) => {
    const item = list.find(s => s.id === id);
    if (item) navigate({snapshot:id, as_of_date:item.as_of_date, replay:'snapshot', compare:''});
  };
  return <div data-uqt-research className={'border-t text-xs '+(active
    ? 'border-amber-500/40 bg-amber-100 text-amber-950 dark:bg-[#302514] dark:text-amber-200'
    : 'border-terminal-border text-slate-600 dark:text-slate-400')}>
    <div className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-x-3 gap-y-1.5 px-3 py-1.5 xl:px-5">
      <strong className={label}><History size={15}/>{active ? t('历史回放 · 只读','HISTORY · READ ONLY') : t('最新','Latest')}</strong>
      <label className={label}>{t('研究日','Research date')} ET
        <input className={control} type="date" min="1900-01-01" max={today} value={day}
          onChange={e => { if (e.target.value) navigate({as_of_date:e.target.value, snapshot:'', replay:mode==='revised'?'revised':'strict'}); }}/>
      </label>
      <label className={label}>{t('模式','Mode')}
        <select className={control} value={active ? mode : ''} onChange={e => {
          const v = e.target.value;
          if (!v) navigate(null);
          else if (v === 'snapshot') choose(list[0].id);
          else navigate({replay:v, as_of_date:day || today, snapshot:''});
        }}>
          <option value="">{t('最新','Latest')}</option>
          <option value="strict">{describe('strict')}</option>
          <option value="revised">{describe('revised')}</option>
          <option value="snapshot" disabled={!list.length}>{t('本机快照','Local snapshot')}</option>
        </select>
      </label>
      <select className={control+' max-w-[215px]'} aria-label={t('打开本机快照','Open local snapshot')} value={saved}
        disabled={!list.length} onChange={e => choose(e.target.value)}>
        <option value="" disabled>{failed ? t('快照列表不可用','List unavailable') : t('本机快照','Local snapshots')+' · '+list.length}</option>
        {options}
      </select>
      {active && <>
        <button type="button" className={label+' font-semibold hover:underline'} onClick={() => navigate(null)}>
          <RotateCcw size={13}/>{t('回到最新','Back to latest')}
        </button>
        <div className="flex flex-wrap items-center gap-1.5 lg:ml-auto">
          <label className={label}><Columns2 size={14}/>{t('对比 B','Compare B')}
            <input className={control} type="date" min="1900-01-01" max={today} value={other.length===10 ? other : ''}
              onChange={e => navigate({compare:e.target.value})}/>
          </label>
          {list.length > 0 && <select aria-label={t('对比快照 B','Compare snapshot B')} className={control+' max-w-[160px]'}
            value={other.length===32 ? other : ''} onChange={e => navigate({compare:e.target.value})}>
            <option value="">{t('或用快照 B','Or snapshot B')}</option>{options}
          </select>}
          {other && <button className="hover:underline" onClick={() => navigate({compare:''})}>{t('结束对比','End comparison')}</button>}
        </div>
      </>}
    </div>
  </div>;
}
