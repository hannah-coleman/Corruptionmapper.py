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
const LEVELS = {
  verified: 'Verified',
  'ruled-out': 'Ruled out (innocent explanation)',
  'foia-pending': 'FOIA pending',
  'ocr-misread': 'Closed (OCR misread)',
  corrected: 'Corrected',
  unsupported: 'Not supported',
  'stale-check': 'Re-verify',
  'unverified-ocr': 'Unverified (OCR)',
  unverified: 'Unverified'
};
const METHODS = {'page-image': 'Page image / original PDF', 'original-record': 'Official original or certified copy', recording: 'Recording', 'agency-response': 'Agency written response'};
const RESULTS = {
  matches: 'Confirmed against original record (the record says what the lead says)',
  'ruled-out-innocent': 'Ruled out via innocent explanation (documented or routine reason)',
  'foia-pending': 'Escalated: FOIA / public records request pending',
  'ocr-misread': 'Closed: OCR misread or extraction artifact',
  corrected: 'The record differs (enter the correction)',
  'not-found': 'The record does not support the lead'
};

function select(name, options) {
  return el('select', {name}, Object.entries(options).map(([v, label]) => el('option', {value: v}, [t(label)])));
}
function field(label, input) { return el('label', {}, [t(label), input]); }

function verifyForm(lead, reload) {
  const form = el('form');
  const msg = el('span', {role: 'status'});
  form.append(field('How did you check?', select('method', METHODS)), field('Result', select('result', RESULTS)),
    field('Your name', el('input', {name: 'reviewer', required: ''})), field('Page or location', el('input', {name: 'page'})),
    field('What exactly did you compare? *', el('textarea', {name: 'note', required: ''})),
    field('Correction (if the record differs)', el('input', {name: 'corrected_text'})),
    field('Contrary evidence or other explanation', el('input', {name: 'counter_evidence'})),
    el('button', {}, [t('Save check')]), msg);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    try {
      await api(`/api/discrepancies/${encodeURIComponent(lead.id)}/verify`, {method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(form).entries())), headers: {'Content-Type': 'application/json'}});
      reload();
    } catch (err) { msg.textContent = err.message; }
  });
  return form;
}

function renderAccountability(report) {
  const flagsBox = document.getElementById('accountability-flags');
  const tbody = document.getElementById('pdf-crumb-body');
  const countEl = document.getElementById('pdf-crumb-count');
  const flags = report?.flags || [];
  const pdfs = report?.pdfs || [];

  if (countEl) countEl.textContent = String(pdfs.length);
  if (flagsBox) {
    flagsBox.replaceChildren(...(flags.length ? flags.map(flag => el('article', {}, [
      el('span', {class: 'tag'}, [t(flag.kind)]), t(' '), el('strong', {}, [t(flag.message)]),
      ...(flag.facts || []).map(f => el('blockquote', {}, [t(f.passage), el('br'), el('small', {}, [sourceLink((f.source && f.source.ref) || '', (f.source && (f.source.title || f.source.ref)) || '')])])),
      el('div', {}, [t('Possible innocent explanations: ' + (flag.innocent_explanations || []).join(' '))]),
      el('div', {}, [t('Next step: ' + (flag.next_action || ''))])
    ])) : [el('p', {}, [t('No accountability, sequence, cohort, or PDF metadata discrepancies detected so far.')])]));
  }
  if (tbody) {
    tbody.replaceChildren(...(pdfs.length ? pdfs.map(pdf => {
      const hasFlag = (pdf.flags || []).length > 0;
      const pillClass = hasFlag ? 'pill-flag' : 'pill-ok';
      const pillLabel = hasFlag ? `${pdf.flags.length} flag (${pdf.flags.map(f => f.kind).join(', ')})` : 'Consistent';
      const producerAuthor = [pdf.producer, pdf.author].filter(Boolean).join(' / ') || 'none recorded';
      return el('tr', {}, [
        el('td', {}, [sourceLink(pdf.url || pdf.path)]),
        el('td', {}, [t(pdf.expected_date || '-')]),
        el('td', {}, [t(pdf.creation_date || 'missing')]),
        el('td', {}, [t(pdf.mod_date || 'missing')]),
        el('td', {}, [t(producerAuthor)]),
        el('td', {}, [el('span', {class: pillClass}, [t(pillLabel)])])
      ]);
    }) : [el('tr', {}, [el('td', {colspan: '6'}, [t('No collected PDFs found in evidence manifests yet.')])])]));
  }
}

let PROFILE_DATA = {profiles: [], anomalies: [], counts: {}};
let THREAD_DATA = {threads: [], condemned_properties: [], graph: {nodes: [], edges: []}};
let PROFILE_CATEGORY = 'all';
let PROFILE_FILTER = '';

function openEntityByName(rawName) {
  const clean = String(rawName || '').replace(/\s*\([^)]*\)\s*$/, '').trim();
  if (!clean) return;
  const low = clean.toLowerCase();
  const profiles = PROFILE_DATA.profiles || [];
  const exact = profiles.find(p => p.name.toLowerCase() === low || p.id.toLowerCase() === low);
  const partial = exact || profiles.find(p => p.name.toLowerCase().includes(low) || low.includes(p.name.toLowerCase()));
  if (partial) {
    renderSpotlight(partial);
    return;
  }
  if (window.openSignalAssistant) {
    window.openSignalAssistant(`Break down ${clean}`);
  } else {
    window.location.href = `/ledger.html?q=${encodeURIComponent(clean)}`;
  }
}

