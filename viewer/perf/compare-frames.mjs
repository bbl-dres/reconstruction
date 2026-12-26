// Frame time of several viewer set-ups, measured alternately in one browser: each set-up opens in its own
// tab, and every round orbits (or pans) each tab in turn, so that other work on the computer affects all
// of them alike. Prints the median and the spread of the rounds. Read-only; no packages.
//   node viewer/perf/compare-frames.mjs --variant "before=http://127.0.0.1:8012/reconstructions/bundeshaus/?instances=1" \
//        --variant "after=http://127.0.0.1:8011/reconstructions/bundeshaus/" [--view "view=dollhouse"] [--rounds 5]
//   --view QUERY      extra parameters for every set-up (a mode, or a shared camera); repeatable
//   --mobile          390 x 844 at DPR 3, touch           --throttle N   CPU slowdown factor
//   --size WxH        viewport, default 1600x900          --gpu high     ask for the high-performance GPU
//   --click SELECTOR  click this before measuring, e.g. "#shadows"
//   --cpu-profile     list the functions that cost most per set-up
// CPU is the time inside the frame callback, GPU the timer query over the same frame (it includes waiting
// for the CPU when that is the slower one). `period` is the interval between frames.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(`--${name}`); return i >= 0 ? args[i + 1] : fallback; };
const list = name => args.flatMap((arg, i) => arg === `--${name}` ? [args[i + 1]] : []);
const variants = list('variant').map(text => { const [name, url] = text.split(/=(.*)/s); return { name, url }; });
if (!variants.length) throw new Error('Give at least one --variant name=url');
const views = list('view'); if (!views.length) views.push('');
const rounds = Number(option('rounds', '5')), seconds = Number(option('seconds', '1.2')), cdpPort = option('cdp', '9348');
const mobile = args.includes('--mobile'), profiling = args.includes('--cpu-profile');
const throttle = Number(option('throttle', mobile ? '4' : '1'));
const [width, height] = option('size', mobile ? '390x844' : '1600x900').split('x').map(Number);
const browserPath = option('browser', 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const median = values => { const s = values.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : NaN; };
const round = n => Math.round(n * 10) / 10;

const instrumentation = `(() => {
  const P = window.__frames = { list: [], open: [] };
  const getContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, options) {
    const context = getContext.call(this, type, options);
    if (type === 'webgl2' && context && !P.gl) { P.gl = context; P.timer = context.getExtension('EXT_disjoint_timer_query_webgl2'); }
    return context;
  };
  const resolve = P.resolve = () => { const gl = P.gl; if (!gl) return;
    P.open = P.open.filter(({ query, frame }) => { if (!gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) return true;
      if (!gl.getParameter(P.timer.GPU_DISJOINT_EXT)) frame.gpu = gl.getQueryParameter(query, gl.QUERY_RESULT) / 1e6; gl.deleteQuery(query); return false; }); };
  const raf = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = callback => raf(time => {
    resolve();
    const gl = P.gl, start = performance.now(), query = gl && P.timer && P.measuring ? gl.createQuery() : null;
    if (query) gl.beginQuery(P.timer.TIME_ELAPSED_EXT, query);
    try { callback(time); } finally {
      if (query) gl.endQuery(P.timer.TIME_ELAPSED_EXT);
      const frame = { start, cpu: performance.now() - start, gpu: NaN };
      if (P.measuring) { P.list.push(frame); if (query) P.open.push({ query, frame }); }
    }
  });
})();`;

const profile = mkdtempSync(path.join(tmpdir(), 'viewer-perf-'));
const flags = [`--remote-debugging-port=${cdpPort}`, `--user-data-dir=${profile}`, '--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--ignore-gpu-blocklist', '--disable-background-timer-throttling', '--window-size=1600,900', 'about:blank'];
if (option('gpu', '') === 'high') flags.unshift('--force_high_performance_gpu');
const browser = spawn(browserPath, flags, { stdio: 'ignore' });
const report = { size: `${width}x${height}`, mobile, throttle, rounds, results: [] };

async function openTab(url) {
  const target = await (await fetch(`http://127.0.0.1:${cdpPort}/json/new?about:blank`, { method: 'PUT' })).json();
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  let id = 0; const pending = new Map(), errors = [];
  socket.onmessage = event => {
    const m = JSON.parse(event.data);
    if (m.id) { pending.get(m.id)?.(m); pending.delete(m.id); }
    else if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description?.split('\n')[0]);
    else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map(a => a.value ?? a.description).join(' ').split('\n')[0]);
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { pending.set(++id, m => m.error ? reject(new Error(`${method}: ${m.error.message}`)) : resolve(m.result)); socket.send(JSON.stringify({ id, method, params })); });
  const evaluate = async expression => (await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result.value;
  await send('Runtime.enable'); await send('Page.enable');
  await send('Page.addScriptToEvaluateOnNewDocument', { source: instrumentation });
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 3 : 1, mobile });
  if (mobile) {
    await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'pointer', value: 'coarse' }, { name: 'any-pointer', value: 'coarse' }] });
  }
  await send('Page.navigate', { url });
  let ready = false;
  for (let i = 0; i < 480 && !ready; i++) {
    await sleep(250);
    ready = await evaluate(`document.getElementById('loading')?.hidden === true && document.getElementById('tree-status')?.hidden === true`).catch(() => false);
  }
  if (!ready) throw new Error(`${url} did not finish loading`);
  if (option('click')) { await evaluate(`document.querySelector(${JSON.stringify(option('click'))}).click()`); await sleep(2000); }
  if (throttle > 1) await send('Emulation.setCPUThrottlingRate', { rate: throttle });
  return { send, evaluate, errors, close: async () => { await send('Page.close').catch(() => {}); socket.close(); } };
}

