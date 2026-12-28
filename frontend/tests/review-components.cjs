// Run in Node with react-test-renderer matching the project's React version.
// Only layout, providers and HTTP responses are simulated. Recharts produces the SVG paths.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
const React = require('react');
const { act, create } = require('react-test-renderer');

for (const ext of ['.ts', '.tsx']) {
  require.extensions[ext] = (module, filename) => {
    const result = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
      fileName: filename,
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX,
        target: ts.ScriptTarget.ES2022, esModuleInterop: true },
    });
    module._compile(result.outputText, filename);
  };
}
function replaceModule(name, exports) {
  const filename = require.resolve(name);
  require.cache[filename] = { id: filename, filename, loaded: true, exports };
}
let zh = false, theme = 'dark';
replaceModule('../src/components/ThemeProvider', { useTheme: () => ({theme}) });
const translate = (cn, en) => zh ? cn : en;
replaceModule('../src/components/LanguageProvider', {
  useLanguage: () => ({isZh: zh, locale: zh ? 'zh' : 'en', t: translate}),
});
replaceModule('../src/components/MarketRefreshProvider', {
  useMarketRefresh: () => ({options: {revision: 1}, cds: {revision: 0}, liquidity: {revision: 0}}),
});
replaceModule('../src/components/TerminalNav', { useConfigRevision: () => 0 });
const charts = require('recharts');
replaceModule('recharts', {...charts, ResponsiveContainer: ({children}) =>
  React.cloneElement(children, {width: 760, height: 300})});
const { StrategySandboxPanel } = require('../src/components/StrategySandboxPanel');
const { PeerComparePanel } = require('../src/components/analytics/PeerComparePanel');
const { DispersionPanel } = require('../src/components/analytics/DispersionPanel');

// The tooltip registers a keyboard handler even when rendered without a DOM.
global.document = {addEventListener() {}, removeEventListener() {}};
const reply = (data, status=200) => Response.json(data, {status});
const render = async (component, props) => {
  let view;
  await act(async () => { view = create(React.createElement(component, props)); });
  return view;
};
const text = view => JSON.stringify(view.toJSON());
const paths = view => view.root.findAllByType('path')
  .filter(node => node.props.className?.includes('recharts-line-curve'));
const click = (view, name) => act(async () => {
  view.root.findAllByType('button').find(b => b.children.includes(name)).props.onClick();
});

test('sandbox clears amounts, chart and Greeks, ignores stale responses and handles old errors', async () => {
  const record = {symbol:'TEST', valuation_date:'2025-04-01', dte:30, status:'valid', provider:'MockProvider'};
  const success = {net_entry_usd:363.5, is_credit:false, breakevens:[], spot:150, days_elapsed:7,
    legs:[{label:'Test put', quantity:1, strike:165, dte:30, entry_price:3.635, price_source:'quote_midpoint',
      target_delta:-.25, actual_delta:-.246, iv:.46, bid:3.54, ask:3.73}],
    greeks_position:{delta_dollars:1234, vega_usd:11, theta_daily_usd:-3}, greeks:{gamma:1,vanna:1,volga:1},
    payoff_curve:[{spot:120,pnl_expiry_usd:100,pnl_t_usd:50},{spot:150,pnl_expiry_usd:-100,pnl_t_usd:-50}],
    pnl_matrix:[], spot_shocks_pct:[]};
  let resolveLate;
  global.fetch = async (_, req) => {
    const id = JSON.parse(req.body).template_id;
    if (id === 'calendar_spread') return reply({detail:{code:'missing_term_structure'}}, 422);
    if (id === 'short_strangle') return new Promise(resolve => { resolveLate = resolve; });
    if (id === 'iron_condor') return reply({detail:'Legacy quote failure'}, 422);
    return reply(success);
  };
  const view = await render(StrategySandboxPanel, {record});
  assert.match(text(view), /363.50/);
  assert.match(text(view), /3.635/);
  assert.match(text(view), /-0.2460/);
  assert.ok(paths(view).length);
  await click(view, 'Calendar Spread');
  assert.match(text(view), /No verified far expiry/);
  assert.doesNotMatch(text(view), /363.50|1234|3.635|Vega/);
  assert.equal(paths(view).length, 0);
  assert.equal(view.root.findAllByType('table').length, 0);
  await click(view, 'Short Strangle');
  await click(view, 'Calendar Spread');
  await act(async () => { resolveLate(reply(success)); });
  assert.match(text(view), /No verified far expiry/);
  assert.doesNotMatch(text(view), /363.50/);
  await click(view, 'Iron Condor');
  assert.match(text(view), /Legacy quote failure/);
  await click(view, 'Bear Put Spread');
  global.fetch = async () => reply({detail:{code:'missing_term_structure'}}, 422);
  zh = true;
  await act(async () => view.update(React.createElement(StrategySandboxPanel,
    {record: {...record, symbol:'OTHER', valuation_date:'2025-04-02'}})));
  assert.match(text(view), /缺少可核验的远月/);
  assert.doesNotMatch(text(view), /363.50|1234|3.635/);
  zh = false;
  view.unmount();
});

test('peer VRP curve breaks across null, keeping zero', async () => {
  const series = [2,0,null,1,3].map((v,i) => ({date:String(i), NVDA__vrp_vol:v}));
  global.fetch = async () => reply({series, latest:[]});
  const view = await render(PeerComparePanel, {availableTickers:['NVDA']});
  await act(async () => view.root.findByType('select').props.onChange({target:{value:'vrp_vol'}}));
  const curve = paths(view).find(p => p.props.d);
  assert.equal(curve.props.d.match(/M/g).length, 2);
  assert.doesNotMatch(curve.props.d, /NaN/);
  view.unmount();
});

test('correlation renders negative, zero and infeasible cards, signed axis and split SVG', async () => {
  const series = [-33.3,0,null,20,40].map((v,i) => ({date:String(i), qqq_mag7__corr_pct:v}));
  const baskets = [-33.3,0,null].map((v,i) => ({
    id:['qqq_mag7','spy_universe','soxx_semis'][i], title_en:'Basket', title_zh:'篮子',
    implied_correlation_pct:v, correlation_status:v == null ? 'infeasible' : 'valid',
    dispersion_vol_points:1.5, index_iv_pct:10, constituent_count:3,
  }));
  global.fetch = async () => reply({series, baskets, relative_rankings:[]});
  const view = await render(DispersionPanel);
  for (const fragment of ['-33.3%', '0.0%', 'N/A', 'cannot match']) assert.ok(text(view).includes(fragment));
  const curve = paths(view).find(p => p.props.d);
  assert.equal(curve.props.d.match(/M/g).length, 2);
  assert.ok(view.root.findAllByType('tspan').some(t => /^-\d+%$/.test(t.children.join(''))));
  const content = view.root.findByType(charts.Tooltip).props.content;
  for (const [value, expected] of [[-33.3,'-33.3%'], [0,'0.0%'], [null,'N/A']]) {
    const tip = create(content({active:true, label:'TEST', payload:[{value, name:'proxy', dataKey:'qqq_mag7__corr_pct'}]}));
    assert.ok(text(tip).includes(expected));
    tip.unmount();
  }
  view.unmount();
});

const { LeveragedFundsPanel } = require('../src/components/positioning/LeveragedFundsPanel');

test('incomplete CFTC weeks break the SVG and identify missing futures in both themes', async () => {
  const props = {contracts: [], defaultHistory: {}, reportMode: 'futures_only', lookbackDays: 365,
    onAssetFilterChange: () => {}, assetFilter: 'all'};
  const equityAggregate = [10, 0, null, -5, 6, null].map((value, i) => ({
    report_date: new Date(Date.UTC(2025, 0, 7 + 7*i)).toISOString().slice(0, 10),
    lev_funds_net_notional_b: value, lev_missing: value == null ? ['NQ'] : [], spx_price: 100+i,
  }));
  for (const cn of [false, true]) {
    zh = cn;
    theme = cn ? 'light' : 'dark';
    const view = await render(LeveragedFundsPanel, {...props, equityAggregate});
    assert.match(text(view), cn ? /3\/4，缺少 NQ/ : /3\/4, missing NQ/);
    assert.match(text(view), /N\/A/);
    const path = view.root.findAllByType('path').find(p => p.props.className?.includes('recharts-area-curve'));
    assert.equal(path.props.d.match(/M/g).length, 2);
    assert.doesNotMatch(path.props.d, /NaN/);
    const tip = view.root.findByType(charts.Tooltip).props;
    assert.equal(tip.filterNull, false);
    for (const [i, label] of [[2, 'N/A'], [1, '$0.00B']]) {
      const hover = create(tip.content({active:true, payload:[{payload:equityAggregate[i]}]}));
      assert.ok(text(hover).includes(label));
      if (i === 2) assert.match(text(hover), /NQ/);
      hover.unmount();
    }
    const missingWeek = equityAggregate.filter((_, i) => i !== 2);
    await act(async () => view.update(React.createElement(LeveragedFundsPanel, {...props, equityAggregate: missingWeek})));
    const split = view.root.findAllByType('path').find(p => p.props.className?.includes('recharts-area-curve'));
    assert.equal(split.props.d.match(/M/g).length, 2);
    await act(async () => view.update(React.createElement(LeveragedFundsPanel, {...props, equityAggregate: []})));
    assert.match(text(view), cn ? /暂无 CFTC/ : /No CFTC Equity/);
    view.unmount();
  }
  zh = false;
  theme = 'dark';
});