function selectGraphNode(graph, pos, edges, node) {
  const detail = document.getElementById('graph-node-detail');
  renderNetworkGraph(graph, node.id);
  if (!detail) return;
  const connected = edges.filter(e => e.source === node.id || e.target === node.id);
  const listItems = connected.length
    ? connected.map(e => {
        const otherId = e.source === node.id ? e.target : e.source;
        const otherNode = pos[otherId]?.node;
        const otherLabel = otherNode?.label || otherId;
        const neighborBtn = el('button', {type: 'button', class: 'co-pill'}, [t(otherLabel)]);
        neighborBtn.addEventListener('click', () => {
          if (otherNode) selectGraphNode(graph, pos, edges, otherNode);
          else openEntityByName(otherLabel);
        });
        return el('li', {style: 'margin:4px 0;'}, [
          t(`${e.relation} → `),
          neighborBtn,
          t(' '),
          ...(e.evidence ? [el('small', {}, [t('('), sourceLink(e.evidence), t(')')])] : [])
        ]);
      })
    : [el('li', {}, [t('No direct cross-node edges rendered; click Inspect Dossier below.')])];

  const dossierBtn = el('button', {type: 'button', class: 'secondary', style: 'padding:4px 10px;font-size:11.5px;'}, [t('Inspect Dossier Below')]);
  dossierBtn.addEventListener('click', () => openEntityByName(node.label));

  const explainBtn = el('button', {type: 'button', class: 'sl-explain-btn'}, [t('Break It Down (5W1H & Questions)')]);
  explainBtn.addEventListener('click', () => {
    if (window.openSignalAssistant) window.openSignalAssistant(`Break down ${node.label}`);
  });

  const ledgerLink = el('a', {
    href: `/ledger.html?q=${encodeURIComponent(node.label.replace(/\s*\([^)]*\)\s*$/, ''))}`,
    class: 'quiet-button',
    style: 'padding:4px 10px;font-size:11.5px;text-decoration:none;display:inline-block;'
  }, [t('Open in Ledger Search →')]);

  detail.replaceChildren(
    el('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;'}, [
      el('div', {}, [
        el('strong', {}, [t(`${node.label} [${node.group} · ${node.tier}]`)]),
        t(node.metric ? ` — ${node.metric}` : '')
      ]),
      el('div', {style: 'display:flex;gap:6px;flex-wrap:wrap;align-items:center;'}, [dossierBtn, explainBtn, ledgerLink])
    ]),
    el('ul', {style: 'margin:8px 0 0;'}, listItems)
  );
}

const SVG_NS = 'http://www.w3.org/2000/svg';
const GROUP_COLORS = {
  official: '#54b8a6',
  council: '#e5b85c',
  bank: '#e06d53',
  nonprofit: '#9d8df1',
  property: '#f28f6b',
  federal: '#64b5f6'
};
const GROUP_COLUMNS = {
  council: 130,
  official: 320,
  bank: 500,
  nonprofit: 530,
  federal: 740,
  property: 830
};

function svgEl(tag, attrs = {}) {
  const n = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, String(v)));
  return n;
}

function renderNetworkGraph(graph, activeId = '') {
  const svg = document.getElementById('network-svg');
  const detail = document.getElementById('graph-node-detail');
  if (!svg) return;
  const nodes = (graph && graph.nodes) || [];
  const edges = (graph && graph.edges) || [];
  if (!nodes.length) {
    svg.replaceChildren();
    if (detail) detail.textContent = 'No connected graph nodes extracted yet.';
    return;
  }

  // Group nodes cleanly into deterministic vertical columns
  const buckets = {council: [], official: [], bank: [], nonprofit: [], federal: [], property: []};
  nodes.forEach(n => (buckets[n.group] || buckets.official).push(n));

  const pos = {};
  Object.entries(buckets).forEach(([group, list]) => {
    const x = GROUP_COLUMNS[group] || 480;
    let yOffset = 38;
    let span = 470;
    if (group === 'bank') { yOffset = 46; span = 120; }
    else if (group === 'nonprofit') { yOffset = 200; span = 300; }
    else if (group === 'federal') { yOffset = 40; span = 220; }
    else if (group === 'property') { yOffset = 285; span = 230; }
    const step = list.length > 1 ? span / (list.length - 1) : 0;
    list.forEach((node, idx) => {
      pos[node.id] = {x, y: list.length === 1 ? yOffset + span / 2 : yOffset + step * idx, node};
    });
  });

  const children = [];
  const relatedEdgeNodes = new Set();
  if (activeId) {
    edges.forEach(e => {
      if (e.source === activeId) relatedEdgeNodes.add(e.target);
      if (e.target === activeId) relatedEdgeNodes.add(e.source);
    });
  }

  edges.forEach(edge => {
    const a = pos[edge.source];
    const b = pos[edge.target];
    if (!a || !b) return;
    const isHot = activeId && (edge.source === activeId || edge.target === activeId);
    const midX = (a.x + b.x) / 2;
    const pathD = `M ${a.x} ${a.y} Q ${midX} ${(a.y + b.y) / 2 - 18} ${b.x} ${b.y}`;
    children.push(svgEl('path', {
      d: pathD,
      fill: 'none',
      stroke: isHot ? '#f5b942' : '#3a5758',
      'stroke-width': isHot ? '2.4' : '1.2',
      'stroke-opacity': !activeId || isHot ? '0.88' : '0.25'
    }));
  });

  nodes.forEach(node => {
    const p = pos[node.id];
    if (!p) return;
    const isSelected = activeId === node.id;
    const isNeighbor = relatedEdgeNodes.has(node.id);
    const dimmed = activeId && !isSelected && !isNeighbor;
    const color = GROUP_COLORS[node.group] || '#54b8a6';
    const g = svgEl('g', {style: `cursor:pointer;opacity:${dimmed ? 0.32 : 1};`});
    g.append(svgEl('circle', {
      cx: p.x,
      cy: p.y,
      r: isSelected ? 11 : 8,
      fill: color,
      stroke: isSelected ? '#ffffff' : '#0b1617',
      'stroke-width': isSelected ? 2.5 : 1.5
    }));
    const label = svgEl('text', {
      x: p.x + 12,
      y: p.y + 4,
      fill: isSelected ? '#ffffff' : '#dbe5e1',
      'font-size': '10.5',
      'font-family': 'Arial, sans-serif'
    });
    label.textContent = node.label.length > 34 ? node.label.slice(0, 32) + '...' : node.label;
    g.append(label);
    g.addEventListener('click', () => {
      selectGraphNode(graph, pos, edges, node);
    });
    children.push(g);
  });

  svg.replaceChildren(...children);
}