async function measure(tab) {
  await tab.send('Page.bringToFront'); await sleep(150);
  await tab.evaluate('window.__frames.list = []; window.__frames.measuring = true');
  let x = width / 2, y = height / 2;
  await tab.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
  for (let i = 0, n = Math.round(seconds * 60); i < n; i++) {
    x += Math.cos(i / 12) * 4; y += Math.sin(i / 9) * 1.5;
    tab.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'left', buttons: 1 }).catch(() => {});
    await sleep(16);
  }
  await tab.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
  await sleep(350);
  const frames = await tab.evaluate('window.__frames.measuring = false, window.__frames.resolve(), window.__frames.list.map(f => ({ ...f, gpu: Number.isFinite(f.gpu) ? f.gpu : null }))');
  const drawn = frames.filter(f => f.cpu > 0.3);
  return { cpu: median(drawn.map(f => f.cpu)), gpu: median(drawn.filter(f => f.gpu !== null).map(f => f.gpu)), period: median(drawn.slice(1).map((f, i) => f.start - drawn[i].start)) };
}

try {
  for (let i = 0; i < 100; i++) { try { await fetch(`http://127.0.0.1:${cdpPort}/json/version`); break; } catch { await sleep(200); } }
  for (const view of views) {
    const tabs = [];
    for (const variant of variants) tabs.push(await openTab(`${variant.url}${variant.url.includes('?') ? '&' : '?'}${['stats=1', view].filter(Boolean).join('&')}`));
    const samples = tabs.map(() => []);
    for (const tab of tabs) await measure(tab); // warm-up
    for (let r = 0; r < rounds; r++) for (let i = 0; i < tabs.length; i++) samples[i].push(await measure(tabs[(i + r) % tabs.length]).then(s => ({ ...s, tab: (i + r) % tabs.length })));
    const all = samples.flat();
    for (let i = 0; i < tabs.length; i++) {
      const mine = all.filter(s => s.tab === i), stat = key => { const v = mine.map(s => s[key]); return `${round(median(v))} (${round(Math.min(...v))}–${round(Math.max(...v))})`; };
      const result = { view: view || 'home', variant: variants[i].name, cpu: stat('cpu'), gpu: stat('gpu'), period: stat('period'),
        stats: await tabs[i].evaluate(`document.getElementById('render-stats')?.textContent || ''`), errors: tabs[i].errors };
      if (profiling) {
        const { send } = tabs[i];
        await send('Profiler.enable'); await send('Profiler.setSamplingInterval', { interval: 200 }); await send('Profiler.start');
        await measure(tabs[i]);
        const count = await tabs[i].evaluate('window.__frames.list.length');
        const { profile: cpu } = await send('Profiler.stop');
        const nodes = new Map(cpu.nodes.map(node => [node.id, node])), self = new Map();
        cpu.samples.forEach((sample, k) => { const { callFrame: f } = nodes.get(sample); const key = `${f.functionName || '(anonymous)'} · ${f.url.split('/').pop().split('?')[0]}:${f.lineNumber + 1}`; self.set(key, (self.get(key) || 0) + (cpu.timeDeltas[k + 1] ?? 0)); });
        result.msPerFrame = Object.fromEntries([...self].filter(([key]) => !/^\((idle|program)\)/.test(key)).sort((a, b) => b[1] - a[1]).slice(0, 18).map(([key, micros]) => [key, Math.round(micros / count / 10) / 100]));
      }
      report.results.push(result);
      console.error(`${result.view} | ${result.variant}: cpu ${result.cpu} gpu ${result.gpu} period ${result.period} | ${result.stats.split(' submitted')[0]}`);
    }
    for (const tab of tabs) await tab.close();
  }
} catch (error) { report.error = error.message; } finally {
  browser.kill(); await sleep(1500);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
console.log(JSON.stringify(report, null, 1));