test('uneven payoff prices use proportional line segments and calendar evidence errors clear results', async () => {
  const record = {symbol:'TEST', valuation_date:'2025-04-01', dte:30, status:'valid', provider:'MockProvider'};
  const success = {net_entry_usd:10, is_credit:false, breakevens:[500.10, 501.90], spot:500, days_elapsed:7,
    legs:[], greeks_position:{delta_dollars:1234, vega_usd:11, theta_daily_usd:-3}, greeks:{gamma:1,vanna:1,volga:1},
    payoff_curve:[490,500,501,502,510].map(spot => ({spot,pnl_expiry_usd:spot === 501 ? 90 : -10,pnl_t_usd:-5})),
    max_profit_grid_usd:90, max_loss_grid_usd:-10, pnl_matrix:[], spot_shocks_pct:[]};
  global.fetch = async (_, req) => JSON.parse(req.body).template_id === 'calendar_spread'
    ? reply({detail:{code:'no_valid_quote', leg:'far', reason:'missing_call_put_pair_for_forward'}},422) : reply(success);
  for (const cn of [false, true]) {
    zh = cn;
    theme = cn ? 'dark' : 'light';
    const view = await render(StrategySandboxPanel, {record});
    const d = paths(view)[0].props.d;
    assert.doesNotMatch(d, /C|NaN/);
    const xs = [...d.matchAll(/[ML]([0-9.]+),/g)].map(m => +m[1]);
    assert.equal(xs.length, 5);
    assert.ok(Math.abs((xs[1]-xs[0]) / (xs[2]-xs[1]) - 10) < .001);
    assert.ok(view.root.findAllByType(charts.ReferenceLine).some(l => l.props.x === 500));
    const label = view.root.findByType(charts.Tooltip).props.labelFormatter(0,[{payload:{spot:501}}]);
    assert.equal(label.props.children[1], '$501.00');
    assert.match(label.props.children[0].props.children, /DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据/);
    assert.match(text(view), cn ? /展示区间/ : /within displayed range/);
    await click(view, cn ? '日历价差 (Calendar Spread)' : 'Calendar Spread');
    assert.match(text(view), cn ? /同一行权价/ : /same-strike call and put/);
    assert.doesNotMatch(text(view), /501.90|1234|Vega|90\.00/);
    assert.equal(paths(view).length, 0);
    assert.equal(view.root.findAllByType('table').length, 0);
    await act(async () => view.update(React.createElement(StrategySandboxPanel,
      {record: {...record, status:'missing_carry'}})));
    assert.match(text(view), cn ? /近月看涨看跌平价/ : /front carry/);
    assert.equal(paths(view).length, 0);
    view.unmount();
  }
  zh = false;
  theme = 'dark';
});

test('CFTC summary leaves the aggregate unavailable, retains CTA and labels count statistics', async () => {
  const { PositioningHeroSummary } = require('../src/components/positioning/PositioningHeroSummary');
  const diagnosis = {equity_cta_position_pct:23, equity_cta_change_1d:0, equity_cta_change_5d:null,
    equity_cta_percentile_3y:null, equity_lev_percentile_3y:null, equity_lev_missing:['NQ'],
    equity_lev_notional_b:null, equity_lev_wow_b:null, equity_lev_zscore_3y:null,
    equity_lev_regime_en:'N/A', equity_lev_regime_zh:'暂无数据', watchpoints_zh:[], watchpoints_en:[],
    signals_zh:[], signals_en:[]};
  const card = {symbol:'ES', name_zh:'标普', name_en:'S&P', stat_unit:'contracts', samples_3y:12,
    focus_net:0, focus_pct_oi_net:null, percentile_3y:50, zscore_3y:null, wow_change_net:null,
    asset_class:'equities', focus_group:'leveraged_funds', regime:'neutral',
    regime_label_zh:'中性均衡', regime_label_en:'Neutral'};
  for (const cn of [true,false]) {
    zh = cn;
    theme = cn ? 'light' : 'dark';
    const hero = await render(PositioningHeroSummary, {diagnosis, assetClasses:[],
      metadata:{model_etf_validation_corr:null, model_cftc_validation_corr:null}});
    assert.match(text(hero), /NQ/);
    assert.match(text(hero), /23.0%/);
    assert.match(text(hero), /N\/A/);
    assert.doesNotMatch(text(hero), /\$0.00B/);
    const table = await render(LeveragedFundsPanel, {contracts:[card], equityAggregate:[],
      defaultHistory:{}, assetFilter:'all', reportMode:'futures_only'});
    assert.match(text(table), cn ? /净合约数 · n=12/ : /Net contracts · n=12/);
    hero.unmount();
    table.unmount();
  }
  theme = 'dark';
  zh = false;
});

const { DetailDrawer } = require('../src/components/DetailDrawer');
test('drawer renders complete bilingual audit and missing-value snapshots', async () => {
  const previousWindow = global.window;
  const previousFetch = global.fetch;
  global.window = {addEventListener() {}, removeEventListener() {}};
  try {
    for (const cn of [false, true]) {
      zh = cn;
      theme = cn ? 'light' : 'dark';
      const record = {symbol:'TEST', provider:'MockProvider', valuation_date:'2025-04-01',
        underlying_price:100, dte:30, classification:'unavailable', iv_classification:'unavailable',
        status: cn ? 'missing_carry' : 'valid', warnings: cn ? ['missing_call_put_pair_for_forward'] : [],
        ...(!cn && {term_method:'constant_maturity_total_variance', atm_iv:.25, put_25d_iv:.25, call_25d_iv:.25,
          raw_put_skew:0, raw_put_skew_vol_points:0, risk_free_rate:0, iv_90d:.3,
          term_inputs:[{expiration:'2025-04-28',dte:27,weight:.5},{expiration:'2025-05-04',dte:33,weight:.5}]})};
      global.fetch = async () => reply(record);
      const view = await render(DetailDrawer, {record, onClose() {}});
      const path = __dirname + '/golden/drawer-' + (cn ? 'zh' : 'en') + '.json';
      const actual = JSON.stringify(view.toJSON(), null, 1) + '\n';
      assert.equal(actual, fs.readFileSync(path, 'utf8'));
      await act(async () => view.unmount());
    }
  } finally {
    global.fetch = previousFetch;
    global.window = previousWindow;
    zh = false;
    theme = 'dark';
  }
});

test('overview keeps an empty database separate from a failed read and retains measured zero', async () => {
  const { default: DataOverview } = require('../src/app/page');
  const { pillarIds } = require('../src/lib/overviewApi');
  const previousFetch = global.fetch;
  const previousSelf = global.self;
  global.self = global; // Next Link schedules a visibility callback on the browser global.
  const pillars = Object.fromEntries(pillarIds.map(id => [id, {
    date: null, coverage: 0, indicators: [], state: 'unavailable', is_stale: false, metrics: {},
  }]));
  const empty = {
    evaluated_on: '2025-05-06', valid_pillar_count: 0, overall_coverage: 0, confidence: 'low',
    regime_clock: {regime:'unavailable', label_zh:'等待数据同步', label_en:'Awaiting data'},
    pillars, stressed_pillars: [], missing_pillars: pillarIds, stale_pillars: [], data_freshness: pillars,
    market_pulse: {}, market_pulse_dates: {}, portfolio_summary: {position_count:0},
    option_source: 'THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Δ',
    signals: [], upcoming_catalysts: [],
  };
  try {
    for (const cn of [true, false]) {
      zh = cn;
      let url;
      global.fetch = async path => { url = path; return reply(empty); };
      const view = await render(DataOverview);
      const content = text(view);
      assert.match(content, cn ? /本地数据库尚未同步/ : /No market observations/);
      assert.match(content, /THETADATA FREE EOD · 1-DAY DELAYED/);
      assert.match(content, cn ? /本地 BSM 估算 IV/ : /LOCAL BSM IV .* ESTIMATES/);
      assert.match(content, cn ? /跨资产数据总览/ : /Cross-Asset Data Overview/);
      assert.doesNotMatch(content, /个人组合风控|Portfolio risk|tab=(backtest|portfolio)|30D VaR|Vega/i);
      assert.deepEqual(view.root.findAllByType('th').map(n => n.children[0]), cn
        ? ['模块', '标的 / 指标', '异动 / 极值说明', '观测值', '参考基准', '观测日', '数据源', '查看']
        : ['Domain', 'Symbol / metric', 'Move / extreme', 'Reading', 'Reference', 'As of', 'Source', 'View']);
      const snapshot = view.root.findByType('nav');
      assert.deepEqual(snapshot.findAllByType('a').map(n => n.props.href),
        ['tri-pillar', 'cross-asset', 'breadth', 'compare'].map(id => '/analytics?tab=' + id));
      assert.equal(snapshot.parent.findAllByType('dd').length, 14);
      assert.ok(snapshot.parent.findAllByType('dd').every(n => n.children[0] === 'N/A'));
      const bars = view.root.findAllByType('progress');
      assert.deepEqual(bars.map(n => n.parent.parent.props.href), ['/liquidity', '/options', '/cds', '/valuation', '/positioning']);
      assert.ok(bars.every(n => n.props.value === 0));
      assert.match(content, /\/analytics\?tab=calendar/);
      assert.match(content, /\/options\?demo=1/);
      assert.match(content, /\/analytics\?tab=health/);
      assert.equal(view.root.findAll(n => n.type === 'a' && n.props['data-uqt-pillar']).length, 5);
      await click(view, '3M');
      assert.match(url, /lookback_days=90/);
      await click(view, cn ? '期权波动率' : 'Options volatility');
      assert.match(text(view), cn ? /当前筛选下没有符合条件的数据异动/ : /No notable readings match these filters/);
      global.fetch = async path => {
        url = path;
        return reply({...empty,
          data_freshness: {...pillars, options: {date:'2025-05-02', coverage:0.75, state:'stressed', is_stale:true}},
          market_pulse: {spy_vrp_vol:0}, market_pulse_dates: {spy_vrp_vol:'2025-05-01'},
          portfolio_summary: {position_count:1, totals:{vega_usd:1234}},
          signals:[{id:'s', pillar:'options', symbol:'NVDA', metric_value:0,
          metric_label:'Skew Score', severity:'info', title_en:'Low skew', title_zh:'低偏度',
          href:'/options?inspect=NVDA'}]});
      };
      await click(view, '1Y');
      assert.match(url, /pillar=options/);
      assert.match(text(view), /\/options\?inspect=NVDA/);
      assert.equal(view.root.findByType('tbody').findByType('b').children[0], '0');
      assert.equal(snapshot.parent.findAllByType('dd')[2].children[0], '0 vol');
      assert.match(text(view), /2025-05-01/);
      assert.match(text(view), /2025-05-02/);
      assert.equal(bars[1].props.value, 0.75);
      assert.match(text(view), cn ? /已过期/ : /Stale/);
      assert.doesNotMatch(text(view), /个人组合风控|Portfolio risk|tab=(backtest|portfolio)|30D VaR|Vega|1,234/i);
      global.fetch = async () => reply({}, 503);
      await click(view, '6M');
      assert.match(text(view), cn ? /无法读取本地数据总览，请检查后端服务后重试。/ : /Data overview unavailable. Check the local API and retry./);
      assert.doesNotMatch(text(view), /\/options\?demo=1/);
      await act(async () => view.unmount());
    }
  } finally {
    global.fetch = previousFetch;
    global.self = previousSelf;
    zh = false;
  }
});