function renderThreads(data) {
  const box = document.getElementById('investigation-threads');
  if (!box) return;
  const threads = (data && data.threads) || [];
  box.replaceChildren(...(threads.length ? threads.map(th => {
    const explainBtn = el('button', {type: 'button', class: 'sl-explain-btn', style: 'margin-left:8px;'}, [t('Break It Down (Who · What · Why & Questions to Ask)')]);
    explainBtn.addEventListener('click', () => {
      if (window.openSignalAssistant) {
        window.openSignalAssistant({kind: 'thread', id: th.id || th.title, label: th.title});
      }
    });
    const entityPills = (th.entities || []).map(entName => {
      const pill = el('button', {type: 'button', class: 'co-pill'}, [t(entName)]);
      pill.addEventListener('click', () => openEntityByName(entName));
      return pill;
    });
    return el('article', {class: 'thread-card'}, [
      el('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;'}, [
        el('div', {}, [el('span', {class: 'tag'}, [t(th.tier_scope)]), t(' '), el('strong', {}, [t(th.title)])]),
        explainBtn
      ]),
      el('p', {}, [t(th.summary)]),
      ...(entityPills.length ? [el('div', {style: 'margin:8px 0;'}, [el('strong', {style: 'font-size:12px;'}, [t('Click any involved entity to inspect: ')]), ...entityPills])] : []),
      ...(th.evidence || []).slice(0, 5).map(ev => el('blockquote', {}, [
        el('strong', {}, [t((ev.label || 'record') + ': ')]), t(ev.passage || ''),
        ...(ev.source ? [el('br'), el('small', {}, [sourceLink(ev.source)])] : [])
      ])),
      el('div', {}, [t('Possible innocent explanations: ' + (th.innocent_explanations || []).join(' '))]),
      el('div', {}, [t('Next step: ' + (th.next_action || ''))])
    ]);
  }) : [el('p', {}, [t(data?.note || 'No active investigation threads assembled yet.')])]));
}

function safeUrl(raw) {
  if (!raw || typeof raw !== 'string') return '';
  try {
    const parsed = new URL(raw);
    return (parsed.protocol === 'https:' || parsed.protocol === 'http:') ? parsed.href : '';
  } catch (e) {
    return '';
  }
}

function sourceLink(rawUrl, labelText = '') {
  const urlStr = String(rawUrl || '').trim();
  if (!urlStr) return t('');
  const href = safeUrl(urlStr);
  const display = labelText || urlStr;
  const localHref = `/api/evidence-file?url=${encodeURIComponent(urlStr)}`;
  if (href) {
    return el('span', {}, [
      el('a', {href, target: '_blank', rel: 'noopener noreferrer'}, [t(display)]),
      t(' · '),
      el('a', {href: localHref, target: '_blank', rel: 'noopener noreferrer'}, [t('Open preserved copy')])
    ]);
  }
  if (urlStr.startsWith('evidence/') || urlStr.endsWith('.pdf') || urlStr.endsWith('.bin') || urlStr.endsWith('.html')) {
    return el('a', {href: localHref, target: '_blank', rel: 'noopener noreferrer'}, [t(display)]);
  }
  return t(display);
}

function formatMoney(n) {
  if (n == null || n === '' || Number.isNaN(Number(n))) return '';
  return '$' + Number(n).toLocaleString(undefined, {maximumFractionDigits: 2});
}

function summarizeMetrics(p) {
  const m = p.metrics || {};
  const parts = [];
  if (m.meetings_present != null || m.meetings_absent != null) {
    parts.push(`Present ${m.meetings_present || 0} / Absent ${m.meetings_absent || 0}`);
  }
  if (m.motions_made || m.motions_seconded) {
    parts.push(`Motions ${m.motions_made || 0}, Seconds ${m.motions_seconded || 0}`);
  }
  if (m.votes_yes || m.votes_no || m.votes_abstain) {
    parts.push(`Votes Y:${m.votes_yes || 0} N:${m.votes_no || 0} A:${m.votes_abstain || 0}`);
  }
  if (m.bank_signatory && m.bank_signatory.length) {
    parts.push(`CD/Bank Signer: ${m.bank_signatory.join(', ')}`);
  }
  if (m.authored_pdfs && m.authored_pdfs.length) {
    parts.push(`Authored PDFs: ${m.authored_pdfs.length}`);
  }
  if (m.latest_revenue != null) {
    parts.push(`990 Rev ${formatMoney(m.latest_revenue)}${m.officer_comp ? ' (Ofcr ' + formatMoney(m.officer_comp) + ')' : ''}`);
  }
  if (m.award_count != null) {
    parts.push(`${m.award_count} Fed Award(s): ${formatMoney(m.total_amount)}`);
  }
  return parts.join(' · ') || 'Indexed directory / search record';
}

