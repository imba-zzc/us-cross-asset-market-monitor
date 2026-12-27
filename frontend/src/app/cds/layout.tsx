import { Suspense } from 'react';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: '5Y CDS Monitor | US Cross-Asset Market Monitor',
  description:
    'Daily 5-year corporate Credit Default Swap (CDS) spreads for Big Tech hyperscalers, AI silicon, and Neocloud issuers sourced from DTCC SEC SBSDR & CFTC public trade tapes.',
};

export default function CdsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <Suspense fallback={<div className="p-6 font-mono">CDS · DTCC</div>}>{children}</Suspense>;
}