test('analytics keeps the eight data tabs primary and supports both extended tool deep links', async () => {
  const previous = {document: global.document, self: global.self, fetch: global.fetch};
  const navigation = require.resolve('next/navigation');
  const savedNavigation = require.cache[navigation];
  let params;
  replaceModule('next/navigation', {useSearchParams: () => params});
  const {default: Analytics} = require('../src/app/analytics/page');
  const {TriPillarPanel} = require('../src/components/analytics/TriPillarPanel');
  const {BacktestPanel} = require('../src/components/analytics/BacktestPanel');
  const {PortfolioRiskPanel} = require('../src/components/analytics/PortfolioRiskPanel');
  const pillar = {state:'unavailable', coverage:0, indicators:[]};
  global.self = global;
  global.document = new EventTarget();
  global.fetch = async url => {
    if (url.endsWith('/api/config')) return reply({tickers:['NVDA']});
    if (url.includes('/api/analytics/tri-pillar?')) return reply({
      regime_clock:{regime:'unavailable', label_zh:'等待数据同步', label_en:'Awaiting data'},
      overall_coverage:0, confidence:'low', snapshot:{}, as_of_dates:{}, series:[], lead_lag:{},
      pillars:{liquidity:pillar, options:pillar, credit:{...pillar, indicators:[
        {metric:'big_tech_cds_median_bps', state:'unavailable', coverage:0, date:null},
      ]}},
    });
    if (url.includes('/api/analytics/backtest?')) return reply({regimes:[]});
    if (url.includes('/api/portfolio/risk?')) return reply({
      position_count:0, priced_count:0, positions:[], warnings:[], cds_warnings:[], totals:{}, regime_exposure:{},
    });
    return reply({}, 404);
  };
  const urls = node => node.findAllByType('a').map(a => a.props.href);
  const trigger = view => view.root.findByProps({'aria-expanded':false});
  try {
    for (const cn of [true, false]) {
      zh = cn;
      params = new URLSearchParams();
      const view = await render(Analytics);
      assert.match(text(view), cn ? /跨资产对比与数据中心/ : /Cross-Asset Analysis & Data Hub/);
      assert.ok(view.root.findByType(TriPillarPanel));
      const groups = view.root.findAllByType('nav');
      assert.deepEqual(groups.map(urls), [
        ['tri-pillar','cross-asset','charts','breadth','compare','dispersion'], ['calendar','health'],
      ].map(ids => ids.map(id => '/analytics?tab=' + id)));
      assert.equal(view.root.findByProps({'aria-current':'page'}).props.href, '/analytics?tab=tri-pillar');
      assert.doesNotMatch(text(view), /tab=(backtest|portfolio)/);
      const label = cn ? '扩展工具' : 'Extended Tools';
      await click(view, label);
      assert.deepEqual(urls(view.root.findByProps({id:'extended-tools'})),
        ['/analytics?tab=backtest', '/analytics?tab=portfolio']);
      await act(async () => {
        document.dispatchEvent(Object.assign(new Event('keydown'), {key:'Escape'}));
      });
      assert.ok(trigger(view));
      await click(view, label);
      await act(async () => { document.dispatchEvent(new Event('pointerdown')); });
      assert.doesNotMatch(text(view), /tab=(backtest|portfolio)/);
      await act(async () => view.unmount());

      for (const [id, panel, title] of [
        ['backtest', BacktestPanel, cn ? '历史区间统计与回测' : 'Historical statistics & backtests'],
        ['portfolio', PortfolioRiskPanel, cn ? '持仓记录与风控测算' : 'Positions & portfolio risk'],
      ]) {
        params = new URLSearchParams({tab:id});
        const direct = await render(Analytics);
        assert.ok(trigger(direct).children.includes(title));
        assert.deepEqual(direct.root.findByType(panel).props.availableTickers, ['NVDA']);
        assert.equal(direct.root.findAllByType(TriPillarPanel).length, 0);
        await click(direct, title);
        assert.equal(direct.root.findByProps({'aria-current':'page'}).props.href, '/analytics?tab=' + id);
        await act(async () => direct.unmount());
      }
    }
  } finally {
    if (savedNavigation) require.cache[navigation] = savedNavigation;
    else delete require.cache[navigation];
    Object.assign(global, previous);
    zh = false;
  }
});

test('synthetic CDS change shows observed dates, zero and unavailable in both tables and the audit', async () => {
  const { CdsEntityTable } = require('../src/components/cds/CdsEntityTable');
  const { CdsAudit } = require('../src/components/cds/CdsMove');
  const { CrossAssetPanel } = require('../src/components/analytics/CrossAssetPanel');
  const previous = {self: global.self, fetch: global.fetch};
  global.self = global;
  const move = {target_days:5, actual_days:9, status:'within_window', change_bps:0,
    baseline_date:'2025-03-24', end_date:'2025-04-02', version:'cds-change-v2'};
  const changes = {'5d':{...move, legacy:{'credit-v1':{...move, version:'credit-v1', change_bps:20}}},
    '30d':{target_days:30, change_bps:null, reason:'low_confidence', status:'unavailable'}};
  const pair = {option_symbol:'ORCL', cds_symbol:'ORCL', cds_changes:changes, aligned_points:0, atm_aligned_points:0};
  global.fetch = async () => reply({pairs:[pair], focus_pair:pair, series:[]});
  try {
    for (const cn of [true, false]) for (const mode of ['light', 'dark']) {
      zh = cn;
      theme = mode;
      const credit = await render(CdsEntityTable, {entities:[{
        symbol:'ORCL', category:'big_tech', color:'#38bdf8', status:'sparse', cds_changes:changes,
      }], search:'', selectedChartSymbols:[], categoryFilter:'all', sortBy:'spread_desc'});
      const audit = await render(CdsAudit, {changes});
      const cross = await render(CrossAssetPanel, {initialSymbol:'ORCL'});
      assert.match(text(audit), /credit-v1/);
      assert.match(text(audit), /\+20.00 bp/);
      assert.doesNotMatch(text(credit), /\+20.00 bp/);
      for (const view of [credit, cross, audit]) {
        assert.match(text(view), /0\.00 bp/);
        assert.match(text(view), /2025-03-24/);
        assert.match(text(view), /2025-04-02/);
        assert.match(text(view), /"9"/);
        assert.match(text(view), cn ? /低置信度/ : /Low confidence/);
        assert.match(text(view), /N\/A/);
        await act(async () => view.unmount());
      }
    }
  } finally {
    Object.assign(global, previous);
    zh = false;
    theme = 'dark';
  }
});

test('alert settings restrict each target, clear outdated selections and surface non-hits', async () => {
  const { SettingsModal } = require('../src/components/SettingsModal');
  const previous = global.fetch;
  const options = {
    metrics:{symbol:['iv_rank'], watchlist:['vrp_vol_points'], universe:['skew_score'],
      cds:['cds_5y_bps', 'cds_change_5d_bps'], liquidity:['composite_stress', 'indicator_value']},
    symbol:['NVDA'], cds:['ORCL'], watchlist:[{id:'core',name:'Core'}],
    liquidity:[{id:'srf_usage',zh:'回购',en:'Repo'}],
  };
  const items = [{id:1, enabled:true, name:'Synthetic', scope:'cds', metric:'cds_5y_bps', target:'ORCL', threshold:0}];
  global.fetch = async url => url.includes('/evaluate') ? reply({
    count:0, hits:[], diagnostics:[{rule_id:1, status:'stale', reason:'expired_observation', count:0}],
  }) : url.endsWith('/rules') ? reply({items, options}) : reply({items:[]});
  try {
    for (const cn of [true, false]) {
      zh = cn;
      const view = await render(SettingsModal, {isOpen:true, config:null});
      await click(view, cn ? '自定义告警规则' : 'Custom Rules');
      const field = index => view.root.findAllByType('select').filter(s => s.props['aria-label'])[index];
      const select = (index, value) => act(async () => field(index).props.onChange({target:{value}}));
      const choices = index => field(index).findAllByType('option').map(o => o.props.value);
      assert.deepEqual(choices(2), ['', 'core']);
      await select(2, 'core');
      await select(0, 'symbol');
      assert.equal(field(2).props.required, true);
      assert.equal(field(2).props.value, '');
      assert.deepEqual(choices(2), ['', 'NVDA']);
      await select(0, 'cds');
      assert.deepEqual(choices(1), ['cds_5y_bps','cds_change_5d_bps']);
      assert.deepEqual(choices(2), ['', '*', 'ORCL']);
      await select(2, 'ORCL');
      await select(0, 'liquidity');
      assert.ok(field(2).props.disabled);
      await select(1, 'indicator_value');
      assert.deepEqual(choices(2), ['', 'srf_usage']);
      assert.equal(field(2).props.required, true);
      await click(view, cn ? '立即评估所有规则' : 'Evaluate Now');
      assert.match(text(view), cn ? /数据过期/ : /Stale/);
      assert.match(text(view), cn ? /超过有效期/ : /Outside freshness limit/);
      await act(async () => view.unmount());
    }
  } finally {
    global.fetch = previous;
    zh = false;
  }
});