function renderSpotlight(p) {
  const box = document.getElementById('profile-spotlight');
  if (!box) return;
  if (!p) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  const closeBtn = el('button', {type: 'button', class: 'secondary'}, [t('Close Dossier')]);
  closeBtn.addEventListener('click', () => { box.hidden = true; });
  const explainBtn = el('button', {type: 'button', class: 'sl-explain-btn'}, [t('Break It Down (Who · What · Why & Questions)')]);
  explainBtn.addEventListener('click', () => {
    if (window.openSignalAssistant) window.openSignalAssistant(`Break down ${p.name}`);
  });

  const ids = p.identifiers || {};
  const idLines = Object.entries(ids).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`);
  const coPills = (p.co_occurrences || []).length
    ? p.co_occurrences.map(co => {
        const btn = el('button', {type: 'button', class: 'co-pill'}, [t(`${co.name} (${co.count} · ${co.shared_via})`)]);
        btn.addEventListener('click', () => {
          const found = PROFILE_DATA.profiles.find(x => x.id === co.id || x.name.toLowerCase() === co.name.toLowerCase());
          if (found) renderSpotlight(found);
        });
        return btn;
      })
    : [t('No shared document or address co-occurrences yet.')];

  const mentionsList = (p.mentions || []).length
    ? p.mentions.map(m => el('blockquote', {}, [
        el('strong', {}, [sourceLink(m.url, m.title || m.url)]), el('br'),
        t(m.excerpt), el('br'),
        el('small', {}, [sourceLink(m.url)])
      ]))
    : [el('p', {}, [t('No verbatim matches in currently captured documents. Use the 5-tier lookup links below to check state/federal portals.')])];

  const discList = (p.linked_discrepancies || []).length
    ? p.linked_discrepancies.map(d => el('li', {}, [el('span', {class: 'pill-flag'}, [t(d.kind)]), t(' ' + d.message)]))
    : [el('li', {}, [t('No open flagged discrepancies naming this record.')])];

  const linkCards = (p.hierarchy_links || []).map(link => {
    const href = safeUrl(link.url);
    const titleNode = href
      ? el('a', {href, target: '_blank', rel: 'noopener noreferrer'}, [el('strong', {}, [t(link.source)])])
      : el('strong', {}, [t(link.source)]);
    return el('div', {class: 'tier-link-card'}, [
      el('span', {class: 'tag'}, [t(`${link.tier} · ${link.access_mode}`)]), t(' '),
      titleNode,
      el('div', {}, [t(link.hint)])
    ]);
  });

  box.replaceChildren(
    el('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;'}, [
      el('div', {}, [
        el('span', {class: 'tag'}, [t(`${p.category} · tier: ${p.tier}`)]),
        ...(p.user_searched ? [t(' '), el('span', {class: 'pill-ok'}, [t('Pinned Search')])] : []),
        el('h3', {style: 'margin-top:6px;'}, [t(p.name)])
      ]),
      el('div', {style: 'display:flex;gap:8px;'}, [explainBtn, closeBtn])
    ]),
    el('div', {class: 'dossier-meta-grid'}, [
      el('div', {class: 'dossier-subcard'}, [
        el('strong', {}, [t('Roles, Departments & Contact')]),
        el('div', {}, [t((p.roles || []).join('; ') || 'No role recorded')]),
        ...(p.departments && p.departments.length ? [el('div', {}, [t('Depts: ' + p.departments.join(', '))])] : []),
        ...(p.emails && p.emails.length ? [el('div', {}, [t('Email: ' + p.emails.join(', '))])] : []),
        ...(p.phones && p.phones.length ? [el('div', {}, [t('Phone: ' + p.phones.join(', '))])] : []),
        ...(p.addresses && p.addresses.length ? [el('div', {}, [t('Address: ' + p.addresses.join(' | '))])] : [])
      ]),
      el('div', {class: 'dossier-subcard'}, [
        el('strong', {}, [t('Pattern of Practice & Filings')]),
        el('div', {}, [t(summarizeMetrics(p))]),
        ...(idLines.length ? [el('div', {}, [t(idLines.join(' · '))])] : []),
        ...(p.notes ? [el('div', {}, [t('Notes: ' + p.notes)])] : [])
      ]),
      el('div', {class: 'dossier-subcard'}, [
        el('strong', {}, [t('Commonalities (Click to Cross-Reference)')]),
        el('div', {}, coPills)
      ])
    ]),
    ...(p.anomalies && p.anomalies.length ? [
      el('div', {style: 'margin:10px 0;'}, [
        el('strong', {}, [t('Detected Role / Metadata / Address Leads:')]),
        el('ul', {}, p.anomalies.map(a => el('li', {}, [el('span', {class: 'pill-flag'}, [t('Lead')]), t(' ' + a)])))
      ])
    ] : []),
    el('details', {open: ''}, [
      el('summary', {}, [el('strong', {}, [t(`Document Hits (${p.document_count || 0}) & Linked Discrepancies (${(p.linked_discrepancies || []).length})`)])]),
      el('ul', {}, discList),
      ...mentionsList
    ]),
    el('details', {open: ''}, [
      el('summary', {}, [el('strong', {}, [t('5-Tier Lawful Hierarchy Search Links (CourtConnect, AR SOS, Ethics, USAspending, 990s)')])]),
      el('div', {class: 'tier-links-grid'}, linkCards)
    ])
  );
  box.scrollIntoView({behavior: 'smooth', block: 'nearest'});
}

function renderProfiles() {
  const anomaliesBox = document.getElementById('profile-anomalies');
  const anomalyCount = document.getElementById('profile-anomaly-count');
  const tbody = document.getElementById('profile-table-body');
  const anomalies = PROFILE_DATA.anomalies || [];
  const all = PROFILE_DATA.profiles || [];

  if (anomalyCount) anomalyCount.textContent = String(anomalies.length);
  if (anomaliesBox) {
    anomaliesBox.replaceChildren(...(anomalies.length ? anomalies.map(a => {
      const involved = a.names && a.names.length ? a.names : (a.name ? [a.name] : []);
      const pills = involved.map(nm => {
        const b = el('button', {type: 'button', class: 'co-pill'}, [t(nm)]);
        b.addEventListener('click', () => openEntityByName(nm));
        return b;
      });
      const askBtn = el('button', {type: 'button', class: 'sl-explain-btn'}, [t('Break It Down (5W1H)')]);
      askBtn.addEventListener('click', () => {
        const target = involved[0] || a.message;
        if (window.openSignalAssistant) window.openSignalAssistant(`Break down ${target}`);
      });
      return el('article', {}, [
        el('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;'}, [
          el('div', {}, [el('span', {class: 'tag'}, [t(a.kind)]), t(' '), el('strong', {}, [t(a.message)])]),
          askBtn
        ]),
        ...(pills.length ? [el('div', {style: 'margin:6px 0;'}, [t('Inspect involved record: '), ...pills])] : []),
        el('div', {}, [t('Source: '), sourceLink(a.source || '')]),
        el('div', {}, [t('Possible innocent explanations: ' + (a.innocent_explanations || []).join(' '))]),
        el('div', {}, [t('Next step: ' + (a.next_action || ''))])
      ]);
    }) : [el('p', {}, [t('No multi-role or shared-address patterns extracted yet.')])]));
  }

  let filtered = all;
  if (PROFILE_CATEGORY !== 'all') {
    if (PROFILE_CATEGORY === 'anomalies') filtered = all.filter(p => (p.anomalies || []).length > 0);
    else if (PROFILE_CATEGORY === 'searched') filtered = all.filter(p => p.user_searched);
    else filtered = all.filter(p => p.category === PROFILE_CATEGORY);
  }
  const q = PROFILE_FILTER.trim().toLowerCase();
  if (q) {
    filtered = filtered.filter(p =>
      p.name.toLowerCase().includes(q)
      || (p.roles || []).join(' ').toLowerCase().includes(q)
      || (p.departments || []).join(' ').toLowerCase().includes(q)
      || (p.addresses || []).join(' ').toLowerCase().includes(q)
      || JSON.stringify(p.identifiers || {}).toLowerCase().includes(q)
    );
  }

  if (tbody) {
    tbody.replaceChildren(...(filtered.length ? filtered.map(p => {
      const btn = el('button', {type: 'button', class: 'secondary'}, [t('Inspect Dossier')]);
      btn.addEventListener('click', () => renderSpotlight(p));
      const askBtn = el('button', {type: 'button', class: 'sl-explain-btn', style: 'margin-top:4px;display:block;'}, [t('Break It Down (5W1H)')]);
      askBtn.addEventListener('click', () => {
        if (window.openSignalAssistant) window.openSignalAssistant(`Break down ${p.name}`);
      });
      const nameBtn = el('button', {
        type: 'button',
        class: 'entity-link',
        style: 'font-weight:bold;font-size:13px;text-align:left;padding:0;margin:0;background:none;border:0;color:var(--teal);text-decoration:underline;cursor:pointer;'
      }, [t(p.name)]);
      nameBtn.addEventListener('click', () => renderSpotlight(p));
      const ledgerHref = `/ledger.html?q=${encodeURIComponent(p.name)}`;
      const ledgerLink = el('a', {href: ledgerHref, style: 'font-size:11px;margin-left:6px;'}, [t('Ledger ↗')]);

      const ids = p.identifiers || {};
      const idStr = ids.ein ? `EIN ${ids.ein}` : (ids.authorized_signers ? `Signers: ${ids.authorized_signers}` : '');
      const roleText = [(p.roles || []).join(', '), (p.departments || []).join(', '), (p.addresses || [])[0] || '', idStr].filter(Boolean).join(' · ');
      const coNodes = (p.co_occurrences || []).slice(0, 3).map(c => {
        const cb = el('button', {type: 'button', class: 'co-pill'}, [t(`${c.name} (${c.count})`)]);
        cb.addEventListener('click', () => openEntityByName(c.name));
        return cb;
      });
      const flagsCount = (p.anomalies || []).length + (p.linked_discrepancies || []).length;
      const badge = el('button', {
        type: 'button',
        class: flagsCount > 0 ? 'pill-flag' : 'pill-ok',
        style: 'border:0;cursor:pointer;'
      }, [t(flagsCount > 0 ? `${flagsCount} lead(s)` : `${p.document_count || 0} docs`)]);
      badge.addEventListener('click', () => renderSpotlight(p));
      return el('tr', {}, [
        el('td', {}, [nameBtn, ledgerLink, el('br'), el('span', {class: 'tag'}, [t(`${p.category} · ${p.tier}`)])]),
        el('td', {}, [t(roleText || '-')]),
        el('td', {}, [t(summarizeMetrics(p))]),
        el('td', {}, coNodes.length ? coNodes : [t('-')]),
        el('td', {}, [t(`${p.document_count || 0} docs `), badge]),
        el('td', {}, [btn, askBtn])
      ]);
    }) : [el('tr', {}, [el('td', {colspan: '6'}, [t('No matching people or entities in this filter.')])])]));
  }
}

function renderLegalRoutes(auditReport) {
  const box = document.getElementById('legal-access-routes');
  const countEl = document.getElementById('legal-routes-count');
  const items = (auditReport && auditReport.access_limitations) || [];
  if (countEl) countEl.textContent = String(items.length);
  if (!box) return;
  if (!items.length) {
    box.replaceChildren(el('p', {}, [t('All target URLs have been collected directly.')]));
    return;
  }
  box.replaceChildren(...items.map(item => {
    const statusBadge = item.has_preserved_equivalent
      ? el('span', {class: 'pill-ok'}, [t('Canonical domain already captured')])
      : el('span', {class: 'pill-flag'}, [t('Manual browser / FOIA route')]);

    const actions = [];
    if (item.preserved_url) {
      actions.push(el('a', {
        href: `/api/evidence-file?url=${encodeURIComponent(item.preserved_url)}`,
        target: '_blank',
        rel: 'noopener noreferrer',
        class: 'btn secondary',
        style: 'padding:5px 10px;font-size:11.5px;'
      }, [t('✓ Open Preserved Canonical Copy')]));
    }
    const workingHref = safeUrl(item.working_url || item.url);
    if (workingHref) {
      actions.push(el('a', {
        href: workingHref,
        target: '_blank',
        rel: 'noopener noreferrer',
        class: 'btn secondary',
        style: 'padding:5px 10px;font-size:11.5px;'
      }, [t('↗ Open Working Portal in Browser')]));
    }
    const waybackHref = safeUrl(item.wayback_url);
    if (waybackHref) {
      actions.push(el('a', {
        href: waybackHref,
        target: '_blank',
        rel: 'noopener noreferrer',
        class: 'btn secondary',
        style: 'padding:5px 10px;font-size:11.5px;'
      }, [t('⌚ Check Wayback Archive')]));
    }
    const uploadJump = el('button', {
      type: 'button',
      class: 'secondary',
      style: 'padding:5px 10px;font-size:11.5px;'
    }, [t('＋ Upload Saved Copy ↓')]);
    uploadJump.addEventListener('click', () => {
      const fileInput = document.querySelector('#upload input[type="file"]');
      const titleInput = document.querySelector('#upload input[name="title"]');
      if (titleInput && !titleInput.value) titleInput.value = `Browser capture: ${item.working_url || item.url}`;
      fileInput?.scrollIntoView({behavior: 'smooth', block: 'center'});
      fileInput?.focus();
    });
    actions.push(uploadJump);

    const foiaBtn = el('button', {
      type: 'button',
      class: 'sl-explain-btn',
      style: 'padding:5px 10px;font-size:11.5px;'
    }, [t(`✉ Queue FOIA Request to ${item.agency || 'Custodian'}`)]);
    foiaBtn.addEventListener('click', async () => {
      foiaBtn.disabled = true;
      try {
        await api('/api/request-queue', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            agency: item.agency || 'Records Custodian',
            jurisdiction: 'Arkansas / local-state',
            status: 'draft',
            description: `Under the Arkansas Freedom of Information Act (Ark. Code Ann. § 25-19-105), I request electronic copies of: ${item.foia_description || ('public records published at ' + item.url)}.`
          })
        });
        foiaBtn.textContent = '✓ Queued in FOIA Request Queue';
      } catch (err) {
        foiaBtn.disabled = false;
        foiaBtn.textContent = `Error: ${err.message}`;
      }
    });
    actions.push(foiaBtn);

    return el('article', {style: 'margin:8px 0;padding:12px 14px;'}, [
      el('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;'}, [
        el('strong', {}, [
          workingHref
            ? el('a', {href: workingHref, target: '_blank', rel: 'noopener noreferrer', style: 'color:var(--teal);text-decoration:underline;'}, [t(item.url)])
            : t(item.url)
        ]),
        statusBadge
      ]),
      el('div', {style: 'font-size:12px;color:#5c6662;margin:4px 0;'}, [
        t(`Automated collector status: ${item.reason} · Custodian: ${item.agency || 'Records Custodian'}`)
      ]),
      el('div', {style: 'font-size:12.5px;margin:4px 0 8px;'}, [
        el('strong', {}, [t('How to access legally: ')]),
        t(item.route_label || item.next_action)
      ]),
      el('div', {style: 'display:flex;flex-wrap:wrap;gap:6px;align-items:center;'}, actions)
    ]);
  }));
}

let US_PORTALS_DATA = {states: [], national_links: []};

function renderUsPortals(data, filterText = '') {
  const stateSelect = document.getElementById('profile-search-state');
  const natGrid = document.getElementById('national-portals-grid');
  const tbody = document.getElementById('all-states-tbody');
  const states = (data && data.states) || [];
  const national = (data && data.national_links) || [];

  if (stateSelect && states.length && stateSelect.options.length <= 2) {
    const prev = stateSelect.value || 'AR';
    stateSelect.replaceChildren(
      el('option', {value: 'ALL'}, [t('All 50 States + National Portals')]),
      ...states.map(s => el('option', {value: s.code}, [
        t(`${s.code} — ${s.name}${s.code === 'AR' ? ' (+ Paragould/Greene Starter Pack)' : ''}`)
      ]))
    );
    stateSelect.value = prev;
  }

  if (natGrid) {
    natGrid.replaceChildren(...national.map(link => {
      const href = safeUrl(link.url);
      return el('div', {class: 'tier-link-card'}, [
        el('span', {class: 'tag'}, [t(`${link.tier} · ${link.access_mode}`)]), t(' '),
        href ? el('a', {href, target: '_blank', rel: 'noopener noreferrer'}, [el('strong', {}, [t(link.source)])]) : el('strong', {}, [t(link.source)]),
        el('div', {}, [t(link.hint)])
      ]);
    }));
  }

  if (tbody) {
    const q = filterText.trim().toLowerCase();
    const filtered = q
      ? states.filter(s => s.code.toLowerCase().includes(q) || s.name.toLowerCase().includes(q))
      : states;
    tbody.replaceChildren(...(filtered.length ? filtered.map(s => el('tr', {}, [
      el('td', {}, [el('strong', {}, [t(`${s.name} (${s.code})`)]), ...(s.code === 'AR' ? [t(' '), el('span', {class: 'pill-ok'}, [t('Starter Pack')])] : [])]),
      el('td', {}, [el('a', {href: safeUrl(s.sos_url), target: '_blank', rel: 'noopener noreferrer'}, [t('Secretary of State / Business Search ↗')])]),
      el('td', {}, [el('a', {href: safeUrl(s.courts_url), target: '_blank', rel: 'noopener noreferrer'}, [t('State Courts / Dockets ↗')])]),
      el('td', {}, [el('a', {href: safeUrl(s.bar_url), target: '_blank', rel: 'noopener noreferrer'}, [t('State Bar / Attorney Lookup ↗')])])
    ])) : [el('tr', {}, [el('td', {colspan: '4'}, [t('No matching state.')])])]));
  }
}

async function load() {
  const [home, accountability, profileData, threadData, collectionAudit, usPortals] = await Promise.all([
    api('/api/home'),
    api('/api/accountability').catch(() => ({pdfs: [], flags: []})),
    api('/api/profiles').catch(() => ({profiles: [], anomalies: [], counts: {}})),
    api('/api/threads').catch(() => ({threads: [], condemned_properties: [], graph: {nodes: [], edges: []}})),
    api('/api/collection-audit').catch(() => ({access_limitations: []})),
    api('/api/us-portals').catch(() => ({states: [], national_links: []}))
  ]);
  PROFILE_DATA = profileData;
  THREAD_DATA = threadData;
  US_PORTALS_DATA = usPortals;
  const reqs = Object.entries(home.requests).map(([s, n]) => `${n} ${s}`).join(', ') || 'none';
  document.getElementById('status').replaceChildren(
    ...[
      ['People & entities indexed', `${home.profiles ?? profileData.profiles.length} (${profileData.anomalies.length} pattern leads)`, '#people-db', 'Jump to People & Entity DB ↓'],
      ['Leads by status', Object.entries(home.verification).map(([k, n]) => `${n} ${LEVELS[k]}`).join(', ') || 'none open', '#leads', 'Jump to Verify Leads ↓'],
      ['Accountability & metadata', `${home.accountability_flags ?? accountability.flags.length} flagged (${accountability.pdfs.length} PDFs)`, '#accountability-flags', 'Jump to Metadata Scanner ↓'],
      ['Records requests', reqs, '/requests.html', 'Open FOIA Request Queue →'],
      ['Mapped places', home.places, '/map.html', 'Open Entity & Place Map →'],
      ['Layoff patterns flagged', home.layoff_flags, '/layoffs.html', 'Open Layoff Pattern Log →']
    ].map(([k, v, href, cta]) => {
      const card = el('div', {class: 'card', style: 'cursor:pointer;'}, [
        el('div', {}, [el('strong', {}, [t(k)]), el('div', {}, [t(v)])]),
        el('a', {href, style: 'margin-top:10px;display:inline-block;'}, [t(cta)])
      ]);
      card.addEventListener('click', ev => {
        if (ev.target.tagName !== 'A') window.location.href = href;
      });
      return card;
    })
  );

  renderNetworkGraph(THREAD_DATA.graph);
  renderThreads(THREAD_DATA);
  renderProfiles();
  renderAccountability(accountability);
  renderLegalRoutes(collectionAudit);
  renderUsPortals(US_PORTALS_DATA);

  const checked = Object.entries(home.verification).some(([k, n]) => k !== 'unverified' && k !== 'unverified-ocr' && n > 0);
  const sent = Object.keys(home.requests).some(k => k !== 'draft');
  const steps = [
    [home.documents > 0, 'Add records', `Add records you have, or use the full workspace to search archives and save pages. ${home.documents} documents indexed so far.`, '#upload'],
    [checked, 'Check your leads', 'Open each lead below, compare it with the original page, and record what you found.', '#leads'],
    [sent, 'Request what is missing', 'Send records requests for anything the leads show is missing (drafts are in the request queue).', '/requests.html'],
    [home.places > 0, 'Map places', 'Add properties, banks, businesses, and agencies from filed records to see shared officers, lenders, and agents.', '/map.html'],
    [home.packet_built, 'Build a packet', 'Package verified and unverified leads with their sources and hashes.', '#packet']
  ];
  document.getElementById('steps').replaceChildren(...steps.map(([done, title, text, href]) =>
    el('li', {}, [t(done ? '✔ ' : '○ '), el('a', {href}, [t(title)]), t(': ' + text)])));
  const list = await api('/api/discrepancies');
  const leads = list.filter(x => x.lead);
  const box = document.getElementById('leads');
  box.replaceChildren(...(leads.length ? leads.map(lead => {
    const details = el('details', {}, [el('summary', {}, [t('Record a check')])]);
    details.append(verifyForm(lead, load));
    return el('article', {}, [
      el('span', {class: 'tag'}, [t(LEVELS[lead.verification] || lead.verification)]), t(' '), el('strong', {}, [t(lead.message)]),
      el('div', {}, [t(`Meeting/item: ${lead.meeting}. Text read by: ${lead.text_method}.`)]),
      ...lead.evidence.map(ev => el('blockquote', {}, [t(ev.passage), el('br'), el('small', {}, [sourceLink(ev.url, ev.title || ev.url)])])),
      el('div', {}, [t('Possible innocent explanations: ' + lead.explanations.join(' '))]),
      el('div', {}, [t('Next step: ' + lead.next_action)]), details]);
  }) : [t('No open leads.')]));
}

function bindAccountabilityForm(formId, table, msgId) {
  const form = document.getElementById(formId);
  if (!form) return;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const msg = document.getElementById(msgId);
    const body = Object.fromEntries(new FormData(form).entries());
    body.table = table;
    try {
      await api('/api/accountability', {method: 'POST', body: JSON.stringify(body), headers: {'Content-Type': 'application/json'}});
      form.reset();
      msg.textContent = 'Saved and scanned.';
      await load();
    } catch (e) { msg.textContent = e.message; }
  });
}
bindAccountabilityForm('cohort-form', 'cohorts', 'cohortmsg');
bindAccountabilityForm('seq-form', 'sequences', 'seqmsg');
bindAccountabilityForm('event-form', 'events', 'eventmsg');

const profileForm = document.getElementById('profile-search-form');
if (profileForm) {
  profileForm.addEventListener('submit', async event => {
    event.preventDefault();
    const msg = document.getElementById('profile-search-msg');
    const body = Object.fromEntries(new FormData(profileForm).entries());
    try {
      const res = await api('/api/profiles/search', {
        method: 'POST',
        body: JSON.stringify(body),
        headers: {'Content-Type': 'application/json'}
      });
      msg.textContent = `Pinned "${res.profile.name}" (${res.profile.document_count} doc hits, ${(res.profile.co_occurrences || []).length} commonalities).`;
      await load();
      const updated = (PROFILE_DATA.profiles || []).find(p => p.id === res.profile.id) || res.profile;
      renderSpotlight(updated);
    } catch (e) {
      msg.textContent = e.message;
    }
  });
}

document.querySelectorAll('#profile-filters .filter-chip').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#profile-filters .filter-chip').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    PROFILE_CATEGORY = btn.dataset.category || 'all';
    renderProfiles();
  });
});

const filterInput = document.getElementById('profile-filter-input');
if (filterInput) {
  filterInput.addEventListener('input', () => {
    PROFILE_FILTER = filterInput.value;
    renderProfiles();
  });
}

const socialQuickInput = document.getElementById('social-quick-name');
if (socialQuickInput) {
  let socialTimer;
  const renderSocialLinks = async () => {
    const grid = document.getElementById('social-portals-grid');
    if (!grid) return;
    const q = socialQuickInput.value.trim();
    if (q.length < 2) {
      grid.replaceChildren();
      return;
    }
    try {
      const res = await api(`/api/us-portals?q=${encodeURIComponent(q)}`);
      const links = res.social_links || [];
      grid.replaceChildren(...links.map(link => {
        const href = safeUrl(link.url);
        return el('div', {class: 'tier-link-card'}, [
          el('span', {class: 'tag'}, [t(`${link.tier} · ${link.access_mode}`)]), t(' '),
          href ? el('a', {href, target: '_blank', rel: 'noopener noreferrer'}, [el('strong', {}, [t(link.source)])]) : el('strong', {}, [t(link.source)]),
          el('div', {}, [t(link.hint)])
        ]);
      }));
    } catch (e) {
      grid.replaceChildren(el('p', {class: 'pill-flag'}, [t(e.message)]));
    }
  };
  socialQuickInput.addEventListener('input', () => {
    clearTimeout(socialTimer);
    socialTimer = setTimeout(renderSocialLinks, 250);
  });
}

const stateFilterInput = document.getElementById('state-directory-filter');
if (stateFilterInput) {
  stateFilterInput.addEventListener('input', () => {
    renderUsPortals(US_PORTALS_DATA, stateFilterInput.value);
  });
}

const foiaQueueBtn = document.getElementById('queue-all-foia');
if (foiaQueueBtn) {
  foiaQueueBtn.addEventListener('click', async () => {
    const msg = document.getElementById('foia-queue-msg');
    try {
      const res = await api('/api/threads/foia', {method: 'POST', body: '{}', headers: {'Content-Type': 'application/json'}});
      msg.textContent = res.note || `Queued ${res.added} new FOIA draft(s) (${res.total_requests} total in queue).`;
      await load();
    } catch (e) {
      msg.textContent = e.message;
    }
  });
}

document.getElementById('packet').addEventListener('click', async () => {
  const msg = document.getElementById('packetmsg');
  try { msg.textContent = 'Written to ' + (await api('/api/lead-packet', {method: 'POST', body: '{}', headers: {'Content-Type': 'application/json'}})).path; }
  catch (e) { msg.textContent = e.message; }
});
load().catch(e => { document.getElementById('leads').textContent = e.message; });

async function watchJob(job, msg) {
  while (job && (job.status === 'queued' || job.status === 'running')) {
    msg.textContent = `Working (${job.status})...`;
    await new Promise(r => setTimeout(r, 2000));
    job = await api('/api/jobs/' + encodeURIComponent(job.id));
  }
  if (!job) return;
  msg.textContent = job.status === 'done' ? 'Finished. Leads below are up to date.' : 'Failed: ' + job.error;
  if (job.status === 'done') load();
}
document.getElementById('upload').addEventListener('submit', async event => {
  event.preventDefault();
  const msg = document.getElementById('uploadmsg');
  const data = new FormData(event.target);
  data.set('protection', document.getElementById('ispublic').checked ? 'public' : 'restricted');
  data.set('kind', 'primary-source');
  try {
    const result = await api('/api/evidence-upload', {method: 'POST', body: data});
    msg.textContent = result.indexing.reason;
    event.target.reset();
    if (result.job) watchJob(result.job, document.getElementById('jobmsg'));
  } catch (e) { msg.textContent = e.message; }
});
document.getElementById('refresh').addEventListener('click', async () => {
  const msg = document.getElementById('jobmsg');
  try { watchJob((await api('/api/jobs/refresh', {method: 'POST', body: '{}', headers: {'Content-Type': 'application/json'}})).job, msg); }
  catch (e) { msg.textContent = e.message; }
});

const ack = document.getElementById('ack');
try { ack.hidden = localStorage.getItem('cm-ack') === '1'; } catch (e) { ack.hidden = false; }
document.getElementById('ackbtn').addEventListener('click', () => {
  try { localStorage.setItem('cm-ack', '1'); } catch (e) { /* private mode: it will show again */ }
  ack.hidden = true;
});

document.querySelectorAll('[data-ask-guide]').forEach(btn => {
  btn.addEventListener('click', () => {
    const q = btn.getAttribute('data-ask-guide');
    if (q && window.openSignalAssistant) window.openSignalAssistant(q);
  });
});
