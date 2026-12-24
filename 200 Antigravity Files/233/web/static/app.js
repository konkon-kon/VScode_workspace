/* Project 233 — Phase 1 Local Browser App (Connected to SQLite REST API) */
(() => {
  'use strict';

  const CATEGORIES = {
    submission: { id: 'submission', label: 'Plan-Ahead Doc Submissions', colorVar: 'var(--chart-6)', tag: 'cat:submission' },
    project: { id: 'project', label: 'Project Goal Timeline', colorVar: 'var(--chart-1)', tag: 'cat:project' },
    contract: { id: 'contract', label: 'Recurring Contract', colorVar: 'var(--chart-2)', tag: 'cat:contract' },
    official: { id: 'official', label: 'Official Documents', colorVar: 'var(--chart-3)', tag: 'cat:official' },
    temporary: { id: 'temporary', label: 'Temporary Events & Deadlines', colorVar: 'var(--chart-4)', tag: 'cat:event' }
  };

  let TODAY = new Date();
  TODAY.setHours(0, 0, 0, 0);
  let PLAN_YEARS = [2026, 2027, 2028, 2029, 2030];
  let DISPLAY_START_YEAR = 2026;
  const MAIN_YEAR_WINDOW_SIZE = 5;
  let GROUPS = [];
  let EVENTS = [];
  let CARDS = [];
  let HISTORY = [];
  let SETTINGS = { obsidianVaultPath: '', resolvedVaultPath: '', vaultSource: 'not-found', vaultExists: false, planYears: [2026, 2027, 2028, 2029, 2030], displayStartYear: 2026 };
  const OBSIDIAN_CACHE = new Map(); // projectId -> { loading, vaultExists, vaultSource, tasks, error }

  const state = {
    view: 'gantt',
    range: '2y',
    anchor: 'rolling',
    showHolidays: true,
    submissionStyle: 'gantt',
    yearWindowOffset: 0,
    activeCategories: new Set(['submission', 'project', 'contract', 'official', 'temporary']),
    selectedId: null,
    calYear: 2027,
    calMonth: 2
  };

  const formState = {
    kind: 'schedule',
    category: 'submission',
    groupId: 'grp-1',
    dateMode: 'span',
    milestones: [],
    checklist: []
  };

  // --- Utilities ---
  const parseDate = s => new Date(s + 'T00:00:00');
  const addMonths = (d, m) => { const x = new Date(d.getTime()); x.setMonth(x.getMonth() + m); return x; };
  const addDays = (d, n) => { const x = new Date(d.getTime()); x.setDate(x.getDate() + n); return x; };
  const formatDate = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const daysBetween = (a, b) => Math.round((b - a) / 86400000);
  const pctPos = (d, s, e) => ((d - s) / (e - s)) * 100;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add('hidden'), 2600);
  }

  async function apiRequest(url, method = 'GET', body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const resp = await fetch(url, opts);
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
    return data;
  }

  async function loadStateFromServer() {
    const data = await apiRequest('/api/state');
    TODAY = parseDate(data.today);
    PLAN_YEARS = data.planYears || [2026, 2027, 2028, 2029, 2030];
    DISPLAY_START_YEAR = data.displayStartYear || PLAN_YEARS[0];
    GROUPS = data.groups || [];
    EVENTS = data.items || [];
    CARDS = data.cards || [];
    HISTORY = data.history || [];
    SETTINGS = data.settings || SETTINGS;
    OBSIDIAN_CACHE.clear();

    const startIdx = PLAN_YEARS.indexOf(DISPLAY_START_YEAR);
    const maxOffset = Math.max(0, PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE);
    state.yearWindowOffset = startIdx >= 0 ? Math.min(startIdx, maxOffset) : 0;

    document.getElementById('today-label').textContent = data.today;
    if (!state.selectedId || !EVENTS.some(e => e.id === state.selectedId)) {
      const preferred = EVENTS.find(e => e.id === 'g1-farm-plan-2027') || EVENTS[0];
      state.selectedId = preferred ? preferred.id : null;
    }
    render();
  }

  function getGroup(groupId) {
    return GROUPS.find(g => g.id === groupId) || null;
  }

  function eventColor(ev) {
    if (ev.groupId) {
      const grp = getGroup(ev.groupId);
      if (grp) return grp.colorVar;
    }
    return (CATEGORIES[ev.category] || CATEGORIES.contract).colorVar;
  }

  function eventDisplayTitle(ev) {
    if (ev.groupId) {
      const grp = getGroup(ev.groupId);
      if (grp) return `${grp.name} — ${ev.title}`;
    }
    return ev.title;
  }

  function filteredEvents() {
    return EVENTS.filter(e => {
      if (!state.activeCategories.has(e.category)) return false;
      if (e.groupId) {
        const grp = getGroup(e.groupId);
        if (!grp || !grp.visible) return false;
        if (e.annualYear && !grp.activeYears.includes(e.annualYear)) return false;
      }
      return true;
    });
  }

  function getStatus(ev) {
    const end = parseDate(ev.end);
    const noticeStart = addDays(end, -(ev.noticeDays || 0));
    const daysLeft = daysBetween(TODAY, end);
    if (ev.progress >= 100) return { label: 'Completed', color: 'var(--success)', daysLeft };
    if (daysLeft < 0) return { label: 'Overdue', color: 'var(--error)', daysLeft };
    if (ev.noticeDays > 0 && TODAY >= noticeStart) return { label: 'Action Window', color: 'var(--warning)', daysLeft };
    if (daysLeft <= 90) return { label: 'Prepare Soon', color: 'var(--chart-5)', daysLeft };
    return { label: 'On Track', color: 'var(--success)', daysLeft };
  }

  function getWindowBounds() {
    if (state.range === 'all') {
      let minStart = new Date('2025-01-01T00:00:00');
      let maxEnd = new Date('2032-01-01T00:00:00');
      EVENTS.forEach(ev => {
        const s = parseDate(ev.start);
        const e = parseDate(ev.end);
        const lead = ev.start === ev.end && ev.noticeDays > 0 ? addDays(e, -ev.noticeDays) : s;
        if (lead < minStart) minStart = new Date(lead.getFullYear(), 0, 1);
        if (e > maxEnd) maxEnd = addMonths(e, 4);
      });
      return { start: minStart, end: maxEnd };
    }
    const start = state.anchor === 'calendar'
      ? new Date(TODAY.getFullYear(), 0, 1)
      : new Date(TODAY.getFullYear(), TODAY.getMonth(), 1);
    const monthsMap = { '6m': 6, '12m': 12, '2y': 24, '5y': 60, '10y': 120 };
    return { start, end: addMonths(start, monthsMap[state.range]) };
  }

  function getTicks(start, end) {
    const totalMonths = (end.getFullYear() - start.getFullYear()) * 12 + (end.getMonth() - start.getMonth());
    const stepMonths = totalMonths > 72 ? 12 : totalMonths > 36 ? 6 : totalMonths > 18 ? 3 : totalMonths > 12 ? 2 : 1;
    const cur = new Date(start.getFullYear(), start.getMonth(), 1), ticks = [];
    const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    while (cur < end) {
      ticks.push({
        pct: pctPos(cur, start, end),
        label: stepMonths >= 12 ? String(cur.getFullYear()) : `${monthNames[cur.getMonth()]} ${String(cur.getFullYear()).slice(2)}`,
        isYear: cur.getMonth() === 0
      });
      cur.setMonth(cur.getMonth() + stepMonths);
    }
    return ticks;
  }

  // --- Persistence Helpers ---
  async function persistItem(ev, toastMsg) {
    try {
      const resp = await apiRequest(`/api/items/${encodeURIComponent(ev.id)}`, 'PUT', ev);
      const idx = EVENTS.findIndex(x => x.id === ev.id);
      if (idx >= 0) EVENTS[idx] = resp.item;
      if (toastMsg) showToast(toastMsg);
      render();
    } catch (err) {
      showToast(`Save failed: ${err.message}`);
    }
  }

  async function persistGroup(grp, silent = false) {
    try {
      const resp = await apiRequest(`/api/groups/${encodeURIComponent(grp.id)}`, 'PUT', {
        name: grp.name,
        visible: grp.visible,
        activeYears: grp.activeYears
      });
      const idx = GROUPS.findIndex(g => g.id === grp.id);
      if (idx >= 0) GROUPS[idx] = resp.group;
      if (!silent) showToast(`Saved group: ${resp.group.name}`);
    } catch (err) {
      showToast(`Group save failed: ${err.message}`);
    }
  }

  // --- Direct Chart Drag Engine (Notice Window & Milestone Diamonds) ---
  let dragCtx = null;
  const hud = document.getElementById('drag-hud');

  function xToDate(clientX, trackRect, start, end) {
    const ratio = clamp((clientX - trackRect.left) / trackRect.width, 0, 1);
    const d = new Date(start.getTime() + ratio * (end.getTime() - start.getTime()));
    d.setHours(0, 0, 0, 0);
    return d;
  }

  function updateDragHUD(x, y, text) {
    hud.textContent = text;
    hud.style.left = Math.min(window.innerWidth - 260, x + 12) + 'px';
    hud.style.top = Math.max(8, y - 34) + 'px';
  }

  window.startNoticeDrag = function (e, evId) {
    e.preventDefault();
    e.stopPropagation();
    const ev = EVENTS.find(x => x.id === evId);
    const trackEl = e.currentTarget.closest('[data-track="true"]');
    if (!ev || !trackEl) return;
    const { start, end } = getWindowBounds();
    dragCtx = {
      type: 'notice',
      ev,
      trackRect: trackEl.getBoundingClientRect(),
      start,
      end,
      startX: e.clientX,
      moved: false,
      barEl: e.currentTarget.closest('[data-bar="true"]'),
      noticeEl: e.currentTarget.closest('[data-notice-seg="true"]'),
      newNoticeDays: ev.noticeDays
    };
    hud.classList.remove('hidden');
    updateDragHUD(e.clientX, e.clientY, `⚠ Notice: ${ev.noticeDays}d (starts ${formatDate(addDays(parseDate(ev.end), -ev.noticeDays))})`);
  };

  window.startMilestoneDrag = function (e, evId, msIdx) {
    e.preventDefault();
    e.stopPropagation();
    const ev = EVENTS.find(x => x.id === evId);
    const trackEl = e.currentTarget.closest('[data-track="true"]');
    if (!ev || !ev.milestones || !ev.milestones[msIdx] || !trackEl) return;
    const { start, end } = getWindowBounds();
    dragCtx = {
      type: 'milestone',
      ev,
      msIdx,
      msEl: e.currentTarget,
      trackRect: trackEl.getBoundingClientRect(),
      start,
      end,
      startX: e.clientX,
      moved: false,
      newDateStr: ev.milestones[msIdx].date
    };
  };

  window.addEventListener('pointermove', e => {
    if (!dragCtx) return;
    if (Math.abs(e.clientX - dragCtx.startX) > 3) dragCtx.moved = true;
    if (!dragCtx.moved && dragCtx.type === 'milestone') return;

    const d = xToDate(e.clientX, dragCtx.trackRect, dragCtx.start, dragCtx.end);
    const iso = formatDate(d);

    if (dragCtx.type === 'notice') {
      const ev = dragCtx.ev, evStart = parseDate(ev.start), evEnd = parseDate(ev.end);
      const isSingleDeadline = ev.start === ev.end;
      const maxNotice = isSingleDeadline ? 365 : Math.min(365, Math.max(7, daysBetween(evStart, evEnd)));
      const newNotice = clamp(daysBetween(d, evEnd), 0, maxNotice);
      dragCtx.newNoticeDays = newNotice;
      const noticeStartDate = addDays(evEnd, -newNotice);
      if (dragCtx.barEl && dragCtx.noticeEl) {
        const visualStart = isSingleDeadline && newNotice > 0 ? noticeStartDate : evStart;
        const leftPct = Math.max(0, pctPos(visualStart, dragCtx.start, dragCtx.end));
        const rightPct = Math.min(100, pctPos(evEnd, dragCtx.start, dragCtx.end));
        if (isSingleDeadline) {
          dragCtx.barEl.style.marginLeft = `${leftPct}%`;
          dragCtx.barEl.style.width = `${Math.max(2.5, rightPct - leftPct)}%`;
          dragCtx.noticeEl.style.width = newNotice > 0 ? '100%' : '0%';
        } else {
          const noticeStartPct = Math.max(leftPct, pctPos(noticeStartDate, dragCtx.start, dragCtx.end));
          const relW = rightPct > leftPct ? clamp(((rightPct - noticeStartPct) / (rightPct - leftPct)) * 100, 0, 100) : 0;
          dragCtx.noticeEl.style.width = (newNotice > 0 ? Math.max(2, relW) : 0) + '%';
        }
      }
      hud.classList.remove('hidden');
      updateDragHUD(e.clientX, e.clientY, `⚠ Notice: ${newNotice}d (starts ${formatDate(noticeStartDate)})`);
    } else if (dragCtx.type === 'milestone') {
      dragCtx.newDateStr = iso;
      dragCtx.msEl.style.left = clamp(pctPos(d, dragCtx.start, dragCtx.end), 0, 100) + '%';
      hud.classList.remove('hidden');
      updateDragHUD(e.clientX, e.clientY, `◆ ${dragCtx.ev.milestones[dragCtx.msIdx].label} → ${iso}`);
    }
  });

  window.addEventListener('pointerup', async () => {
    if (!dragCtx) return;
    const ctx = dragCtx;
    dragCtx = null;
    hud.classList.add('hidden');
    state.selectedId = ctx.ev.id;

    if (ctx.type === 'notice' && ctx.newNoticeDays !== ctx.ev.noticeDays) {
      ctx.ev.noticeDays = ctx.newNoticeDays;
      await persistItem(ctx.ev, `Updated Notice Window to ${ctx.ev.noticeDays} days`);
    } else if (ctx.type === 'milestone' && ctx.moved) {
      ctx.ev.milestones[ctx.msIdx].date = ctx.newDateStr;
      await persistItem(ctx.ev, `Moved milestone to ${ctx.newDateStr}`);
    } else {
      render();
    }
  });

  function getVisibleWindowYears() {
    const maxOffset = Math.max(0, PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE);
    state.yearWindowOffset = clamp(state.yearWindowOffset, 0, maxOffset);
    return PLAN_YEARS.slice(state.yearWindowOffset, state.yearWindowOffset + MAIN_YEAR_WINDOW_SIZE);
  }

  // --- Controls Rendering ---
  function renderAnnualGroupsPanel() {
    const windowYears = getVisibleWindowYears();
    const firstYr = windowYears[0], lastYr = windowYears[windowYears.length - 1];
    document.getElementById('annual-groups-heading').textContent =
      `📋 Annual Doc Plot Groups (${firstYr}–${lastYr})`;

    const navEl = document.getElementById('year-window-nav');
    const hasMore = PLAN_YEARS.length > MAIN_YEAR_WINDOW_SIZE;
    navEl.classList.toggle('hidden', !hasMore);
    if (hasMore) {
      document.getElementById('yr-win-label').textContent = `${firstYr}–${lastYr} / ${PLAN_YEARS[PLAN_YEARS.length - 1]}`;
      document.getElementById('yr-win-prev').disabled = state.yearWindowOffset <= 0;
      document.getElementById('yr-win-next').disabled = state.yearWindowOffset >= PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE;
    }

    // Also keep the recurrence dropdown label in sync with configured years
    const recOpt = document.querySelector('#f-recurrence option[value="Annual (5Y Plan-Ahead)"]');
    if (recOpt) {
      recOpt.textContent = `Annual (Auto-plot ${PLAN_YEARS[0]}–${PLAN_YEARS[PLAN_YEARS.length - 1]})`;
    }

    const panel = document.getElementById('annual-groups-panel');
    panel.innerHTML = GROUPS.map((grp, idx) => `
      <div class="group-row ${grp.visible ? '' : 'is-hidden'}">
        <div class="row">
          <label class="row" style="gap: 6px; cursor: pointer;" title="Show or hide this group">
            <input type="checkbox" ${grp.visible ? 'checked' : ''} onchange="toggleGroupVisible('${grp.id}')" />
            <span class="swatch" style="background: ${grp.colorVar};"></span>
          </label>
          <input type="text"
                 id="grp-input-${grp.id}"
                 class="group-name-input"
                 value="${esc(grp.name)}"
                 placeholder="Group ${idx + 1} name..."
                 oninput="renameGroupLive('${grp.id}', this.value)"
                 onblur="finalizeGroupName('${grp.id}', this.value, ${idx + 1})"
                 onkeydown="if(event.key==='Enter'){this.blur();}" />
          <button type="button" onclick="focusGroupInput('${grp.id}')" class="btn btn-sm" title="Rename group">✎</button>
          <span class="mono muted">${grp.visible ? 'Shown' : 'Hidden'}</span>
        </div>
        <div class="row">
          <div class="row" style="${grp.visible ? '' : 'pointer-events: none; opacity: 0.4;'}">
            ${windowYears.map(yr => {
              const on = grp.activeYears.includes(yr);
              return `
                <label class="year-chip mono ${on ? 'checked' : 'unchecked'}">
                  <input type="checkbox" ${on ? 'checked' : ''} onchange="toggleGroupYear('${grp.id}', ${yr})" />
                  <span>${yr}</span>
                </label>`;
            }).join('')}
            <button type="button" onclick="setGroupYears('${grp.id}', true)" class="btn btn-sm" title="Enable all configured years (${PLAN_YEARS[0]}–${PLAN_YEARS[PLAN_YEARS.length - 1]})">All</button>
            <button type="button" onclick="setGroupYears('${grp.id}', false)" class="btn btn-sm" title="Uncheck all years">None</button>
          </div>
          <button type="button" onclick="openAddDocForGroup('${grp.id}')" class="btn btn-sm btn-primary" title="Add a new annual submitting document to ${esc(grp.name)}">+ Doc</button>
        </div>
      </div>
    `).join('');
  }

  function renderControls() {
    document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('btn-active', b.dataset.view === state.view));
    const isCal = state.view === 'calendar';
    document.getElementById('timeline-controls').classList.toggle('hidden', isCal);
    document.getElementById('calendar-controls').classList.toggle('hidden', !isCal);
    if (isCal) {
      const mNames = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
      document.getElementById('cal-month-label').textContent = `${mNames[state.calMonth]} ${state.calYear}`;
    }

    document.querySelectorAll('.range-btn').forEach(b => b.classList.toggle('active', b.dataset.range === state.range));
    document.querySelectorAll('.anchor-btn').forEach(b => b.classList.toggle('active', b.dataset.anchor === state.anchor));
    document.querySelectorAll('.submode-btn').forEach(b => b.classList.toggle('active', b.dataset.submode === state.submissionStyle));

    renderAnnualGroupsPanel();

    const catEl = document.getElementById('category-filters');
    catEl.innerHTML = '<span class="muted"><strong>Categories:</strong></span>' + Object.values(CATEGORIES).map(cat => {
      const on = state.activeCategories.has(cat.id);
      return `<button type="button" onclick="toggleCategory('${cat.id}')" class="pill ${on ? '' : 'off'}"><span class="dot" style="background: ${cat.colorVar};"></span><span>${esc(cat.label)}</span></button>`;
    }).join('');

    const banners = {
      gantt: '<strong>📊 Gantt Chart:</strong> Drag the <strong>white grip handle</strong> on any amber Notice Window edge to resize, or drag any <strong>◆ Milestone</strong> to reschedule. All edits auto-save to SQLite.',
      roadmap: '<strong>🧭 Milestone Timeline / Roadmap:</strong> Drag any <strong>◆ Milestone</strong> left or right along its lane to reschedule it live across every view.',
      calendar: '<strong>📅 Calendar View:</strong> Monthly grid showing exact DUE dates, ⚠ Notice starts, ◆ Milestones, ongoing span dots, and Holiday/Birthday cards.',
      radar: '<strong>🎯 Upcoming Radar:</strong> Action-oriented urgency cards sorted by days remaining, plus your Holiday & Birthday deck.',
      split: '<strong>🧩 Split View:</strong> Interactive draggable Gantt Chart alongside the live Checklist, Renewal, and Paperless-ngx Inspector.'
    };
    const { start, end } = getWindowBounds();
    const rightTxt = isCal ? `Month: ${state.calYear}-${String(state.calMonth + 1).padStart(2, '0')}` : `${formatDate(start)} → ${formatDate(end)}`;
    document.getElementById('window-readout').textContent = rightTxt;
    document.getElementById('view-banner').innerHTML = banners[state.view];
  }

  // --- View Builders ---
  function renderBarPiece(ev, colorVar, start, end, compact, stacked = false) {
    const evStart = parseDate(ev.start), evEnd = parseDate(ev.end);
    const isSingleDeadline = ev.start === ev.end;
    const noticeDate = addDays(evEnd, -(ev.noticeDays || 0));
    // For Single Deadline items (like a 10-year Passport), plot the advance Notice Window leading up to expiry.
    const visualStart = (isSingleDeadline && ev.noticeDays > 0) ? noticeDate : evStart;
    if (evEnd < start || visualStart > end) return '';
    const leftPct = Math.max(0, pctPos(visualStart, start, end));
    const rightPct = Math.min(100, pctPos(evEnd, start, end));
    const widthPct = Math.max(2.5, rightPct - leftPct);

    const noticeStartPct = Math.max(leftPct, pctPos(noticeDate, start, end));
    const noticeWidthRel = (ev.noticeDays > 0 && rightPct > leftPct)
      ? (isSingleDeadline ? 100 : clamp(((rightPct - noticeStartPct) / (rightPct - leftPct)) * 100, 2, 100))
      : 0;
    const isSel = state.selectedId === ev.id;

    const diamonds = (ev.milestones || []).map((m, idx) => {
      const md = parseDate(m.date);
      if (md < start || md > end) return '';
      return `<div class="ms-diamond-wrap" style="left: ${pctPos(md, start, end)}%;" onpointerdown="startMilestoneDrag(event, '${ev.id}', ${idx})" title="Drag to move Milestone: ${esc(m.label)} (${m.date})"><div class="diamond"></div></div>`;
    }).join('');

    const barLabel = stacked
      ? String(ev.annualYear || ev.end.slice(0, 4))
      : (compact ? ev.title.split('—')[0] : ev.title);

    return `
      <div data-bar="true"
           onclick="event.stopPropagation(); selectEvent('${ev.id}')"
           title="${esc(eventDisplayTitle(ev))} (${ev.start} → ${ev.end} · Notice: ${ev.noticeDays}d)"
           class="gantt-bar ${stacked ? 'stacked' : ''} ${isSel ? 'selected' : ''}"
           style="${stacked ? `left:${leftPct}%` : `margin-left:${leftPct}%`}; width:${widthPct}%; background:${colorVar};">
        ${ev.progress > 0 ? `<div class="bar-progress" style="width:${ev.progress}%;"></div>` : ''}
        <div data-notice-seg="true" class="notice-seg" style="width:${noticeWidthRel}%;">
          <div class="notice-handle" onpointerdown="startNoticeDrag(event, '${ev.id}')" title="Drag left/right to resize Notice Window (${ev.noticeDays}d)">
            <span class="notice-grip"></span>
          </div>
        </div>
        <span class="bar-label">${esc(barLabel)}</span>
      </div>
      ${diamonds}`;
  }

  function buildGanttHTML(compact = false) {
    const { start, end } = getWindowBounds(), ticks = getTicks(start, end);
    const todayPct = pctPos(TODAY, start, end), showToday = todayPct >= 0 && todayPct <= 100;
    const events = filteredEvents();

    const gridLines = ticks.map(t => `<div class="t-gridline ${t.isYear ? 'year' : ''}" style="left:${t.pct}%;"></div>`).join('');
    const todayMarker = showToday ? `<div class="today-line" style="left:${todayPct}%;"></div>` : '';

    // Holidays rail
    let holidayRail = '';
    if (state.showHolidays) {
      const pins = CARDS.filter(c => { const d = parseDate(c.date); return d >= start && d <= end; }).map(c => {
        const left = clamp(pctPos(parseDate(c.date), start, end), 2, 96);
        return `<div class="rail-pin" style="left:${left}%; cursor: default;" title="${esc(c.title)} (${c.date}) — ${esc(c.note)}"><span>${esc(c.icon)}</span><span class="truncate" style="max-width: 95px;">${esc(c.title.split(' ')[0])}</span></div>`;
      }).join('');
      holidayRail = `
        <div class="t-grid rail-row">
          <div class="t-left muted">🗓️ Holidays & Birthdays</div>
          <div class="rail-track">${todayMarker}${pins || '<div class="muted" style="padding:10px;">Zoom to 6M–2Y to view individual holiday & birthday pins</div>'}</div>
        </div>`;
    }

    // Optional Holiday-Style Pin Rails per visible Annual Group
    let subRails = '';
    if (state.submissionStyle === 'rail' && state.activeCategories.has('submission')) {
      subRails = GROUPS.filter(g => g.visible).map(grp => {
        const grpEvents = events.filter(e => e.groupId === grp.id && parseDate(e.end) >= start && parseDate(e.end) <= end);
        const pins = grpEvents.map(ev => {
          const left = clamp(pctPos(parseDate(ev.end), start, end), 2, 96);
          const shortLbl = (ev.seriesTitle || ev.title).split(' (')[0];
          return `<button type="button" onclick="selectEvent('${ev.id}')" class="rail-pin ${state.selectedId === ev.id ? 'selected' : ''}" style="left:${left}%;" title="${esc(eventDisplayTitle(ev))} · Due ${ev.end}"><span class="dot" style="background:${grp.colorVar};"></span><span class="truncate" style="max-width:105px;">${esc(shortLbl)} '${String(ev.annualYear || ev.end.slice(0,4)).slice(2)}</span></button>`;
        }).join('');
        return `
          <div class="t-grid rail-row">
            <div class="t-left row" style="gap:6px; font-weight:600;"><span class="swatch" style="background:${grp.colorVar};"></span><span class="truncate">📋 ${esc(grp.name)}</span></div>
            <div class="rail-track">${gridLines}${todayMarker}${pins || `<div class="muted" style="padding:10px;">Check years (2026–2030) for ${esc(grp.name)} above</div>`}</div>
          </div>`;
      }).join('');
    }

    // Submission Gantt Lanes
    let subLanes = '';
    if (state.submissionStyle === 'gantt' && state.activeCategories.has('submission')) {
      subLanes = GROUPS.filter(g => g.visible).map(grp => {
        const grpEvents = events.filter(e => e.groupId === grp.id);
        const seriesMap = new Map();
        grpEvents.forEach(ev => {
          const key = ev.seriesKey || ev.id;
          if (!seriesMap.has(key)) seriesMap.set(key, { title: ev.seriesTitle || ev.title, items: [] });
          seriesMap.get(key).items.push(ev);
        });
        const rows = Array.from(seriesMap.values()).map(s => {
          const vis = s.items.filter(ev => parseDate(ev.end) >= start && parseDate(ev.start) <= end);
          if (!vis.length) return '';
          const anySel = vis.some(ev => ev.id === state.selectedId);
          const yrs = vis.map(ev => ev.annualYear || ev.end.slice(0, 4)).join(', ');
          const targetEv = vis.find(ev => ev.id === state.selectedId) || vis.find(ev => parseDate(ev.end) >= TODAY) || vis[0];
          return `
            <div class="t-grid gantt-row ${anySel ? 'selected' : ''}">
              <div class="t-left t-left-edit" title="Click to edit ${esc(targetEv.title)}" onclick="event.stopPropagation(); selectAndEdit('${targetEv.id}')">
                <div class="row-between" style="flex-wrap:nowrap; gap:6px;">
                  <div class="row" style="gap:6px; flex-wrap:nowrap; min-width:0;"><span class="dot" style="background:${grp.colorVar};"></span><strong class="truncate">${esc(s.title)}</strong></div>
                  <span class="edit-hint">✎</span>
                </div>
                <div class="mono muted truncate" style="font-size:11px; margin-top:2px;">Plotted: ${yrs}</div>
              </div>
              <div data-track="true" class="gantt-track stacked">${gridLines}${todayMarker}${vis.map(ev => renderBarPiece(ev, grp.colorVar, start, end, compact, true)).join('')}</div>
            </div>`;
        }).join('');
        return rows.trim() ? `<div><div class="lane-header"><div class="row"><span class="swatch" style="background:${grp.colorVar};"></span><span>📋 ${esc(grp.name)}</span><span class="muted" style="font-weight:400;">(${grp.activeYears.length}/${PLAN_YEARS.length} years)</span></div><span class="mono muted">cat:submission · ${esc(grp.tagSlug)}</span></div>${rows}</div>` : '';
      }).join('');
    }

    // Other 4 Categories
    const otherLanes = Object.values(CATEGORIES)
      .filter(cat => cat.id !== 'submission' && state.activeCategories.has(cat.id))
      .map(cat => {
        const rows = events.filter(e => e.category === cat.id).map(ev => {
          const evEnd = parseDate(ev.end);
          const visualStart = (ev.start === ev.end && ev.noticeDays > 0) ? addDays(evEnd, -ev.noticeDays) : parseDate(ev.start);
          if (evEnd < start || visualStart > end) return '';
          const status = getStatus(ev);
          const dateCaption = ev.start === ev.end ? `Due ${ev.end}` : `${ev.start.slice(0,7)} → ${ev.end.slice(0,7)}`;
          return `
            <div class="t-grid gantt-row ${state.selectedId === ev.id ? 'selected' : ''}" onclick="selectEvent('${ev.id}')" style="cursor:pointer;">
              <div class="t-left t-left-edit" title="Click to edit ${esc(ev.title)}" onclick="event.stopPropagation(); selectAndEdit('${ev.id}')">
                <div class="row-between" style="flex-wrap:nowrap; gap:6px;">
                  <div class="row" style="gap:6px; flex-wrap:nowrap; min-width:0;"><span class="dot" style="background:${status.color};"></span><strong class="truncate">${esc(ev.title)}</strong></div>
                  <span class="edit-hint">✎</span>
                </div>
                <div class="row-between mono muted" style="font-size:11px; margin-top:2px;"><span>${dateCaption}</span><span>${ev.progress}%</span></div>
              </div>
              <div data-track="true" class="gantt-track">${gridLines}${todayMarker}${renderBarPiece(ev, cat.colorVar, start, end, compact, false)}</div>
            </div>`;
        }).join('');
        return rows.trim() ? `<div><div class="lane-header"><div class="row"><span class="swatch" style="background:${cat.colorVar};"></span><span>${esc(cat.label)}</span></div><span class="mono muted">${cat.tag}</span></div>${rows}</div>` : '';
      }).join('');

    return `
      <div class="card" style="overflow:hidden;">
        <div class="scroll-x">
          <div class="timeline-min">
            <div class="t-grid t-head">
              <div class="t-left">Task / Contract / Submission</div>
              <div class="t-axis">
                ${ticks.map(t => `<div class="t-tick mono ${t.isYear ? 'year' : ''}" style="left:${t.pct}%;">${t.label}</div>`).join('')}
                ${showToday ? `<div class="today-line" style="left:${todayPct}%;"><span class="today-tag mono">Today</span></div>` : ''}
              </div>
            </div>
            ${holidayRail}
            ${subRails}
            ${subLanes}
            ${otherLanes}
            ${(!subLanes && !otherLanes && !subRails) ? '<div class="muted" style="padding:24px; text-align:center;">No items visible in this window.</div>' : ''}
          </div>
        </div>
        <div class="legend-bar">
          <span><strong>Drag white edge</strong> on amber bar to resize Notice Window</span>
          <span><strong>Drag ◆</strong> to move Milestone</span>
          <span>Red line = Today</span>
        </div>
      </div>`;
  }

  function buildRoadmapHTML() {
    const { start, end } = getWindowBounds(), ticks = getTicks(start, end);
    const todayPct = pctPos(TODAY, start, end), showToday = todayPct >= 0 && todayPct <= 100;
    const events = filteredEvents();
    const gridLines = ticks.map(t => `<div class="t-gridline ${t.isYear ? 'year' : ''}" style="left:${t.pct}%;"></div>`).join('');
    const todayMarker = showToday ? `<div class="today-line" style="left:${todayPct}%;"></div>` : '';

    const allMs = [];
    events.forEach(ev => (ev.milestones || []).forEach((m, msIdx) => {
      const d = parseDate(m.date);
      if (d >= start && d <= end) {
        const grp = ev.groupId ? getGroup(ev.groupId) : null;
        allMs.push({ ...m, msIdx, dateObj: d, ev, color: eventColor(ev), laneLabel: grp ? grp.name : CATEGORIES[ev.category].label });
      }
    }));
    allMs.sort((a, b) => a.dateObj - b.dateObj);

    const lanesList = [];
    if (state.activeCategories.has('submission')) {
      GROUPS.filter(g => g.visible).forEach(grp => {
        lanesList.push({
          label: `📋 ${grp.name}`, colorVar: grp.colorVar,
          milestones: allMs.filter(m => m.ev.groupId === grp.id),
          spans: events.filter(e => e.groupId === grp.id && parseDate(e.end) >= start && parseDate(e.start) <= end)
        });
      });
    }
    Object.values(CATEGORIES).filter(c => c.id !== 'submission' && state.activeCategories.has(c.id)).forEach(cat => {
      lanesList.push({
        label: cat.label, colorVar: cat.colorVar,
        milestones: allMs.filter(m => m.ev.category === cat.id),
        spans: events.filter(e => e.category === cat.id && parseDate(e.end) >= start && parseDate(e.start) <= end)
      });
    });

    const tracks = lanesList.map(lane => `
      <div class="t-grid-roadmap gantt-row">
        <div class="t-left" style="background: var(--content); display:flex; flex-direction:column; justify-content:center;">
          <div class="row" style="gap:6px;"><span class="dot" style="background:${lane.colorVar};"></span><strong class="truncate">${esc(lane.label)}</strong></div>
          <div class="mono muted" style="font-size:11px; margin-top:3px;">${lane.milestones.length} milestones</div>
        </div>
        <div data-track="true" class="roadmap-track">
          ${gridLines}${todayMarker}
          <div class="roadmap-spine"></div>
          ${lane.spans.map(ev => {
            const l = Math.max(0, pctPos(parseDate(ev.start), start, end));
            const r = Math.min(100, pctPos(parseDate(ev.end), start, end));
            return `<div class="roadmap-span" onclick="selectEvent('${ev.id}')" title="${esc(eventDisplayTitle(ev))}" style="left:${l}%; width:${Math.max(1.5, r - l)}%; background:${lane.colorVar};"></div>`;
          }).join('')}
          ${lane.milestones.map((m, idx) => {
            const left = clamp(pctPos(m.dateObj, start, end), 2, 96);
            const posClass = idx % 2 === 0 ? 'above' : 'below';
            const sel = state.selectedId === m.ev.id;
            return `
              <div class="ms-diamond-wrap" style="left:${left}%;" onpointerdown="startMilestoneDrag(event, '${m.ev.id}', ${m.msIdx})" title="Drag left/right to reschedule ${esc(m.label)} (${m.date})">
                <div class="diamond" style="background:${lane.colorVar};"></div>
                <div class="roadmap-pill ${posClass} ${sel ? 'selected' : ''}"><strong>${esc(m.label)}</strong> <span class="mono" style="opacity:0.8;">${m.date.slice(5)}</span></div>
              </div>`;
          }).join('') || '<div class="muted" style="text-align:center; padding-top:26px;">No milestones in this window</div>'}
        </div>
      </div>`).join('');

    const feed = allMs.map(m => {
      const daysLeft = daysBetween(TODAY, m.dateObj);
      return `
        <div onclick="selectEvent('${m.ev.id}')" class="radar-item row-between ${state.selectedId === m.ev.id ? 'selected' : ''}">
          <div class="row" style="min-width:0; flex-wrap:nowrap;">
            <span class="swatch" style="background:${m.color}; transform:rotate(45deg);"></span>
            <div style="min-width:0;">
              <div class="truncate"><strong>${esc(m.label)}</strong> <span class="muted">— ${esc(eventDisplayTitle(m.ev))}</span></div>
              <div class="mono muted" style="font-size:11px;">${m.date} · ${esc(m.laneLabel)}</div>
            </div>
          </div>
          <span class="tag-chip mono">${daysLeft >= 0 ? 'in ' + daysLeft + 'd' : Math.abs(daysLeft) + 'd ago'}</span>
        </div>`;
    }).join('');

    return `
      <div class="stack">
        <div class="card" style="overflow:hidden;">
          <div class="scroll-x">
            <div class="timeline-min">
              <div class="t-grid-roadmap t-head">
                <div class="t-left">Roadmap Lane</div>
                <div class="t-axis">
                  ${ticks.map(t => `<div class="t-tick mono ${t.isYear ? 'year' : ''}" style="left:${t.pct}%;">${t.label}</div>`).join('')}
                  ${showToday ? `<div class="today-line" style="left:${todayPct}%;"><span class="today-tag mono">Today</span></div>` : ''}
                </div>
              </div>
              ${tracks}
            </div>
          </div>
          <div class="legend-bar">↔ <strong>Drag any ◆ Milestone</strong> left or right to reschedule and save automatically.</div>
        </div>
        <div class="card card-pad stack">
          <strong>🧭 Chronological Milestone List (${allMs.length} in window)</strong>
          <div class="grid-2">${feed || '<div class="muted">No milestones in this window.</div>'}</div>
        </div>
      </div>`;
  }

  function buildCalendarHTML() {
    const year = state.calYear, month = state.calMonth;
    const firstDay = new Date(year, month, 1), lastDay = new Date(year, month + 1, 0);
    const events = filteredEvents();
    const cells = [];
    for (let i = 0; i < firstDay.getDay(); i++) cells.push(null);
    for (let d = 1; d <= lastDay.getDate(); d++) cells.push(new Date(year, month, d));
    while (cells.length % 7 !== 0) cells.push(null);

    const headers = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(d => `<div class="cal-day-head">${d}</div>`).join('');
    const body = cells.map(dateObj => {
      if (!dateObj) return '<div class="cal-cell empty"></div>';
      const iso = formatDate(dateObj), isToday = iso === formatDate(TODAY), items = [];
      events.forEach(ev => {
        const col = eventColor(ev), noticeStr = ev.noticeDays > 0 ? formatDate(addDays(parseDate(ev.end), -ev.noticeDays)) : '';
        const title = eventDisplayTitle(ev);
        if (ev.end === iso) items.push(`<div onclick="selectEvent('${ev.id}')" class="cal-chip clickable" style="background:${col}; color:#fff;" title="${esc(title)}">DUE: ${esc(title)}</div>`);
        else if (noticeStr === iso) items.push(`<div onclick="selectEvent('${ev.id}')" class="cal-chip clickable" style="background:var(--warning); color:#fff;" title="${esc(title)}">⚠ Notice: ${esc(title)}</div>`);
        (ev.milestones || []).forEach(m => {
          if (m.date === iso && m.date !== ev.end) items.push(`<div onclick="selectEvent('${ev.id}')" class="cal-chip clickable" style="background:${col}; color:#fff;" title="${esc(m.label)}">◆ ${esc(m.label)}</div>`);
        });
      });
      if (state.showHolidays) {
        CARDS.forEach(c => {
          if (iso >= c.date && iso <= c.end) items.push(`<div class="cal-chip card-chip" title="${esc(c.note)}">${esc(c.icon)} ${esc(c.title)}</div>`);
        });
      }
      const ongoing = events.filter(ev => iso >= ev.start && iso <= ev.end);
      return `
        <div class="cal-cell ${isToday ? 'today' : ''}">
          <div class="row-between">
            <span class="mono ${isToday ? 'badge-solid' : 'muted'}" style="${isToday ? 'background:var(--error); padding:1px 6px;' : ''}">${dateObj.getDate()}</span>
            <div class="row" style="gap:3px;">${ongoing.slice(0, 5).map(s => `<span class="dot" style="width:6px;height:6px;background:${eventColor(s)};opacity:0.75;"></span>`).join('')}</div>
          </div>
          ${items.join('')}
        </div>`;
    }).join('');

    return `
      <div class="card" style="overflow:hidden;">
        <div class="scroll-x"><div class="timeline-min"><div class="cal-grid">${headers}</div><div class="cal-grid">${body}</div></div></div>
        <div class="legend-bar"><span>Dots = ongoing spans</span><span>◆ = Milestone</span><span>⚠ = Notice opens</span><span>DUE = Hard deadline</span></div>
      </div>`;
  }

  function buildRadarHTML() {
    const events = filteredEvents().map(ev => ({ ev, status: getStatus(ev) })).filter(x => x.status.daysLeft >= -14).sort((a, b) => a.status.daysLeft - b.status.daysLeft);
    const buckets = [
      { title: 'Action / Prepare (≤ 90 Days)', items: events.filter(x => x.status.daysLeft <= 90), accent: 'var(--warning)' },
      { title: 'This Year (91–365 Days)', items: events.filter(x => x.status.daysLeft > 90 && x.status.daysLeft <= 365), accent: 'var(--chart-1)' },
      { title: 'Multi-Year Horizon (2–5+ Years)', items: events.filter(x => x.status.daysLeft > 365), accent: 'var(--chart-3)' }
    ];
    const cols = buckets.map(b => `
      <div class="card card-pad stack">
        <div class="row-between" style="padding-bottom:8px; border-bottom:1px solid var(--card-border);">
          <div class="row"><span class="dot" style="background:${b.accent};"></span><strong>${b.title}</strong></div>
          <span class="mono muted">${b.items.length}</span>
        </div>
        <div class="stack" style="max-height: 430px; overflow-y: auto;">
          ${b.items.map(({ ev, status }) => `
            <div onclick="selectEvent('${ev.id}')" class="radar-item ${state.selectedId === ev.id ? 'selected' : ''}">
              <div class="row-between" style="align-items:flex-start;">
                <strong>${esc(eventDisplayTitle(ev))}</strong>
                <span class="badge-solid mono" style="background:${status.color};">${status.daysLeft}d</span>
              </div>
              <div class="row muted" style="margin-top:6px; font-size:12px;">
                <span class="dot" style="background:${eventColor(ev)};"></span>
                <span>${esc(ev.groupId && getGroup(ev.groupId) ? getGroup(ev.groupId).name : CATEGORIES[ev.category].label)}</span>
                <span class="mono">Due ${ev.end}</span>
              </div>
            </div>`).join('') || '<div class="muted" style="text-align:center; padding:12px;">No items</div>'}
        </div>
      </div>`).join('');

    const holidayDeck = state.showHolidays ? `
      <div class="card card-pad stack">
        <strong>🎂 Upcoming Birthdays & Holiday Event Cards</strong>
        <div class="grid-4">
          ${CARDS.map(c => `
            <div class="panel-box row-between" style="align-items:flex-start;">
              <div class="row" style="align-items:flex-start; flex-wrap:nowrap;">
                <span style="font-size:16px;">${esc(c.icon)}</span>
                <div>
                  <strong>${esc(c.title)}</strong>
                  <div class="mono muted" style="font-size:11px;">${c.date}${c.end !== c.date ? ' → ' + c.end : ''}</div>
                  <div class="muted" style="font-size:11px; margin-top:2px;">${esc(c.note)}</div>
                </div>
              </div>
              <button type="button" onclick="deleteCard('${c.id}')" class="btn btn-sm btn-danger" title="Remove card">✕</button>
            </div>`).join('')}
        </div>
      </div>` : '';

    return `<div class="stack"><div class="grid-3">${cols}</div>${holidayDeck}</div>`;
  }

  function detectProjectId(ev) {
    for (const tag of (ev.paperless?.tags || [])) {
      if (tag.toLowerCase().startsWith('proj:')) {
        const val = tag.slice(5).trim();
        if (val) return val;
      }
    }
    const m = (ev.title || '').match(/\b(\d{3}(?:_[A-Za-z0-9]+)?)\b/);
    return m ? m[1] : null;
  }

  async function fetchObsidianTasks(projectId, force = false) {
    if (!projectId) return;
    if (!force && OBSIDIAN_CACHE.has(projectId)) return;
    OBSIDIAN_CACHE.set(projectId, { loading: true, tasks: [] });
    try {
      const resp = await apiRequest(`/api/obsidian/tasks?project_id=${encodeURIComponent(projectId)}`);
      OBSIDIAN_CACHE.set(projectId, { loading: false, ...resp });
    } catch (err) {
      OBSIDIAN_CACHE.set(projectId, { loading: false, vaultExists: false, tasks: [], error: err.message });
    }
    renderViewsOnly();
  }

  function buildObsidianSectionHTML(ev) {
    if (ev.category !== 'project') return '';
    const projectId = detectProjectId(ev);
    if (!projectId) return '';

    const cached = OBSIDIAN_CACHE.get(projectId);
    if (!cached) {
      setTimeout(() => fetchObsidianTasks(projectId, false), 0);
      return `<div class="panel-box muted">Loading unfinished tasks for <strong>${esc(projectId)}</strong> from Obsidian...</div>`;
    }

    const prioColors = { P0: 'var(--error)', P1: 'var(--warning)', P2: 'var(--chart-1)', P3: 'var(--muted)' };
    let bodyHTML = '';
    if (cached.loading) {
      bodyHTML = '<div class="muted">Scanning Obsidian notes (read-only)...</div>';
    } else if (cached.error) {
      bodyHTML = `<div style="color:var(--error);">Could not read Obsidian tasks: ${esc(cached.error)}</div>`;
    } else if (!cached.vaultExists) {
      bodyHTML = `<div class="muted">Obsidian vault folder not found (${esc(cached.vaultSource || 'not-found')}). Click <strong>⚙ Vault Path</strong> to point to your Obsidian folder.</div>`;
    } else if (!cached.tasks || !cached.tasks.length) {
      bodyHTML = `<div class="muted">No unfinished tasks found in <code>${esc(projectId)}   *.md</code> 🎉</div>`;
    } else {
      bodyHTML = cached.tasks.map(t => `
        <div class="row-between" style="padding: 6px 8px; border-radius: 6px; background: var(--card); border: 1px solid var(--card-border); align-items: flex-start;">
          <div class="row" style="align-items: flex-start; flex-wrap: nowrap; min-width: 0; gap: 8px;">
            <span class="badge-solid mono" style="background:${prioColors[t.priority] || 'var(--chart-1)'}; flex-shrink:0;">${esc(t.priority)}</span>
            <div style="min-width:0;">
              <div style="font-weight: 600;">${t.kind === 'bug' ? '🐞 ' : ''}${esc(t.title)}</div>
              <div class="mono muted" style="font-size: 11px; margin-top: 2px;">${esc(t.sourceFile)}#L${t.lineNumber}${t.createdDate ? ' · ' + esc(t.createdDate) : ''}</div>
            </div>
          </div>
          ${t.owner ? `<span class="tag-chip mono" style="flex-shrink:0;">${esc(t.owner)}</span>` : ''}
        </div>`).join('');
    }

    return `
      <div class="panel-box stack" style="gap: 8px;">
        <div class="row-between">
          <div>
            <strong>📌 Unfinished Prioritized Tasks from Obsidian (${esc(projectId)})</strong>
            <span class="mono muted" style="font-size:11px; margin-left:6px;">Read-only · ${esc(cached.vaultSource || '')}</span>
          </div>
          <div class="row" style="gap: 4px;">
            <button type="button" onclick="refreshObsidianTasks('${esc(projectId)}')" class="btn btn-sm">↻ Refresh</button>
            <button type="button" onclick="openSettingsModal()" class="btn btn-sm">⚙ Vault Path</button>
          </div>
        </div>
        <div class="stack" style="gap: 6px;">${bodyHTML}</div>
      </div>`;
  }

  function buildInspectorHTML(ev) {
    if (!ev) return '<div class="muted">Select an event to view details, checklist, and actions.</div>';
    const color = eventColor(ev), status = getStatus(ev);
    const grp = ev.groupId ? getGroup(ev.groupId) : null;
    const badgeLabel = grp ? `📋 ${grp.name}` : CATEGORIES[ev.category].label;
    const noticeDate = ev.noticeDays > 0 ? formatDate(addDays(parseDate(ev.end), -ev.noticeDays)) : 'None';

    return `
      <div class="stack">
        <div class="row-between" style="padding-bottom:10px; border-bottom:1px solid var(--card-border); align-items:flex-start;">
          <div>
            <div class="row">
              <span class="badge-solid" style="background:${color};">${esc(badgeLabel)}</span>
              <span class="badge-solid mono" style="background:${status.color};">${status.label} (${status.daysLeft}d)</span>
              <span class="tag-chip mono">Progress: ${ev.progress}%</span>
            </div>
            <h3 style="margin: 6px 0 0; font-size: 15px;">${esc(eventDisplayTitle(ev))}</h3>
          </div>
          <div class="row">
            <button type="button" onclick="openRenewModal('${ev.id}')" class="btn btn-sm btn-success">✓ Renew / Complete</button>
            <button type="button" onclick="openEditModal('${ev.id}')" class="btn btn-sm">✎ Edit</button>
            <a href="/api/export/ics?item_id=${encodeURIComponent(ev.id)}" class="btn btn-sm">📅 .ics</a>
            <button type="button" onclick="deleteItem('${ev.id}')" class="btn btn-sm btn-danger">🗑 Delete</button>
          </div>
        </div>

        <div class="grid-2">
          <div class="panel-box">
            <div class="muted">Duration / Term</div>
            <div class="mono" style="font-weight:600; margin-top:3px;">${ev.start} → ${ev.end}</div>
          </div>
          <div class="panel-box row-between">
            <div>
              <div class="muted">Notice Window (${ev.noticeDays}d)</div>
              <div class="mono" style="font-weight:600; margin-top:3px;">${ev.noticeDays > 0 ? 'Starts ' + noticeDate : 'None'}</div>
            </div>
            <div class="row" style="gap:4px;">
              <button type="button" onclick="nudgeNotice('${ev.id}', -7)" class="btn btn-sm">-7d</button>
              <button type="button" onclick="nudgeNotice('${ev.id}', 7)" class="btn btn-sm">+7d</button>
            </div>
          </div>
        </div>

        ${(ev.milestones && ev.milestones.length) ? `<div class="row"><span class="muted"><strong>Milestones:</strong></span>${ev.milestones.map(m => `<span class="tag-chip mono">◆ ${esc(m.label)} (${m.date})</span>`).join('')}</div>` : ''}

        <div class="panel-box muted">
          <strong style="color:var(--fg);">Recurrence:</strong> ${esc(ev.recurrence)}<br />
          <span>${esc(ev.notes || '—')}</span>
        </div>

        ${buildObsidianSectionHTML(ev)}

        <div class="stack" style="gap:6px;">
          <strong>Prep & Renewal Checklist</strong>
          ${(ev.checklist || []).map((item, idx) => `
            <label class="row" style="cursor:pointer; padding:4px 6px; border-radius:6px;">
              <input type="checkbox" ${item.done ? 'checked' : ''} onchange="toggleCheck('${ev.id}', ${idx})" />
              <span style="${item.done ? 'text-decoration:line-through; color:var(--muted);' : ''}">${esc(item.text)}</span>
            </label>`).join('') || '<div class="muted">No checklist items yet. Click Edit to add steps.</div>'}
        </div>

        <div class="panel-box stack" style="gap:6px;">
          <div class="row-between">
            <strong>📄 Paperless-ngx Sync Link (Phase 2 Ready)</strong>
            <span class="mono muted">${ev.paperless?.docId ? 'Doc #' + ev.paperless.docId : 'Not linked yet'}</span>
          </div>
          <div class="row-between muted">
            <span>Doc Type: <strong class="mono" style="color:var(--fg);">${esc(ev.paperless?.docType || '—')}</strong></span>
            ${ev.paperless?.url ? `<a href="${esc(ev.paperless.url)}" target="_blank" rel="noopener" class="btn btn-sm">Open PDF ↗</a>` : ''}
          </div>
          <div class="row">${(ev.paperless?.tags || []).map(t => `<span class="tag-chip mono">${esc(t)}</span>`).join('')}</div>
        </div>
      </div>`;
  }

  function renderHistoryPanel() {
    const el = document.getElementById('history-panel');
    if (!HISTORY.length) {
      el.classList.add('hidden');
      return;
    }
    el.classList.remove('hidden');
    el.innerHTML = `
      <div class="stack">
        <strong>📜 Recent Renewal History (${HISTORY.length})</strong>
        <div class="grid-2">
          ${HISTORY.slice(0, 6).map(h => `
            <div class="panel-box row-between">
              <div>
                <strong>${esc(h.itemTitle)}</strong>
                <div class="mono muted" style="font-size:11px;">Completed ${h.completedDate} · ${h.previousEndDate} → ${h.nextEndDate}</div>
                ${h.notes ? `<div class="muted" style="font-size:11px;">${esc(h.notes)}</div>` : ''}
              </div>
              ${h.paperlessDocId ? `<span class="tag-chip mono">Doc #${h.paperlessDocId}</span>` : ''}
            </div>`).join('')}
        </div>
      </div>`;
  }

  function renderViewsOnly() {
    const main = document.getElementById('main-view');
    const detail = document.getElementById('detail-panel');
    const selectedEv = EVENTS.find(e => e.id === state.selectedId) || filteredEvents()[0] || null;

    if (state.view === 'gantt') {
      main.innerHTML = buildGanttHTML(false);
      detail.classList.remove('hidden');
      detail.innerHTML = buildInspectorHTML(selectedEv);
    } else if (state.view === 'roadmap') {
      main.innerHTML = buildRoadmapHTML();
      detail.classList.remove('hidden');
      detail.innerHTML = buildInspectorHTML(selectedEv);
    } else if (state.view === 'calendar') {
      main.innerHTML = buildCalendarHTML();
      detail.classList.remove('hidden');
      detail.innerHTML = buildInspectorHTML(selectedEv);
    } else if (state.view === 'radar') {
      main.innerHTML = buildRadarHTML();
      detail.classList.remove('hidden');
      detail.innerHTML = buildInspectorHTML(selectedEv);
    } else {
      detail.classList.add('hidden');
      main.innerHTML = `<div class="split-grid"><div>${buildGanttHTML(true)}</div><aside class="card card-pad">${buildInspectorHTML(selectedEv)}</aside></div>`;
    }
    renderHistoryPanel();
  }

  function render() {
    renderControls();
    renderViewsOnly();
  }

  // --- Data Entry Modal ---
  function syncModalUI() {
    const isCard = formState.kind === 'card';
    document.getElementById('kind-schedule').classList.toggle('btn-active', !isCard);
    document.getElementById('kind-card').classList.toggle('btn-active', isCard);
    document.getElementById('card-fields').classList.toggle('hidden', !isCard);
    document.getElementById('schedule-fields').classList.toggle('hidden', isCard);

    document.getElementById('f-category-grid').innerHTML = Object.values(CATEGORIES).map(cat => {
      const on = formState.category === cat.id;
      return `<button type="button" onclick="setFormCategory('${cat.id}')" class="btn ${on ? 'btn-active' : ''}" style="justify-content:space-between;"><span class="row" style="gap:6px;"><span class="dot" style="background:${cat.colorVar};"></span>${esc(cat.label)}</span><span class="mono" style="opacity:0.8;">${cat.tag}</span></button>`;
    }).join('');

    const isSub = formState.category === 'submission';
    document.getElementById('f-subgroup-wrap').classList.toggle('hidden', !isSub);
    document.getElementById('f-subgroup').innerHTML = GROUPS.map(g => `<option value="${g.id}" ${formState.groupId === g.id ? 'selected' : ''}>${esc(g.name)} (${g.visible ? 'Shown' : 'Hidden'})</option>`).join('');

    const isPoint = formState.dateMode === 'point';
    document.getElementById('date-mode-span').classList.toggle('active', !isPoint);
    document.getElementById('date-mode-point').classList.toggle('active', isPoint);
    document.getElementById('start-date-wrap').classList.toggle('hidden', isPoint);

    const endVal = document.getElementById('f-end').value;
    const noticeDays = parseInt(document.getElementById('f-notice').value || '0', 10);
    document.getElementById('notice-preview').textContent = (endVal && noticeDays > 0)
      ? `⚠ Action Window opens: ${formatDate(addDays(parseDate(endVal), -noticeDays))}`
      : 'No advance notice window';

    document.getElementById('milestones-list').innerHTML = formState.milestones.map((m, idx) => `
      <div class="row">
        <input type="date" value="${esc(m.date)}" onchange="updateFormMilestone(${idx}, 'date', this.value)" class="input-ctrl mono" style="width:150px;" />
        <input type="text" value="${esc(m.label)}" placeholder="Milestone label" onchange="updateFormMilestone(${idx}, 'label', this.value)" class="input-ctrl" style="flex:1;" />
        <button type="button" onclick="removeFormMilestone(${idx})" class="btn btn-sm">✕</button>
      </div>`).join('') || '<div class="muted">Optional — click "+ Add Milestone".</div>';

    document.getElementById('checklist-list').innerHTML = formState.checklist.map((c, idx) => `
      <div class="row">
        <input type="text" value="${esc(c.text)}" placeholder="Checklist step..." onchange="updateFormCheck(${idx}, this.value)" class="input-ctrl" style="flex:1;" />
        <button type="button" onclick="removeFormCheck(${idx})" class="btn btn-sm">✕</button>
      </div>`).join('') || '<div class="muted">Optional — add reusable prep steps.</div>';

    const catObj = CATEGORIES[formState.category], startVal = isPoint ? endVal : (document.getElementById('f-start').value || endVal);
    const grp = isSub ? getGroup(formState.groupId) : null;
    const grpTag = grp ? `, ${grp.tagSlug}` : '';
    document.getElementById('plx-preview').textContent = `Tags: 233-sync, ${catObj.tag}${grpTag}, status:active  |  contract_start=${startVal || '—'} · contract_end=${endVal || '—'} · notice_days=${noticeDays}`;
  }

  function applyPreset(name) {
    document.getElementById('f-id').value = '';
    if (name === 'card') {
      formState.kind = 'card';
      document.getElementById('f-title').value = 'Family Birthday';
      document.getElementById('f-card-icon').value = '🎂';
      document.getElementById('f-card-start').value = '2027-07-10';
      document.getElementById('f-card-end').value = '2027-07-10';
      document.getElementById('f-card-note').value = 'Order gift 3 days ahead.';
      syncModalUI();
      return;
    }
    formState.kind = 'schedule';
    const presets = {
      submission: { title: 'Soil Survey Form (土壌調査票)', cat: 'submission', grp: GROUPS[0]?.id || 'grp-1', mode: 'span', start: '2027-09-01', end: '2027-10-15', notice: 14, rec: 'Annual (5Y Plan-Ahead)', docType: 'Annual Submission Doc', milestones: [], checklist: [], notes: 'Auto-plots across configured years inside the selected Annual Doc Group.' },
      contract: { title: 'Warehouse Rental Contract (2-Year)', cat: 'contract', grp: 'grp-1', mode: 'span', start: '2027-01-01', end: '2028-12-31', notice: 60, rec: 'Every 2 Years (Auto-roll)', docType: 'Rental Contract', milestones: [], checklist: [], notes: '2-year contract term with 60-day advance notice.' },
      license: { title: 'Vehicle Inspection (Shaken / 2-Year)', cat: 'official', grp: 'grp-1', mode: 'point', start: '2027-10-15', end: '2027-10-15', notice: 30, rec: 'Every 2 Years (Auto-roll)', docType: 'Driver License', milestones: [], checklist: [], notes: 'Inspection allowed 1 month before expiry.' },
      tax: { title: 'FY2027 Consumption Tax Filing', cat: 'official', grp: 'grp-1', mode: 'span', start: '2028-01-15', end: '2028-03-31', notice: 30, rec: 'Annual', docType: 'Tax Return', milestones: [], checklist: [], notes: 'Annual tax submission window.' },
      project: { title: 'Project 234 — Crop Rotation App v1', cat: 'project', grp: 'grp-1', mode: 'span', start: '2027-03-01', end: '2027-08-31', notice: 14, rec: 'Project Milestone', docType: 'Project Spec', milestones: [], checklist: [], notes: 'Sibling browser app for agricultural work logs.' }
    };
    const p = presets[name];
    formState.category = p.cat;
    formState.groupId = p.grp;
    formState.dateMode = p.mode;
    document.getElementById('f-title').value = p.title;
    document.getElementById('f-start').value = p.start;
    document.getElementById('f-end').value = p.end;
    document.getElementById('f-notice').value = p.notice;
    document.getElementById('f-recurrence').value = p.rec;
    document.getElementById('f-progress').value = 0;
    document.getElementById('f-progress-val').textContent = '0%';
    document.getElementById('f-notes').value = p.notes;
    document.getElementById('f-doc-type').value = p.docType;
    document.getElementById('f-doc-id').value = '';
    document.getElementById('f-doc-url').value = '';
    formState.milestones = p.milestones.map(m => ({ ...m }));
    formState.checklist = p.checklist.map(c => ({ ...c }));
    syncModalUI();
  }

  function openModal(ev = null) {
    document.getElementById('entry-modal').classList.remove('hidden');
    document.getElementById('entry-error').classList.add('hidden');
    document.getElementById('modal-title').textContent = ev ? 'Edit Schedule Item' : 'Add New Schedule Item';
    document.getElementById('f-id').value = ev ? ev.id : '';
    const deleteBtn = document.getElementById('modal-delete-btn');
    if (deleteBtn) deleteBtn.classList.toggle('hidden', !ev);
    const isSeriesEdit = !!(ev && ev.seriesKey);
    document.getElementById('f-series-scope-wrap').classList.toggle('hidden', !isSeriesEdit);
    document.getElementById('f-apply-series').checked = isSeriesEdit;
    formState.kind = 'schedule';
    if (ev) {
      formState.category = ev.category;
      formState.groupId = ev.groupId || GROUPS[0]?.id || 'grp-1';
      formState.dateMode = ev.start === ev.end ? 'point' : 'span';
      document.getElementById('f-title').value = isSeriesEdit ? (ev.seriesTitle || ev.title) : ev.title;
      document.getElementById('f-start').value = ev.start;
      document.getElementById('f-end').value = ev.end;
      document.getElementById('f-notice').value = ev.noticeDays || 0;
      document.getElementById('f-recurrence').value = ev.recurrence || 'Annual';
      document.getElementById('f-progress').value = ev.progress || 0;
      document.getElementById('f-progress-val').textContent = (ev.progress || 0) + '%';
      document.getElementById('f-notes').value = ev.notes || '';
      document.getElementById('f-doc-type').value = ev.paperless?.docType || 'Annual Submission Doc';
      document.getElementById('f-doc-id').value = ev.paperless?.docId || '';
      document.getElementById('f-doc-url').value = ev.paperless?.url || '';
      formState.milestones = (ev.milestones || []).map(m => ({ ...m }));
      formState.checklist = (ev.checklist || []).map(c => ({ ...c }));
    } else {
      applyPreset('submission');
    }
    syncModalUI();
  }

  // --- Global Handlers ---
  window.selectEvent = id => { state.selectedId = id; renderViewsOnly(); };
  window.selectAndEdit = id => { state.selectedId = id; renderViewsOnly(); window.openEditModal(id); };
  window.openAddDocForGroup = grpId => {
    openModal(null);
    applyPreset('submission');
    formState.groupId = grpId;
    document.getElementById('f-title').value = '';
    document.getElementById('f-start').value = '2027-03-01';
    document.getElementById('f-end').value = '2027-04-15';
    formState.milestones = [];
    formState.checklist = [];
    syncModalUI();
    document.getElementById('f-title').focus();
  };
  window.refreshObsidianTasks = projectId => { fetchObsidianTasks(projectId, true); showToast(`Refreshed ${projectId} tasks from Obsidian`); };
  function renderSettingsCardsList() {
    document.getElementById('s-cards-count').textContent = `${CARDS.length} saved`;
    document.getElementById('s-cards-list').innerHTML = CARDS.map(c => `
      <div class="row-between" style="padding: 5px 8px; border-radius: 6px; background: var(--card); border: 1px solid var(--card-border);">
        <div class="row" style="min-width: 0; gap: 6px; flex-wrap: nowrap;">
          <span>${esc(c.icon)}</span>
          <div style="min-width: 0;">
            <strong class="truncate" style="display:block;">${esc(c.title)}</strong>
            <span class="mono muted" style="font-size: 11px;">${c.date}${c.end !== c.date ? ' → ' + c.end : ''}${c.note ? ' · ' + esc(c.note) : ''}</span>
          </div>
        </div>
        <button type="button" onclick="deleteCard('${c.id}', true)" class="btn btn-sm btn-danger" title="Remove">✕</button>
      </div>`).join('') || '<div class="muted">No Holidays or Birthdays saved yet.</div>';
  }

  window.openSettingsModal = (scrollToHolidays = false) => {
    const maxYr = PLAN_YEARS[PLAN_YEARS.length - 1];
    document.getElementById('s-years-count').textContent = `${PLAN_YEARS.length} years (${PLAN_YEARS[0]}–${maxYr})`;
    document.getElementById('s-years-pills').innerHTML = PLAN_YEARS.map(y => `<span class="tag-chip mono">${y}</span>`).join('');
    document.getElementById('add-next-1-yr').textContent = `+ Add ${maxYr + 1}`;
    document.getElementById('add-next-5-yr').textContent = `+ Add ${maxYr + 1}–${maxYr + 5}`;
    document.getElementById('s-custom-year').value = '';

    const startSel = document.getElementById('s-display-start');
    const maxStartIdx = Math.max(0, PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE);
    startSel.innerHTML = PLAN_YEARS.slice(0, maxStartIdx + 1).map((yr, idx) => {
      const endYr = PLAN_YEARS[Math.min(PLAN_YEARS.length - 1, idx + MAIN_YEAR_WINDOW_SIZE - 1)];
      const selected = yr === DISPLAY_START_YEAR ? 'selected' : '';
      return `<option value="${yr}" ${selected}>${yr}–${endYr}</option>`;
    }).join('');

    renderSettingsCardsList();

    document.getElementById('s-vault-path').value = SETTINGS.obsidianVaultPath || '';
    const statusLabel = SETTINGS.vaultExists
      ? `<span class="badge-solid" style="background:var(--success);">✓ Connected</span> <span class="mono muted">(${esc(SETTINGS.vaultSource)})</span><div class="mono muted" style="font-size:11px; margin-top:4px; word-break:break-all;">${esc(SETTINGS.resolvedVaultPath)}</div>`
      : `<span class="badge-solid" style="background:var(--warning);">⚠ Vault Not Found</span> <span class="mono muted">(${esc(SETTINGS.vaultSource)})</span><div class="muted" style="font-size:11px; margin-top:4px;">Enter your Obsidian folder path below so Project Goal tasks work anywhere.</div>`;
    document.getElementById('settings-status-box').innerHTML = statusLabel;
    document.getElementById('settings-modal').classList.remove('hidden');
    if (scrollToHolidays) {
      document.getElementById('settings-holidays-section').scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };
  window.toggleCategory = id => {
    if (state.activeCategories.has(id)) {
      if (state.activeCategories.size > 1) state.activeCategories.delete(id);
    } else {
      state.activeCategories.add(id);
    }
    render();
  };
  window.toggleCheck = async (evId, idx) => {
    const ev = EVENTS.find(e => e.id === evId);
    if (!ev || !ev.checklist[idx]) return;
    ev.checklist[idx].done = !ev.checklist[idx].done;
    await persistItem(ev, 'Checklist updated');
  };
  window.nudgeNotice = async (evId, delta) => {
    const ev = EVENTS.find(e => e.id === evId);
    if (!ev) return;
    ev.noticeDays = clamp((ev.noticeDays || 0) + delta, 0, 365);
    await persistItem(ev, `Notice Window: ${ev.noticeDays}d`);
  };
  window.toggleGroupVisible = async grpId => {
    const g = getGroup(grpId);
    if (!g) return;
    g.visible = !g.visible;
    render();
    await persistGroup(g);
  };
  window.focusGroupInput = grpId => {
    const el = document.getElementById('grp-input-' + grpId);
    if (el) { el.focus(); el.select(); }
  };
  window.renameGroupLive = (grpId, val) => {
    const g = getGroup(grpId);
    if (g) { g.name = val; renderViewsOnly(); }
  };
  window.finalizeGroupName = async (grpId, val, num) => {
    const g = getGroup(grpId);
    if (!g) return;
    g.name = (val || '').trim() || ('Annual Group ' + num);
    render();
    await persistGroup(g);
  };
  window.toggleGroupYear = async (grpId, yr) => {
    const g = getGroup(grpId);
    if (!g) return;
    if (g.activeYears.includes(yr)) g.activeYears = g.activeYears.filter(y => y !== yr);
    else g.activeYears = [...g.activeYears, yr].sort((a, b) => a - b);
    render();
    await persistGroup(g, true);
  };
  window.setGroupYears = async (grpId, on) => {
    const g = getGroup(grpId);
    if (!g) return;
    g.activeYears = on ? [...PLAN_YEARS] : [];
    render();
    await persistGroup(g, true);
  };

  window.setFormCategory = id => { formState.category = id; syncModalUI(); };
  window.updateFormMilestone = (idx, key, val) => { formState.milestones[idx][key] = val; };
  window.removeFormMilestone = idx => { formState.milestones.splice(idx, 1); syncModalUI(); };
  window.updateFormCheck = (idx, val) => { formState.checklist[idx].text = val; };
  window.removeFormCheck = idx => { formState.checklist.splice(idx, 1); syncModalUI(); };
  window.openEditModal = id => { const ev = EVENTS.find(e => e.id === id); if (ev) openModal(ev); };

  window.deleteItem = async id => {
    const ev = EVENTS.find(e => e.id === id);
    if (!ev || !confirm(`Delete "${eventDisplayTitle(ev)}"?`)) return;
    try {
      await apiRequest(`/api/items/${encodeURIComponent(id)}`, 'DELETE');
      EVENTS = EVENTS.filter(e => e.id !== id);
      if (state.selectedId === id) state.selectedId = EVENTS[0]?.id || null;
      showToast('Deleted item');
      render();
    } catch (err) {
      showToast(`Delete failed: ${err.message}`);
    }
  };

  window.deleteCard = async (id, refreshSettings = false) => {
    try {
      await apiRequest(`/api/cards/${encodeURIComponent(id)}`, 'DELETE');
      CARDS = CARDS.filter(c => c.id !== id);
      showToast('Removed Holiday/Birthday card');
      if (refreshSettings) renderSettingsCardsList();
      render();
    } catch (err) {
      showToast(`Failed: ${err.message}`);
    }
  };

  window.openRenewModal = id => {
    const ev = EVENTS.find(e => e.id === id);
    if (!ev) return;
    document.getElementById('r-item-id').value = ev.id;
    document.getElementById('r-doc-id').value = '';
    document.getElementById('r-note').value = '';
    const isAutoRoll = !ev.annualYear && /monthly|annual|every \d+ years/i.test(ev.recurrence);
    document.getElementById('renew-summary').innerHTML = `
      <strong>${esc(eventDisplayTitle(ev))}</strong><br />
      <span class="muted">${isAutoRoll
        ? `This will log completion to History, reset the checklist, and automatically roll dates forward (${esc(ev.recurrence)}).`
        : 'This will log completion to History and mark this item 100% completed.'}</span>`;
    document.getElementById('renew-modal').classList.remove('hidden');
  };

  // --- Wire Static Controls ---
  document.querySelectorAll('.view-btn').forEach(b => b.onclick = () => { state.view = b.dataset.view; render(); });
  document.querySelectorAll('.range-btn').forEach(b => b.onclick = () => { state.range = b.dataset.range; render(); });
  document.querySelectorAll('.anchor-btn').forEach(b => b.onclick = () => { state.anchor = b.dataset.anchor; render(); });
  document.querySelectorAll('.submode-btn').forEach(b => b.onclick = () => { state.submissionStyle = b.dataset.submode; render(); });
  document.getElementById('toggle-holidays').onchange = e => { state.showHolidays = e.target.checked; render(); };

  document.getElementById('cal-prev').onclick = () => { state.calMonth--; if (state.calMonth < 0) { state.calMonth = 11; state.calYear--; } render(); };
  document.getElementById('cal-next').onclick = () => { state.calMonth++; if (state.calMonth > 11) { state.calMonth = 0; state.calYear++; } render(); };
  document.getElementById('cal-today').onclick = () => { state.calYear = TODAY.getFullYear(); state.calMonth = TODAY.getMonth(); render(); };
  document.getElementById('cal-jump-mar').onclick = () => { state.calYear = 2027; state.calMonth = 2; render(); };

  document.getElementById('open-add-modal').onclick = () => openModal(null);
  document.getElementById('close-modal').onclick = () => document.getElementById('entry-modal').classList.add('hidden');
  document.getElementById('cancel-modal').onclick = () => document.getElementById('entry-modal').classList.add('hidden');
  document.getElementById('modal-delete-btn').onclick = async () => {
    const editId = document.getElementById('f-id').value;
    if (!editId) return;
    const ev = EVENTS.find(x => x.id === editId);
    if (!ev) return;
    if (ev.seriesKey && document.getElementById('f-apply-series')?.checked) {
      const siblings = EVENTS.filter(x => x.seriesKey === ev.seriesKey);
      if (!confirm(`Delete all ${siblings.length} years of "${ev.seriesTitle || ev.title}"?`)) return;
      try {
        for (const s of siblings) {
          await apiRequest(`/api/items/${encodeURIComponent(s.id)}`, 'DELETE');
        }
        const delIds = new Set(siblings.map(s => s.id));
        EVENTS = EVENTS.filter(x => !delIds.has(x.id));
        if (delIds.has(state.selectedId)) state.selectedId = EVENTS[0]?.id || null;
        document.getElementById('entry-modal').classList.add('hidden');
        showToast(`Deleted annual series (${siblings.length} years)`);
        render();
      } catch (err) {
        showToast(`Delete failed: ${err.message}`);
      }
      return;
    }
    await window.deleteItem(editId);
    if (!EVENTS.some(x => x.id === editId)) {
      document.getElementById('entry-modal').classList.add('hidden');
    }
  };
  document.getElementById('kind-schedule').onclick = () => { formState.kind = 'schedule'; syncModalUI(); };
  document.getElementById('kind-card').onclick = () => { formState.kind = 'card'; syncModalUI(); };
  document.getElementById('date-mode-span').onclick = () => { formState.dateMode = 'span'; syncModalUI(); };
  document.getElementById('date-mode-point').onclick = () => { formState.dateMode = 'point'; syncModalUI(); };
  document.getElementById('f-subgroup').onchange = e => { formState.groupId = e.target.value; syncModalUI(); };
  document.querySelectorAll('.preset-btn').forEach(b => b.onclick = () => applyPreset(b.dataset.preset));
  document.querySelectorAll('.notice-chip').forEach(b => b.onclick = () => { document.getElementById('f-notice').value = b.dataset.notice; syncModalUI(); });
  ['f-start', 'f-end', 'f-notice', 'f-recurrence'].forEach(id => document.getElementById(id).addEventListener('input', syncModalUI));
  document.getElementById('f-progress').addEventListener('input', e => { document.getElementById('f-progress-val').textContent = e.target.value + '%'; });
  document.getElementById('add-milestone-row').onclick = () => { formState.milestones.push({ date: document.getElementById('f-end').value || '2027-06-01', label: '' }); syncModalUI(); };
  document.getElementById('add-check-row').onclick = () => { formState.checklist.push({ text: '', done: false }); syncModalUI(); };

  document.getElementById('entry-form').onsubmit = async e => {
    e.preventDefault();
    const errBox = document.getElementById('entry-error');
    errBox.classList.add('hidden');
    const title = document.getElementById('f-title').value.trim();
    if (!title) {
      errBox.textContent = 'Please enter a Title before saving.';
      errBox.classList.remove('hidden');
      return;
    }

    try {
      if (formState.kind === 'card') {
        const start = document.getElementById('f-card-start').value || formatDate(TODAY);
        const end = document.getElementById('f-card-end').value || start;
        const icon = document.getElementById('f-card-icon').value;
        const resp = await apiRequest('/api/cards', 'POST', {
          type: icon === '🎂' ? 'birthday' : 'holiday',
          title, date: start, end, icon,
          note: document.getElementById('f-card-note').value.trim()
        });
        CARDS.push(resp.card);
        state.showHolidays = true;
        document.getElementById('toggle-holidays').checked = true;
        showToast('Saved Holiday/Birthday card');
      } else {
        const endVal = document.getElementById('f-end').value;
        if (!endVal) {
          errBox.textContent = 'Please choose an End / Hard Deadline Date.';
          errBox.classList.remove('hidden');
          return;
        }
        const startVal = formState.dateMode === 'point' ? endVal : (document.getElementById('f-start').value || endVal);
        const editId = document.getElementById('f-id').value;
        const recVal = document.getElementById('f-recurrence').value;
        const catObj = CATEGORIES[formState.category];
        const chosenGroup = formState.category === 'submission' ? getGroup(formState.groupId) : null;
        const existing = editId ? EVENTS.find(x => x.id === editId) : null;
        const applyToSeries = !!(existing && existing.seriesKey && document.getElementById('f-apply-series').checked);
        const payload = {
          ...(existing || {}),
          title,
          category: formState.category,
          groupId: chosenGroup ? chosenGroup.id : null,
          start: startVal,
          end: endVal,
          noticeDays: parseInt(document.getElementById('f-notice').value || '0', 10),
          progress: parseInt(document.getElementById('f-progress').value || '0', 10),
          recurrence: recVal,
          milestones: formState.milestones.filter(m => m.date && m.label.trim()),
          checklist: formState.checklist.filter(c => c.text.trim()),
          notes: document.getElementById('f-notes').value.trim(),
          paperless: {
            docId: document.getElementById('f-doc-id').value ? parseInt(document.getElementById('f-doc-id').value, 10) : null,
            docType: document.getElementById('f-doc-type').value,
            url: document.getElementById('f-doc-url').value.trim(),
            tags: ['233-sync', catObj.tag, ...(chosenGroup ? [chosenGroup.tagSlug] : []), 'status:active']
          },
          applyToSeries,
          createAnnualSeries: !editId && !!chosenGroup && (recVal === 'Annual (5Y Plan-Ahead)' || recVal === 'Annual')
        };

        if (editId) {
          const resp = await apiRequest(`/api/items/${encodeURIComponent(editId)}`, 'PUT', payload);
          if (resp.items) {
            resp.items.forEach(updatedEv => {
              const i = EVENTS.findIndex(x => x.id === updatedEv.id);
              if (i >= 0) EVENTS[i] = updatedEv;
            });
            showToast(`Updated all ${resp.items.length} years in series`);
          } else {
            const idx = EVENTS.findIndex(x => x.id === editId);
            if (idx >= 0) EVENTS[idx] = resp.item;
            showToast('Updated schedule item');
          }
          state.selectedId = resp.item.id;
        } else {
          const resp = await apiRequest('/api/items', 'POST', payload);
          if (resp.items) {
            EVENTS.push(...resp.items);
            if (chosenGroup) chosenGroup.visible = true;
            state.selectedId = resp.items[1]?.id || resp.items[0]?.id;
            showToast(`Created multi-year series (${resp.items.length} years)`);
          } else {
            EVENTS.push(resp.item);
            state.selectedId = resp.item.id;
            showToast('Saved new item to SQLite');
          }
        }
        state.activeCategories.add(formState.category);
      }

      document.getElementById('entry-modal').classList.add('hidden');
      render();
    } catch (err) {
      errBox.textContent = `Could not save: ${err.message}`;
      errBox.classList.remove('hidden');
      showToast(`Error: ${err.message}`);
    }
  };

  document.getElementById('close-renew-modal').onclick = () => document.getElementById('renew-modal').classList.add('hidden');
  document.getElementById('cancel-renew').onclick = () => document.getElementById('renew-modal').classList.add('hidden');
  document.getElementById('renew-form').onsubmit = async e => {
    e.preventDefault();
    const id = document.getElementById('r-item-id').value;
    try {
      const resp = await apiRequest(`/api/items/${encodeURIComponent(id)}/renew`, 'POST', {
        paperlessDocId: document.getElementById('r-doc-id').value || null,
        note: document.getElementById('r-note').value.trim()
      });
      const idx = EVENTS.findIndex(x => x.id === id);
      if (idx >= 0) EVENTS[idx] = resp.item;
      HISTORY.unshift(resp.history);
      document.getElementById('renew-modal').classList.add('hidden');
      showToast(`Renewed! Next due: ${resp.item.end}`);
      render();
    } catch (err) {
      showToast(`Renewal failed: ${err.message}`);
    }
  };

  async function addPlanYearsFromSettings(payload) {
    try {
      const resp = await apiRequest('/api/settings/years', 'POST', payload);
      PLAN_YEARS = resp.planYears;
      GROUPS = resp.groups;
      EVENTS = resp.items;
      SETTINGS = resp.settings;
      DISPLAY_START_YEAR = SETTINGS.displayStartYear || PLAN_YEARS[0];
      const addedTxt = resp.addedYears.length ? resp.addedYears.join(', ') : 'none (already added)';
      showToast(`Added year(s): ${addedTxt} (${resp.createdItemsCount} annual docs extended)`);
      window.openSettingsModal();
      render();
    } catch (err) {
      showToast(`Could not add year: ${err.message}`);
    }
  }

  document.getElementById('yr-win-prev').onclick = () => { state.yearWindowOffset = Math.max(0, state.yearWindowOffset - 1); renderAnnualGroupsPanel(); };
  document.getElementById('yr-win-next').onclick = () => { state.yearWindowOffset = Math.min(Math.max(0, PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE), state.yearWindowOffset + 1); renderAnnualGroupsPanel(); };

  document.getElementById('add-next-1-yr').onclick = () => addPlanYearsFromSettings({ count: 1 });
  document.getElementById('add-next-5-yr').onclick = () => addPlanYearsFromSettings({ count: 5 });
  document.getElementById('add-custom-yr').onclick = () => {
    const val = parseInt(document.getElementById('s-custom-year').value, 10);
    if (!val || val < 2020 || val > 2100) {
      showToast('Enter a valid year between 2020 and 2100');
      return;
    }
    addPlanYearsFromSettings({ years: [val] });
  };

  document.getElementById('manage-holidays-btn').onclick = () => window.openSettingsModal(true);
  document.getElementById('s-add-card-btn').onclick = async () => {
    const title = document.getElementById('s-card-title').value.trim();
    const start = document.getElementById('s-card-start').value;
    if (!title || !start) {
      showToast('Enter a title and start date for the Holiday/Birthday');
      return;
    }
    const end = document.getElementById('s-card-end').value || start;
    const icon = document.getElementById('s-card-icon').value;
    try {
      const resp = await apiRequest('/api/cards', 'POST', {
        type: icon === '🎂' ? 'birthday' : 'holiday',
        title, date: start, end, icon,
        note: document.getElementById('s-card-note').value.trim()
      });
      CARDS.push(resp.card);
      CARDS.sort((a, b) => a.date.localeCompare(b.date));
      document.getElementById('s-card-title').value = '';
      document.getElementById('s-card-note').value = '';
      state.showHolidays = true;
      document.getElementById('toggle-holidays').checked = true;
      renderSettingsCardsList();
      render();
      showToast(`Added: ${resp.card.title}`);
    } catch (err) {
      showToast(`Error: ${err.message}`);
    }
  };

  // Backup JSON Import / Restore (auto-saves safety copy on server before replacing DB)
  const restoreInput = document.getElementById('restore-json-input');
  function triggerRestorePicker() {
    restoreInput.value = '';
    restoreInput.click();
  }
  document.getElementById('restore-json-btn').onclick = triggerRestorePicker;
  document.getElementById('settings-restore-btn').onclick = triggerRestorePicker;
  restoreInput.onchange = async e => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      if (!parsed || !Array.isArray(parsed.groups) || !Array.isArray(parsed.items)) {
        showToast('Invalid backup file: expected Project 233 JSON with groups and items.');
        return;
      }
      const cardCount = Array.isArray(parsed.cards) ? parsed.cards.length : 0;
      const ok = confirm(
        `Restore "${file.name}"?\n\n` +
        `• ${parsed.groups.length} Annual Doc Groups\n` +
        `• ${parsed.items.length} Schedule Items\n` +
        `• ${cardCount} Holiday/Birthday Cards\n\n` +
        `An automatic safety backup of your current data will be saved inside data/ first.`
      );
      if (!ok) return;

      const resp = await apiRequest('/api/backup/restore', 'POST', parsed);
      TODAY = parseDate(resp.today);
      PLAN_YEARS = resp.planYears || [2026, 2027, 2028, 2029, 2030];
      DISPLAY_START_YEAR = resp.displayStartYear || PLAN_YEARS[0];
      GROUPS = resp.groups || [];
      EVENTS = resp.items || [];
      CARDS = resp.cards || [];
      HISTORY = resp.history || [];
      SETTINGS = resp.settings || SETTINGS;
      OBSIDIAN_CACHE.clear();
      const startIdx = PLAN_YEARS.indexOf(DISPLAY_START_YEAR);
      state.yearWindowOffset = startIdx >= 0 ? Math.min(startIdx, Math.max(0, PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE)) : 0;
      state.selectedId = EVENTS[0]?.id || null;
      document.getElementById('settings-modal').classList.add('hidden');
      render();
      showToast(`Restored ${resp.summary.items} items! Safety copy saved: ${resp.summary.safetyBackupFile}`);
    } catch (err) {
      showToast(`Restore failed: ${err.message}`);
    }
  };

  document.getElementById('open-settings-modal').onclick = () => window.openSettingsModal(false);
  document.getElementById('close-settings-modal').onclick = () => document.getElementById('settings-modal').classList.add('hidden');
  document.getElementById('cancel-settings').onclick = () => document.getElementById('settings-modal').classList.add('hidden');
  document.getElementById('reset-vault-auto').onclick = async () => {
    document.getElementById('s-vault-path').value = '';
    try {
      SETTINGS = await apiRequest('/api/settings', 'PUT', { obsidianVaultPath: '' });
      OBSIDIAN_CACHE.clear();
      window.openSettingsModal();
      renderViewsOnly();
      showToast('Reset Obsidian vault path to Auto-Detect');
    } catch (err) {
      showToast(`Failed: ${err.message}`);
    }
  };
  document.getElementById('settings-form').onsubmit = async e => {
    e.preventDefault();
    try {
      const selectedStart = parseInt(document.getElementById('s-display-start').value, 10);
      SETTINGS = await apiRequest('/api/settings', 'PUT', {
        obsidianVaultPath: document.getElementById('s-vault-path').value.trim(),
        displayStartYear: selectedStart
      });
      DISPLAY_START_YEAR = SETTINGS.displayStartYear || PLAN_YEARS[0];
      const idx = PLAN_YEARS.indexOf(DISPLAY_START_YEAR);
      state.yearWindowOffset = idx >= 0 ? Math.min(idx, Math.max(0, PLAN_YEARS.length - MAIN_YEAR_WINDOW_SIZE)) : 0;
      OBSIDIAN_CACHE.clear();
      document.getElementById('settings-modal').classList.add('hidden');
      showToast('Settings saved');
      render();
    } catch (err) {
      showToast(`Save failed: ${err.message}`);
    }
  };

  // Safe localStorage helpers (never crash if Edge blocks storage on localhost/InPrivate!)
  function safeStorageGet(key) {
    try { return window.localStorage.getItem(key); } catch (_) { return null; }
  }
  function safeStorageSet(key, value) {
    try { window.localStorage.setItem(key, value); } catch (_) { /* ignore */ }
  }
  function safeStorageRemove(key) {
    try { window.localStorage.removeItem(key); } catch (_) { /* ignore */ }
  }

  // Theme Toggle (Defaults to Dark Mode; safe even when browser blocks localStorage)
  safeStorageRemove('p233_theme');
  const themeBtn = document.getElementById('theme-toggle');
  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    safeStorageSet('p233_theme_v2', theme);
    if (themeBtn) themeBtn.textContent = theme === 'dark' ? '☀ Light Mode' : '🌙 Dark Mode';
  }
  const savedTheme = safeStorageGet('p233_theme_v2') || 'dark';
  applyTheme(savedTheme);
  if (themeBtn) {
    themeBtn.onclick = () => {
      const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(next);
    };
  }

  // Boot: always load SQLite state from backend
  loadStateFromServer().catch(err => {
    document.getElementById('main-view').innerHTML = `<div class="card card-pad" style="color:var(--error);">Failed to load Project 233 backend: ${esc(err.message)}</div>`;
  });
})();
