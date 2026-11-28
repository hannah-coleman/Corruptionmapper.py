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
const safeUrl = raw => { try { const u = new URL(raw); return /^https?:$/.test(u.protocol) ? u.href : ''; } catch (e) { return ''; } };
const money = n => (n == null || n === '' || Number.isNaN(Number(n))) ? '' : '$' + Number(n).toLocaleString(undefined, {maximumFractionDigits: 0});
const KIND_LABEL = {person: 'Person', nonprofit: 'Nonprofit', church: 'Church', bank: 'Bank', business: 'Business', agency: 'Agency', property: 'Property'};
const ROLE_LABEL = {
  'officer-director': 'Officer / director', 'paid-contractor': 'Paid contractor', 'insider-transaction': 'Insider transaction',
  'insider-loan': 'Insider loan', 'insider-grant': 'Grant to related person', 'related-organization': 'Related organization',
  'care-of': "'In care of' on IRS registry", 'authorized-signer': 'Authorized signer', council: 'Council member',
  'public-office': 'Public office', 'owner-of-record': 'Owner of record', 'registered-agent': 'Registered agent',
  officer: 'Officer', lender: 'Lender', 'subsidiary-of': 'Subsidiary of'
};
const label = k => ROLE_LABEL[k] || k;
const STARTERS = ['chamber of commerce', 'housing', 'church', 'bank', 'foundation', 'american legion'];

let state = {kinds: '', local: false, q: '', selected: null, limit: 40, offset: 0, accumulated: []};

function link(href, text) {
  const safe = safeUrl(href);
  return safe ? el('a', {href: safe, target: '_blank', rel: 'noopener noreferrer'}, [t(text)]) : t(text);
}

function entityButton(id, name, extra) {
  const b = el('button', {type: 'button', class: 'entity-link'}, [t(name)]);
  b.addEventListener('click', () => showEntity(id));
  return extra ? el('span', {}, [b, t(extra)]) : b;
}

function section(title, count, ...kids) {
  return el('section', {class: 'detail-section'}, [el('h3', {}, [t(count == null ? title : `${title} (${count})`)]), ...kids]);
}

function table(headers, rows) {
  return el('div', {class: 'meta-table-wrap'}, [el('table', {class: 'ledger-table'}, [
    el('thead', {}, [el('tr', {}, headers.map(h => el('th', {}, [t(h)])))]),
    el('tbody', {}, rows.map(cells => el('tr', {}, cells.map(c => el('td', {}, [c instanceof Node ? c : t(c)])))))
  ])]);
}

function renderResults(data, append = false) {
  const box = document.getElementById('results');
  const total = data.total ?? data.results.length;
  state.accumulated = append ? [...state.accumulated, ...data.results] : [...data.results];
  document.getElementById('results-title').textContent = total ? `Results (${state.accumulated.length} of ${total})` : 'Results';
  if (!state.accumulated.length) {
    box.replaceChildren(el('p', {class: 'muted'}, [t('Nothing in the ledger matches. Try fewer words, a different spelling, or turn off the filters. Names that are not here yet can be looked up with the lawful search links on any record, then saved with “Add your own record” on the Command Center.')]));
    return;
  }
  const rows = state.accumulated.map(r => {
    const row = el('button', {type: 'button', class: 'result-row' + (state.selected === r.id ? ' selected' : '')}, [
      el('strong', {}, [t(r.name)]),
      el('span', {class: 'tag'}, [t(KIND_LABEL[r.kind] || r.kind)]),
      ...(r.scope ? [el('span', {class: 'pill-ok'}, [t('Local')])] : []),
      el('small', {}, [t([r.city, r.ein ? `EIN ${r.ein}` : '', `${r.roles} connections`, `${r.mentions} documents`, r.flags ? `${r.flags} open lead(s)` : ''].filter(Boolean).join(' · '))])
    ]);
    row.addEventListener('click', () => showEntity(r.id));
    return row;
  });
  if (data.has_more) {
    const moreBtn = el('button', {type: 'button', class: 'secondary', style: 'margin-top:8px;width:100%;'}, [
      t(`Load more results (${state.accumulated.length} of ${total} shown)`)
    ]);
    moreBtn.addEventListener('click', () => {
      state.offset += state.limit;
      runSearch(false, true);
    });
    rows.push(moreBtn);
  }
  box.replaceChildren(...rows);
}

