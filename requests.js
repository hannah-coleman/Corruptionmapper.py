const t = v => document.createTextNode(v == null ? '' : String(v));
function el(tag, attrs = {}, kids = []) {
  const n = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v));
  kids.forEach(k => n.append(k));
  return n;
}
async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set('X-Signal-Ledger', '1');
  const r = await fetch(path, {...options, headers});
  const raw = await r.text();
  let d = {};
  if (raw) {
    try {
      d = JSON.parse(raw);
    } catch (e) {
      throw new Error(`Unexpected response from server (HTTP ${r.status}).`);
    }
  } else if (!r.ok) {
    throw new Error(`Server returned empty response (HTTP ${r.status}). If hosted online, wait a moment and retry.`);
  }
  if (!r.ok) throw new Error(d.error || `Request failed (HTTP ${r.status})`);
  return d;
}
const iso = d => d.toISOString().slice(0, 10);
function threeWorkingDays(from) {
  const d = new Date(from);
  let n = 0;
  while (n < 3) { d.setDate(d.getDate() + 1); if (d.getDay() % 6) n++; }
  return d;
}
function card(r, deadlines) {
  const text = r.request_text || r.description || '';
  const mail = 'mailto:?subject=' + encodeURIComponent('Public records request') + '&body=' + encodeURIComponent(text);
  const kids = [el('strong', {}, [t(`${r.agency} (${r.status})`)]), el('div', {}, [el('small', {}, [t(r.basis || '')])]), el('pre', {}, [t(text)])];
  const note = deadlines.find(d => d.id === r.id);
  if (r.sent_on) kids.push(el('div', {}, [t(`Sent ${r.sent_on}. ${note ? note.message + ' ' + (note.days_remaining != null ? `Days remaining: ${note.days_remaining}.` : '') : ''}`)]));
  if (r.status === 'draft') {
    const copy = el('button', {type: 'button'}, [t('Copy text')]);
    copy.addEventListener('click', async () => { await navigator.clipboard.writeText(text); copy.textContent = 'Copied'; });
    const sent = el('input', {type: 'date'}); sent.value = iso(new Date());
    const due = el('input', {type: 'date'}); due.value = iso(threeWorkingDays(new Date()));
    const mark = el('button', {type: 'button'}, [t('I sent it: track the deadline')]);
    const msg = el('span', {role: 'status'});
    mark.addEventListener('click', async () => {
      try {
        await api(`/api/requests/${r.id}/sent`, {method: 'POST', body: JSON.stringify({sent_on: sent.value, deadline: due.value}), headers: {'Content-Type': 'application/json'}});
        await draw();
      } catch (e) { msg.textContent = e.message; }
    });
    kids.push(copy, el('a', {href: mail, class: 'btn'}, [t('Open in my email app')]),
      el('div', {}, [el('label', {}, [t('Date sent '), sent]), t(' '), el('label', {}, [t('Response due (edit if the agency states otherwise) '), due]), mark, msg]));
  }
  return el('article', {}, kids);
}
const TEMPLATES = {
  minutes: 'All meeting agendas, agenda packets, approved and draft minutes, roll-call vote logs, and audio/video recordings for all regular and special meetings.',
  contracts: 'All solicitations, RFP/RFQ bid tabulations, scoring sheets, executed contracts, amendments, memoranda of understanding (MOUs), invoices, and check/ACH payment registers.',
  depository: 'All public depository agreements, competitive interest-rate quotes solicited from local banks, Certificate of Deposit (CD) signature cards, and Depository Board minutes.',
  conflicts: 'All written conflict-of-interest disclosures, recusal notices, ethics filings, and cost-sharing agreements with affiliated economic development corporations or chambers.',
  police: 'All written general orders, standard operating procedures (SOPs), equipment/grant purchase records, and command-roster effective-date records.'
};

let FOIA_LAWS = {};

async function initWizard() {
  const stateSel = document.getElementById('foia-state');
  const tplSel = document.getElementById('foia-template');
  const descEl = document.getElementById('foia-desc');
  const previewEl = document.getElementById('foia-law-preview');
  const form = document.getElementById('foia-wizard');
  if (!stateSel || !form) return;

  try {
    const portals = await api('/api/us-portals');
    FOIA_LAWS = portals.foia_laws || {};
    stateSel.replaceChildren(
      el('option', {value: 'FEDERAL'}, [t('Federal — U.S. Federal Agencies (5 U.S.C. § 552)')]),
      ...(portals.states || []).map(s => el('option', {value: s.code}, [t(`${s.code} — ${s.name}`)]))
    );
    stateSel.value = 'AR';
  } catch (e) { /* keep fallback */ }

  const updatePreview = () => {
    const info = FOIA_LAWS[stateSel.value];
    if (previewEl) {
      previewEl.textContent = info ? `Applicable statute: ${info.law} — ${info.note}` : '';
    }
  };
  stateSel.addEventListener('change', updatePreview);
  updatePreview();

  if (tplSel && descEl) {
    tplSel.addEventListener('change', () => {
      if (TEMPLATES[tplSel.value]) descEl.value = TEMPLATES[tplSel.value];
    });
  }

  form.addEventListener('submit', async ev => {
    ev.preventDefault();
    const msg = document.getElementById('foia-wizard-msg');
    const fd = new FormData(form);
    const st = String(fd.get('state') || 'FEDERAL');
    const info = FOIA_LAWS[st] || {law: 'Applicable Public Records / FOIA Law'};
    const range = String(fd.get('date_range') || '').trim();
    const rawDesc = String(fd.get('description') || '').trim();
    const fullText = `Under ${info.law}, I request electronic copies of the following public records${range ? ` for the period ${range}` : ''}: ${rawDesc} Please provide records electronically where available; if any portion is withheld, please cite the specific statutory exemption and release all segregable non-exempt portions.`;
    try {
      await api('/api/request-queue', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          agency: String(fd.get('agency') || '').trim(),
          jurisdiction: st,
          date_range: range,
          status: 'draft',
          description: fullText
        })
      });
      form.reset();
      updatePreview();
      if (msg) msg.textContent = 'Draft queued below!';
      await draw();
    } catch (e) {
      if (msg) msg.textContent = e.message;
    }
  });
}

async function draw() {
  const [list, deadlines] = await Promise.all([api('/api/request-queue'), api('/api/request-deadlines')]);
  document.getElementById('list').replaceChildren(...(list.length ? list.map(r => card(r, deadlines)) : [t('No requests yet.')]));
}
initWizard();
draw().catch(e => { document.getElementById('list').textContent = e.message; });
