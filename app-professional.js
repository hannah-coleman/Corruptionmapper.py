// Signal Ledger: Professional Evidence Management System
// Sophisticated relationship mapping with exculpatory evidence tracking

// The server rejects state-changing requests without this header, which cross-site pages cannot send.
const nativeFetch = window.fetch.bind(window);
window.fetch = async (resource, options = {}) => {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});
  if (method !== 'GET' && method !== 'HEAD') headers.set('X-Signal-Ledger', '1');
  const response = await nativeFetch(resource, (method === 'GET' || method === 'HEAD') ? options : { ...options, headers });
  response.json = async () => {
    const raw = await response.clone().text();
    if (!raw) {
      if (!response.ok) throw new Error(`Server returned empty response (HTTP ${response.status}).`);
      return {};
    }
    try {
      return JSON.parse(raw);
    } catch (e) {
      throw new Error(`Unexpected response from server (HTTP ${response.status}).`);
    }
  };
  return response;
};

let nodes = [];
let edges = [];
const graph = document.querySelector('#graph');
const detail = document.querySelector('#detail-content');
let lookup = Object.fromEntries(nodes.map(node => [node.id, node]));
let selected = null;
let liveEvidenceData = [];
let liveDiscrepancies = [];
let liveClaims = [];

function renderGraph() { 
  graph.innerHTML = ''; 
  if (!nodes.length) {
    const empty=document.createElementNS('http://www.w3.org/2000/svg','text');empty.setAttribute('x',380);empty.setAttribute('y',235);empty.setAttribute('text-anchor','middle');empty.setAttribute('class','node-label');empty.textContent='No entities yet. Add sourced entities from reviewed evidence.';graph.appendChild(empty);
    return;
  }
  edges.forEach(([from,to,status]) => { 
    const a=lookup[from], b=lookup[to]; 
    const line=document.createElementNS('http://www.w3.org/2000/svg','line'); 
    line.setAttribute('x1',a.x);line.setAttribute('y1',a.y);line.setAttribute('x2',b.x);line.setAttribute('y2',b.y);line.setAttribute('class',`edge ${status==='lead'?'lead':''}`);graph.appendChild(line); 
  }); 
  nodes.forEach(node => { 
    const group=document.createElementNS('http://www.w3.org/2000/svg','g');group.setAttribute('class',`node ${node.status==='lead'?'lead':''} ${node.id===selected?'selected':''}`);group.dataset.id=node.id; 
    const circle=document.createElementNS('http://www.w3.org/2000/svg','circle');circle.setAttribute('cx',node.x);circle.setAttribute('cy',node.y);circle.setAttribute('r',node.id===selected?27:23); 
    const text=document.createElementNS('http://www.w3.org/2000/svg','text');text.setAttribute('x',node.x);text.setAttribute('y',node.y+43);text.setAttribute('text-anchor','middle');text.setAttribute('class','node-label');text.textContent=node.label;group.append(circle,text);group.addEventListener('click',()=>{selected=node.id;renderGraph();renderDetail(node);});graph.appendChild(group); 
  }); 
}

function renderDetail(node) { 
  if (!node) { detail.innerHTML='<div class="detail-body"><h3>Nothing selected</h3><p>The relationship graph is empty until sourced entities are added.</p></div>'; return; }
  const isLead = node.status === 'lead';
  const statusBadge = isLead ? 'UNVERIFIED LEAD' : 'SOURCED RECORD';
  const statusMeta = isLead
    ? (node.sources.length ? `unverified lead (${node.sources.length} portal/context ref; needs direct filing check)` : 'unverified lead (0 linked records — add evidence or run request)')
    : `sourced (${node.sources.length} linked source${node.sources.length === 1 ? '' : 's'})`;
  const trailHtml = node.sources.length
    ? node.sources.map(source => {
        const title = escapeHtml(source[0] || 'Public record');
        const rawUrl = String(source[1] || '');
        const extHref = safeHref(rawUrl);
        const localHref = rawUrl ? `/api/evidence-file?url=${encodeURIComponent(rawUrl)}` : '';
        const meta = escapeHtml(source[2] || '');
        return `<div class="evidence-item">
          <strong>${title}</strong>
          ${extHref !== '#' ? `<a href="${extHref}" target="_blank" rel="noopener noreferrer" title="Live source URL">${escapeHtml(rawUrl)}</a>` : `<span>${escapeHtml(rawUrl)}</span>`}
          ${localHref ? `<small><a href="${localHref}" target="_blank" rel="noopener noreferrer">Open preserved copy</a> · ${meta}</small>` : `<small>${meta}</small>`}
        </div>`;
      }).join('')
    : '<p class="muted" style="font-size:12px;color:#65706b;">No preserved record is directly linked to this node yet. Use "+ Add evidence" below or check the Source Catalog.</p>';
  detail.innerHTML=`<div class="detail-top"><span class="detail-type">${statusBadge} · ${escapeHtml(node.type.toUpperCase())}</span><h2 class="detail-title">${escapeHtml(node.label)}</h2><span class="detail-meta">Status: ${escapeHtml(statusMeta)}</span></div><div class="detail-body"><h3>Working description</h3><p>${escapeHtml(node.summary)}</p><div>${node.tags.map(tag=>`<span class="tag">${escapeHtml(tag)}</span>`).join('')}</div><h3 style="margin-top:23px">Evidence trail · ${node.sources.length}</h3>${trailHtml}<button class="primary-button" data-action="add-evidence" style="width:100%;margin-top:12px">＋ Add evidence</button></div>`; 
}

renderGraph();renderDetail(lookup[selected]);

function renderGraphCounts() {
  const nodeCount = document.querySelector('#node-count');
  const edgeCount = document.querySelector('#edge-count');
  if (nodeCount) nodeCount.textContent = nodes.length;
  if (edgeCount) edgeCount.textContent = edges.length;
}

// Initialize modals and forms
function initModals() {
  const modal = document.getElementById('evidence-modal');
  const closeBtn = document.querySelector('.modal-close');
  
  if (!modal) return;
  
  closeBtn?.addEventListener('click', () => { modal.hidden = true; });
  window.addEventListener('click', (e) => { if (e.target === modal) modal.hidden = true; });
}

// Open evidence intake modal
function openEvidenceModal() {
  const modal = document.getElementById('evidence-modal');
  if (modal) modal.hidden = false;
}