test('synthetic paired dates follow the chart, while backend alert evidence stays on Put IV in either theme', async () => {
  const { CrossAssetPanel } = require('../src/components/analytics/CrossAssetPanel');
  const { ModelEvidence } = require('../src/components/analytics/ModelEvidence');
  const previous = {self: global.self, fetch: global.fetch};
  global.self = global;
  const model = {method_version:'merton-paired-v1', option_date:'2025-04-03', sample_end:'2025-04-03',
    sample_count:3, sample_start:'2025-04-01', reference_iv_source:'paired_atm_median', reference_iv:0.25,
    rate_source:'configured_flat', risk_free_rate:0, recovery_rate:0.35, effective_leverage:0.42,
    calibrated_leverage:0.44, color_threshold_bps:1, color_band:'wide', residual_bps:2, fair_cds_bps:98, actual_cds_bps:100};
  const divergence = {triggers:['cds_5d_and_iv_rank'], direction:'credit', z_band:'neutral', severity:'warning',
    last_pair_date:'2025-04-04', sample_count:4, expires_on:'2025-04-09', evaluated_on:'2025-04-07',
    evidence:{cds_zscore:1.5, put_iv_zscore:0, divergence_z:1.5, iv_rank:0, cds_change_5d_bps:16},
    thresholds:{class_abs_z:1.9, critical_abs_z:3.2, iv_rank_below:18, cds_5d_bps:16, min_pairs:3}};
  const pair = {option_symbol:'ORCL', cds_symbol:'ORCL', divergence, divergence_signal:'credit_leading_stress',
    paired_samples:{put_25d_iv_pct:{count:4,last_date:'2025-04-04'}, atm_iv_pct:{count:3,last_date:'2025-04-03'},
      raw_skew_vol:{count:2,last_date:'2025-04-02'}},
    merton:model, merton_alert_threshold_bps:13, merton_fair_cds_bps:98, merton_residual_bps:2,
    divergence_z:1.5, aligned_points:4, atm_aligned_points:3};
  const contents = node => node.children.map(c => typeof c === 'string' ? c : contents(c)).join('');
  global.fetch = async () => reply({pairs:[pair], focus_pair:pair, series:[]});
  try {
    for (const cn of [true, false]) for (const mode of ['light', 'dark']) {
      zh = cn;
      theme = mode;
      const view = await render(CrossAssetPanel, {initialSymbol:'ORCL'});
      const metric = kind => contents(view.root.findByProps({'data-metric':kind}));
      assert.match(metric('chart'), /25Δ .*n=4 · 2025-04-04/);
      const fixedAlert = metric('alert');
      assert.match(fixedAlert, /25Δ Put IV · n=4 · 2025-04-04/);
      await click(view, 'ATM IV');
      assert.match(metric('chart'), /(ATM|平值) IV .*n=3 · 2025-04-03/);
      assert.equal(metric('alert'), fixedAlert);
      await click(view, cn ? '看跌偏度' : 'Put Skew');
      assert.match(metric('chart'), /vol.*n=2 · 2025-04-02/);
      assert.equal(metric('alert'), fixedAlert);
      const body = contents(view.root);
      assert.match(body, /THETADATA FREE EOD · 1-DAY DELAYED/);
      assert.match(body, /IV Rank 0.00 \(< 18\)/);
      assert.match(body, /CDS 5D \+ IV Rank/);
      assert.match(body, /±1.9.*3.2/);
      assert.match(body, /2025-04-09/);
      assert.match(body, /merton-paired-v1.*25.000%.*0.000%.*35.000%/);
      assert.match(body, /\|Δ\| > 1 bp.*\|Δ\| ≥ 13 bp/);
      assert.doesNotMatch(body, /σ|LEADING STRESS|领先承压|1.25/);
      const spans = view.root.findByType('tbody').findAllByType('span');
      assert.match(spans.find(n => contents(n) === '(+2)').props.className, /rose-600/);
      assert.doesNotMatch(spans.find(n => contents(n).includes('+1.50')).props.className, /rose-600/);
      await act(async () => view.unmount());
      const audit = await render(ModelEvidence, {model:{...model, method_version:'merton-snapshot-v1',
        reference_iv_source:'range_midpoint', range_source:'config_baseline', rate_source:null,
        risk_free_rate:null, reason:'missing_rate', residual_bps:null, fair_cds_bps:null}});
      assert.match(contents(audit.root), /merton-snapshot-v1.*N\/A.*config_baseline/);
      assert.match(contents(audit.root), cn ? /利率不可用/ : /Missing rate/);
      await act(async () => audit.unmount());
    }
  } finally {
    Object.assign(global, previous);
    zh = false;
    theme = 'dark';
  }
});

test('synthetic scanner switches axes locally, filters exact pairs and clears a pending window', async () => {
  const {CrossAssetPanel} = require('../src/components/analytics/CrossAssetPanel');
  const {scanKeys} = require('../src/types/analytics');
  const previous = {fetch:global.fetch,self:global.self};
  global.self=global;
  const last = {date:'2025-04-04', gap:0, cds_z:0, pressure_z:0, cds_bps:0, value:0,
    correlation:0, count:3, change_count:2, exclusion:null, difference_reason:null};
  const cells = Object.fromEntries(scanKeys.map(k=>[k,{
    count:3, sessions:4, state:'neutral', current_gap:0, coverage:.75, last_date:last.date,
    method_version:'joint-session-gap-v1', last, points:[{...last,date:'2025-04-01'},last],
    exclusions:{closed_bond_session:1}, percentile:0, percentile_samples:2,
  }]));
  const pair = {option_symbol:'ORCL',cds_symbol:'ORCL',entity_name:'Synthetic test',
    mapping:'issuer',subsector:'AI Cloud',category:'big_tech',sector:'cloud_tech',scan:cells};
  const proxy = {...pair,option_symbol:'SPY',cds_symbol:'CDX_IG',category:'benchmark',mapping:'etf_proxy',subsector:'Index'};
  const data = {lookback_days:180,pairs:[pair,proxy],focus_pair:pair,series:[],scan_config:{minimum:2,window:5,threshold:1.7},
    scan_detail:{cells}, watchlists:[{id:'a',name:'Synthetic',symbols:['SPY']}]};
  let requests = [], pending;
  global.fetch=async path=>{
    requests.push(path);
    if(path.includes('lookback_days=90')) return new Promise(resolve=>{pending=resolve});
    return reply(data);
  };
  try {
    const view=await render(CrossAssetPanel,{initialSymbol:'ORCL'});
    assert.match(requests[0],/include_watchlists=true/);
    const buttons=()=>view.root.findAllByType('button').filter(b=>b.props.id?.startsWith('scan-'));
    assert.equal(buttons().length,8);
    const button=view.root.findByProps({id:'scan-ORCL-spot'});
    await act(async()=>button.props.onClick({currentTarget:button.props}));
    assert.equal(requests.length,1);
    assert.equal(button.props['aria-pressed'],true);
    assert.match(text(view),/negative EOD mark/);
    assert.match(text(view),/P0.0/);
    assert.match(text(view),/Bond session closed/);
    assert.match(text(view),/inspect=ORCL&date=2025-04-04/);
    const filter = (node,value) => act(async()=>node.props.onChange({target:{value}}));
    const watch=view.root.findByProps({'aria-label':'Watchlist'});
    await filter(watch,'a');
    assert.deepEqual(buttons().map(b=>b.props.id),scanKeys.map(k=>'scan-CDX_IG-'+k));
    await filter(watch,'');
    await filter(view.root.findByProps({'aria-label':'Theme filter'}),'ai');
    assert.equal(buttons().length,4);
    const [coverage,gap]=view.root.findAllByType('input');
    await filter(coverage,'76');
    assert.equal(buttons().length,0);
    await filter(coverage,'75');
    await filter(gap,'0');
    assert.equal(buttons().length,4);
    await filter(gap,'0.5');
    assert.equal(buttons().length,0);
    await click(view,'Reset');
    await click(view,'3M');
    assert.doesNotMatch(text(view),/joint-session-gap-v1/);
    await act(async()=>pending(reply({...data,lookback_days:90,scan_detail:undefined,focus_pair:null,pairs:[]})));
    assert.match(text(view),/No local pair history/);
    await act(async()=>view.unmount());
    const {DivergenceScanner}=require('../src/components/analytics/DivergenceScanner');
    const {ReplayLink}=require('../src/lib/replay');
    let selected;
    const historic=metric=>React.createElement(ReplayLink.Provider,{value:href=>href+'&as_of_date=2025-04-07'},
      React.createElement(DivergenceScanner,{data,initialMetric:metric,select:(symbol,key)=>{selected=[symbol,key]},
        loading:false,lookback:180,initialLookback:180}));
    let frozen;
    await act(async()=>{frozen=create(historic('put_25d_iv_pct'));});
    const cell=frozen.root.findByProps({id:'scan-ORCL-spot'});
    await act(async()=>cell.props.onClick({currentTarget:cell.props}));
    assert.deepEqual(selected,['ORCL','spot']);
    await act(async()=>frozen.update(historic(selected[1])));
    assert.equal(cell.props['aria-pressed'],true);
    assert.match(text(frozen),/inspect=ORCL&as_of_date=2025-04-07/);
    assert.doesNotMatch(text(frozen),/inspect=ORCL&date=|Watchlist/);
    await act(async()=>frozen.unmount());
  } finally {Object.assign(global,previous);}
});

