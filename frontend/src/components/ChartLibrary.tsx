'use client';

import Link from 'next/link';
import { createContext, useState, useEffect, type MutableRefObject } from 'react';
import { ChartNoAxesCombined } from 'lucide-react';
import { chartRequest, library, templateLink, type Template, type ChartParams } from '../lib/charts';
import { useLanguage } from './LanguageProvider';
import { control } from './ResearchBar';

const action = control + ' inline-flex items-center gap-1 hover:border-sky-500';
const accent = 'text-sky-700 dark:text-cyan-300';
export type Draft = { id: string; params: ChartParams };
export const ChartDraft = createContext<MutableRefObject<Draft | null> | null>(null);

export function useChartLibrary(enabled = true) {
  const [items, setItems] = useState<Template[]>([]);
  const [error, setError] = useState(false);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    chartRequest<{ items: Template[] }>(library, controller.signal)
      .then((list) => {
        if (!controller.signal.aborted) {
          setItems(list.items ?? []);
          setError(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoaded(true);
      });
    return () => controller.abort();
  }, [enabled]);
  return { items, setItems, error, loaded };
}

export function ChartLinks() {
  const { t } = useLanguage();
  const { items } = useChartLibrary();
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <Link className={action + ' font-semibold'} href="/analytics?tab=charts">
        <ChartNoAxesCombined className={accent} size={15} />
        {t('自定义图表', 'Custom charts')}
      </Link>
      {items
        .filter((s) => s.params)
        .map((s) => (
          <Link key={s.id} href={templateLink(s)} className={action + ' max-w-full'}>
            <span className="truncate">
              {s.favorite ? '★ ' : ''}
              {s.name}
            </span>
          </Link>
        ))}
    </div>
  );
}