// Submit evidence form
async function submitEvidenceForm(event) {
  event.preventDefault();
  const form = event.target;
  const formData = new FormData(form);
  const record = {
    title: formData.get('title') || 'Untitled evidence',
    url: formData.get('url') || '',
    summary: formData.get('summary') || '',
    kind: formData.get('kind') || 'primary-source',
    protection: formData.get('protection') || 'public',
    lane: formData.get('lane') || 'public-record',
    citation_page: formData.get('citation_page') || '',
    citation_section: formData.get('citation_section') || '',
    citation_excerpt: formData.get('citation_excerpt') || '',
    location_label: formData.get('location_label') || '',
    latitude: formData.get('latitude') || '',
    longitude: formData.get('longitude') || '',
    geographic_source_url: formData.get('geographic_source_url') || '',
    imagery_captured_at: formData.get('imagery_captured_at') || ''
  };
  
  try {
    const response = await fetch('/api/evidence', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(record)
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Evidence save failed');
    
    form.reset();
    document.getElementById('evidence-modal').hidden = true;
    alert(`Evidence saved: ${payload.record.title}`);
    refreshEvidenceTable();
  } catch (error) {
    alert(`Error: ${error.message}`);
  }
}

// Refresh evidence table from live API
async function refreshEvidenceTable() {
  try {
    const response = await fetch('/api/evidence-live');
    if (!response.ok) throw new Error('Failed to load evidence');
    liveEvidenceData = await response.json();
    renderEvidenceTable();
    renderCoverage();
  } catch (error) {
    console.error('Evidence refresh failed:', error);
  }
}

// Render evidence table
function markedExcerpt(text) {
  return escapeHtml(text).replace(/&lt;mark&gt;/g, '<mark>').replace(/&lt;\/mark&gt;/g, '</mark>');
}

function safeHref(url) {
  return /^https?:\/\//i.test(url) ? escapeHtml(url) : '#';
}

async function initSearch() {
  const input = document.getElementById('search');
  const agency = document.getElementById('search-agency');
  const kind = document.getElementById('search-kind');
  const results = document.getElementById('search-results');
  if (!input || !results) return;
  const catalog = await fetch('/api/source-catalog').then(r => r.ok ? r.json() : []);
  catalog.filter(item => item.hosts && item.hosts.length).forEach(item => agency.append(new Option(item.label, item.id)));
  let timer;
  let latest = 0;
  const run = async () => {
    const term = input.value.trim();
    if (term.length < 2) { results.hidden = true; return; }
    const ticket = ++latest;
    const params = new URLSearchParams({ q: term });
    if (agency.value) params.set('agency', agency.value);
    if (kind.value) params.set('kind', kind.value);
    const unfiltered = !agency.value && !kind.value;
    const [docResponse, recordResponse] = await Promise.all([
      fetch(`/api/search-text?${params}`),
      unfiltered ? fetch(`/api/search?q=${encodeURIComponent(term)}`) : Promise.resolve(null)
    ]);
    if (ticket !== latest) return;
    const docs = docResponse.ok ? await docResponse.json() : [];
    const records = recordResponse && recordResponse.ok ? await recordResponse.json() : [];
    results.hidden = false;
    results.innerHTML = `
      <h3>Captured pages and documents · ${docs.length}</h3>
      ${docs.map(doc => `<article class="search-hit"><a href="${safeHref(doc.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(doc.title || doc.url)}</a>
        <small><a href="/api/evidence-file?sha256=${encodeURIComponent(doc.sha256 || '')}&url=${encodeURIComponent(doc.url || '')}" target="_blank" rel="noopener noreferrer">Open preserved copy</a> · ${escapeHtml(doc.url)} · ${doc.content_type === 'application/pdf' ? 'PDF' : 'Web page'} · captured ${escapeHtml((doc.captured_at || '').slice(0, 10))} · SHA-256 ${escapeHtml((doc.sha256 || '').slice(0, 12))}</small>
        <p>${markedExcerpt(doc.excerpt || '')}</p></article>`).join('') || '<p>No captured pages match. Absence here is not absence in the public record: consider a records request.</p>'}
      ${unfiltered ? `<h3>Casefile records · ${records.length}</h3>${records.map(item => `<article class="search-hit"><strong>${escapeHtml(item.title)}</strong> <small>${escapeHtml(item.result_type)}</small><p>${escapeHtml(item.detail || '')}</p></article>`).join('') || '<p>No casefile records match.</p>'}` : ''}`;
  };
  const schedule = () => { clearTimeout(timer); timer = setTimeout(() => run().catch(error => console.error('Search failed:', error)), 250); };
  input.addEventListener('input', schedule);
  agency.addEventListener('change', schedule);
  kind.addEventListener('change', schedule);
}

function passageHtml(fact) {
  const at = fact.passage.indexOf(fact.matched_text);
  if (!fact.matched_text || at < 0) return escapeHtml(fact.passage);
  return `${escapeHtml(fact.passage.slice(0, at))}<mark>${escapeHtml(fact.matched_text)}</mark>${escapeHtml(fact.passage.slice(at + fact.matched_text.length))}`;
}

async function refreshFacts() {
  const body = document.getElementById('facts-body');
  if (!body) return;
  const status = document.getElementById('facts-status-filter').value;
  const response = await fetch(`/api/facts${status ? `?status=${status}` : ''}`);
  if (!response.ok) throw new Error('Failed to load facts');
  const facts = await response.json();
  const withheld = Number(response.headers.get('X-Protected-Withheld') || 0);
  const notice = document.getElementById('facts-withheld');
  notice.hidden = !withheld;
  notice.textContent = withheld ? `${withheld} restricted or counsel-protected fact(s) are hidden. Restart the server with --allow-protected on this machine to review them.` : '';
  document.getElementById('facts-count').textContent = `${facts.length} shown`;
  body.innerHTML = facts.map(fact => `<tr>
    <td>${escapeHtml(fact.kind)}</td>
    <td><strong>${escapeHtml(fact.value)}</strong>${fact.unit ? `<small>${escapeHtml(fact.unit)}</small>` : ''}${fact.original_value ? `<small>was ${escapeHtml(fact.original_value)}</small>` : ''}</td>
    <td>${passageHtml(fact)}${fact.page ? `<small>Page ${fact.page}</small>` : ''}</td>
    <td>${/^https?:\/\//i.test(fact.source.ref || '') ? `<a href="${safeHref(fact.source.ref)}" target="_blank" rel="noopener noreferrer">${escapeHtml(fact.source.title || fact.source.ref)}</a>` : escapeHtml(fact.source.title || fact.source.ref)}<small>${fact.source.sha256 ? `<a href="/api/evidence-file?sha256=${encodeURIComponent(fact.source.sha256)}" target="_blank" rel="noopener noreferrer">Open preserved copy</a> · ` : ''}SHA-256 ${escapeHtml((fact.source.sha256 || '').slice(0, 12))} · ${escapeHtml(fact.protection)}</small></td>
    <td><span class="table-status ${fact.status === 'confirmed' ? 'sourced' : 'review'}">${escapeHtml(fact.status)}</span>
      ${fact.status === 'proposed' ? `<button class="quiet-button" data-fact="${escapeHtml(fact.id)}" data-disposition="confirmed">Confirm</button><button class="quiet-button" data-fact="${escapeHtml(fact.id)}" data-disposition="corrected">Correct…</button><button class="quiet-button" data-fact="${escapeHtml(fact.id)}" data-disposition="rejected">Reject…</button>` : `<small>${escapeHtml(fact.reviewer || '')}${fact.review_note ? ': ' + escapeHtml(fact.review_note) : ''}</small>`}</td></tr>`).join('') || '<tr><td colspan="5">No facts in this view.</td></tr>';
}

function populateFactEvidence() {
  const select = document.getElementById('facts-evidence');
  if (!select) return;
  select.innerHTML = '<option value="">Choose a preserved file…</option>' + liveEvidenceData.filter(item => item.stored_file)
    .map(item => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.title || item.original_filename)}</option>`).join('');
}

function initFacts() {
  const reviewer = document.getElementById('facts-reviewer');
  if (!reviewer) return;
  reviewer.value = localStorage.getItem('signalLedgerReviewer') || '';
  reviewer.addEventListener('change', () => localStorage.setItem('signalLedgerReviewer', reviewer.value.trim()));
  document.getElementById('facts-status-filter').addEventListener('change', () => refreshFacts().catch(error => alert(error.message)));
  const extract = async payload => {
    const response = await fetch('/api/facts/extract', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    const result = await response.json();
    if (!response.ok) { alert(result.error || 'Extraction failed'); return; }
    alert(`${result.added} new fact(s) proposed${result.already_present ? `, ${result.already_present} already present` : ''}${result.truncated ? '. Limit reached; the rest were not extracted' : ''}.`);
    document.getElementById('facts-status-filter').value = 'proposed';
    refreshFacts().catch(error => alert(error.message));
  };
  document.getElementById('facts-extract-evidence').addEventListener('click', () => {
    const id = document.getElementById('facts-evidence').value;
    if (id) extract({ evidence_id: id }); else alert('Choose a preserved file first.');
  });
  document.getElementById('facts-extract-url').addEventListener('click', () => {
    const url = document.getElementById('facts-url').value.trim();
    if (url) extract({ url }); else alert('Enter the exact URL of a captured page.');
  });
  document.getElementById('facts-body').addEventListener('click', async event => {
    const button = event.target.closest('[data-fact]');
    if (!button) return;
    const name = reviewer.value.trim();
    if (!name) { alert('Enter your name as reviewer first.'); return; }
    const payload = { reviewer: name, disposition: button.dataset.disposition };
    if (payload.disposition === 'rejected') {
      payload.note = prompt('Why is this fact wrong or not usable? (required)');
      if (!payload.note) return;
    } else if (payload.disposition === 'corrected') {
      payload.disposition = 'confirmed';
      payload.corrected_value = prompt('Enter the correct value (dates as YYYY-MM-DD, amounts as 1234.56, votes as 5-2):');
      if (!payload.corrected_value) return;
      payload.note = prompt('Note on the correction (optional):') || '';
    }
    const response = await fetch(`/api/facts/${encodeURIComponent(button.dataset.fact)}/review`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    if (!response.ok) { alert((await response.json()).error || 'Review failed'); return; }
    refreshFacts().catch(error => alert(error.message));
  });
  document.querySelector('[data-view="facts"]').addEventListener('click', () => { populateFactEvidence(); refreshFacts().catch(error => alert(error.message)); });
}

function renderCoverage() {
  const total = liveEvidenceData.length;
  const cited = liveEvidenceData.filter(item => item.url && (item.captured_at || item.recorded_at)).length;
  const percent = total ? Math.round((cited / total) * 100) : 0;
  const set = (id, value) => { const el = document.getElementById(id); if (el) el.textContent = value; };
  set('coverage-percent', `${percent}%`);
  set('coverage-headline', total ? (percent === 100 ? 'All records cited' : 'Citations incomplete') : 'No evidence yet');
  set('coverage-detail', total ? `${cited} of ${total} preserved records have a source URL, SHA-256 hash, and capture date.` : 'Preserve or collect a source to begin.');
  const counts = { primary: 0, secondary: 0, lead: 0 };
  liveEvidenceData.forEach(item => {
    const kind = String(item.kind || '').toLowerCase();
    const hasProvenance = Boolean((item.url || item.stored_file) && (item.sha256 || item.captured_at || item.recorded_at));
    if (kind.includes('secondary') || kind.includes('reference') || kind.includes('news') || kind.includes('statement')) {
      counts.secondary++;
    } else if (
      hasProvenance && (
        kind.includes('primary') ||
        kind.includes('captured-public-page') ||
        kind.includes('public-record') ||
        kind.includes('foia') ||
        kind.includes('official')
      )
    ) {
      counts.primary++;
    } else {
      counts.lead++;
    }
  });
  Object.entries(counts).forEach(([key, value]) => {
    set(`coverage-${key}-count`, value);
    const bar = document.getElementById(`coverage-${key}-bar`);
    if (bar) bar.style.width = `${total ? Math.round((value / total) * 100) : 0}%`;
  });
}

function renderEvidenceTable() {
  const tbody = document.querySelector('#evidence-view tbody');
  if (!tbody) return;
  
  if (!liveEvidenceData.length) {
    tbody.innerHTML = '<tr><td colspan="5">No evidence records yet. Add your first source to begin.</td></tr>';
    return;
  }
  
  tbody.innerHTML = liveEvidenceData.map((item) => {
    const localHref = item.stored_file ? `/api/evidence-file?id=${encodeURIComponent(item.id)}` : '';
    const extHref = /^https?:\/\//i.test(item.url || '') ? safeHref(item.url) : '';
    const primaryHref = localHref || extHref;
    const titleHtml = primaryHref
      ? `<a href="${primaryHref}" target="_blank" rel="noopener noreferrer" style="color:var(--teal);text-decoration:underline"><strong>${escapeHtml(item.title || 'Untitled')}</strong></a>`
      : `<strong>${escapeHtml(item.title || 'Untitled')}</strong>`;
    const urlHtml = extHref
      ? `<small><a href="${extHref}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.url)}</a></small>`
      : `<small>${escapeHtml(item.url || 'no url')}</small>`;
    const actionsHtml = [
      localHref ? `<a href="${localHref}" target="_blank" rel="noopener noreferrer">Open preserved copy</a>` : '',
      extHref ? `<a href="${extHref}" target="_blank" rel="noopener noreferrer">Open live URL</a>` : '',
      item.stored_file ? `<button type="button" class="text-button" data-inspect-evidence="${escapeHtml(item.id)}" style="padding:0;font-size:11px">Extract / review facts</button>` : ''
    ].filter(Boolean).join(' · ');
    const capturedDate = (item.captured_at || item.recorded_at || '').slice(0, 10) || 'not recorded';
    return `
    <tr>
      <td>
        ${titleHtml}
        ${urlHtml}
        ${actionsHtml ? `<small>${actionsHtml}</small>` : ''}
        <small>Record ID: ${escapeHtml(item.id)}${item.sha256 ? ` · SHA-256: ${escapeHtml(item.sha256.slice(0, 16))}…` : ''}</small>
        ${(item.citation_page || item.citation_section || item.citation_excerpt) ? `<small>Citation: ${escapeHtml([item.citation_page, item.citation_section, item.citation_excerpt].filter(Boolean).join(' · '))}</small>` : ''}
        ${item.location_label ? `<small>Geography: ${escapeHtml(item.location_label)}</small>` : ''}
        ${(item.latitude !== '' && item.longitude !== '' && item.latitude != null && item.longitude != null) ? `<small><a href="https://earth.google.com/web/search/${encodeURIComponent(`${item.latitude},${item.longitude}`)}" target="_blank" rel="noopener noreferrer">Open coordinates in Google Earth</a></small>` : ''}
      </td>
      <td>${escapeHtml((item.kind || 'manual').replace(/-/g, ' '))}</td>
      <td>${escapeHtml(capturedDate)}</td>
      <td><span class="table-status sourced">${escapeHtml(item.protection || 'public')}</span></td>
      <td><span class="tag">${escapeHtml(item.lane || 'review')}</span></td>
    </tr>
  `;
  }).join('');
  tbody.querySelectorAll('[data-inspect-evidence]').forEach(btn => {
    btn.addEventListener('click', () => {
      const evId = btn.getAttribute('data-inspect-evidence');
      document.querySelector('[data-view="facts"]')?.click();
      const select = document.getElementById('facts-evidence');
      if (select) select.value = evId;
    });
  });
  populateClaimEvidenceOptions();
}