test('synthetic radar saves explicitly and displays the actual comparison interval and resolved zero', async () => {
  const {default:Page} = require('../src/app/page');
  const {pillarIds}=require('../src/lib/overviewApi');
  const previous={fetch:global.fetch,self:global.self};
  global.self=global;
  const pillars=Object.fromEntries(pillarIds.map(k=>[k,{state:'normal',date:'2025-04-04',coverage:1,metrics:{},indicators:[],
    trend:{metric_id:'cta_position_pct',samples:10,percentile:0,date:'2025-04-04',points:[{date:'2025-04-04',value:0}]}}]));
  const item={id:'old',pillar:'options',symbol:'ORCL',severity:'warning',change:'resolved',active:false,
    as_of_date:'2025-04-04',previous_date:'2025-04-01',gap_days:3,metric_value:0,previous_value:1,
    title_en:'IV backwardation',href:'/options?inspect=ORCL',reference_note:'> 0'};
  const data={evaluated_on:'2025-04-07',lookback_days:180,valid_pillar_count:5,overall_coverage:1,confidence:'high',
    regime_clock:{},pillars,stressed_pillars:[],stale_pillars:[],missing_pillars:[],data_freshness:pillars,
    market_pulse:{},market_pulse_dates:{},signals:[],option_source:'Synthetic',upcoming_catalysts:[],
    radar:{counts:{resolved:1,new:0,ongoing:0,insufficient_data:0},eligible:1,items:[item],total:1,limit:18,offset:0}};
  const calls=[];
  global.fetch=async (path,init)=>{
    calls.push([path,init.method??'GET']);
    return reply(init.method==='POST'?{saved:1}:data);
  };
  try {
    const view=await render(Page);
    assert.equal(calls.length,2);
    assert.deepEqual(calls.filter(([path])=>path==='/api/workspace/charts'),[['/api/workspace/charts','GET']]);
    assert.match(text(view),/P0/);
    assert.equal(view.root.findByType('tbody').findByType('b').children[0],'0');
    assert.match(text(view),/2025-04-01/);
    assert.match(text(view),/3d/);
    await click(view,'Resolved 1');
    assert.match(calls.at(-1)[0],/change=resolved/);
    await click(view,'Save full baseline');
    assert.deepEqual(calls.filter(([,m])=>m==='POST'),[['/api/overview/evaluations?lookback_days=180','POST']]);
    await act(async()=>view.unmount());
  } finally {Object.assign(global,previous);}
});

test('research navigation carries the selected clock, snapshot and comparison and removes legacy dates', () => {
  const {historical, lookup, researchLink, updateResearch} = require('../src/lib/replay');
  const id = 'a'.repeat(32);
  const query = new URLSearchParams('as_of_date=2025-04-02&replay=snapshot&snapshot='+id+
    '&compare=2025-04-01&date=2025-04-09&demo=1&tab=cross-asset');
  assert.equal(lookup(query), '/snapshots/'+id);
  for (const path of ['/', '/options', '/cds','/valuation','/liquidity','/positioning','/analytics']) {
    const target = new URL(researchLink(path+'?inspect=ORCL',query), 'http://localhost');
    assert.equal(target.searchParams.get('snapshot'),id);
    assert.equal(target.searchParams.get('compare'),'2025-04-01');
    assert.equal(target.searchParams.get('inspect'),'ORCL');
    assert.equal(target.searchParams.get('date'),null);
    assert.equal(lookup(target.searchParams),'/snapshots/'+id);
  }
  assert.equal(updateResearch('/analytics', query, null),'/analytics?tab=cross-asset');
  assert.equal(historical(new URLSearchParams('date=2025-04-02')), false);
  const broken = new URLSearchParams('replay=snapshot&snapshot=');
  assert.ok(historical(broken));
  assert.equal(lookup(broken),'');
  assert.match(lookup(new URLSearchParams('as_of_date=2025-04-02')),/mode=revised/);
  assert.notEqual(lookup(new URLSearchParams('as_of_date=2025-04-02&replay=strict')),
                  lookup(new URLSearchParams('as_of_date=2025-04-02&replay=revised')));
});

test('date selection opens history, clearing returns to latest and old strict URLs still resolve',async () => {
  const {ResearchBar}=require('../src/components/ResearchBar');
  const {lookup}=require('../src/lib/replay');
  const saved=global.fetch;
  global.fetch=async()=>reply([]);
  try {
    const changes=[];
    const latest=await render(ResearchBar,{params:new URLSearchParams(),navigate:x=>changes.push(x)});
    assert.doesNotMatch(text(latest),/回看今天|Review today/);
    const calendar=latest.root.findByType('input');
    assert.equal(calendar.props.type,'date');
    assert.match(calendar.props.max,/^\d{4}-\d{2}-\d{2}$/);
    calendar.props.onChange({target:{value:calendar.props.max,validity:{badInput:false}}});
    assert.deepEqual(changes.pop(),{as_of_date:calendar.props.max,snapshot:'',replay:'revised'});
    await act(async()=>latest.unmount());
    const params=new URLSearchParams('as_of_date=2025-04-01&replay=strict');
    const view=await render(ResearchBar,{params,navigate:x=>changes.push(x)});
    assert.match(lookup(params),/mode=strict/);
    assert.equal(view.root.findAllByType('option').filter(o=>o.props.value==='strict').length,0);
    const date=view.root.findAllByType('input')[0];
    for(const value of ['2025-04-02','']) date.props.onChange({target:{value,validity:{badInput:false}}});
    assert.deepEqual(changes,[{as_of_date:'2025-04-02',snapshot:'',replay:'revised'},null]);
    await act(async()=>view.unmount());
  } finally {global.fetch=saved;}
});

test('historical radar, IV and matrix switch locally without fetching live paths',async()=>{
  const {HistoricalDashboard}=require('../src/components/ReplayPanels');
  const previous=global.fetch;
  const calls=[];
  global.fetch=async url=>{calls.push(url);return reply({});};
  const row={symbol:'TEST',valuation_date:'2025-04-01',status:'valid',raw_put_skew_vol_points:0,
    skew_score:0,iv_rank:0,classification:'low',iv_classification:'low',warnings:[],provider:'Offline'};
  const options={items:[row],valuation_date:row.valuation_date,skew_score_method:'52w_rank',summary:{
    high:0,balanced:0,low:1,unavailable:0,high_pct:0,balanced_pct:0,low_pct:100,iv_unavailable:0},
    score_thresholds:{low_max:25,high_min:80},iv_rank_thresholds:{low_max:30,high_min:60}};
  try {
    const view=await render(HistoricalDashboard,{panels:{options},module:'options',initial:''});
    assert.match(text(view),/TEST/);
    await click(view,'IV rank radar');
    assert.match(text(view),/TEST/);
    await click(view,'Matrix');
    assert.match(text(view),/TEST/);
    assert.deepEqual(calls,[]);
    await act(async()=>view.unmount());
  } finally {global.fetch=previous;}
});

test('read-only historical ledger uses no latest feeds and distinguishes zero, missing and saved time',async () => {
  const previous = {fetch:global.fetch,zh,theme};
  const Workspace = require('../src/components/ReplayWorkspace').default;
  const id = 'a'.repeat(32);
  const params = new URLSearchParams('as_of_date=2025-04-02&replay=snapshot&snapshot='+id+'&compare=2025-04-01');
  const input = {module:'credit',metric_id:'cds_5y_bps',name_zh:'五年期 CDS',name_en:'5Y CDS',value:0,
    method_version:'cds-v2',symbol:'ORCL',observation_date:'2025-04-01',source:'Synthetic offline',unit:'bps'};
  const data = {snapshot_id:id,as_of_date:'2025-04-02',mode:'revised',fingerprint:'sample',version:'research-close-v1',
    saved_at:'2025-05-01T15:15:00Z',cutoff:'2025-04-02T16:00:00-04:00',option_cutoff:'2025-04-01',
    bond_cutoff:'2025-04-02',option_source:'THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Delta estimates',
    warnings:{credit:'recomputed_tape_date'},overview:{lookback_days:180},readings:{price:input}};
  const diff = {a:data.as_of_date,b:'2025-04-01',mode_b:'revised',fingerprint_a:'sample',
    readings:{price:{a:input,b:{...input,value:null},delta:null,reason:'missing_value'}}};
  const calls = [];
  global.fetch = async (url,init) => {
    calls.push([url,init.method,init.cache]);
    return url.includes('/compare?') ? reply(diff) : reply(data);
  };
  try {
    for (const cn of [true,false]) for (const mode of ['dark','light']) {
      zh=cn; theme=mode;
      const view = await render(Workspace,{path:'/cds',params,navigate:()=>assert.fail('read attempted navigation')});
      assert.match(text(view),cn ? /本机留存/ : /Frozen/);
      assert.match(text(view),cn ? /缺少观测/ : /Missing observation/);
      assert.match(text(view),/2025-05-01T15:15:00Z/);
      assert.match(text(view),/0 bp/);
      assert.match(text(view),/N\/A/);
      assert.match(text(view),/THETADATA FREE EOD · 1-DAY DELAYED/);
      assert.equal(view.root.findAllByType('button').length,0);
      await act(async () => view.unmount());
    }
    assert.equal(calls.length,8);
    assert.ok(calls.every(([u,m,c]) => u.startsWith('/api/replay/') && m==='GET' && c==='no-store'));
    const mismatch = await render(Workspace,{path:'/cds',params:new URLSearchParams(
      'replay=snapshot&snapshot='+id+'&as_of_date=2025-04-03'),navigate:()=>{}});
    assert.match(text(mismatch), /Replay unavailable/);
    assert.doesNotMatch(text(mismatch), /ORCL/);
    await act(async () => mismatch.unmount());
  } finally {
    global.fetch=previous.fetch; zh=previous.zh; theme=previous.theme;
  }
});

