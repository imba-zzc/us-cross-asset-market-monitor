import { describe, nameOf, optionLabel, plotUnit, reason, type Study, type Translate } from './charts';
import type { Locale } from './i18n';

export function chartCsv(data: Study, locale: Locale) {
  const t: Translate = (zh, en) => (locale === 'zh' ? zh : en);
  const { params: p, pair } = data;
  const rows: unknown[][] = [
    [t('研究口径', 'Method'), data.version, describe(t, data.mode), data.as_of_date, data.cutoff, p.snapshot_id],
    [
      t('范围', 'Range'),
      data.start,
      data.end,
      describe(t, p.transform),
      t('窗口', 'Window'),
      p.window,
      t('最少样本', 'Minimum'),
      data.minimum,
    ],
    [
      t('配对', 'Pair'),
      p.series[0],
      p.series[1],
      describe(t, p.basis),
      pair && describe(t, pair.frequency),
      t('正滞后表示 X 领先 Y，相关不代表因果', 'Positive lag means X leads Y. Correlation is not causation.'),
    ],
    [
      t('时间对齐', 'Alignment'),
      t(
        '日频按共同交易日，日周按周观测当日，双周线按同一 ISO 周',
        'Common daily sessions, exact date for mixed inputs, same ISO week for two weekly inputs',
      ),
    ],
    [
      t('事件', 'Events'),
      p.events,
      t('报告日与观测日不代表公布日', 'Report and observation dates do not establish publication'),
    ],
    [optionLabel(t), data.option_cutoff],
    [
      t('序列', 'Series'),
      t('名称', 'Name'),
      t('原单位', 'Raw unit'),
      t('显示单位', 'Plot unit'),
      t('频率', 'Frequency'),
      t('来源', 'Source'),
      t('可知时间', 'Available at'),
      t('版本', 'Version'),
      t('期限', 'Term'),
      t('基期', 'Base date'),
      t('说明', 'Notes'),
    ],
    ...data.series.map((s) => [
      s.key,
      nameOf(s, locale),
      s.unit,
      plotUnit(s, p),
      describe(t, s.frequency),
      s.source,
      s.available_at,
      s.method_version,
      s.term_method,
      s.base_date,
      reason(t, s.reason || s.warning),
    ]),
    [
      t('观测日', 'Observation date'),
      t('序列', 'Series'),
      t('原值', 'Raw'),
      t('显示值', 'Plotted'),
      'n',
      t('原因', 'Reason'),
    ],
  ];
  for (const s of data.series)
    for (const pt of s.points) rows.push([pt.date, s.key, pt.raw, pt.value, pt.n, reason(t, pt.reason)]);
  if (pair) {
    rows.push([
      t('窗口起点', 'Window start'),
      t('终点', 'End'),
      'X ' + t('日期', 'date'),
      'Y ' + t('日期', 'date'),
      'X',
      'Y',
      'X ' + t('状态', 'status'),
      'Y ' + t('状态', 'status'),
      'r',
      'n',
      t('原因', 'Reason'),
    ]);
    for (const r of pair.rolling)
      rows.push([
        r.start,
        r.date,
        r.x_date,
        r.y_date,
        r.x,
        r.y,
        reason(t, r.x_reason),
        reason(t, r.y_reason),
        r.r,
        r.n,
        reason(t, r.reason),
      ]);
    rows.push([t('滞后', 'Lag'), 'r', 'n', t('原因', 'Reason')]);
    for (const r of pair.lags) rows.push([r.lag, r.r, r.n, reason(t, r.reason)]);
  }
  rows.push([t('日期', 'Date'), t('事件类别', 'Event type'), t('名称', 'Name'), t('公布时刻', 'Publication time')]);
  for (const e of data.events) rows.push([e.date, describe(t, e.kind), t(e.title_zh, e.title), e.stamp]);
  const encode = (v: unknown) => {
    let s = String(v ?? 'N/A');
    if (typeof v === 'string' && /^\s*[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  };
  return '\ufeff' + rows.map((row) => row.map(encode).join(',')).join('\r\n');
}

export async function saveChartFile(blob: Blob, format: 'png' | 'csv') {
  if (document.documentElement.dataset.uqt === 'macos') {
    // WKWebView denies blob navigation. The main-frame bridge opens the existing native save sheet.
    const reader = new FileReader();
    const body = await new Promise<string>((resolve, reject) => {
      reader.onload = () => resolve(String(reader.result).split(',')[1]);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
    window.dispatchEvent(new CustomEvent('uqt-chart-export', { detail: { format, body } }));
    return;
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'cross-chart.' + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

export async function chartImage(svg: SVGSVGElement, data: Study, locale: Locale) {
  const t: Translate = (zh, en) => (locale === 'zh' ? zh : en);
  const p = data.params;
  const labels = [
    [data.version, describe(t, data.mode), data.cutoff, data.start + ' – ' + data.end].join(' · '),
    [
      describe(t, p.transform),
      'W=' + p.window,
      'min n=' + data.minimum,
      describe(t, p.basis),
      data.pair && describe(t, data.pair.frequency),
    ].join(' · '),
    ...data.series.map(
      (s, i) =>
        String.fromCharCode(65 + i) +
        '   ' +
        nameOf(s, locale) +
        '   ' +
        s.unit +
        '   ' +
        s.method_version +
        '   ' +
        (s.term_method || ''),
    ),
    optionLabel(t) + ' · ' + data.option_cutoff,
  ];
  const img = new Image();
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' }));
  try {
    const width = svg.viewBox.baseVal.width,
      height = svg.viewBox.baseVal.height;
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(width, 920) * 2;
    canvas.height = (height + labels.length * 24 + 30) * 2;
    const ctx = canvas.getContext('2d')!;
    ctx.scale(2, 2);
    ctx.fillStyle = '#091323';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.font = '14px monospace';
    labels.forEach((label, i) => {
      ctx.fillStyle = i < 2 ? '#67e8f9' : '#f1f5f9';
      ctx.fillText(label, 20, 24 + i * 24, canvas.width / 2 - 40);
    });
    img.src = url;
    await img.decode();
    ctx.drawImage(img, (canvas.width / 2 - width) / 2, labels.length * 24 + 20, width, height);
    return await new Promise<Blob>((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject()), 'image/png'));
  } finally {
    URL.revokeObjectURL(url);
  }
}