function populateClaimEvidenceOptions() {
  const select = document.getElementById('claim-sources');
  if (!select) return;
  select.innerHTML = liveEvidenceData.map(item => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.title || 'Untitled evidence')} (${escapeHtml(item.id)})</option>`).join('');
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[character]);
}

async function refreshClaims() {
  const response = await fetch('/api/claims');
  if (!response.ok) throw new Error('Failed to load claims');
  liveClaims = await response.json();
  const list = document.getElementById('claims-list');
  if (!list) return;
  if (!liveClaims.length) {
    list.innerHTML = '<p>No claims logged. Add a question, theory, or record-backed finding.</p>';
    return;
  }
  list.innerHTML = liveClaims.map(claim => `<article class="claim-record ${escapeHtml(claim.status)}"><span class="table-status ${claim.status === 'finding' ? 'sourced' : 'review'}">${escapeHtml(claim.status.replace(/-/g, ' '))}</span><h3>${escapeHtml(claim.statement)}</h3><p><strong>Sources:</strong> ${claim.source_ids.length ? escapeHtml(claim.source_ids.join(', ')) : 'None yet'}</p><p><strong>Alternative explanation:</strong> ${claim.alternative_explanations.length ? escapeHtml(claim.alternative_explanations.join('; ')) : 'Not recorded yet'}</p><p><strong>Next test:</strong> ${escapeHtml(claim.next_test || 'Not recorded yet')}</p><p><strong>Latest review:</strong> ${escapeHtml(claim.review_status || 'unreviewed')}</p><button class="quiet-button" data-action="review-claim" data-claim-id="${escapeHtml(claim.id)}">Review claim</button></article>`).join('');
  refreshResearchQueue().catch(error => console.error('Research queue refresh failed:', error));
}

async function refreshResearchQueue() {
  const response = await fetch('/api/research-queue');
  if (!response.ok) throw new Error('Failed to calculate research queue');
  const queue = await response.json();
  const container = document.getElementById('research-queue');
  if (!container) return;
  if (!queue.length) {
    container.innerHTML = '<h3>Research queue</h3><p>No open questions require action.</p>';
    return;
  }
  container.innerHTML = `<h3>Research queue · ${queue.length} open</h3><ol>${queue.map(item => `<li><strong>${escapeHtml(item.statement)}</strong><br>${escapeHtml(item.reason)} ${item.next_test ? `Next: ${escapeHtml(item.next_test)}` : ''}</li>`).join('')}</ol>`;
}

async function askRecords(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const question = String(new FormData(form).get('question') || '').trim();
  const button = document.getElementById('ask-records-submit');
  const results = document.getElementById('ask-records-results');
  button.disabled = true;
  results.textContent = 'Searching captured public pages…';
  try {
    const params = new URLSearchParams({ q: question, mode: 'question' });
    const response = await fetch(`/api/search-text?${params}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Question search failed');
    const records = Array.isArray(payload) ? payload : [];
    results.innerHTML = `
      <p><strong>${records.length} matching captured record${records.length === 1 ? '' : 's'}.</strong> Matches are clues to review, not answers or proof.</p>
      ${records.map(record => `<article class="search-hit">
        <a href="${safeHref(record.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(record.title || record.url)}</a>
        <small>${escapeHtml(record.url)} · ${record.content_type === 'application/pdf' ? 'PDF' : 'Web page'} · captured ${escapeHtml((record.captured_at || '').slice(0, 10))} · SHA-256 ${escapeHtml((record.sha256 || '').slice(0, 12))}</small>
        <p>${markedExcerpt(record.excerpt || '')}</p>
      </article>`).join('') || '<p>No captured public pages matched. This does not show that no relevant record exists; consider a narrowly scoped records request.</p>'}
      <button type="button" class="quiet-button" data-action="save-asked-question">Save this question to the research ledger</button>`;
    results.querySelector('[data-action="save-asked-question"]').addEventListener('click', async saveButton => {
      saveButton.currentTarget.disabled = true;
      try {
        const saveResponse = await fetch('/api/claims', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            statement: question,
            status: 'question',
            source_ids: [],
            alternative_explanations: [],
            next_test: 'Review the matching captured records and identify a specific follow-up test.'
          })
        });
        const saved = await saveResponse.json();
        if (!saveResponse.ok) throw new Error(saved.error || 'Could not save the question');
        saveButton.textContent = 'Saved to the research ledger';
        await refreshClaims();
      } catch (error) {
        saveButton.disabled = false;
        alert(`Error: ${error.message}`);
      }
    });
  } catch (error) {
    results.textContent = `Error: ${error.message}`;
  } finally {
    button.disabled = false;
  }
}

async function refreshCollectionAudit() {
  const response = await fetch('/api/collection-audit');
  if (!response.ok) throw new Error('Failed to load collection audit');
  const report = await response.json();
  const container = document.getElementById('collection-audit');
  if (!container) return;
  const totals = report.totals;
  const coveredCount = report.access_limitations.filter(x => x.has_preserved_equivalent).length;
  const manualCount = report.access_limitations.length - coveredCount;
  const scopeLimited = document.getElementById('scope-limited-count');
  if (scopeLimited) scopeLimited.textContent = String(report.access_limitations.length);
  container.innerHTML = `
    <article class="claim-record"><span class="table-status sourced">Collection summary</span><h3>${totals.collected} collected · ${totals.unavailable} URLs with robot/portal limits (${coveredCount} covered by canonical domain captures, ${manualCount} manual portal / FOIA routes) · ${totals.unique_hosts} hosts</h3><p>${escapeHtml(report.scope)}</p><p>${escapeHtml(report.interpretation)}</p></article>
    <article class="claim-record"><span class="table-status review">Access limitations &amp; lawful routes</span><h3>${report.access_limitations.length} URL${report.access_limitations.length === 1 ? '' : 's'} with 1-click legal access routes</h3>
      <p style="margin-bottom:10px;">Government firewalls and <code>robots.txt</code> rules block automated scripts on some URLs. Use the clickable lawful routes below to open the canonical preserved copy, open the live working portal in your browser (save as PDF/HTML/CSV and click <strong>Preserve local file</strong>), check the Internet Archive, or queue an Arkansas FOIA request:</p>
      ${report.access_limitations.length ? report.access_limitations.map((item, idx) => `
        <div style="border-top:1px solid var(--line);padding:10px 0;margin-top:6px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong><a href="${safeHref(item.working_url || item.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--teal);text-decoration:underline;">${escapeHtml(item.url)}</a></strong>
            ${item.has_preserved_equivalent ? `<span class="table-status sourced">Canonical domain captured</span>` : `<span class="table-status review">Manual portal / FOIA route</span>`}
          </div>
          <small style="display:block;color:#65706b;margin:3px 0;">Automated status: ${escapeHtml(item.reason)} · Custodian: ${escapeHtml(item.agency || 'Records Custodian')}</small>
          <p style="margin:4px 0 8px;font-size:12px;color:#2c3836;"><strong>Lawful route:</strong> ${escapeHtml(item.route_label || item.next_action)}</p>
          <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
            ${item.preserved_url ? `<a class="quiet-button" style="padding:5px 10px;font-size:11px;text-decoration:none;" href="/api/evidence-file?url=${encodeURIComponent(item.preserved_url)}" target="_blank" rel="noopener noreferrer">✓ Open Preserved Canonical Copy</a>` : ''}
            <a class="quiet-button" style="padding:5px 10px;font-size:11px;text-decoration:none;" href="${safeHref(item.working_url || item.url)}" target="_blank" rel="noopener noreferrer">↗ Open Working Portal in Browser</a>
            ${item.wayback_url ? `<a class="quiet-button" style="padding:5px 10px;font-size:11px;text-decoration:none;" href="${safeHref(item.wayback_url)}" target="_blank" rel="noopener noreferrer">⌚ Check Wayback Archive</a>` : ''}
            <button type="button" class="quiet-button" style="padding:5px 10px;font-size:11px;" data-action="preserve-for-url">＋ Upload Saved Page/PDF</button>
            <button type="button" class="quiet-button" style="padding:5px 10px;font-size:11px;" data-queue-limit-foia="${idx}">✉ Queue Arkansas FOIA Draft</button>
          </div>
        </div>
      `).join('') : '<p>None recorded.</p>'}
    </article>
    <article class="claim-record"><span class="table-status review">Duplicate-content check</span><h3>${report.duplicate_content.length} potential duplicate group${report.duplicate_content.length === 1 ? '' : 's'}</h3>${report.duplicate_content.length ? report.duplicate_content.map(item => `<p>${escapeHtml(item.urls.join(' | '))}<br>${escapeHtml(item.message)}</p>`).join('') : '<p>No duplicate content groups in the latest collection result for each URL.</p>'}</article>`;

  container.querySelectorAll('[data-action="preserve-for-url"]').forEach(btn => {
    btn.addEventListener('click', () => document.getElementById('evidence-file')?.click());
  });
  container.querySelectorAll('[data-queue-limit-foia]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const item = report.access_limitations[Number(btn.getAttribute('data-queue-limit-foia'))];
      if (!item) return;
      btn.disabled = true;
      try {
        const res = await fetch('/api/request-queue', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            agency: item.agency || 'Records Custodian',
            jurisdiction: 'Arkansas / local-state',
            status: 'draft',
            description: `Under the Arkansas Freedom of Information Act (Ark. Code Ann. § 25-19-105), I request electronic copies of: ${item.foia_description || ('public records published at ' + item.url)}.`
          })
        });
        if (!res.ok) throw new Error((await res.json()).error || 'Could not queue draft');
        btn.textContent = '✓ Queued in FOIA Request Log';
        refreshRequests().catch(() => {});
      } catch (err) {
        btn.disabled = false;
        alert(`Error: ${err.message}`);
      }
    });
  });
}