async function runSearch(push = true, append = false) {
  if (!append) state.offset = 0;
  const params = new URLSearchParams({q: state.q, limit: String(state.limit), offset: String(state.offset)});
  if (state.kinds) params.set('kinds', state.kinds);
  if (state.local) params.set('local', '1');
  try {
    renderResults(await api('/api/ledger/search?' + params), append);
  } catch (e) {
    document.getElementById('results').replaceChildren(el('p', {class: 'pill-flag'}, [t(e.message)]));
  }
  if (push) {
    const url = new URL(location.href);
    url.searchParams.set('q', state.q);
    url.searchParams.delete('id');
    history.replaceState(null, '', url);
  }
}

async function showEntity(id) {
  state.selected = id;
  const pane = document.getElementById('detail');
  pane.replaceChildren(t('Loading…'));
  let d, bdData;
  try {
    [d, bdData] = await Promise.all([
      api('/api/ledger/entity?id=' + id),
      api('/api/assistant?kind=entity&id=' + id).catch(() => null)
    ]);
  } catch (e) {
    pane.replaceChildren(el('p', {class: 'pill-flag'}, [t(e.message)]));
    return;
  }
  const e = d.entity;
  const url = new URL(location.href);
  url.searchParams.set('id', id);
  history.replaceState(null, '', url);
  document.querySelectorAll('.result-row').forEach(r => r.classList.remove('selected'));

  const facts = [e.ein ? `EIN ${e.ein}` : '', [e.address, e.city, e.state, e.zip].filter(Boolean).join(', ')].filter(Boolean);
  const attrs = e.attrs || {};
  if (attrs.ntee) facts.push(`NTEE ${attrs.ntee}`);
  if (attrs.revenue) facts.push(`Reported revenue ${money(attrs.revenue)}`);
  if (attrs.assets) facts.push(`Assets ${money(attrs.assets)}`);
  const lin = d.provenance_lineage || {};
  const aliasNames = [...new Set((d.aliases || []).map(a => a.alias_raw).filter(Boolean))];
  const linLabel = lin.primary_tier
    ? `Lineage: ${lin.primary_tier} (${Math.round((lin.confidence || 0.85) * 100)}% confidence · key ${lin.canonical_key || e.key || ''})`
    : '';
  const parts = [
    el('div', {class: 'detail-head'}, [
      el('span', {class: 'tag'}, [t(KIND_LABEL[e.kind] || e.kind)]),
      ...(e.scope ? [t(' '), el('span', {class: 'pill-ok'}, [t('Local area')])] : []),
      ...(linLabel ? [t(' '), el('span', {class: lin.is_deterministic ? 'pill-ok' : 'tag'}, [t(linLabel)])] : []),
      el('h2', {}, [t(e.name)]),
      el('p', {class: 'muted'}, [t(facts.join(' · '))]),
      ...(aliasNames.length > 1 ? [el('p', {class: 'muted'}, [t(`Resolved aliases: ${aliasNames.join(' · ')}`)])] : [])
    ]),
  ];
  if (bdData && bdData.breakdown && window.renderSignalBreakdownCard) {
    parts.push(window.renderSignalBreakdownCard(bdData.breakdown));
  }
  if (d.identity_note) parts.push(el('p', {class: 'identity-note'}, [t(d.identity_note)]));
  if (attrs.group_exemption_note) parts.push(el('p', {class: 'identity-note'}, [t(attrs.group_exemption_note)]));
  if (d.flags.length) {
    parts.push(section('Open leads that name this record', d.flags.length, ...d.flags.map(f => el('article', {}, [
      el('span', {class: 'pill-flag'}, [t(f.kind)]), t(' ' + f.message),
      el('div', {}, [t('Next step: ' + (f.next_action || ''))]), ...(f.source_url ? [el('small', {}, [link(f.source_url, 'Source record')])] : [])]))));
  }
  if (e.grp === 'person') {
    const people = d.buddies.filter(b => b.shared.some(s => s.org_kind !== 'agency'));
    const bodies = d.buddies.filter(b => b.shared.every(s => s.org_kind === 'agency'));
    parts.push(section('Recorded alongside (shared organizations)', people.length, people.length ? table(['Person', 'Shared organization(s)'],
      people.map(b => [entityButton(b.id, b.name), el('span', {}, b.shared.filter(s => s.org_kind !== 'agency').flatMap((s, i) => [...(i ? [t('; ')] : []), entityButton(s.org_id, s.org, s.their_roles ? ` (${s.their_roles.split(',').map(label).join(', ')})` : '')]))])) :
      el('p', {class: 'muted'}, [t('No other person is recorded at the same organization in the records loaded so far.')])));
    if (bodies.length) parts.push(section('Serve on the same public body', bodies.length, el('p', {}, bodies.slice(0, 40).map((b, i) => entityButton(b.id, b.name, i < Math.min(bodies.length, 40) - 1 ? ' · ' : '')))));
    parts.push(section('Organizations this name is recorded with', d.affiliations.length, d.affiliations.length ? table(['Organization', 'Role on record', 'Year', 'Pay / amount', 'Source'],
      d.affiliations.map(a => [entityButton(a.other_id, a.other_name), `${label(a.kind)}${a.title ? ': ' + a.title : ''}`, a.year || '', money(a.comp ?? a.amount), link(a.source_url, a.source || 'source')])) :
      el('p', {class: 'muted'}, [t('No organization role is recorded for this name yet.')])));
  } else {
    parts.push(section('People and organizations on record here', d.members.length, d.members.length ? table(['Name', 'Role on record', 'Year', 'Pay / amount', 'Source'],
      d.members.map(m => [entityButton(m.other_id, m.other_name), `${label(m.kind)}${m.title ? ': ' + m.title : ''}${m.detail && m.kind !== 'officer-director' ? ' (' + m.detail + ')' : ''}`, m.year || '', money(m.comp ?? m.amount), link(m.source_url, m.source || 'source')])) :
      el('p', {class: 'muted'}, [t('No officers, directors or other people are on record for this one yet. See the note below for where that information can lawfully be found.')])));
    if (d.affiliations.length) parts.push(section('Related to', d.affiliations.length, table(['Organization', 'Relationship'], d.affiliations.map(a => [entityButton(a.other_id, a.other_name), `${label(a.kind)}${a.title ? ': ' + a.title : ''}`]))));
    if (d.related_organizations.length) parts.push(section('Other organizations that share a person with this one', d.related_organizations.length,
      table(['Organization', 'Shared people'], d.related_organizations.map(o => [entityButton(o.id, o.name), (o.people || '').split(',').slice(0, 6).join(', ')]))));
  }
  if (d.shared_addresses.length) {
    parts.push(section('Shares an address with', d.shared_addresses.reduce((n, s) => n + s.count, 0), ...d.shared_addresses.map(s => el('div', {class: 'address-block'}, [
      el('strong', {}, [t(s.address)]), t(s.generic ? ` — shared by ${s.count} records (a commonly used address, so this is weak evidence)` : ''),
      ...(s.generic ? [] : [el('p', {}, s.entities.map((o, i) => entityButton(o.id, o.name, i < s.entities.length - 1 ? ' · ' : '')))])]))));
  }
  parts.push(section('Appears in preserved documents', d.mentions.length, d.mentions.length ? el('div', {}, d.mentions.map(m => el('blockquote', {}, [
    t(m.excerpt), el('br'), el('small', {}, [link(m.url, m.title || m.url), t(m.captured_at ? ` · captured ${m.captured_at.slice(0, 10)}` : '')])]))) :
    el('p', {class: 'muted'}, [t('Not named in any preserved page or PDF yet.')])));
  parts.push(el('p', {class: 'coverage-note'}, [el('strong', {}, [t('What is not here: ')]), t(d.coverage_note)]));
  const tiers = {};
  d.lookups.forEach(l => (tiers[l.tier] = tiers[l.tier] || []).push(l));
  parts.push(el('details', {}, [el('summary', {}, [el('strong', {}, [t('Look this name up in the official sources')])]),
    el('p', {class: 'muted'}, [t('Search each source by hand, then save the page or PDF with “Add your own record” on the Command Center so it is dated and hashed.')]),
    el('div', {class: 'tier-links-grid'}, Object.entries(tiers).flatMap(([tier, items]) => items.map(l => el('div', {class: 'tier-link-card'}, [
      el('span', {class: 'tag'}, [t(tier)]), t(' '), link(l.url, l.source), el('div', {}, [t(l.hint)])])))) ]));
  if (e.sources.length) parts.push(el('p', {class: 'muted'}, [t('Sources: ' + e.sources.slice(0, 6).join(' · '))]));
  pane.replaceChildren(...parts);
  pane.scrollIntoView({behavior: 'smooth', block: 'start'});
}

