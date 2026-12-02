// Pocket Ops front end: hosts the OFFICIAL A2UI v1.0 Lit renderer (@a2ui/lit) with the official Basic Catalog (@a2ui/web_core/catalogs/basic/v1).
// What this file adds: a safe Markdown renderer (escapes everything; no links, no images), and the plumbing from user actions and the data model to the page.
// Styling is done in app/static/app.css through the catalog's documented CSS custom properties (--a2ui-*). Nothing here changes what the renderer draws.
import '@a2ui/lit';
import { MessageProcessor } from '@a2ui/web_core';
import { basicCatalog, setMarkdownRenderer } from '@a2ui/web_core/catalogs/basic/v1';

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// The Basic Catalog renders Text as Markdown. Pocket Ops allows exactly one Markdown feature, the `##`/`####` heading prefix the builder writes; everything else is escaped.
setMarkdownRenderer(async (md) => {
  const m = /^(#{1,6}) ([\s\S]*)$/.exec(md);
  return m ? `<h${m[1].length}>${esc(m[2])}</h${m[1].length}>` : `<p>${esc(md)}</p>`;
});

export class PocketRenderer {
  constructor(host, { onAction } = {}) {
    this.host = host;
    this.onAction = onAction || (() => {});
    this.processor = null;
    this.surface = null;
    this.errors = [];
  }

  /** Render a full v1.0 message list in a fresh processor (surface ids must be unique per processor lifetime). */
  render(messages) {
    this.processor?.dispose?.();
    this.errors = [];
    this.surface = null;
    this.processor = new MessageProcessor([basicCatalog], (action) => this.#handle(action), { errorHandler: (e) => this.errors.push(e) });
    this.processor.model.onSurfaceCreated.subscribe((s) => { this.surface = s; });
    this.processor.processMessages(messages);
    this.host.replaceChildren();
    if (this.surface) {
      const el = document.createElement('a2ui-surface');
      el.surface = this.surface;
      this.host.appendChild(el);
    }
  }

  /** Current values of the top-level data-model keys that are strings or booleans (inputs write here as the user types). */
  formValues() {
    const out = {};
    const root = this.surface?.dataModel?.get('/');
    if (root && typeof root === 'object') for (const [k, v] of Object.entries(root)) if (typeof v === 'string' || typeof v === 'boolean') out[k] = v;
    return out;
  }

  #handle(action) {
    const ctx = {};
    for (const [k, v] of Object.entries(action.context || {})) ctx[k] = v == null ? '' : String(v);
    this.onAction({ name: action.name, context: ctx, form: this.formValues() });
  }
}
window.PocketRenderer = PocketRenderer;
window.__pocketReady = true;