async function refreshSearchHistory() {
  const container = document.getElementById('search-history');
  if (!container) return;
  try {
    const response = await fetch('/api/search-history');
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Failed to load search history');
    container.innerHTML = result.searches.map(item => `<article class="claim-record">
      <h3>${escapeHtml(item.source_family || 'Source not recorded')} · ${escapeHtml(item.status)}</h3>
      <p>${escapeHtml(item.requested_at)} · ${escapeHtml(item.method)} ${escapeHtml(item.url)}</p>
      ${item.request_body ? `<details><summary>Search parameters</summary><pre>${escapeHtml(JSON.stringify(item.request_body, null, 2))}</pre></details>` : ''}
      <p>Response SHA-256: ${escapeHtml(item.response_sha256 || 'not available')}${Number.isInteger(item.returned_count) ? ` · ${item.returned_count} returned` : ''}${Number.isInteger(item.total_results) ? ` · ${item.total_results} reported total` : ''}</p>
      ${item.collection_limit ? `<p>Collection limit: ${escapeHtml(item.collection_limit)}</p>` : ''}
      ${item.page_metadata?.hasNext ? '<p>More pages were reported; this page alone is incomplete.</p>' : ''}
      ${item.pagination ? `<p>Pagination: ${escapeHtml(JSON.stringify(item.pagination))}</p>` : ''}
      ${item.http_status ? `<p>HTTP status: ${escapeHtml(String(item.http_status))}</p>` : ''}
      ${item.coverage_note || item.reason || item.error_type ? `<p>${escapeHtml(item.coverage_note || item.reason || item.error_type)}</p>` : ''}
    </article>`).join('') || '<p>No recorded API searches yet. Older searches do not have this history.</p>';
  } catch (error) {
    container.textContent = `Could not load search history: ${error.message}`;
  }
}

async function refreshSourceChanges() {
  const response = await fetch('/api/source-changes');
  if (!response.ok) throw new Error('Failed to compare source captures');
  const changes = await response.json();
  const container = document.getElementById('source-changes');
  if (!container) return;
  if (!changes.length) {
    container.innerHTML = '<p>Each URL has one capture so far; run another approved collection to establish a comparison.</p>';
    return;
  }
  container.innerHTML = changes.map((change, index) => `<article class="claim-record"><span class="table-status ${change.change_type === 'content-unchanged' ? 'sourced' : 'review'}">${escapeHtml(change.change_type.replace(/-/g, ' '))}</span><h3>${escapeHtml(change.url)}</h3><p><strong>Prior capture:</strong> ${escapeHtml(new Date(change.previous_captured_at).toLocaleString())}<br><strong>Latest capture:</strong> ${escapeHtml(new Date(change.captured_at).toLocaleString())}</p><p>${escapeHtml(change.detail)}</p>${change.sha256 ? `<p><strong>Latest SHA-256:</strong> ${escapeHtml(change.sha256)}</p>` : ''}<button class="quiet-button" data-action="compare-source" data-source-url="${encodeURIComponent(change.url)}" data-diff-target="source-diff-${index}">Compare preserved text</button><pre id="source-diff-${index}" class="source-diff" hidden></pre></article>`).join('');
}

async function showSourceDiff(encodedUrl, targetId) {
  const output = document.getElementById(targetId);
  const response = await fetch(`/api/source-diff?url=${encodedUrl}`);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Comparison failed');
  output.hidden = false;
  output.textContent = result.available ? `${result.message}\n\n${result.lines.join('\n') || 'No text differences detected.'}${result.truncated ? '\n\nOutput truncated.' : ''}` : result.message;
}

async function refreshTimeline() {
  await Promise.all([refreshActivityTimeline(), refreshStatementTimeline()]);
}

async function refreshActivityTimeline() {
  const response = await fetch('/api/timeline');
  if (!response.ok) throw new Error('Failed to load chronology');
  const events = await response.json();
  const container = document.getElementById('timeline-list');
  if (!container) return;
  if (!events.length) {
    container.innerHTML = '<p>No chronological events have been recorded.</p>';
    return;
  }
  container.innerHTML = events.map(event => `<article class="timeline-event"><span class="table-status ${event.type === 'collection' && event.status === 'collected' ? 'sourced' : 'review'}">${escapeHtml(event.type)} · ${escapeHtml(event.status)}</span><h3>${escapeHtml(event.title)}</h3><time>${event.timestamp ? escapeHtml(new Date(event.timestamp).toLocaleString()) : 'Date not recorded'}</time><p>${escapeHtml(event.detail)}</p></article>`).join('');
}

async function refreshStatementTimeline() {
  const container = document.getElementById('statement-timeline');
  if (!container) return;
  try {
    const response = await fetch('/api/statement-timeline');
    const rows = await response.json();
    if (!response.ok) throw new Error(rows.error || 'Failed to load statements');
    container.innerHTML = rows.map(item => `<article class="timeline-event">
      <h4>${escapeHtml(item.author || 'Author not recorded')}${item.role ? ` · ${escapeHtml(item.role)}` : ''}</h4>
      <p>Posted: ${escapeHtml(item.posted || 'date not recorded')} · ${escapeHtml(item.platform || 'platform not recorded')}</p>
      <blockquote>${escapeHtml(item.quote)}</blockquote>
      <p>Researcher-entered source: <a href="${safeHref(item.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.url)}</a></p>
      ${item.comparisons.map(lead => `<details><summary>${escapeHtml(lead.kind || 'Comparison')} · ${escapeHtml(lead.status)}</summary>
        <p>${escapeHtml(lead.message)}</p>
        <p><strong>Next step:</strong> ${escapeHtml(lead.next_action)}</p>
        <p><strong>Alternative explanations:</strong> ${escapeHtml(lead.alternative_explanations.join(' ') || 'Not recorded.')}</p>
        ${lead.sources.map(source => `<p><strong>${escapeHtml(source.title || 'Record')}</strong><br>${escapeHtml(source.passage)}<br>${escapeHtml(source.ref)}<br>SHA-256: ${escapeHtml(source.sha256 || 'not recorded')}</p>`).join('')}
      </details>`).join('') || '<p>No stored comparison leads. This does not establish that the statement is supported or contradicted.</p>'}
    </article>`).join('') || '<p>No public statements have been entered. Add one in the collection audit.</p>';
  } catch (error) {
    container.textContent = `Could not load statement timeline: ${error.message}`;
  }
}

async function refreshAuditor() {
  const response = await fetch('/api/audit-status');
  if (!response.ok) throw new Error('Failed to verify audit ledger');
  const audit = await response.json();
  const container = document.getElementById('auditor-status');
  if (!container) return;
  const statusClass = audit.valid ? 'sourced' : 'review';
  container.innerHTML = `<article class="claim-record"><span class="table-status ${statusClass}">${audit.valid ? 'Verified' : 'Review required'}</span><h3>${audit.entries} append-only action${audit.entries === 1 ? '' : 's'} verified</h3><p>Latest chain hash: ${escapeHtml(audit.latest_hash || 'No entries yet')}</p>${audit.issues.length ? `<p>${escapeHtml(audit.issues.join(' '))}</p>` : '<p>Every entry links to the previous entry and matches its recorded integrity hash.</p>'}</article><article class="claim-record"><span class="table-status review">Recent activity</span><h3>Most recent operational events</h3>${audit.recent_entries.length ? audit.recent_entries.slice().reverse().map(entry => `<p><strong>${escapeHtml(entry.action)}</strong> · ${escapeHtml(entry.timestamp)}<br>Object: ${escapeHtml(entry.object_id || 'system event')}</p>`).join('') : '<p>No audited actions yet.</p>'}</article>`;
}

async function refreshBackupStatus() {
  const response = await fetch('/api/backup-status');
  if (!response.ok) throw new Error('Failed to check backup status');
  const backup = await response.json();
  const container = document.getElementById('backup-status');
  if (!container) return;
  container.innerHTML = `<article class="claim-record"><span class="table-status ${backup.valid ? 'sourced' : 'review'}">${backup.valid ? 'Backup verified' : 'Backup needed'}</span><h3>${backup.valid ? `${backup.files} files verified` : 'No verified backup available'}</h3><p>${backup.valid ? `Archive: ${escapeHtml(backup.archive)}` : escapeHtml(backup.issues.join(' '))}</p></article>`;
}

async function refreshSecurityStatus() {
  const response = await fetch('/api/security-status');
  if (!response.ok) throw new Error('Failed to check local access');
  const security = await response.json();
  const container = document.getElementById('security-status');
  if (!container) return;
  container.innerHTML = `<article class="claim-record"><span class="table-status ${security.private ? 'sourced' : 'review'}">${security.private ? 'Owner-only access' : 'Access review needed'}</span><h3>${security.checked} evidence paths checked</h3><p>${security.private ? 'No group or world filesystem access detected.' : escapeHtml(security.issues.join(' '))}</p><p>${escapeHtml(security.limitation)}</p></article>`;
}

async function hardenEvidenceAccess() {
  const button = document.getElementById('harden-evidence-button');
  button.disabled = true;
  button.textContent = 'Hardening access...';
  try {
    const response = await fetch('/api/harden-evidence', { method: 'POST' });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Access hardening failed');
    await refreshSecurityStatus();
    refreshAuditor().catch(error => console.error('Auditor refresh failed:', error));
  } finally {
    button.disabled = false;
    button.textContent = 'Harden local access';
  }
}

async function createVerifiedBackup() {
  const button = document.getElementById('create-backup-button');
  button.disabled = true;
  button.textContent = 'Creating backup...';
  try {
    const response = await fetch('/api/backup', { method: 'POST' });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Backup failed');
    await refreshBackupStatus();
    refreshAuditor().catch(error => console.error('Auditor refresh failed:', error));
  } finally {
    button.disabled = false;
    button.textContent = 'Create verified backup';
  }
}

