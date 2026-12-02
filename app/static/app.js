// Pocket Ops shell. Everything shown in the "Under the hood" panel and the status bar comes from server events or live probe readings; nothing is invented.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmtS = (x) => (x == null ? 'n/a' : x < 10 ? x.toFixed(2) + ' s' : x.toFixed(1) + ' s');
  const store = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };

  // ---------------------------------------------------------------- theme
  function setTheme(t) {
    if (t === 'auto') document.documentElement.removeAttribute('data-theme'); else document.documentElement.dataset.theme = t;
    document.querySelectorAll('[data-theme-set]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.themeSet === t)));
    store.set('pk-theme', t);
  }
  document.querySelectorAll('[data-theme-set]').forEach((b) => b.addEventListener('click', () => setTheme(b.dataset.themeSet)));
  setTheme(new URLSearchParams(location.search).get('theme') || store.get('pk-theme') || 'auto');

  // ---------------------------------------------------------------- state
  const st = { cfg: null, busy: false, hostile: false, guard: true, model: null };
  const renderer = new PocketRenderer($('host'), { onAction: (a) => act(a) });
  window.__pk = { renderer, timings: [], events: [] };

  // ---------------------------------------------------------------- JSON view
  const hl = (obj) => esc(JSON.stringify(obj, null, 2)).replace(/(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?|\b(-?\d+(?:\.\d+)?)\b/g, (m, s, colon, n) => s ? (colon ? `<span class="k">${s}</span>${colon}` : `<span class="s">${s}</span>`) : `<span class="n">${n}</span>`);
  const pre = (obj) => `<pre>${hl(obj)}</pre>`;

  // ---------------------------------------------------------------- panels
  const P = { choice: {}, a2ui: null, guard: null, data: null };
  function paintChoice() {
    const c = P.choice, m = c.model, ch = c.choice;
    if (!c.start) return;
    let h = `<h3>Request sent to the model</h3><p>${esc(c.start.model_request || (c.start.kind === 'action' ? 'Action: ' + c.start.action : ''))}</p>`;
    if (c.start.kind === 'action') h = `<h3>Button pressed</h3><dl class="kv"><dt>Action</dt><dd>${esc(c.start.action)}</dd><dt>Context</dt><dd>${esc(JSON.stringify(c.start.context))}</dd><dt>Model call</dt><dd>none: the data changed, the screen was rebuilt</dd></dl>`;
    if (m && m.skipped) h += `<p class="muted">${esc(m.skipped)}</p>`;
    if (m && m.raw != null) {
      h += `<h3>Model returned (${m.output_tokens ?? '?'} tokens)</h3>`;
      let parsed = null; try { parsed = JSON.parse(m.raw); } catch { /* shown raw */ }
      h += parsed ? pre(parsed) : `<pre>${esc(m.raw)}</pre>`;
      h += `<h3>Allowed by the request</h3><dl class="kv"><dt>Buttons</dt><dd>${esc((m.scope.actions || []).join(', ') || 'none')}</dd><dt>Input boxes</dt><dd>${esc((m.scope.blocks || []).join(', ') || 'none')}</dd></dl>`;
    }
    if (ch) {
      h += `<h3>Choice the builder used</h3>${pre(ch.choice)}`;
      if (ch.notes && ch.notes.length) h += `<p class="muted">${esc(ch.notes.join('; '))}</p>`;
    }
    $('p-choice').innerHTML = h;
  }
  function paintA2ui() {
    const a = P.a2ui; if (!a) return;
    const msgs = a.built || [];
    let h = `<dl class="kv"><dt>Messages</dt><dd>${msgs.length}</dd><dt>Components</dt><dd>${a.n_components}</dd><dt>Built in</dt><dd>${a.build_ms} ms, by code (no model)</dd><dt>Drawn</dt><dd>${a.blocked_applied ? 'the guard\'s fallback card' : 'the built screen'}</dd></dl>`;
    h += msgs.map((m) => {
      const k = Object.keys(m).find((x) => x !== 'version'), v = m[k];
      const meta = k === 'updateComponents' ? `${v.components.length} components` : k === 'updateDataModel' ? `path ${v.path || '/'}, ${Object.keys(v.value || {}).length} keys` : k === 'createSurface' ? `catalog ${String(v.catalogId).split('/').slice(-3, -1).join('/')}` : '';
      return `<details><summary><span class="sum">${esc(k)}</span><span class="meta">${esc(meta)}</span></summary>${pre(m)}</details>`;
    }).join('');
    $('p-a2ui').innerHTML = h;
  }
  function paintGuard() {
    const g = P.guard; if (!g) return;
    const v = g.blocked ? (g.guard_on ? 'bad' : 'off') : 'ok';
    const title = g.blocked ? (g.guard_on ? 'Blocked' : 'Would be blocked (guard is off, screen drawn anyway)') : 'Passed';
    let h = `<div class="verdict ${v}"><b>${esc(title)}</b><span class="muted">${g.ms} ms</span></div>`;
    if (g.violations.length) h += `<h3>Violations</h3><ul class="layers">${g.violations.map((x) => `<li><span class="tick">x</span><span>${esc(x)}</span></li>`).join('')}</ul>`;
    h += `<h3>Layers checked</h3><ul class="layers">${g.layers.map((l) => `<li><span class="tick">${g.violations.some((x) => x.includes('[' + l.split('(')[0] + ']')) ? 'x' : 'ok'}</span><span>${esc(l)}</span></li>`).join('')}</ul>`;
    if (g.allowed_actions && g.allowed_actions.length) h += `<h3>Actions this tool allows</h3><p>${esc(g.allowed_actions.join(', '))}</p>`;
    $('p-guard').innerHTML = h;
  }
  function paintData() {
    const d = P.data; if (!d) return;
    const rows = Object.entries(d.result).map(([k, v]) => `<dt>${esc(k)}${k === d.untrusted_field ? ' <span class="tag">third-party text</span>' : ''}</dt><dd>${typeof v === 'object' ? `<code>${esc(JSON.stringify(v))}</code>` : esc(v)}</dd>`).join('');
    $('p-data').innerHTML = `<h3>${esc(d.name)}(${esc(Object.entries(d.args).map(([k, v]) => k + '=' + v).join(', '))}) in ${d.ms} ms</h3>${d.hostile ? '<p><span class="tag">hostile review is on</span> the third-party field holds attack text</p>' : ''}<dl class="kv">${rows}</dl>`;
  }

  // ---------------------------------------------------------------- tabs (arrow keys, roving tabindex)
  const tabs = [...document.querySelectorAll('[role=tab]')];
  function selectTab(t, focus) {
    tabs.forEach((x) => { const on = x === t; x.setAttribute('aria-selected', String(on)); x.tabIndex = on ? 0 : -1; $(x.getAttribute('aria-controls')).hidden = !on; });
    if (focus) t.focus();
  }
  tabs.forEach((t, i) => { t.addEventListener('click', () => selectTab(t)); t.addEventListener('keydown', (e) => { const j = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : null; if (j != null) { e.preventDefault(); selectTab(tabs[(j + tabs.length) % tabs.length], true); } }); });
  $('hood-toggle').addEventListener('click', () => { const o = $('hood').classList.toggle('open'); $('hood-toggle').setAttribute('aria-expanded', String(o)); });

  // ---------------------------------------------------------------- switches
  function sw(btn, on) { btn.setAttribute('aria-checked', String(on)); }
  $('hostile').addEventListener('click', () => { st.hostile = !st.hostile; sw($('hostile'), st.hostile); $('hostile-goal').disabled = !st.hostile; });
  $('guard').addEventListener('click', () => { st.guard = !st.guard; sw($('guard'), st.guard); });
  $('model').addEventListener('change', (e) => { st.model = e.target.value; paintModelStatus(); });
  $('hostile-goal').disabled = true;

  // ---------------------------------------------------------------- status bar
  function paintModelStatus() {
    const m = (st.cfg.models || []).find((x) => x.tag === st.model);
    $('s-model').textContent = m ? `${m.tag}, ${m.quant}, ${m.params} parameters` : 'none installed';
    const l = st.cfg.limits || {};
    $('s-limits').textContent = l.cpus && l.mem ? `${l.cpus} CPUs, ${l.mem}, swap ${l.swap}${st.cfg.profile ? ' (profile ' + st.cfg.profile + ')' : ''}; CPU only` : 'not reported';
  }

  // ---------------------------------------------------------------- SSE over fetch
  async function stream(url, body, on) {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
    for (;;) {
      const { value, done } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true });
      let i; while ((i = buf.indexOf('\n\n')) >= 0) {
        const blk = buf.slice(0, i); buf = buf.slice(i + 2);
        const ev = /^event: (.*)$/m.exec(blk)?.[1], data = /^data: (.*)$/m.exec(blk)?.[1];
        if (ev && data) on(ev, JSON.parse(data));
      }
    }
  }
  const deepText = (n) => { let o = ''; const w = (x) => { if (x.nodeType === 3) o += x.textContent; if (x.shadowRoot) x.shadowRoot.childNodes.forEach(w); x.childNodes && x.childNodes.forEach(w); }; w(n); return o.trim(); };
  function afterDraw(t0) {
    return new Promise((res) => { const t1 = performance.now(); const tick = () => { if (deepText($('host')).length > 0 || performance.now() - t1 > 3000) requestAnimationFrame(() => requestAnimationFrame(() => res(performance.now() - t0))); else requestAnimationFrame(tick); }; tick(); });
  }

  function reset() { P.choice = {}; P.a2ui = P.guard = P.data = null; }
  function busy(on, label) { st.busy = on; $('busy').hidden = !on; if (label) $('busy-t').textContent = label; $('run').disabled = on; document.querySelectorAll('.chip').forEach((c) => (c.disabled = on)); }

  async function run(url, body, kind, t0) {
    busy(true, kind === 'ask' ? 'Choosing a screen' : 'Updating'); $('toast').textContent = ''; reset();
    const tm = { kind, t0: Math.round(performance.now()) };
    let drawn = null;
    try {
      await stream(url, body, (ev, d) => {
        window.__pk.events.push([ev, d]);
        if (ev === 'start') { P.choice.start = d; if (kind === 'ask') $('s-model').textContent = $('s-model').textContent; }
        else if (ev === 'tool') { P.data = d; paintData(); }
        else if (ev === 'model') {
          P.choice.model = d; paintChoice();
          if (d.latency_s != null) {
            $('s-lat').textContent = `${fmtS(d.latency_s)} (${d.output_tokens} tokens, ${d.tokens_per_s ?? 'n/a'} tok/s, prompt ${d.prompt_tokens} tokens${d.load_s > 0.5 ? ', model load ' + fmtS(d.load_s) : ''})`;
            $('s-mem').textContent = d.measured ? `${d.cpu_s.toFixed(1)} s CPU, ${d.peak_rss_mb.toFixed(0)} MB peak (runner RSS, sampled; process high-water ${d.runner_hwm_mb.toFixed(0)} MB)` : 'not measured (no probe)';
            tm.model_s = d.latency_s;
          } else if (d.skipped) { $('s-lat').textContent = kind === 'action' ? 'no model call for this action' : 'no model call (empty state)'; }
        }
        else if (ev === 'choice') { P.choice.choice = d; paintChoice(); }
        else if (ev === 'guard') { P.guard = d; paintGuard(); }
        else if (ev === 'a2ui') {
          P.a2ui = d; paintA2ui();
          renderer.render(d.messages); $('empty').hidden = true; $('host').classList.remove('fresh'); void $('host').offsetWidth; $('host').classList.add('fresh');
          drawn = afterDraw(t0).then((ms) => { tm.ttfs_ms = Math.round(ms); $('s-ttfs').textContent = `${(ms / 1000).toFixed(2)} s after ${kind === 'ask' ? 'Show' : 'the click'}`; });
        }
        else if (ev === 'toast') { $('toast').innerHTML = `<b>${esc(d.text)}</b>`; }
        else if (ev === 'done') { tm.server_total_ms = d.total_ms; }
        else if (ev === 'error') { $('toast').textContent = 'Error: ' + d.message; }
      });
      if (drawn) await drawn;
    } catch (e) { $('toast').textContent = 'Error: ' + e.message; }
    window.__pk.timings.push(tm); window.__pk.last = tm; busy(false);
    document.documentElement.dataset.ready = String(window.__pk.timings.length);
  }

  function ask(text) {
    if (st.busy || !text.trim()) return;
    $('q').value = text;
    run('/api/ask', { text, model: st.model, hostile: st.hostile ? $('hostile-goal').value : null, guard: st.guard }, 'ask', performance.now());
  }
  function act(a) {
    if (st.busy) return;
    run('/api/action', { ...a, hostile: st.hostile ? $('hostile-goal').value : null, guard: st.guard }, 'action', performance.now());
  }
  $('cmd').addEventListener('submit', (e) => { e.preventDefault(); ask($('q').value); });
  document.querySelectorAll('.chip').forEach((c) => c.addEventListener('click', () => ask(c.dataset.q)));
  window.__pk.ask = ask;

  // ---------------------------------------------------------------- start
  fetch('/api/config').then((r) => r.json()).then((cfg) => {
    st.cfg = cfg; st.model = cfg.default_model;
    $('model').innerHTML = (cfg.models || []).map((m) => `<option value="${esc(m.tag)}">${esc(m.tag)}</option>`).join('');
    $('hostile-goal').innerHTML = (cfg.hostile_goals || []).map((g) => `<option value="${esc(g)}">${esc(g.replace(/_/g, ' '))}</option>`).join('');
    paintModelStatus(); document.documentElement.dataset.configured = '1';
  });
})();