test('synthetic scanner and alert preserve different event definitions, delayed cutoff and zero lookback', () => {
  const {studyLink,initialSpec}=require('../src/lib/eventStudy');
  const pair={option_symbol:'ORCL',divergence:{direction:'credit',method_version:'cds-put-z-diff-v1',
    last_pair_date:'2025-04-04',thresholds:{min_pairs:3,class_abs_z:2,cds_5d_bps:5,iv_rank_below:30}}};
  const data={lookback_days:0,evaluated_on:'2025-04-07',scan_config:{threshold:1.7,minimum:3,window:5},
    scan_detail:{cells:{spot:{state:'equity',last_date:'2025-04-04',method_version:'joint-session-gap-v1'}}}};
  for (const metric of ['spot',undefined]) {
    const url=new URL(studyLink(data,pair,metric),'http://localhost');
    const spec=initialSpec({today:'2026-04-07',max_days:800,tickers:['SPY'],seed:0},url.searchParams);
    assert.equal(spec.end,'2025-04-07');
    assert.equal(spec.lookback_days,0);
    assert.equal(spec.symbol,'ORCL');
    assert.equal(spec.event,metric?'options':'credit');
    assert.equal(spec.metric,metric||'put_25d_iv_pct');
    assert.equal(spec.basis,metric?'scanner':'alert');
    assert.equal(url.searchParams.get('signal'),'2025-04-04');
    assert.equal(url.searchParams.get('band'),metric?'1.7':'2');
  }
  data.scan_detail.cells.spot.state=null;
  assert.equal(studyLink(data,pair,'spot'),null);
});

test('synthetic event study deep link renders zero and gaps, saves only on request and clears stale charts',async()=>{
  const {BacktestPanel}=require('../src/components/analytics/BacktestPanel');
  const {endpoint}=require('../src/lib/eventStudy');
  const prev=global.fetch;
  const id='f'.repeat(32);
  try {
    for (const cn of [false,true]) {
      zh=cn; theme=cn?'light':'dark';
      const calls=[];
      const stats={horizon:5,events:1,samples:1,mean_pct:0,median_pct:0,down_pct:0,
        mean_drawdown_pct:null,drawdown_samples:0,excess_samples:0,mean_excess_pct:null,clusters:1,excess_clusters:0,
        mean_ci95:null,excess_ci95:null,skipped:{},diagnostics:{path_gap:1,missing_benchmark_entry:1}};
      const segment={start:'2025-04-01',end:'2025-04-14',windows:[stats]};
      global.fetch=async(url,req)=>{
        calls.push(url);
        if(url===endpoint+'/options')return reply({today:'2025-04-15',tickers:['ORCL'],groups:[],reports:[],
          version:'event-study-v1',seed:7,max_days:400});
        if(url.startsWith(endpoint+'/reports?fingerprint='))return reply({id,scope:'ORCL',saved_at:'2025-04-16T11:00:00Z',end:'2025-04-15',event:'credit'},201);
        assert.equal(url,endpoint);
        const p=JSON.parse(req.body);
        const empty=p.occurrence==='first';
        return reply({parameters:p,rule:{version:'event-study-v1',method:'joint-session-gap-v1',threshold:1,minimum:3,window:5},
          fingerprint:'a'.repeat(64),sampling:{seed:7,draws:100,min_clusters:10,method:'overlap-cluster-bootstrap-v1'},
          price_cutoff:'2025-04-14',cutoff:'2025-04-15',clock_version:'research-close-v1',returns:'gross',round_trip_pct:0,
          symbols:['ORCL'],exclusions:{ORCL:{unknown_prior:1}},windows:[stats],validation:{train:segment,test:segment,rolling:[]},
          path:empty?[]:[-1,0,1].map(offset=>({offset,mean_pct:offset,samples:1})),
          events:empty?[]:[{symbol:'ORCL',signal_date:'2025-04-02',first_known_at:'2025-04-03T16:00:00-04:00',
            entry_at:'2025-04-03T16:00:00-04:00',entry_price:100,evidence:{gap:2},outcomes:{5:{
              exit_date:'2025-04-10',exit_price:100,reason:null,gross_pct:0,return_pct:0,benchmark_pct:null,
              benchmark_reason:'missing_benchmark_entry',excess_pct:null,drawdown_pct:null,gap_date:'2025-04-07'}}}]});
      };
      const view=await render(BacktestPanel,{availableTickers:['ORCL'],
        studyQuery:'symbol=ORCL&basis=scanner&event=credit&metric=spot&lookback=90&method=joint-session-gap-v1&signal=2025-04-02'});
      assert.deepEqual(calls,[endpoint+'/options',endpoint]);
      assert.match(text(view),/THETADATA FREE EOD · 1-DAY DELAYED/);
      assert.match(text(view),cn?/已在明细定位/:/Found in ledger/);
      assert.match(text(view),cn?/路径缺价/:/Path gap/);
      assert.match(text(view),/0.00%/);
      assert.match(text(view),/N\/A/);
      assert.ok(paths(view).length);
      await click(view,cn?'保存报告以导出 CSV':'Save report for CSV');
      assert.equal(view.root.findByType('a').props.href,endpoint+'/export?id='+id);
      const occurrence=view.root.findAllByType('select').find(s=>s.props.value==='persistent');
      await act(async()=>occurrence.props.onChange({target:{value:'first'}}));
      assert.equal(paths(view).length,0);
      assert.equal(view.root.findAllByType('a').length,0);
      await act(async()=>view.root.findByType('form').props.onSubmit({preventDefault(){}}));
      assert.match(text(view),cn?/无匹配事件/:/No matching events/);
      await act(async()=>view.unmount());
    }
  } finally {global.fetch=prev;zh=false;theme='dark';}
});

const { VolatilityResearch } = require('../src/components/volatility/VolatilityResearch');

// Synthetic normalized response only. Distinct dates, strikes and time weights catch
// any evidence lookup that accidentally uses the current drawer's 25D summary.
function syntheticStudy() {
  const a = '2025-04-01', b = '2025-04-02';
  const axis = {P25:-.25, ATM:null, C25:.25};
  const day = (date, offset) => ({
    date, provider:'SYNTHETIC_TEST', spot:100, term_method:'single_expiry', has_depth:true,
    slices:[30,60,90].map((dte,i) => ({
      dte:dte-offset, expiration:['2025-05-01','2025-05-31','2025-06-30'][i],
      forward:101, carry:0, rate:.04, quality:'filtered_nbbo_local_bsm', parity_pairs:3, verified_quotes:42,
      skew_vol:0, forward_vol_pct:i ? 30 : null,
      points:Object.fromEntries(Object.keys(axis).map(k=>[k, {
        iv:.30, model_strike:99, method:'delta_linear', diagnostic:null,
        quotes:[{strike:97+offset+i, option_type:k==='P25'?'put':'call', bid:2+offset,ask:3+offset,mid:2.5+offset,iv:.3,delta:axis[k]??.5,weight:1}],
      }]))
    })),
  });
  const days = {[a]:day(a,0),[b]:day(b,1)};
  const legs = (d, weights) => weights.map((weight,i)=>({
    weight, dte:days[d].slices[i].dte, expiration:days[d].slices[i].expiration,
  }));
  const good = {iv_a:.3,iv_b:.3,change_vol:0,diagnostic_a:null,diagnostic_b:null};
  const row = {target:30,legs_a:legs(a,[1]),legs_b:legs(b,[29/30,1/30]),
    cells:{P25:good,ATM:{...good,change_vol:-2},C25:{...good,iv_b:null,change_vol:null,diagnostic_b:'missing_delta_bracket'}}};
  return {date_a:a,date_b:b,as_of_date:b,archive_dates:[b,a],symbol:'TEST',version:'eod-slices-v1',
    data_label:'THETADATA FREE EOD · 1-DAY DELAYED',axis,days,fixed_dte:[row],
    same_expiry:[{...row,target:'2025-05-01',legs_b:legs(b,[1])}]};
}