async function pollCollectionJob(job, status) {
  while (job && (job.status === 'queued' || job.status === 'running')) {
    status.textContent = `Collection pipeline ${job.status}...`;
    await new Promise(resolve => setTimeout(resolve, 2000));
    const response = await fetch(`/api/jobs/${encodeURIComponent(job.id)}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Could not check collection status');
    job = payload;
  }
  if (!job) throw new Error('Collection job status was unavailable');
  if (job.status !== 'done') throw new Error(job.error || 'Collection pipeline failed');
  return job.result;
}

async function runApprovedCollection(event) {
  event.preventDefault();
  const button = document.getElementById('run-approved-collection');
  const status = document.getElementById('collection-job-status');
  const form = document.getElementById('collection-scope');
  const formData = new FormData(form);
  if (button) {
    button.disabled = true;
    button.textContent = 'Starting pipeline...';
  }
  status.textContent = 'Queueing permitted public sources...';
  try {
    const response = await fetch('/api/collect-approved', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        city: formData.get('city'),
        state: formData.get('state'),
        county: formData.get('county'),
        county_fips: formData.get('county_fips'),
        start: formData.get('start'),
        end: formData.get('end'),
        include_campaign_finance: formData.get('include_campaign_finance') === 'on'
      })
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Collection failed');
    const result = await pollCollectionJob(payload.job, status);
    await refreshCollectionAudit();
    await refreshSearchHistory();
    const collected = result.results.filter(item => item.status === 'collected').length;
    await refreshAfterAutopopulate();
    const filings = result.api?.form_990 || {};
    const policySkipped = result.results.filter(item => item.status === 'not-collected').length;
    alert(`Research pipeline complete: ${collected} of ${result.results.length - policySkipped} permitted web sources preserved; ${policySkipped} source(s) left for manual handling by source policy; ${result.api?.new_captures ?? 0} new API captures; ${filings.fetched ?? 0} IRS Form 990 filings fetched (${filings.eligible_filings ?? 0} eligible).\n${describeAutopopulate(result.summary)}${(result.api?.errors || []).length ? '\nCoverage notes: ' + result.api.errors.join('; ') : ''}`);
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = 'Run collection and analysis';
    }
    status.textContent = '';
  }
}

async function searchHistoricalArchives(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = document.getElementById('historical-archive-submit');
  const output = document.getElementById('historical-archive-results');
  const formData = new FormData(form);
  button.disabled = true;
  button.textContent = 'Searching archives…';
  output.textContent = 'Searching Arkansas State Archives and Library of Congress catalogs. Large searches may take a little while.';
  try {
    const response = await fetch('/api/historical-archive-search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query: formData.get('query'),
        start_date: formData.get('start_date'),
        end_date: formData.get('end_date')
      })
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Historical archive search failed');
    const result = payload.result;
    const archiveSummary = result.archives.map(archive =>
      `${escapeHtml(archive.archive)}: ${archive.errors?.length ? 'Search incomplete — see access notes below. ' : ''}${archive.pages_preserved} source record(s) preserved, ${archive.catalog_only} catalog-only result(s)${archive.total_matches == null ? ', total matches unknown' : `, ${archive.total_matches} catalog matches`}${archive.date_filtered ? `, ${archive.date_filtered} outside the selected date range` : ''}${archive.has_more ? `; more results may remain (per-search limit: ${archive.result_limit})` : ''}`
    ).join('<br>');
    output.innerHTML = `
      <p><strong>${result.pages_preserved} source text record(s) preserved</strong> from ${result.archives.length} catalog(s) attempted.${result.errors.length ? ' One or more searches were incomplete; no result count can be interpreted as a complete search.' : ''}</p>
      <p>${archiveSummary}</p>
      <p>These are search leads, not verified claims. Preserved text has been added to the evidence index and discrepancy pipeline.</p>
      ${result.matches.map(match => `<article class="search-hit">
        <a href="${safeHref(match.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(match.title)}</a>
        <small>${escapeHtml(match.archive)} · ${escapeHtml(match.date || 'Date not recorded')} · source-text SHA-256 ${escapeHtml(match.sha256.slice(0, 12))}</small>
        <p>${escapeHtml(match.excerpt)}</p>
      </article>`).join('') || '<p>No page text was preserved. Check the errors below, broaden the search terms, or use another archive catalog.</p>'}
      ${result.errors.length ? `<p><strong>Archive access notes:</strong><br>${result.errors.map(escapeHtml).join('<br>')}</p>` : ''}
      ${result.has_more ? '<p>Some archive catalogs had more results than the per-catalog limit. Search narrower terms or date ranges to review additional pages.</p>' : ''}
      ${result.ingest ? `<p>Index refreshed: ${result.ingest.indexed} pages indexed; ${result.ingest.facts_proposed} facts proposed; ${result.ingest.discrepancies.flags} discrepancy flags retained or updated (${result.ingest.discrepancies.added} new).</p>` : ''}`;
  } catch (error) {
    output.textContent = `Error: ${error.message}`;
  } finally {
    button.disabled = false;
    button.textContent = 'Search and index archives';
  }
}

async function submitClaimForm(event) {
  event.preventDefault();
  const formData = new FormData(event.target);
  const record = {
    statement: formData.get('statement'),
    source_ids: formData.getAll('source_ids'),
    alternative_explanations: String(formData.get('alternatives') || '').split('\n').map(item => item.trim()).filter(Boolean),
    next_test: formData.get('next_test'),
    status: formData.get('status'),
    review_status: 'unreviewed'
  };
  const response = await fetch('/api/claims', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(record) });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'Claim save failed');
  event.target.reset();
  document.getElementById('claim-modal').hidden = true;
  await refreshClaims();
}

async function submitReviewForm(event) {
  event.preventDefault();
  const claimId = document.getElementById('review-claim-id').value;
  const formData = new FormData(event.target);
  const response = await fetch(`/api/claims/${encodeURIComponent(claimId)}/review`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.fromEntries(formData)) });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'Review save failed');
  event.target.reset();
  document.getElementById('review-modal').hidden = true;
  await refreshClaims();
  refreshAuditor().catch(error => console.error('Auditor refresh failed:', error));
  refreshBackupStatus().catch(error => console.error('Backup status refresh failed:', error));
  refreshSecurityStatus().catch(error => console.error('Security status refresh failed:', error));
}

async function preserveSelectedFile(event) {
  const file = event.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append('file', file);
  formData.append('title', file.name);
  formData.append('protection', 'restricted');
  const response = await fetch('/api/evidence-upload', { method: 'POST', body: formData });
  const payload = await response.json();
  event.target.value = '';
  if (!response.ok) throw new Error(payload.error || 'File preservation failed');
  await refreshEvidenceTable();
  alert(`Local file preserved: ${payload.record.title}`);
}

async function refreshAccountabilityMatrix() {
  const container = document.getElementById('accountability-matrix');
  try {
    const response = await fetch('/api/accountability-matrix');
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    const { rows } = await response.json();
    container.innerHTML = rows.map(row => `<article class="claim-card">
      <h3>${escapeHtml(row.lead)}</h3>
      <p><strong>Question:</strong> ${escapeHtml(row.question)}</p>
      <p><strong>Next step:</strong> ${escapeHtml(row.next_action)}</p>
      <p><strong>Comparison basis:</strong> ${escapeHtml(row.link.basis || 'Not recorded')}${row.link.detail ? ` — ${escapeHtml(row.link.detail)}` : ''}<br>
      <strong>Fact review:</strong> ${escapeHtml(row.vector.fact_review || 'Not recorded')}<br>
      <strong>Source relationship:</strong> ${escapeHtml(row.vector.source_independence || 'Not recorded')}</p>
      <p><strong>Possible custodians (verify):</strong> ${row.possible_custodians.map(item => `${escapeHtml(item.agency)} — ${escapeHtml(item.route)}`).join('; ') || 'Not identified.'}</p>
      <p><strong>Other possible explanations:</strong> ${row.alternative_explanations.map(escapeHtml).join('; ') || 'Not recorded.'}</p>
      <h4>Sources to review</h4>
      ${row.sources.map(source => `<p><strong>${escapeHtml(source.title)}</strong><br>
        ${/^https?:\/\//i.test(source.ref) ? `<a href="${safeHref(source.ref)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.ref)}</a>` : escapeHtml(source.ref || 'Reference not recorded')}<br>
        <strong>Value:</strong> ${escapeHtml(String(source.value ?? 'Not recorded'))}${source.unit ? ` ${escapeHtml(source.unit)}` : ''} · <strong>Review:</strong> ${escapeHtml(source.status || 'Not recorded')} · <strong>Page:</strong> ${escapeHtml(String(source.page ?? 'Not recorded'))}<br>
        SHA-256: ${escapeHtml(source.sha256 || 'not recorded')}<br>${escapeHtml(source.passage || 'Passage not recorded')}</p>`).join('') || '<p>No source passages recorded.</p>'}
      ${row.requests.length ? `<p><strong>Linked public requests:</strong> ${row.requests.map(item => `${escapeHtml(item.agency || 'Agency not recorded')} (${escapeHtml(item.status)})`).join('; ')}</p>` : ''}
    </article>`).join('') || '<p>No explicitly public open comparison leads are available yet. Collect and review records to create leads.</p>';
  } catch (error) {
    container.textContent = `Could not load accountability matrix: ${error.message}`;
  }
}

// Render discrepancies with sophistication
async function refreshDiscrepancies() {
  try {
    const response = await fetch('/api/discrepancies');
    if (!response.ok) return;
    liveDiscrepancies = await response.json();
    renderDiscrepancies();
  } catch (error) {
    console.error('Discrepancy refresh failed:', error);
  }
}

function describeAutopopulate(summary) {
  if (!summary) return '';
  const scanned = (summary.unreadable_or_scanned || []).length;
  return `Verified captures: ${summary.captures}. Indexed: ${summary.indexed}. New evidence records: ${summary.records_added}. Proposed facts added: ${summary.facts_proposed} (all unreviewed). Possible conflicts: ${summary.discrepancies.flags}. ` +
    `${scanned ? `${scanned} scanned/unreadable PDFs need OCR or a records request.` : ''}`;
}

async function refreshAfterAutopopulate() {
  await refreshEvidenceTable();
  const response = await fetch('/api/discrepancies');
  if (response.ok) { liveDiscrepancies = await response.json(); renderDiscrepancies(); }
  const status = await fetch('/api/status');
  if (status.ok) renderWorkingSet(await status.json());
}

let latestStatusCounts = null;
let latestLedgerTotal = null;

function renderWorkingSet(status, ledgerTotal) {
  if (status) latestStatusCounts = status;
  if (typeof ledgerTotal === 'number') latestLedgerTotal = ledgerTotal;
  const evCount = liveEvidenceData.length || latestStatusCounts?.evidence_records || 0;
  const factCount = latestStatusCounts?.facts ?? 0;
  const label = document.querySelector('#working-set');
  if (label) {
    label.textContent = `Working set · ${evCount.toLocaleString()} preserved records · ${factCount.toLocaleString()} extracted facts${latestLedgerTotal ? ` · ${latestLedgerTotal.toLocaleString()} ledger entities` : ''}`;
  }
  const onboardEv = document.getElementById('onboard-ev-count');
  if (onboardEv) onboardEv.textContent = evCount.toLocaleString();
  const onboardFact = document.getElementById('onboard-fact-count');
  if (onboardFact) onboardFact.textContent = factCount.toLocaleString();
  const onboardLedger = document.getElementById('onboard-ledger-count');
  if (onboardLedger && latestLedgerTotal != null) onboardLedger.textContent = latestLedgerTotal.toLocaleString();
}

const VERIFICATION_BADGES = {
  verified: { label: 'Verified against original', cls: 'low' },
  'ruled-out': { label: 'Ruled out (innocent explanation)', cls: 'low' },
  'foia-pending': { label: 'FOIA pending', cls: 'medium' },
  'ocr-misread': { label: 'Closed: OCR misread', cls: 'low' },
  corrected: { label: 'Corrected', cls: 'low' },
  unsupported: { label: 'Unsupported', cls: 'low' },
  'stale-check': { label: 'Re-verify (stale)', cls: 'medium' },
  'unverified-ocr': { label: 'Unverified (OCR)', cls: 'high' },
  unverified: { label: 'Unverified lead', cls: 'medium' }
};

function discrepancyDetail(item) {
  const evidence = (item.evidence || []).map(entry => {
    const rawUrl = String(entry.url || '');
    const localHref = rawUrl ? `/api/evidence-file?url=${encodeURIComponent(rawUrl)}` : '';
    return `<blockquote>
      <small>${escapeHtml(entry.title || 'Source')}${rawUrl ? ` · <a href="${safeHref(rawUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(rawUrl)}</a>` : ''}${localHref ? ` · <a href="${localHref}" target="_blank" rel="noopener noreferrer">Open preserved copy</a>` : ''}</small><br>
      ${escapeHtml(entry.passage)}
    </blockquote>`;
  }).join('');
  const explanations = (item.explanations || []).map(text => `<li>${escapeHtml(text)}</li>`).join('');
  const verifyHtml = item.id ? `
    <form class="sl-inline-verify-form" data-verify-lead="${escapeHtml(item.id)}" style="margin-top:10px;padding:10px 12px;background:#fff;border:1px solid var(--line);border-radius:4px;">
      <strong style="display:block;margin-bottom:6px;font-size:12px;">Log Verification or Rule-Out Disposition</strong>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;">
        <label style="font-size:11px;">Method
          <select name="method" style="width:100%;padding:5px;font-size:12px;">
            <option value="page-image">Page image / preserved PDF</option>
            <option value="original-record">Official original / certified copy</option>
            <option value="agency-response">Agency written / FOIA response</option>
            <option value="recording">Audio / video recording</option>
          </select>
        </label>
        <label style="font-size:11px;">Outcome / Disposition
          <select name="result" style="width:100%;padding:5px;font-size:12px;">
            <option value="matches">Confirmed against original record</option>
            <option value="ruled-out-innocent">Ruled out via innocent explanation</option>
            <option value="foia-pending">Escalated: FOIA / records request pending</option>
            <option value="ocr-misread">Closed: OCR misread / extraction artifact</option>
            <option value="corrected">Corrected (record differs — enter correction)</option>
            <option value="not-found">Not supported by cited record</option>
          </select>
        </label>
        <label style="font-size:11px;">Reviewer *
          <input name="reviewer" required placeholder="Your name" style="width:100%;padding:5px;font-size:12px;">
        </label>
      </div>
      <div style="display:grid;grid-template-columns:1fr auto;gap:8px;margin-top:8px;align-items:end;">
        <label style="font-size:11px;">Verification / rule-out note *
          <input name="note" required placeholder="What did you compare or which innocent explanation applies?" style="width:100%;padding:5px;font-size:12px;">
        </label>
        <button type="submit" class="quiet-button" style="padding:6px 12px;font-size:12px;">Save check</button>
      </div>
      <input type="hidden" name="corrected_text" value="">
      <span class="verify-status-msg" role="status" style="font-size:11px;display:block;margin-top:4px;"></span>
    </form>
  ` : '';
  return `<details><summary>Show the passages, innocent explanations, and verification log</summary>
    ${evidence}
    <p><strong>Rule out first:</strong></p><ul>${explanations}</ul>
    <p><strong>Next step:</strong> ${escapeHtml(item.next_action || 'Review the source documents.')}</p>
    ${verifyHtml}
    <small style="display:block;margin-top:6px;">This is a lead for review, not a finding. ${item.text_method === 'ocr' ? 'Text was read by OCR and may contain misread characters.' : ''}</small>
  </details>`;
}

function renderDiscrepancyCard(item, displayNum) {
  const severity = (item.severity || 'medium').toLowerCase();
  const severityLabel = severity === 'high' ? 'High' : severity === 'medium' ? 'Medium' : 'Low';
  const isExculpatory = item.kind?.includes('innocence-supporting');
  const vInfo = item.verification ? VERIFICATION_BADGES[item.verification] : null;
  const classOverride = isExculpatory ? 'exculpatory' : (vInfo ? vInfo.cls : (severity === 'high' ? 'high' : severity === 'medium' ? 'medium' : 'low'));
  const badgeText = isExculpatory ? 'Supports innocence' : (vInfo ? `${vInfo.label} · tier ${item.tier || 3}` : (item.lead ? 'Lead · tier ' + item.tier : severityLabel));
  return `
    <article class="${isExculpatory ? 'exculpatory-evidence' : ''}">
      <span class="signal-number">${String(displayNum).padStart(2, '0')}</span>
      <div>
        <strong>${escapeHtml(item.kind?.replace(/[-_]/g, ' ') || 'Review item')}${item.meeting ? ` · ${escapeHtml(item.meeting)}` : ''}</strong>
        <p>${escapeHtml(item.message || item.routing_rationale || 'Review the evidence chain.')}</p>
        ${item.lead ? discrepancyDetail(item) : ''}
      </div>
      <span class="priority ${classOverride}">${escapeHtml(badgeText)}</span>
    </article>
  `;
}

function renderDiscrepancies() {
  const list = document.querySelector('#discrepancy-list');
  const counter = document.querySelector('#discrepancy-count');
  if (!list) return;
  
  if (!liveDiscrepancies.length) {
    counter.textContent = '0 open';
    list.innerHTML = '<article><span class="signal-number">00</span><div><strong>No discrepancies recorded</strong><p>No comparison has been run yet. An empty list does not mean the records are consistent.</p></div><span class="priority medium">Not run</span></article>';
    return;
  }

  // Group recurring rule hits by kind so one noisy rule family never crowds out the top of the queue
  const byKind = new Map();
  liveDiscrepancies.forEach(item => {
    const k = item.kind || 'Other';
    if (!byKind.has(k)) byKind.set(k, []);
    byKind.get(k).push(item);
  });

  const primaryItems = [];
  const overflowByKind = [];
  byKind.forEach((items, k) => {
    primaryItems.push(...items.slice(0, 2));
    if (items.length > 2) {
      overflowByKind.push({ kind: k, items: items.slice(2), total: items.length });
    }
  });

  counter.textContent = `${liveDiscrepancies.length} open leads (${byKind.size} categories)`;
  let idx = 1;
  const primaryHtml = primaryItems.map(item => renderDiscrepancyCard(item, idx++)).join('');
  const overflowHtml = overflowByKind.map(group => `
    <details class="claim-record" style="margin-bottom:10px;background:#faf9f4;">
      <summary style="cursor:pointer;font-weight:bold;font-size:13px;color:var(--teal);">
        ＋ Show ${group.items.length} more "${escapeHtml(group.kind)}" leads (${group.total} total in this category)
      </summary>
      <div style="margin-top:12px;">
        ${group.items.map(item => renderDiscrepancyCard(item, idx++)).join('')}
      </div>
    </details>
  `).join('');

  list.innerHTML = primaryHtml + overflowHtml;
}

function renderRequestTable(requests) {
  const table = document.querySelector('#requests-view tbody');
  if (!table || !requests.length) return;
  table.innerHTML = requests.map(item => `<tr><td><strong>${escapeHtml(item.description)}</strong><small>${escapeHtml(item.date_range || 'Date range not recorded')}</small></td><td>${escapeHtml(item.agency)}</td><td>${escapeHtml(item.custodian || 'Not recorded')}</td><td><span class="table-status review">${escapeHtml(item.status)}</span><small>${escapeHtml(item.deadline ? `Deadline: ${item.deadline}` : 'No deadline recorded')}</small><small>Response files: ${(item.response_evidence_ids || []).length}</small><button class="quiet-button" data-action="link-response-evidence" data-request-id="${escapeHtml(item.id)}">Link response</button></td></tr>`).join('');
}

async function refreshFoiaPlan() {
  const container = document.getElementById('foia-plan');
  if (!container) return;
  const response = await fetch('/api/foia-plan');
  if (!response.ok) { container.innerHTML = '<p>FOIA plan unavailable.</p>'; return; }
  const plan = await response.json();
  container.innerHTML = plan.agencies.map((agency, a) => `
    <details class="foia-agency"${agency.suggestions.some(s => s.basis === 'evidence-indicated') ? ' open' : ''}>
      <summary><strong>${escapeHtml(agency.agency)}</strong> · ${escapeHtml(agency.law)} · ${agency.captured_pages} captured page(s)</summary>
      <p><small>Route: ${escapeHtml(agency.route || 'not recorded')}${agency.law_note ? ' · ' + escapeHtml(agency.law_note) : ''}${agency.source_status === 'verify-official-url' ? ' · Verify the official URL and custodian before filing.' : ''}</small></p>
      ${agency.suggestions.map((item, i) => `
        <article class="foia-item">
          <strong>${escapeHtml(item.document_type)}</strong> <span class="table-status ${item.basis === 'evidence-indicated' ? 'review' : 'sourced'}">${item.basis === 'evidence-indicated' ? 'Indicated by captured pages' : 'Standard record set'}</span>
          <p>${escapeHtml(item.rationale)}</p>
          ${item.evidence.map(e => `<small>${escapeHtml(e.url)}: “…${escapeHtml(e.excerpt)}…”</small>`).join('<br>')}
          <details><summary>Draft request text</summary><p>${escapeHtml(item.draft.request_text)}</p><ul>${item.draft.notes.map(n => `<li>${escapeHtml(n)}</li>`).join('')}</ul></details>
          ${item.already_requested ? '<small>Already in your request log.</small>' : `<button class="text-button" data-foia-agency="${a}" data-foia-item="${i}">＋ Add draft to request log</button>`}
        </article>`).join('')}
    </details>`).join('') || '<p>No agencies in the source registry.</p>';
  container.onclick = async event => {
    const button = event.target.closest('[data-foia-agency]');
    if (!button) return;
    const agency = plan.agencies[Number(button.dataset.foiaAgency)];
    const item = agency.suggestions[Number(button.dataset.foiaItem)];
    button.disabled = true;
    const saved = await fetch('/api/request-queue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      agency: agency.agency, description: item.draft.request_text, date_range: plan.time_range, status: 'draft', jurisdiction: agency.jurisdiction }) });
    if (!saved.ok) { button.disabled = false; alert((await saved.json()).error || 'Could not save draft'); return; }
    button.replaceWith(Object.assign(document.createElement('small'), { textContent: 'Added to request log.' }));
    refreshRequests().catch(() => {});
  };
}

async function refreshRequests() {
  const response = await fetch('/api/request-queue');
  if (!response.ok) throw new Error('Failed to load request log');
  renderRequestTable(await response.json());
  refreshRequestDeadlines().catch(error => console.error('Request deadline refresh failed:', error));
}

async function refreshRequestDeadlines() {
  const response = await fetch('/api/request-deadlines');
  if (!response.ok) throw new Error('Failed to load request deadlines');
  const risks = await response.json();
  let container = document.getElementById('request-deadlines');
  if (!container) {
    container = document.createElement('div');
    container.id = 'request-deadlines';
    container.className = 'research-queue';
    document.querySelector('#requests-view .panel-heading')?.insertAdjacentElement('afterend', container);
  }
  if (!container) return;
  if (!risks.length) {
    container.innerHTML = '<h3>Request deadlines</h3><p>No submitted or pending requests need deadline review.</p>';
    return;
  }
  container.innerHTML = `<h3>Request deadline review · ${risks.length} tracked</h3><ol>${risks.map(risk => `<li><strong>${escapeHtml(risk.agency || 'Agency not recorded')} · ${escapeHtml(risk.level.replace(/-/g, ' '))}</strong><br>${escapeHtml(risk.message)}${Number.isInteger(risk.days_remaining) ? ` ${risk.days_remaining} day${risk.days_remaining === 1 ? '' : 's'} remaining.` : ''}</li>`).join('')}</ol>`;
}

async function submitRequestForm(event) {
  event.preventDefault();
  const response = await fetch('/api/request-queue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.fromEntries(new FormData(event.target))) });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'Request save failed');
  event.target.reset();
  document.getElementById('request-modal').hidden = true;
  await refreshRequests();
  refreshAuditor().catch(error => console.error('Auditor refresh failed:', error));
}

function openResponseEvidenceModal(requestId) {
  const select = document.getElementById('response-evidence-id');
  select.innerHTML = liveEvidenceData.map(item => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.title || 'Untitled evidence')} (${escapeHtml(item.id)})</option>`).join('');
  document.getElementById('response-request-id').value = requestId;
  document.getElementById('response-evidence-modal').hidden = false;
}

async function submitResponseEvidenceForm(event) {
  event.preventDefault();
  const requestId = document.getElementById('response-request-id').value;
  const evidenceId = new FormData(event.target).get('evidence_id');
  const response = await fetch(`/api/requests/${encodeURIComponent(requestId)}/response-evidence`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ evidence_id: evidenceId }) });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'Response linking failed');
  document.getElementById('response-evidence-modal').hidden = true;
  await refreshRequests();
  refreshAuditor().catch(error => console.error('Auditor refresh failed:', error));
}

