/* Plain-English Investigation Guide & 5W1H Breakdown Assistant (100% Local) */
(function () {
  const t = v => document.createTextNode(v == null ? '' : String(v));
  function el(tag, attrs = {}, kids = []) {
    const n = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => {
      if (v != null) n.setAttribute(k, String(v));
    });
    kids.forEach(k => { if (k != null) n.append(k instanceof Node ? k : t(k)); });
    return n;
  }

  async function safeJson(r) {
    const raw = await r.text();
    if (!raw) return {};
    try {
      return JSON.parse(raw);
    } catch (e) {
      throw new Error(`Unexpected response from server (HTTP ${r.status}).`);
    }
  }

  async function askApi(params) {
    const headers = new Headers({'Content-Type': 'application/json', 'X-Signal-Ledger': '1'});
    const r = await fetch('/api/assistant', {
      method: 'POST',
      headers,
      body: JSON.stringify(params)
    });
    const d = await safeJson(r);
    if (!r.ok) throw new Error(d.error || `Could not build breakdown (HTTP ${r.status}).`);
    return d;
  }

  // Keep sidebar state & environment label unambiguous across local, demo, and hosted Render modes
  fetch('/api/status').then(safeJson).then(st => {
    const footer = document.querySelector('.sidebar-footer');
    if (!footer || !st || typeof st.mode !== 'string') return;
    const modeLabel = st.mode === 'hosted-public-web'
      ? 'Hosted public web'
      : (st.mode === 'demo' ? 'Demo mode (synthetic)' : 'Local loopback');
    const counts = typeof st.evidence_records === 'number'
      ? ` · ${st.evidence_records} records · ${st.indexed_documents || 0} docs`
      : '';
    footer.replaceChildren(
      el('span', {class: 'status-dot'}),
      t(`${modeLabel}${counts}`)
    );
  }).catch(() => {});

  const QUICK_CHIPS = [
    {label: 'Where do I start?', q: 'Where do I start?'},
    {label: 'How to navigate tabs', q: 'How do I navigate tabs?'},
    {label: 'Search public socials & safety', q: 'How do I search public socials and safety checks?'},
    {label: 'Top 4 leads (5W1H)', q: 'What are the top leads?'},
    {label: 'Questions to ask officials', q: 'What questions should I ask officials?'},
    {label: 'Break down Josh Agee', q: 'Break down Josh Agee'},
    {label: 'Break down Allison Hestand', q: 'Break down Allison Hestand'},
    {label: 'Got a 403 error? (10-sec fix)', q: 'Why am I getting a 403 error?'},
    {label: 'Explain Form 990s & PO Boxes', q: 'Explain Form 990s and shared PO Boxes'},
    {label: 'Investigate my own town', q: 'How do I use this for my own town?'}
  ];

  function renderBreakdownCard(bd) {
    if (!bd) return el('p', {}, ['No breakdown available.']);
    const whatList = Array.isArray(bd.what) ? bd.what : [String(bd.what || '')];
    const questions = Array.isArray(bd.questions_to_ask) ? bd.questions_to_ask : [];
    const sources = Array.isArray(bd.sources) ? bd.sources : [];

    const copyBtn = el('button', {type: 'button', class: 'secondary sl-copy-questions'}, ['Copy Questions to Clipboard']);
    copyBtn.addEventListener('click', () => {
      const text = [
        `${bd.title}`,
        `Summary: ${bd.headline}`,
        '',
        'Questions to Ask:',
        ...questions.map((q, i) => `${i + 1}. ${q}`)
      ].join('\n');
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(() => {
          copyBtn.textContent = 'Copied! Paste into your notes or FOIA email';
          setTimeout(() => { copyBtn.textContent = 'Copy Questions to Clipboard'; }, 2500);
        });
      }
    });

    return el('article', {class: 'sl-breakdown-card'}, [
      el('div', {class: 'sl-bd-header'}, [
        el('span', {class: 'tag'}, [bd.kind || '5W1H Breakdown']),
        el('h4', {}, [bd.title || 'Plain-English Breakdown']),
        el('p', {class: 'sl-bd-headline'}, [bd.headline || ''])
      ]),
      el('div', {class: 'sl-bd-grid'}, [
        el('div', {class: 'sl-bd-row'}, [
          el('strong', {class: 'sl-bd-badge'}, ['WHO']),
          el('div', {}, [bd.who || 'Not specified'])
        ]),
        el('div', {class: 'sl-bd-row'}, [
          el('strong', {class: 'sl-bd-badge'}, ['WHAT THE RECORDS SHOW']),
          el('ul', {class: 'sl-bd-list'}, whatList.map(item => el('li', {}, [item])))
        ]),
        el('div', {class: 'sl-bd-row'}, [
          el('strong', {class: 'sl-bd-badge'}, ['WHEN & WHERE']),
          el('div', {}, [`${bd.when || ''} · ${bd.where || ''}`])
        ]),
        el('div', {class: 'sl-bd-row sl-bd-why'}, [
          el('strong', {class: 'sl-bd-badge'}, ['WHY IT MATTERS']),
          el('div', {}, [bd.why_it_matters || '']),
          ...(bd.innocent_explanations ? [
            el('div', {class: 'sl-bd-innocent'}, [
              el('strong', {}, ['Fairness check / innocent explanations: ']),
              t(bd.innocent_explanations)
            ])
          ] : [])
        ]),
        ...(questions.length ? [
          el('div', {class: 'sl-bd-row sl-bd-questions'}, [
            el('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;'}, [
              el('strong', {class: 'sl-bd-badge'}, ['QUESTIONS YOU CAN ASK (MEETINGS / CLERK / FOIA)']),
              copyBtn
            ]),
            el('ol', {class: 'sl-bd-qlist'}, questions.map(q => el('li', {}, [q])))
          ])
        ] : []),
        el('div', {class: 'sl-bd-row'}, [
          el('strong', {class: 'sl-bd-badge'}, ['HOW TO VERIFY']),
          el('div', {}, [bd.how_to_verify || 'Inspect the preserved source documents.']),
          ...(sources.length ? [
            el('div', {class: 'sl-bd-sources'}, sources.flatMap((s, idx) => {
              const raw = String(s.url || '').trim();
              if (!raw) return [];
              const localUrl = `/api/evidence-file?url=${encodeURIComponent(raw)}`;
              const nodes = [];
              if (idx > 0) nodes.push(t(' · '));
              nodes.push(el('a', {href: localUrl, target: '_blank', rel: 'noopener noreferrer'}, [`Open preserved copy (${s.label || 'record'})`]));
              if (/^https?:\/\//i.test(raw)) {
                nodes.push(t(' ['));
                nodes.push(el('a', {href: raw, target: '_blank', rel: 'noopener noreferrer'}, ['live URL']));
                nodes.push(t(']'));
              }
              return nodes;
            }))
          ] : [])
        ])
      ])
    ]);
  }

  // Expose helper so any page can render an inline 5W1H card
  window.renderSignalBreakdownCard = renderBreakdownCard;

  function initAssistantWidget() {
    if (document.getElementById('sl-assistant-drawer')) return;

    const launcher = el('button', {
      id: 'sl-assistant-launcher',
      type: 'button',
      class: 'sl-assistant-fab',
      'aria-label': 'Open Investigation Guide and 5W1H Breakdown Assistant'
    }, ['? Need Help? Ask the OSINT Guide']);

    const feed = el('div', {id: 'sl-assistant-feed', class: 'sl-assistant-feed'});
    const input = el('input', {
      id: 'sl-assistant-input',
      type: 'text',
      placeholder: 'Ask anything: "Who is Josh Agee?", "What questions should I ask?", "403 error"...'
    });
    const form = el('form', {class: 'sl-assistant-form'}, [
      input,
      el('button', {type: 'submit'}, ['Break It Down'])
    ]);

    const closeBtn = el('button', {type: 'button', class: 'secondary'}, ['Close ✕']);
    const chipBar = el('div', {class: 'sl-assistant-chips'}, QUICK_CHIPS.map(c => {
      const btn = el('button', {type: 'button', class: 'filter-chip'}, [c.label]);
      btn.addEventListener('click', () => runQuery({question: c.q, label: c.label}));
      return btn;
    }));

    const drawer = el('aside', {id: 'sl-assistant-drawer', class: 'sl-assistant-drawer', hidden: ''}, [
      el('div', {class: 'sl-assistant-head'}, [
        el('div', {}, [
          el('span', {class: 'eyebrow'}, ['LOCAL INVESTIGATION GUIDE & JARGON TRANSLATOR']),
          el('h3', {style: 'margin:2px 0 0;'}, ['Plain-English Breakdown (Who · What · Why · Questions)'])
        ]),
        closeBtn
      ]),
      el('p', {class: 'sl-assistant-sub'}, [
        'Click any topic below or type a name, organization, or question. 100% local — spells out what the records say, why it matters, and what questions to ask.'
      ]),
      chipBar,
      feed,
      form
    ]);

    async function runQuery(opts) {
      drawer.hidden = false;
      const userLabel = opts.label || opts.question || `${opts.kind}: ${opts.id}`;
      const loadingNode = el('div', {class: 'sl-assistant-msg'}, [
        el('div', {class: 'sl-assistant-q'}, [`You asked: ${userLabel}`]),
        el('p', {class: 'muted'}, ['Breaking down the records in plain English...'])
      ]);
      feed.prepend(loadingNode);
      feed.scrollTop = 0;
      try {
        const res = await askApi(opts);
        loadingNode.replaceChildren(
          el('div', {class: 'sl-assistant-q'}, [`Asked: ${userLabel}`]),
          renderBreakdownCard(res.breakdown)
        );
      } catch (err) {
        loadingNode.replaceChildren(
          el('div', {class: 'sl-assistant-q'}, [`Asked: ${userLabel}`]),
          el('p', {class: 'pill-flag'}, [err.message])
        );
      }
    }

    launcher.addEventListener('click', () => {
      drawer.hidden = !drawer.hidden;
      if (!drawer.hidden && !feed.children.length) {
        runQuery({question: 'Where do I start?', label: 'Where do I start? (Quick Tour)'});
      }
      if (!drawer.hidden) input.focus();
    });

    closeBtn.addEventListener('click', () => { drawer.hidden = true; });

    form.addEventListener('submit', e => {
      e.preventDefault();
      const val = input.value.trim();
      if (!val) return;
      input.value = '';
      runQuery({question: val});
    });

    window.openSignalAssistant = function (opts) {
      if (typeof opts === 'string') {
        runQuery({question: opts});
      } else if (opts && typeof opts === 'object') {
        runQuery(opts);
      } else {
        drawer.hidden = false;
      }
    };

    document.body.append(launcher, drawer);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAssistantWidget);
  } else {
    initAssistantWidget();
  }
})();
