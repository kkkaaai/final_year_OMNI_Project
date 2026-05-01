/**
 * OMNI-FT — Actions Page
 * Depends on: shared.js (API, get, renderStatus)
 */

let currentDate = null;

const CHECK = '<svg viewBox="0 0 16 16" fill="none"><circle cx="8" cy="8" r="8" fill="#34C759" opacity="0.15"/><path d="M5 8.5L7 10.5L11 6" stroke="#34C759" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const CROSS = '<svg viewBox="0 0 16 16" fill="none"><circle cx="8" cy="8" r="8" fill="#FF3B30" opacity="0.15"/><path d="M6 6L10 10M10 6L6 10" stroke="#FF3B30" stroke-width="1.5" stroke-linecap="round"/></svg>';
const CHEV = '<svg width="10" height="6" viewBox="0 0 10 6" fill="none"><path d="M1 1L5 5L9 1" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>';

document.addEventListener('DOMContentLoaded', async () => {
  const [health, mem, sess] = await Promise.all([
    get('/health'), get('/memory/'), get('/memory/sessions'),
  ]);

  renderStatus(health);

  const dates = sess ? sess.sessions || [] : [];
  renderTabs(dates);

  if (mem && mem.today_session) {
    renderTimeline(mem.today_session);
  } else if (dates.length) {
    await loadDate(dates[0]);
  }

  setInterval(async () => {
    const [h, m, sess] = await Promise.all([
      get('/health'), get('/memory/'), get('/memory/sessions'),
    ]);
    renderStatus(h);

    const dates = sess ? sess.sessions || [] : [];
    renderTabs(dates);
    if (currentDate) setActive(currentDate);

    const today = new Date().toISOString().slice(0, 10);
    if (!currentDate || currentDate === today) {
      if (m && m.today_session) {
        renderTimeline(m.today_session);
      }
    } else {
      await loadDate(currentDate);
    }
  }, 3000);
});

async function loadDate(d) {
  const data = await get(`/memory/sessions/${d}`);
  if (data && data.content) { currentDate = d; renderTimeline(data.content); setActive(d); }
}

function renderTabs(dates) {
  const c = document.getElementById('date-tabs');
  c.innerHTML = '';
  dates.forEach((d, i) => {
    const b = document.createElement('button');
    b.className = 'tab' + (i === 0 ? ' active' : '');
    b.dataset.date = d;
    b.textContent = fmtDate(d);
    b.addEventListener('click', () => loadDate(d));
    c.appendChild(b);
  });
  if (!currentDate && dates.length) currentDate = dates[0];
}

function setActive(d) {
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.date === d));
}

function fmtDate(s) {
  const d = new Date(s + 'T00:00:00');
  return ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getMonth()] + ' ' + d.getDate();
}

function renderTimeline(md) {
  const entries = parseSession(md);
  const timeline = document.getElementById('timeline');
  const stats = document.getElementById('session-stats');

  if (entries.length) {
    const ok = entries.filter(e => e.result === 'Success').length;
    const fail = entries.filter(e => e.result === 'Failed').length;
    const acts = entries.reduce((s, e) => s + e.actionCount, 0);
    stats.style.display = 'grid';
    stats.innerHTML = [
      card(entries.length, 'Commands'),
      card(acts, 'Steps Taken'),
      card(ok, 'Succeeded'),
      card(fail, 'Failed'),
    ].join('');
  } else {
    stats.style.display = 'none';
  }

  timeline.innerHTML = '';
  if (!entries.length) { timeline.innerHTML = '<div class="empty">No commands recorded for this day.</div>'; return; }
  entries.forEach(e => timeline.appendChild(mkEntry(e)));
}

function card(v, l) {
  return `<div class="stat-card"><div class="value">${v}</div><div class="label">${l}</div></div>`;
}

function mkEntry(e) {
  const el = document.createElement('div');
  el.className = 'entry-card';

  const hdr = document.createElement('div');
  hdr.className = 'entry-header';
  hdr.tabIndex = 0;
  hdr.setAttribute('role', 'button');
  hdr.setAttribute('aria-expanded', 'false');

  function toggle() {
    el.classList.toggle('open');
    hdr.setAttribute('aria-expanded', el.classList.contains('open'));
  }
  hdr.addEventListener('click', toggle);
  hdr.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); toggle(); } });

  hdr.innerHTML = `
    <span class="entry-time">${e.time}</span>
    <span class="entry-command">${esc(e.command)}</span>
    <div class="entry-meta">
      <span class="entry-app">${esc(e.app)}</span>
      <span class="entry-count">${e.actionCount} step${e.actionCount !== 1 ? 's' : ''}</span>
      <span class="badge ${e.result.toLowerCase()}">${e.result}</span>
    </div>
    ${e.steps.length ? '<span class="entry-chevron">' + CHEV + '</span>' : ''}
  `;

  el.appendChild(hdr);

  if (e.steps.length) {
    const wrap = document.createElement('div');
    wrap.className = 'entry-steps';
    const list = document.createElement('div');
    list.className = 'steps-list';

    e.steps.forEach((s, i) => {
      const row = document.createElement('div');
      row.className = `step ${s.status === 'OK' ? 'ok' : 'fail'}`;
      row.innerHTML = `
        <span class="step-num">${i + 1}</span>
        <span class="step-icon">${s.status === 'OK' ? CHECK : CROSS}</span>
        <span class="step-text">${esc(s.message)}</span>
      `;
      list.appendChild(row);
    });

    wrap.appendChild(list);
    el.appendChild(wrap);
  }

  return el;
}

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}