// Main initialization
fetch('/api/case').then(response => {
  if (!response.ok) throw new Error('API unavailable');
  return response.json();
}).then(async casefile => {
  const [entityResponse, relationshipResponse, sourcesResponse, catalogResponse, discrepancyResponse, evidenceResponse, requestResponse] = await Promise.all([
    fetch('/api/entities'),
    fetch('/api/relationships'),
    fetch('/api/sources'),
    fetch('/api/source-catalog'),
    fetch('/api/discrepancies'),
    fetch('/api/evidence-live'),
    fetch('/api/request-queue')
  ]);
  
  if (!entityResponse.ok || !relationshipResponse.ok) throw new Error('Graph API unavailable');
  
  const liveEntities = await entityResponse.json();
  const liveRelationships = await relationshipResponse.json();
  const caseSources = sourcesResponse.ok ? await sourcesResponse.json() : [];
  if (evidenceResponse.ok) {
    liveEvidenceData = await evidenceResponse.json();
  }
  const sourceById = Object.fromEntries(caseSources.map(s => [s.id, s]));
  
  if (liveEntities.length) {
    nodes = liveEntities.map(entity => {
      const touchingRels = liveRelationships.filter(
        r => r.source_entity_id === entity.id || r.target_entity_id === entity.id
      );
      const hasSourcedRel = touchingRels.some(r => r.evidence_status !== 'unresolved');
      const allRelsUnresolved = touchingRels.length > 0 && touchingRels.every(r => r.evidence_status === 'unresolved');

      const srcIds = new Set();
      touchingRels.forEach(r => {
        try {
          JSON.parse(r.source_ids_json || '[]').forEach(id => srcIds.add(id));
        } catch (e) { /* ignore malformed json */ }
      });

      const nodeSources = [];
      const seenUrls = new Set();
      srcIds.forEach(id => {
        const s = sourceById[id];
        if (!s) return;
        let host = '';
        try { host = new URL(s.url).hostname.replace(/^www\./, ''); } catch (e) { host = ''; }
        const matchingCaptures = host
          ? liveEvidenceData.filter(ev => String(ev.url || '').includes(host))
          : [];
        if (matchingCaptures.length && !allRelsUnresolved) {
          matchingCaptures.slice(0, 4).forEach(ev => {
            if (!seenUrls.has(ev.url)) {
              seenUrls.add(ev.url);
              nodeSources.push([
                ev.title || s.title,
                ev.url,
                `Captured ${(ev.captured_at || '').slice(0, 10) || 'local'} · SHA-256 ${(ev.sha256 || '').slice(0, 12)}`
              ]);
            }
          });
          if (matchingCaptures.length > 4) {
            nodeSources.push([
              `+${matchingCaptures.length - 4} more preserved captures from ${host}`,
              s.url,
              `${matchingCaptures.length} total files in Evidence Index`
            ]);
          }
        } else if (!seenUrls.has(s.url)) {
          seenUrls.add(s.url);
          nodeSources.push([
            s.title || s.id,
            s.url || '',
            `${s.access_method || 'public-portal'}${s.captured_at ? ' · ' + s.captured_at.slice(0, 10) : ''}`
          ]);
        }
      });

      const isLeadNode = entity.status === 'unverified-lead' || allRelsUnresolved || nodeSources.length === 0 || !hasSourcedRel;
      return {
        id: entity.id,
        label: entity.label,
        type: entity.entity_type,
        x: entity.x,
        y: entity.y,
        status: isLeadNode ? 'lead' : 'fact',
        summary: entity.summary || 'No description recorded.',
        tags: [entity.entity_type, isLeadNode ? 'needs-verification' : 'sourced-trail'],
        sources: nodeSources
      };
    });
    edges = liveRelationships.map(relationship => [
      relationship.source_entity_id,
      relationship.target_entity_id,
      relationship.evidence_status === 'unresolved' ? 'lead' : 'fact'
    ]);
    lookup = Object.fromEntries(nodes.map(node => [node.id, node]));
    selected = nodes[0]?.id;
    renderGraph();
    renderDetail(lookup[selected]);
  }
  renderGraphCounts();
  
  if (catalogResponse.ok) {
    const catalog = await catalogResponse.json();
    document.querySelector('#source-count').textContent = `${catalog.length} source families`;
    document.querySelector('#source-catalog-body').innerHTML = catalog.map(source => 
      `<tr><td><strong>${escapeHtml(source.label)}</strong><small>${escapeHtml(source.id)}</small></td><td>${escapeHtml(source.category)}</td><td><span class="table-status review">${escapeHtml(source.access)}</span>${source.access_method ? `<small>${escapeHtml(source.access_method)}</small>` : ''}</td><td>${escapeHtml(source.discovery)}${source.coverage_limit ? `<small>${escapeHtml(source.coverage_limit)}</small>` : ''}</td><td>${escapeHtml(source.request_route)}${source.access_note ? `<small>${escapeHtml(source.access_note)}</small>` : ''}</td></tr>`
    ).join('');
  }
  
  Promise.all([
    fetch('/api/status').then(r => r.ok ? r.json() : null).catch(() => null),
    fetch('/api/ledger/stats').then(r => r.ok ? r.json() : null).catch(() => null)
  ]).then(([s, lStats]) => {
    const ledgerTotal = lStats && lStats.entities_by_kind
      ? Object.values(lStats.entities_by_kind).reduce((a, b) => a + Number(b || 0), 0)
      : null;
    renderWorkingSet(s, ledgerTotal);
  });
  if (discrepancyResponse.ok) {
    liveDiscrepancies = await discrepancyResponse.json();
    renderDiscrepancies();
  }
  
  if (liveEvidenceData.length) {
    renderEvidenceTable();
    renderCoverage();
    renderWorkingSet(latestStatusCounts, latestLedgerTotal);
  }

  initFacts();
  initSearch().catch(error => console.error('Search init failed:', error));
  refreshFoiaPlan().catch(error => console.error('FOIA plan failed:', error));
  refreshClaims().catch(error => console.error('Claims refresh failed:', error));
  refreshCollectionAudit().catch(error => console.error('Collection audit refresh failed:', error));
  refreshSearchHistory();
  refreshSourceChanges().catch(error => console.error('Source change refresh failed:', error));
  refreshTimeline().catch(error => console.error('Timeline refresh failed:', error));
  refreshAuditor().catch(error => console.error('Auditor refresh failed:', error));
  
  if (requestResponse.ok) {
    const requests = await requestResponse.json();
    renderRequestTable(requests);
    refreshRequestDeadlines().catch(error => console.error('Request deadline refresh failed:', error));
  }
  
  document.querySelector('.topbar .eyebrow').textContent = `CASEFILE / ${casefile.title.toUpperCase()}`;
  document.querySelector('.notice p').innerHTML = '<strong>Live casefile connected.</strong> All evidence, relationships, and discrepancies update in real-time from your local workspace.';
}).catch(error => {
  console.error('Initialization failed:', error);
  const banner = document.createElement('div');
  banner.setAttribute('role', 'alert');
  banner.style.cssText = 'padding:10px 16px;background:#7a1f1f;color:#fff;font:14px sans-serif';
  banner.textContent = `Live data failed to load: ${error.message}. Is the server running with an imported casefile?`;
  document.body.prepend(banner);
});