function renderCoverage(s) {
  const c = s.coverage;
  const list = obj => Object.entries(obj).map(([k, v]) => `${v.toLocaleString()} ${k}`).join(', ');
  document.getElementById('coverage-body').replaceChildren(
    el('ul', {}, [
      el('li', {}, [t(`Loaded: ${c.registry_orgs.toLocaleString()} IRS-registered Arkansas organizations (${c.local_orgs} in the local area, ${c.local_churches} of them churches) and ${c.banks_in_county} banks with Greene County branches.`)]),
      el('li', {}, [t(`Form 990 filings read: ${c.form_990_filings_read}. Local organizations with officer/director names on record: ${c.local_orgs_with_officer_data} of ${c.local_orgs}.`)]),
      el('li', {}, [t(`Records in the ledger: ${list(s.entities_by_kind)}.`)]),
      el('li', {}, [t(`Documents: ${list(s.documents_by_class)} (only “evidence” is searched by default).`)]),
      el('li', {}, [t(`Addresses used by more than one record: ${s.shared_addresses}.`)]),
    ]),
    el('p', {}, [el('strong', {}, [t('Still done by hand (these sources block automated tools, and we do not get around that):')])]),
    el('ul', {}, s.still_manual.map(x => el('li', {}, [t(x)]))),
    el('p', {class: 'muted'}, [t(`Built ${s.built_at.slice(0, 16).replace('T', ' ')} UTC.`)])
  );
}

