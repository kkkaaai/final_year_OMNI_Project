/**
 * OMNI-FT — Shared utilities for dashboard pages.
 */

const API = window.location.origin;

async function get(p) {
  try { const r = await fetch(API + p); return r.ok ? r.json() : null; }
  catch { return null; }
}

function renderStatus(d) {
  const dot = document.getElementById('status-dot');
  const txt = document.getElementById('status-text');
  if (d && d.status === 'ok') { dot.className = 'dot on'; txt.textContent = 'Connected'; }
  else { dot.className = 'dot off'; txt.textContent = 'Offline'; }
}
