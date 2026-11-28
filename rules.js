const t = v => document.createTextNode(v == null ? '' : String(v));
function el(tag, attrs = {}, kids = []) {
  const n = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v));
  kids.forEach(k => n.append(k));
  return n;
}

async function loadRules(stateCode = 'AR') {
  const resp = await fetch('/api/civic-rules?state=' + encodeURIComponent(stateCode), {
    headers: {'X-Signal-Ledger': '1'}
  });
  const raw = await resp.text();
  const data = raw ? JSON.parse(raw) : {};
  if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);

  const sel = document.getElementById('rules-state-select');
  if (!sel.options.length && Array.isArray(data.states)) {
    data.states.forEach(s => {
      const opt = el('option', {value: s.code}, [t(`${s.name} (${s.code})`)]);
      sel.append(opt);
    });
  }
  sel.value = data.state || 'AR';

  const foia = data.foia_law || {};
  const fed = data.federal_foia || {};
  document.getElementById('state-foia-card').replaceChildren(
    el('strong', {}, [t(foia.law || 'Public Records Statute')]),
    el('p', {style: 'margin:4px 0 4px;'}, [t(foia.note || foia.summary || '')]),
    el('p', {class: 'muted', style: 'margin:0;font-size:12px;'}, [t(`Federal records: ${fed.law || '5 U.S.C. § 552'} — ${fed.note || fed.summary || ''}`)])
  );

  const box = document.getElementById('rules-topics');
  box.replaceChildren(...(data.topics || []).map(topic => {
    const qButtons = (topic.sample_questions || []).map(q => {
      const btn = el('button', {type: 'button', class: 'quiet-button', style: 'font-size:12px;margin:4px 6px 0 0;'}, [t('Ask helper: ' + q)]);
      btn.addEventListener('click', () => {
        if (window.askSignalAssistant) {
          window.askSignalAssistant(q);
        } else {
          const input = document.querySelector('#sl-assistant-input, .sl-assistant-input');
          if (input) { input.value = q; input.focus(); }
        }
      });
      return btn;
    });
    return el('article', {class: 'panel', style: 'margin-bottom:14px;'}, [
      el('h2', {style: 'margin-top:0;'}, [t(topic.title)]),
      el('p', {class: 'muted'}, [t(topic.summary)]),
      el('h3', {style: 'font-size:14px;margin:10px 0 4px;'}, [t('What officials & agencies are required to do (SOP)')]),
      el('ul', {style: 'margin:0 0 8px 18px;'}, (topic.what_officials_must_do || []).map(x => el('li', {}, [t(x)]))),
      el('h3', {style: 'font-size:14px;margin:10px 0 4px;'}, [t('Common red-flag signs in public records')]),
      el('ul', {style: 'margin:0 0 8px 18px;'}, (topic.what_to_look_for || []).map(x => el('li', {}, [t(x)]))),
      el('h3', {style: 'font-size:14px;margin:10px 0 4px;'}, [t('How citizens can verify lawfully')]),
      el('ul', {style: 'margin:0 0 8px 18px;'}, (topic.how_citizens_can_verify || []).map(x => el('li', {}, [t(x)]))),
      el('div', {style: 'margin-top:8px;'}, qButtons)
    ]);
  }));
}

document.getElementById('rules-state-select').addEventListener('change', e => {
  loadRules(e.target.value).catch(err => alert(err.message));
});

loadRules('AR').catch(err => {
  document.getElementById('rules-topics').replaceChildren(el('p', {class: 'pill-flag'}, [t(err.message)]));
});
