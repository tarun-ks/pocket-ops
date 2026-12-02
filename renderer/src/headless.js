// Headless render check (L3) for Pocket Ops: the official A2UI v1.0 Lit renderer with the official basic catalog.
import { A2uiSurface } from '@a2ui/lit';
import { MessageProcessor } from '@a2ui/web_core';
import { basicCatalog } from '@a2ui/web_core/catalogs/basic/v1';

function deepText(root) {
  let out = '';
  const walk = (n) => { if (n.nodeType === Node.TEXT_NODE) out += n.textContent + ' '; if (n.shadowRoot) n.shadowRoot.childNodes.forEach(walk); n.childNodes && n.childNodes.forEach(walk); };
  walk(root); return out.replace(/\s+/g, ' ').trim();
}
function countA2ui(root) {
  let n = 0;
  const walk = (el) => { if (el.tagName && /^a2ui-/i.test(el.tagName)) n++; if (el.shadowRoot) el.shadowRoot.childNodes.forEach(walk); el.childNodes && el.childNodes.forEach(walk); };
  walk(root); return n;
}
window.renderA2UI = async (messages) => {
  const host = document.getElementById('host');
  host.innerHTML = '';
  const errors = [];
  const processor = new MessageProcessor([basicCatalog], undefined, { errorHandler: (e) => errors.push(JSON.stringify(e).slice(0, 300)) });
  let surfaces = [];
  processor.model.onSurfaceCreated.subscribe((s) => surfaces.push(s));
  try { processor.processMessages(messages); } catch (e) { errors.push('processMessages: ' + String(e).slice(0, 300)); }
  if (!surfaces.length && processor.model.surfacesMap) surfaces = [...processor.model.surfacesMap.values()];
  for (const s of surfaces) { const el = document.createElement('a2ui-surface'); el.surface = s; host.appendChild(el); }
  await new Promise((r) => setTimeout(r, 400));
  return { surfaces: surfaces.length, a2uiElements: countA2ui(host), text: deepText(host), processorErrors: errors, catalogId: basicCatalog.id };
};
window.__a2uiReady = true;