// Cleaner event delegation
function initializeUi() {
  initModals();
  document.addEventListener('click', event => {
    if (event.target.closest('[data-action="add-evidence"]')) openEvidenceModal();
    const reviewButton = event.target.closest('[data-action="review-claim"]');
    if (reviewButton) {
      document.getElementById('review-claim-id').value = reviewButton.dataset.claimId;
      document.getElementById('review-modal').hidden = false;
    }
    const responseButton = event.target.closest('[data-action="link-response-evidence"]');
    if (responseButton) openResponseEvidenceModal(responseButton.dataset.requestId);
    const compareButton = event.target.closest('[data-action="compare-source"]');
    if (compareButton) showSourceDiff(compareButton.dataset.sourceUrl, compareButton.dataset.diffTarget).catch(error => alert(`Error: ${error.message}`));
    const viewButton = event.target.closest('[data-open-view]');
    if (viewButton) document.querySelector(`.nav-item[data-view="${viewButton.dataset.openView}"]`)?.click();
    if (event.target.closest('#requests-view .text-button')) {
      document.getElementById('request-modal').hidden = false;
    }
  });

  document.addEventListener('submit', async event => {
    const verifyForm = event.target.closest('form[data-verify-lead]');
    if (!verifyForm) return;
    event.preventDefault();
    const leadId = verifyForm.getAttribute('data-verify-lead');
    const msg = verifyForm.querySelector('.verify-status-msg');
    const data = Object.fromEntries(new FormData(verifyForm).entries());
    if (data.result === 'corrected' && !data.corrected_text) {
      const corr = prompt('Enter the corrected value/text exactly as it appears in the original record:');
      if (!corr) return;
      data.corrected_text = corr;
    }
    try {
      const r = await fetch(`/api/discrepancies/${encodeURIComponent(leadId)}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      const payload = await r.json();
      if (!r.ok) throw new Error(payload.error || 'Verification save failed');
      if (msg) msg.textContent = 'Verification disposition saved.';
      await refreshDiscrepancies();
    } catch (err) {
      if (msg) msg.textContent = `Error: ${err.message}`;
    }
  });
  
  // Navigation
  document.querySelectorAll('.nav-item').forEach(button => {
    button.addEventListener('click', () => {
      const view = button.dataset.view;
      document.querySelectorAll('.nav-item').forEach(item => item.classList.remove('active'));
      button.classList.add('active');
      
      document.querySelectorAll('.view').forEach(v => {
        if (view === 'map') {
          v.hidden = !(v.id === 'map-view' || v.classList.contains('bottom-grid'));
        } else {
          v.hidden = v.id !== `${view}-view`;
        }
      });
      
      const titles = { map: 'Connection map', evidence: 'Evidence index', claims: 'Claims ledger', matrix: 'Accountability matrix', audit: 'Collection audit', changes: 'Source changes', timeline: 'Chronology', facts: 'Facts', auditor: 'Integrity auditor', requests: 'Records requests', protocol: 'Audit protocol', sources: 'Source catalog' };
      document.querySelector('h1').textContent = titles[view] || 'Signal Ledger';
      if (view === 'matrix') refreshAccountabilityMatrix();
      if (view === 'timeline') refreshTimeline().catch(error => {
        document.getElementById('timeline-list').textContent = `Could not load chronology: ${error.message}`;
      });
    });
  });
  
  // Import records
  document.querySelector('#import-records')?.addEventListener('click', () => document.querySelector('#record-file').click());
  document.querySelector('#record-file')?.addEventListener('change', async event => {
    const file = event.target.files[0];
    if (!file) return;
    try {
      const imported = JSON.parse(await file.text());
      if (!Array.isArray(imported.nodes)) throw new Error('JSON must contain a nodes array.');
      nodes = imported.nodes;
      edges = Array.isArray(imported.edges) ? imported.edges : [];
      lookup = Object.fromEntries(nodes.map(node => [node.id, node]));
      selected = nodes[0]?.id;
      renderGraph();
      renderDetail(lookup[selected]);
      renderGraphCounts();
    } catch (error) {
      alert(`Import failed: ${error.message}`);
    }
  });
  
  // Evidence modal
  document.getElementById('add-evidence-button')?.addEventListener('click', openEvidenceModal);
  document.getElementById('evidence-form')?.addEventListener('submit', submitEvidenceForm);
  document.getElementById('preserve-file-button')?.addEventListener('click', () => document.getElementById('evidence-file').click());
  document.getElementById('evidence-file')?.addEventListener('change', event => preserveSelectedFile(event).catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('add-claim-button')?.addEventListener('click', () => { document.getElementById('claim-modal').hidden = false; });
  document.getElementById('claim-form')?.addEventListener('submit', event => submitClaimForm(event).catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('ask-records-form')?.addEventListener('submit', event => askRecords(event));
  document.querySelector('[data-action="close-claim-modal"]')?.addEventListener('click', () => { document.getElementById('claim-modal').hidden = true; });
  document.querySelector('[data-action="close-review-modal"]')?.addEventListener('click', () => { document.getElementById('review-modal').hidden = true; });
  document.querySelector('[data-action="close-request-modal"]')?.addEventListener('click', () => { document.getElementById('request-modal').hidden = true; });
  document.querySelector('[data-action="close-response-evidence-modal"]')?.addEventListener('click', () => { document.getElementById('response-evidence-modal').hidden = true; });
  document.getElementById('review-form')?.addEventListener('submit', event => submitReviewForm(event).catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('request-form')?.addEventListener('submit', event => submitRequestForm(event).catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('response-evidence-form')?.addEventListener('submit', event => submitResponseEvidenceForm(event).catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('create-backup-button')?.addEventListener('click', () => createVerifiedBackup().catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('harden-evidence-button')?.addEventListener('click', () => hardenEvidenceAccess().catch(error => alert(`Error: ${error.message}`)));
  document.getElementById('run-autopopulate')?.addEventListener('click', async event => {
    const button = event.currentTarget;
    button.disabled = true;
    button.textContent = 'Indexing and comparing...';
    try {
      const response = await fetch('/api/autopopulate', { method: 'POST' });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Autopopulate failed');
      await refreshAfterAutopopulate();
      alert(describeAutopopulate(payload.summary));
    } catch (error) {
      alert(`Error: ${error.message}`);
    } finally {
      button.disabled = false;
      button.textContent = 'Index and compare collected pages';
    }
  });
  document.getElementById('statement-form')?.addEventListener('submit', async event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const isReference = data.is_reference === 'on';
    const body = isReference
      ? { url: data.url, outlet: data.platform, published: data.posted, topic: data.author, summary: data.quote }
      : { url: data.url, author: data.author, role: data.role, platform: data.platform, posted: data.posted, quote: data.quote };
    try {
      const response = await fetch(isReference ? '/api/references' : '/api/statements', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Save failed');
      if (!isReference) {
        const comparison = await fetch('/api/autopopulate', { method: 'POST' });
        if (!comparison.ok) throw new Error('Statement saved, but comparison failed; run indexing and comparison again.');
        await refreshStatementTimeline();
      }
      event.currentTarget.reset();
      alert(isReference ? 'Citation saved.' : 'Statement saved and compared. Review the statement timeline and original sources.');
    } catch (error) {
      alert(`Error: ${error.message}`);
    }
  });
  document.getElementById('build-lead-report')?.addEventListener('click', async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      const response = await fetch('/api/report');
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Report failed');
      document.getElementById('lead-report').textContent = payload.markdown;
      document.getElementById('lead-report-download').href = URL.createObjectURL(new Blob([payload.markdown], { type: 'text/markdown' }));
      document.getElementById('lead-report-panel').hidden = false;
    } catch (error) {
      alert(`Error: ${error.message}`);
    } finally {
      button.disabled = false;
    }
  });
  document.getElementById('collection-scope')?.addEventListener('submit', event => runApprovedCollection(event).catch(error => {
    document.getElementById('collection-job-status').textContent = `Pipeline error: ${error.message}`;
  }));
  document.getElementById('historical-archive-form')?.addEventListener('submit', event => searchHistoricalArchives(event));
  
  // Top-bar "＋ Collect public sources" button & remaining workspace shortcut buttons
  document.getElementById('trigger-collection-button')?.addEventListener('click', () => {
    const auditNav = document.querySelector('.nav-item[data-view="audit"]');
    const alreadyOnAudit = auditNav?.classList.contains('active');
    auditNav?.click();
    const form = document.getElementById('collection-scope');
    if (alreadyOnAudit && form) {
      form.requestSubmit();
    } else if (form) {
      form.scrollIntoView({ behavior: 'smooth', block: 'start' });
      document.getElementById('collection-city')?.focus();
    }
  });

  document.querySelector('.case-action')?.addEventListener('click', () => {
    document.querySelector('.nav-item[data-view="audit"]')?.click();
    document.getElementById('collection-scope')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    document.getElementById('collection-city')?.focus();
  });

  document.querySelector('.map-footer .text-button')?.addEventListener('click', () => {
    openEvidenceModal();
  });

  document.querySelector('.sidebar-footer .icon-button')?.addEventListener('click', () => {
    document.querySelector('.nav-item[data-view="auditor"]')?.click();
  });

  document.querySelector('.coverage-panel .icon-button')?.addEventListener('click', () => {
    document.querySelector('.nav-item[data-view="evidence"]')?.click();
  });

  // Close notice
  document.querySelectorAll('.close-notice').forEach(btn => {
    btn.addEventListener('click', () => btn.closest('.notice').remove());
  });
}

initializeUi();