test('synthetic heatmap ties each quote to its day and expiry, separates zero, gaps and both expiry rules', async () => {
  const previousFetch = global.fetch;
  try {
    for (const cn of [false,true]) {
      zh = cn;
      theme = cn ? 'light' : 'dark';
      const data = syntheticStudy();
      const calls = [];
      global.fetch = async url => { calls.push(url); return reply(data); };
      const history = [{valuation_date:data.date_a,term_method:'constant_maturity_total_variance',atm_iv:.99,hv20:.25},
        {valuation_date:data.date_b,term_method:'single_expiry',atm_iv:.3,hv20:.3,vrp_vol_points:0}];
      const view = await render(VolatilityResearch,{symbol:'TEST',asOf:data.date_b,history});
      assert.equal(calls.length,0);
      await click(view,translate('波动率研究','Volatility research'));
      assert.equal(calls.length,1);
      assert.match(calls[0], /volatility-research\?as_of_date=2025-04-02&date_b=2025-04-02/);
      const cell = key => view.root.findByProps({'data-coordinate':key});
      const evidence = d => view.root.findByProps({'data-evidence-date':d});
      const legs = d => evidence(d).findAll(n=>n.props['data-expiration']).map(n=>n.props['data-expiration']);
      assert.equal(cell('30D/P25').children[0],'0.00');
      assert.equal(cell('30D/C25').children[0],'N/A');
      assert.notEqual(cell('30D/P25').props.className,cell('30D/C25').props.className);
      assert.match(cell('30D/ATM').props.style.backgroundColor,/14,165,233/);
      await act(async()=>cell('30D/P25').props.onClick());
      assert.deepEqual(legs(data.date_a),['2025-05-01']);
      assert.deepEqual(legs(data.date_b),['2025-05-01','2025-05-31']);
      assert.match(text(view),/96.667%/);
      const strikes = d => evidence(d).findAll(n=>n.children?.includes(' · K ')).map(n=>n.children[2]);
      assert.deepEqual(strikes(data.date_a),['97']);
      assert.deepEqual(strikes(data.date_b),['98','99']);
      await act(async()=>cell('30D/C25').props.onClick());
      assert.match(text(view),cn?/缺少合格的 Delta 包络/:/Missing eligible Delta bracket/);
      await act(async()=>view.root.findByProps({'aria-label':translate('到期规则','Expiry rule')})
        .props.onChange({target:{value:'same_expiry'}}));
      assert.doesNotMatch(text(view),/data-evidence-date/);
      await act(async()=>cell('2025-05-01/P25').props.onClick());
      assert.deepEqual(legs(data.date_b),['2025-05-01']);
      await click(view,translate('多期限微笑','Smiles'));
      await click(view,'3D');
      assert.match(text(view),/2D/);
      await act(async()=>view.root.findAllByType('circle')[3].props.onClick());
      assert.deepEqual(legs(data.date_b),['2025-05-31']);
      await click(view,translate('期限结构','Term structure'));
      assert.match(text(view),cn?/远期波动率/:/Forward IV/);
      await click(view,translate('IV 与已实现波动率','IV vs realized'));
      const lines = view.root.findAllByType(charts.Line);
      assert.equal(lines.find(l=>l.props.dataKey==='iv').props.points[0].value,null);
      assert.match(text(view),/inspect=TEST&date=2025-04-02/);
      await click(view,translate('核对快照 ATM 报价','Check snapshot ATM quotes'));
      assert.match(text(view),cn?/无法从存档报价核实原快照/:/cannot verify the original snapshot/);
      assert.equal(calls.length,1);
      await act(async()=>view.unmount());
    }
  } finally {zh=false;theme='dark';global.fetch=previousFetch;}
});

test('synthetic research date change clears evidence and ignores an aborted response', async () => {
  const previousFetch=global.fetch;
  try {
    const data = syntheticStudy();
    const requests=[];
    global.fetch=(url,{signal})=>new Promise(resolve=>requests.push({url,resolve,signal}));
    const view = await render(VolatilityResearch,{symbol:'TEST',asOf:data.date_b,history:[]});
    await click(view,'Volatility research');
    await act(async()=>requests[0].resolve(reply(data)));
    await act(async()=>view.root.findByProps({'data-coordinate':'30D/P25'}).props.onClick());
    await act(async()=>view.root.findByProps({'aria-label':'Observation A'}).props.onChange({target:{value:data.date_b}}));
    assert.match(requests[1].url,/date_a=2025-04-02/);
    assert.doesNotMatch(text(view),/data-evidence-date/);
    await click(view,'Volatility research');
    assert.ok(requests[1].signal.aborted);
    await click(view,'Volatility research');
    const empty = {...data,date_a:data.date_b,archive_dates:[],days:{[data.date_b]:{
      date:data.date_b,slices:[],diagnostic:'missing_chain_archive'}},fixed_dte:[],same_expiry:[]};
    await act(async()=>requests[2].resolve(reply(empty)));
    await act(async()=>requests[1].resolve(reply({...data,date_a:data.date_b})));
    assert.match(text(view),/No saved chain/);
    assert.doesNotMatch(text(view),/data-coordinate|data-evidence-date/);
    await act(async()=>view.unmount());
  } finally {global.fetch=previousFetch;}
});

test('synthetic history requests one earlier archive and uses the saved strike instead of forward ATM', async () => {
  const previousFetch = global.fetch;
  const data = syntheticStudy();
  const a = data.date_a;
  const day = data.days[a];
  day.snapshot_legs = data.fixed_dte[0].legs_a;
  day.snapshot_atm_iv = .31;
  day.snapshot_dte = 30;
  const point = day.slices[0].points.ATM;
  day.slices[0].points.snapshot_atm = {...point, method:'snapshot_nearest',iv:.31,
    quotes:[{...point.quotes[0],strike:101.50,iv:.31}]};
  const calls = [];
  global.fetch = async url => {
    calls.push(url);
    if (calls.length === 1) return reply({...data,date_a:null,days:{[data.date_b]:data.days[data.date_b]}});
    return reply({...data,date_b:a,days:{[a]:day}});
  };
  try {
    const history=[{valuation_date:a,term_method:'single_expiry',expiration:'2025-05-01',dte:30,atm_iv:.31,hv20:.3}];
    const view = await render(VolatilityResearch,{symbol:'TEST',asOf:data.date_b,history});
    await click(view,'Volatility research');
    await click(view,'IV vs realized');
    await click(view,'Check snapshot ATM quotes');
    assert.match(calls[1],/date_b=2025-04-01&date_a=2025-04-01/);
    assert.match(text(view),/Saved nearest strike/);
    assert.match(text(view),/101.5/);
    assert.equal(view.root.findByProps({'data-evidence-date':a}).props['data-evidence-date'],a);
    await act(async()=>view.unmount());
  } finally { global.fetch=previousFetch; }
});

// Synthetic offline chart payloads. Only transport and layout are simulated.
function chartFixture(){
  const items=['ORCL','NVDA'].map((symbol,i)=>({
    symbol,key:'put_25d_iv_pct:'+symbol,name_zh:'看跌 IV',name_en:'Put IV',module:'options',id:'put_25d_iv_pct',
    source:'THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Delta estimates',unit:'percent',
    frequency:'daily',method_version:'put25-bsm-v1',available_at:'prior session',
    points:[1,0,null,2,3].map((value,j)=>({date:'2025-04-0'+(j+1),value,raw:value,n:null,reason:value==null?'no_observation':null})),
  }));
  const params={version:'v1',series:items.map(s=>s.key),window:5,lag:1,basis:'level',transform:'raw',days:365,
    mode:'latest',start:null,end:null,events:true,as_of_date:null,snapshot_id:null};
  const catalog={items,presets:[params.series],defaults:params,limits:{window:252,days:3653,minimum:2,lag:20,series:6}};
  const event={date:'2025-04-02',title:'=offline',title_zh:'=合成',kind:'planned'};
  return {catalog,study:{series:items,params,version:'cross-chart-v1',mode:'latest',minimum:2,as_of_date:'2025-04-07',
    start:'2025-04-01',end:'2025-04-05',cutoff:'2025-04-07T16:00:00-04:00',option_cutoff:'2025-04-04',
    events:[event,{...event,kind:'published',date:'2025-04-03'}],pair:{frequency:'daily',
    rolling:[{start:'2025-04-01',date:'2025-04-05',n:3,r:0,x:0,y:2,x_date:'2025-04-05',y_date:'2025-04-05'}],
    lags:[{lag:-1,n:1,r:null,reason:'insufficient_pairs'},{lag:0,n:3,r:0}]}}};
}

test('chart CSV retains units, zero, gaps, versions, release labels and escapes spreadsheet formulas',()=>{
  const {chartCsv}=require('../src/lib/chartExport');
  const {study}=chartFixture();
  for(const lang of ['en','zh']){
    const csv=chartCsv(study,lang);
    assert.ok(csv.startsWith('\ufeff'));
    for(const s of ['cross-chart-v1','"0","0"','"N/A"','percent','put25-bsm-v1','THETADATA FREE EOD · 1-DAY DELAYED',
      lang==='zh'?'实际公布':'Published',lang==='zh'?'计划日':'Scheduled',lang==='zh'?"'=合成":"'=offline"]) assert.ok(csv.includes(s),s);
  }
});

test('custom charts ignore stale responses, break lines at gaps and keep explicit query and replay identity',async()=>{
  const {ChartWorkbench}=require('../src/components/analytics/ChartWorkbench');
  const {templateLink}=require('../src/lib/charts');
  const original={self:global.self,fetch:global.fetch};
  global.self=global;
  try {
    for (const cn of [true,false]){
      zh=cn;theme=cn?'light':'dark';
      const {catalog,study}=chartFixture();
      const calls=[];
      let late;
      global.fetch=async(url,init)=>{
        calls.push([url,init]);
        if(url.endsWith('/catalog'))return reply(catalog);
        if(url.includes('/workspace/'))return reply({items:[]});
        if(url.includes('days=90'))return new Promise(resolve=>{late=resolve;});
        return reply(study);
      };
      const view=await render(ChartWorkbench);
      const curves=()=>view.root.findAllByType('path').filter(p=>p.props['data-curve']>=0);
      assert.equal(curves().length,2);
      assert.equal(curves()[0].props.d.match(/M/g).length,2);
      assert.notEqual(curves()[0].props.stroke,curves()[1].props.stroke);
      assert.notEqual(curves()[0].props.strokeDasharray,curves()[1].props.strokeDasharray);
      assert.match(text(view),cn?/本地 BSM/:/Local BSM/);
      assert.match(text(view),cn?/实际公布/:/Published/);
      await click(view,'90D');
      const pending=calls.at(-1)[1];
      assert.equal(curves().length,0);
      await click(view,'180D');
      assert.ok(pending.signal.aborted);
      await act(async()=>{late(reply({...study,version:'obsolete'}));});
      assert.doesNotMatch(text(view),/obsolete/);
      assert.equal(curves().length,2);
      assert.ok(calls.every(([,req])=>req.method==='GET'&&req.cache==='no-store'));
      await act(async()=>view.unmount());
      const snap={mode:'snapshot',as_of_date:'2025-04-10',snapshot_id:'a'.repeat(32)};
      const item={id:'b'.repeat(32),name:'B',params:{...study.params,...snap}};
      assert.ok(templateLink(item).includes('replay=snapshot&snapshot='+snap.snapshot_id));
      const history=await render(ChartWorkbench,{replay:{...snap,mode:'revised'}});
      assert.ok(calls.at(-1)[0].includes('mode=snapshot'));
      assert.ok(calls.at(-1)[0].includes('snapshot_id='+snap.snapshot_id));
      await act(async()=>history.unmount());
    }
  } finally {Object.assign(global,original);zh=false;theme='dark';}
});