function setup() {
  const form = document.getElementById('search-form');
  form.addEventListener('submit', ev => { ev.preventDefault(); state.q = document.getElementById('q').value.trim(); if (state.q) runSearch(); });
  document.querySelectorAll('#kind-filters .filter-chip').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('#kind-filters .filter-chip').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    state.kinds = b.dataset.kinds;
    if (state.q) runSearch();
  }));
  document.getElementById('local-only').addEventListener('change', ev => { state.local = ev.target.checked; if (state.q) runSearch(); });
  document.getElementById('rebuild').addEventListener('click', async () => {
    const msg = document.getElementById('rebuildmsg');
    msg.textContent = 'Rebuilding…';
    try {
      const r = await api('/api/ledger/rebuild', {method: 'POST', body: '{}', headers: {'Content-Type': 'application/json'}});
      msg.textContent = `Rebuilt: ${r.entities.toLocaleString()} records, ${r.roles.toLocaleString()} connections.`;
      renderCoverage(await api('/api/ledger/stats'));
    } catch (e) { msg.textContent = e.message; }
  });
  const starters = document.getElementById('results');
  starters.append(el('p', {}, STARTERS.map(s => {
    const b = el('button', {type: 'button', class: 'filter-chip'}, [t(s)]);
    b.addEventListener('click', () => { document.getElementById('q').value = s; state.q = s; runSearch(); });
    return b;
  })));
  api('/api/ledger/stats').then(renderCoverage).catch(e => { document.getElementById('coverage-body').textContent = e.message; });
  const params = new URLSearchParams(location.search);
  if (params.get('q')) { document.getElementById('q').value = state.q = params.get('q'); runSearch(false); }
  if (params.get('id')) showEntity(Number(params.get('id')));
}
setup();