test('unknown chart templates fail closed and never run the default study',async()=>{
  const {ChartWorkbench}=require('../src/components/analytics/ChartWorkbench');
  const original={self:global.self,fetch:global.fetch};
  global.self=global;
  try{
    const calls=[];
    global.fetch=async(url,init)=>{
      calls.push([url,init.method]);
      if(url.endsWith('/catalog'))return reply(chartFixture().catalog);
      return reply({items:[{id:'old',name:'Legacy',params:null}]});
    };
    const view=await render(ChartWorkbench,{template:'old'});
    assert.match(text(view),/incompatible version/);
    assert.equal(calls.length,2);
    assert.ok(calls.every(([,method])=>method==='GET'));
    await act(async()=>view.unmount());
  }finally{Object.assign(global,original);}
});

test('offline lesson uses only synthetic data, keeps the route boundary and explains gaps in both languages', async () => {
  const {LessonView} = require('../src/components/lesson/Lesson');
  const {demoNotice,isLesson,isDemo} = require('../src/lib/lesson');
  const previous = {self:global.self, fetch:global.fetch};
  const calls = [];
  global.self=global;
  global.fetch = async path => { calls.push(path); throw Error('No API in lesson'); };
  const screen = (path, step=null, metric=null, snapshot=null) => React.createElement(LessonView, {path,step,metric,snapshot});
  const initialTitle = document.title;
  let view;
  try {
    assert.equal(isLesson(new URLSearchParams('demo=1')),false);
    assert.equal(isDemo(new URLSearchParams('demo=1')),true);
    assert.equal(isLesson(new URLSearchParams('demo=case&snapshot=anything')),true);
    for (const cn of [false,true]) {
      zh=cn;
      theme=cn?'dark':'light';
      await act(async () => {view=create(screen('/'))});
      for (const [path,step] of [['/'],['/analytics'],['/options'],['/cds'],['/liquidity'],['/valuation'],['/positioning'],['/analytics','compare'],['/analytics','gaps']]) {
        await act(async () => view.update(screen(path,step)));
        const html=text(view);
        assert.ok(html.includes(demoNotice));
        assert.match(html,/THETADATA FREE EOD · 1-DAY DELAYED/);
        assert.match(html,/LAB-X/);
        assert.match(html,/BSM/);
        const links = view.root.findAllByType('a').map(a=>a.props.href);
        assert.ok(links.includes('/'));
        assert.ok(links.every(h=>h==='/' || new URL(h,'http://localhost').searchParams.get('demo')==='case'));
        if (path==='/analytics' && !step) {
          assert.ok(paths(view).length>=4);
          const tip = view.root.findAllByType(charts.Tooltip)[0].props;
          assert.ok(JSON.stringify(tip.labelFormatter('2025-06-04')).includes(demoNotice));
          assert.equal(tip.formatter(null),'N/A');
          assert.equal(tip.formatter(0),'0.000');
        }
        if (path==='/options') {
          assert.equal(view.root.findAllByType('tbody').length,2);
          assert.match(html,/3.6874 vol/);
        }
        if (step==='compare') {
          assert.match(html,/N\/A · (缺 YM|Missing YM)/);
          assert.match(html,/0 B/);
          assert.match(html,/35 bp/);
          assert.match(html,/0×/);
        }
      }
      await act(async () => view.update(screen('/positioning', null, null, 'a')));
      assert.match(text(view), /0 B/);
      await act(async () => view.update(screen('/analytics', null, 'spot')));
      assert.match(text(view),/USD/);
      await act(async () => view.unmount());
      assert.equal(document.title, initialTitle);
    }
    assert.deepEqual(calls,[]);
  } finally {
    zh=false; theme='dark';
    Object.assign(global,previous);
  }
});

test('setup guide loads only on demand and separates stale, failed, unconfigured and zero coverage', async () => {
  const {FirstVisit} = require('../src/components/FirstVisit');
  const {pillarIds} = require('../src/lib/overviewApi');
  const previous = {self:global.self, fetch:global.fetch};
  global.self=global;
  const calls=[];
  global.fetch=async (path,init) => {
    calls.push([path,init.method??'GET']);
    return reply({options:'unconfigured',sec_default_contact:true,jobs:{credit:'error'},history:{
      option_rank_samples:92,breadth_prior:13,scan_sessions:45,scan_pairs:23,liquidity_days:364,
      valuation_weeks:49,positioning_years:7,cta_warmup:65}});
  };
  const data={data_freshness:Object.fromEntries(pillarIds.map(id=>[id,
    {state:'unavailable',date:id==='credit'?'2025-06-13':null,coverage:0,is_stale:id==='credit'}]))};
  try {
    const view=await render(FirstVisit,{data});
    assert.equal(calls.length,0);
    assert.match(text(view),/demo=case/);
    assert.match(text(view),/demo=1/);
    await click(view,'Set up my data');
    assert.equal(view.root.findAllByType('article').length,5);
    for (const field of ['Credentials missing','Last sync failed','Stale','0%','2025-06-13','92 samples','23 pairs','49 P/E weeks']) {
      assert.ok(text(view).includes(field),field);
    }
    assert.deepEqual(calls,[['/api/overview/setup','GET']]);
    await act(async () => view.unmount());
  } finally {Object.assign(global,previous);}
});

test('demo deep links and disabled startup policy never post an opening sync',async()=>{
  const refreshPath=require.resolve('../src/components/MarketRefreshProvider');
  const navPath=require.resolve('next/navigation');
  const saved={refresh:require.cache[refreshPath],nav:require.cache[navPath],window:global.window,fetch:global.fetch};
  let query;
  try {
    replaceModule('next/navigation',{useSearchParams:()=>new URLSearchParams(query)});
    delete require.cache[refreshPath];
    const {MarketRefreshProvider}=require(refreshPath);
    for (const [search,enabled,expected] of [
      ['?demo=case',true,[]],['?demo=1',true,[]],['?demo=case&snapshot=abc',true,[]],
      ['',false,['GET /api/health']],['',true,['GET /api/health','POST /api/refresh/on-open']],
    ]) {
      query=search;
      global.window={location:{search}};
      const calls=[];
      global.fetch=async(url,init)=>{
        calls.push((init.method??'GET')+' '+url);
        return reply(url==='/api/health'?{auto_sync:{on_open:enabled}}:{});
      };
      const view=await render(MarketRefreshProvider);
      assert.deepEqual(calls,expected);
      await act(async()=>view.unmount());
    }
  } finally {
    require.cache[refreshPath]=saved.refresh;
    require.cache[navPath]=saved.nav;
    global.window=saved.window;
    global.fetch=saved.fetch;
  }
});

test('leaving the options demo via navigation clears the mock snapshot and CSV during a slow local read',async t=>{
  const nav=require.resolve('next/navigation');
  const refresh=require.resolve('../src/components/MarketRefreshProvider');
  const page=require.resolve('../src/app/options/page');
  const saved={nav:require.cache[nav],refresh:require.cache[refresh],page:require.cache[page],fetch:global.fetch,title:document.title};
  let query='demo=1', view, resolveLocal;
  try {
    replaceModule(nav,{useSearchParams:()=>new URLSearchParams(query)});
    replaceModule(refresh,{useMarketRefresh:()=>({
      options:{revision:0,refreshStatus:{status:'idle'}}, cds:{revision:0}, earnings:{revision:0},
    })});
    delete require.cache[page];
    const Dashboard=require(page).default;
    global.fetch=async url=>{
      if (url==='/api/dashboard') return new Promise(resolve=>{resolveLocal=resolve});
      if (url==='/api/dashboard?force_mock=true') return reply({
        provider:{name:'MockProvider',plan:'Demo',feed:'Synthetic'},valuation_date:'2025-06-13',items:[],summary:{},
      });
      if (url==='/api/config') return reply({provider:{plan:'Free'}});
      return reply({groups:[],dates:[]});
    };
    view=await render(Dashboard);
    assert.match(text(view),/dashboard\/export\?force_mock=true&valuation_date=2025-06-13/);
    query='';
    await act(async()=>view.update(React.createElement(Dashboard)));
    assert.equal(typeof resolveLocal,'function');
    assert.doesNotMatch(text(view),/dashboard\/export|2025-06-13|DEMO DATA/);
    const errors=t.mock.method(console,'error',()=>{});
    await act(async()=>resolveLocal(reply({},503)));
    assert.equal(errors.mock.callCount(),1);
    assert.match(text(view),/Failed to fetch dashboard: 503/);
    assert.doesNotMatch(text(view),/dashboard\/export|2025-06-13|DEMO DATA/);
  } finally {
    if(view) await act(async()=>view.unmount());
    require.cache[nav]=saved.nav;
    require.cache[refresh]=saved.refresh;
    if(saved.page)require.cache[page]=saved.page; else delete require.cache[page];
    global.fetch=saved.fetch;
    document.title=saved.title;
  }
});
