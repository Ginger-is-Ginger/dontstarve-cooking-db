/* 饥荒：联机版 · 食谱管理工具 —— 前端逻辑（无任何第三方依赖） */
(() => {
  'use strict';

  /* ---------------------------------------------------------------- 工具 */
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v === null || v === undefined ? '' : v)
    .replace(/[&<>"']/g, (c) => ENTITIES[c]);

  const num = (v) => {
    if (v === null || v === undefined) return '-';
    const n = Number(v);
    if (!Number.isFinite(n)) return '-';
    return Number.isInteger(n) ? String(n) : String(Math.round(n * 100) / 100);
  };
  const signed = (v) => {
    const n = Number(v || 0);
    if (n === 0) return '0';
    const s = Number.isInteger(n) ? String(n) : String(Math.round(n * 100) / 100);
    return n > 0 ? '+' + s : s;
  };

  const state = {
    meta: null,
    ingredients: [],
    detailId: null,
    cookSlots: [],
    recNeeds: new Set(),
    recHave: [],
    comboHave: new Map(),
  };

  /* ---------------------------------------------------------------- 请求 */
  async function api(path, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    if (opts.body && typeof opts.body !== 'string') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      throw new Error((data && data.error) || ('请求失败：' + res.status));
    }
    return data;
  }

  let toastTimer = null;
  function toast(msg, isError) {
    const el = $('#toast');
    el.textContent = msg;
    el.className = 'toast show' + (isError ? ' err' : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = 'toast'; }, 2600);
  }

  const debounce = (fn, ms) => {
    let t = null;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  };

  /* ---------------------------------------------------------------- 主题 */
  function initTheme() {
    const saved = localStorage.getItem('dst-theme');
    if (saved) document.documentElement.dataset.theme = saved;
    const sync = () => {
      $('#themeToggle').textContent =
        document.documentElement.dataset.theme === 'dark' ? '☀️' : '🌙';
    };
    sync();
    $('#themeToggle').addEventListener('click', () => {
      const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      localStorage.setItem('dst-theme', next);
      sync();
    });
  }

  /* ---------------------------------------------------------------- 标签页 */
  const views = {};
  function switchView(name) {
    $$('.tab').forEach((b) => b.classList.toggle('active', b.dataset.view === name));
    $$('.view').forEach((v) => v.classList.toggle('active', v.id === 'view-' + name));
    if (name === 'database' && !views.database) { views.database = true; loadDatabase(); }
    if (name === 'characters' && !views.characters) { views.characters = true; renderCharacters(); }
    if (name === 'mechanics' && !views.mechanics) { views.mechanics = true; renderMechanics(); }
  }

  function initTabs() {
    $$('.tab').forEach((btn) => btn.addEventListener('click', () => {
      switchView(btn.dataset.view);
      setHash(btn.dataset.view);
    }));
  }

  /* ------------------------------------------------------- 可分享的深链接 */
  let hashLock = false;
  function setHash(h) {
    if (decodeURIComponent(location.hash.replace(/^#/, '')) === h) return;
    hashLock = true;
    location.hash = h;
    setTimeout(() => { hashLock = false; }, 0);
  }

  async function applyHash() {
    const raw = decodeURIComponent((location.hash || '').replace(/^#/, '')).trim();
    if (!raw) return;
    const slash = raw.indexOf('/');
    const route = slash < 0 ? raw : raw.slice(0, slash);
    const arg = slash < 0 ? '' : raw.slice(slash + 1);
    const parts = arg ? arg.split(',').map((s) => s.trim()).filter(Boolean) : [];
    const findIng = (name) => state.ingredients.find(
      (x) => x.id === name || x.name_zh === name || x.name_en === name);

    if (route === 'detail' && parts[0]) {
      switchView('search');
      showDetail(parts[0], '#detailPane');
      loadDefaultDishes();
      return;
    }
    if (route === 'cook') {
      switchView('cook');
      if (!parts.length) return;
      const slots = state.cookSlots.map((_, i) => findIng(parts[i]) || null);
      state.cookSlots = slots;
      state.renderCook();
      if (slots.some(Boolean)) $('#cookRun').click();
      return;
    }
    if (route === 'recommend') {
      switchView('recommend');
      if (!parts.length) return;
      state.recNeeds = new Set(
        parts.filter((p) => state.meta.needs.some((n) => n.id === p)));
      renderNeedChips();
      $('#recRun').click();
      return;
    }
    if (route === 'combos') {
      switchView('combos');
      if (!parts.length) return;
      state.comboHave.clear();
      parts.forEach((p) => {
        const it = findIng(p);
        if (it) state.comboHave.set(it.id, (state.comboHave.get(it.id) || 0) + 1);
      });
      renderComboHave();
      if (state.comboHave.size) $('#comboRun').click();
      return;
    }
    if (['search', 'database', 'characters', 'mechanics'].includes(route)) {
      switchView(route);
    }
  }

  /* ---------------------------------------------------------------- 通用组件 */
  function statPills(stats) {
    if (!stats) return '';
    const h = Number(stats.hunger || 0);
    const s = Number(stats.sanity || 0);
    const he = Number(stats.health || 0);
    const out = [];
    out.push(`<span class="pill hunger" title="饱食度">饱 ${num(h)}</span>`);
    if (s !== 0) out.push(`<span class="pill ${s > 0 ? 'sanity' : 'neg'}" title="理智">理 ${signed(s)}</span>`);
    if (he !== 0) out.push(`<span class="pill ${he > 0 ? 'health' : 'neg'}" title="生命">命 ${signed(he)}</span>`);
    return out.join('');
  }

  function wikiPill(wiki) {
    if (!wiki || !wiki.url) return '';
    const isPage = wiki.kind === 'page';
    const label = isPage ? '中文 Wiki ↗' : 'Wiki 搜索 ↗';
    const title = isPage
      ? `在中文 Wiki 查看「${wiki.title}」`
      : `中文 Wiki 暂无「${wiki.title}」的独立页面，打开站内搜索`;
    return `<a class="pill wiki-pill${isPage ? '' : ' weak'}" href="${esc(wiki.url)}"
      target="_blank" rel="noopener noreferrer" title="${esc(title)}"
      onclick="event.stopPropagation()">${label}</a>`;
  }

  function cardHtml(c, score) {
    const kindPill = `<span class="pill ${c.kind === 'dish' ? 'kind-dish' : 'kind-ingredient'}">${esc(c.kind_zh)}</span>`;
    const typePill = c.food_type_zh ? `<span class="pill">${esc(c.food_type_zh)}</span>` : '';
    const fav = (c.favorite_of || []).length
      ? `<span class="pill fav" title="最喜欢的食物">★ ${esc(c.favorite_of.join('、'))}</span>` : '';
    const scorePill = score !== undefined
      ? `<span class="pill">匹配 ${Number(score).toFixed(2)}</span>` : '';
    return `<div class="card" data-id="${esc(c.id)}">
      <div class="c-top">
        <span class="c-name">${esc(c.name_zh)}</span>
        <span class="c-en">${esc(c.name_en)}</span>
      </div>
      <div class="c-tags">${kindPill}${typePill}${statPills(c.stats)}${fav}${scorePill}${wikiPill(c.wiki)}</div>
      <div class="c-id">${esc(c.id)} · 保质 ${esc(c.perish_text)} · 堆叠 ${num(c.stack_limit)}</div>
    </div>`;
  }

  function attachChooser(inputSel, menuSel, onPick) {
    const input = $(inputSel);
    const menu = $(menuSel);
    let shown = [];
    let active = 0;

    function render() {
      const q = input.value.trim().toLowerCase();
      shown = state.ingredients.filter((it) => {
        if (!q) return true;
        return it.name_zh.toLowerCase().includes(q)
          || it.name_en.toLowerCase().includes(q)
          || it.id.includes(q);
      }).slice(0, 40);
      if (!shown.length) { menu.classList.remove('open'); menu.innerHTML = ''; return; }
      active = Math.min(active, shown.length - 1);
      menu.innerHTML = shown.map((it, i) =>
        `<div class="opt ${i === active ? 'active' : ''}" data-i="${i}">
           <span>${esc(it.name_zh)}</span><small>${esc(it.name_en)}</small>
         </div>`).join('');
      menu.classList.add('open');
    }

    function pick(it) {
      if (!it) return;
      onPick(it);
      input.value = '';
      menu.classList.remove('open');
      input.focus();
    }

    input.addEventListener('input', () => { active = 0; render(); });
    input.addEventListener('focus', render);
    input.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { active = Math.min(active + 1, shown.length - 1); render(); e.preventDefault(); }
      else if (e.key === 'ArrowUp') { active = Math.max(active - 1, 0); render(); e.preventDefault(); }
      else if (e.key === 'Enter') { pick(shown[active]); e.preventDefault(); }
      else if (e.key === 'Escape') { menu.classList.remove('open'); }
    });
    menu.addEventListener('mousedown', (e) => {
      const opt = e.target.closest('.opt');
      if (!opt) return;
      e.preventDefault();
      pick(shown[Number(opt.dataset.i)]);
    });
    document.addEventListener('click', (e) => {
      if (e.target !== input && !menu.contains(e.target)) menu.classList.remove('open');
    });
  }

  /* ---------------------------------------------------------------- 详情 */
  function paintCards(box, items) {
    if (!items.length) {
      box.innerHTML = '<div class="empty">没有匹配的条目</div>';
      return;
    }
    box.innerHTML = items.map((c) => cardHtml(c, c.score)).join('');
    Array.from(box.children).forEach((el) => {
      if (!el.dataset || !el.dataset.id) return;
      el.addEventListener('click', (e) => {
        if (e.target.closest('a')) return;   // 点 Wiki 链接不打开详情
        Array.from(box.children).forEach((c) => c.classList.remove('selected'));
        el.classList.add('selected');
        showDetail(el.dataset.id, '#detailPane');
      });
    });
  }

  function detailHtml(d) {
    const rows = [];
    const push = (k, v) => { if (v !== null && v !== undefined && v !== '') rows.push([k, v]); };

    push('代码 id', `<span class="c-id">${esc(d.id)}</span>`);
    push('类别', esc(d.kind_zh));
    push('食物类型', esc(d.food_type_zh) + (d.secondary_food_type ? ' + ' + esc(d.secondary_food_type) : ''));
    if (d.ingredient_category) push('食材分类', esc(d.ingredient_category));
    if (d.cook_tool) {
      push('烹饪工具', d.kind === 'dish'
        ? `${esc(d.cook_tool)} · ${num(d.cook_time_seconds)} 秒 · 优先级 ${num(d.priority)}`
        : esc(d.cook_tool) + '（可烤成另一种食物）');
    }
    push('食用类型', esc(d.edible_type));
    push('三围', `${statPills(d.stats)}`);
    push('保质期', esc(d.perish_text));
    push('堆叠上限', num(d.stack_limit) + ' 个/格');
    if (d.rarity) push('获取难度', '★'.repeat(d.rarity) + '☆'.repeat(Math.max(0, 5 - d.rarity)));
    if (d.cook_values && d.cook_values.length) {
      push('烹饪食物值', d.cook_values.map((x) => `<span class="pill">${esc(x.tag)} ${num(x.value)}</span>`).join(' '));
    } else if (d.kind === 'dish') {
      push('烹饪食物值', '—（料理是产物，不能再入锅）');
    } else {
      push('烹饪食物值', '无（不参与锅配方）');
    }
    if (d.obtain) push('获取方式', esc(d.obtain));
    if (d.recipe_hint) push('配方速记', esc(d.recipe_hint));

    let html = `<div class="detail">
      <h3>${esc(d.name_zh)}</h3>
      <div class="d-sub">${esc(d.name_en)}</div>
      <dl>${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join('')}</dl>`;

    if (d.test) {
      html += `<div class="d-block"><h4>配方判定式（游戏原始 Lua）</h4>
        <code class="mono">${esc(d.test)}</code></div>`;
    }
    if (d.special_effects && d.special_effects.length) {
      html += `<div class="d-block"><h4>特殊食用效果</h4>${d.special_effects
        .map((e) => `<div class="recipe-line"><span>· ${esc(e)}</span></div>`).join('')}</div>`;
    }
    if (d.favorite_of && d.favorite_of.length) {
      html += `<div class="d-block"><h4>是谁的最喜欢的食物</h4>${d.favorite_of
        .map((f) => `<div class="recipe-line">★ ${esc(f.name_zh)}：饱食 ×${num(f.multiplier)}（额外 +${num(f.bonus_hunger)}）</div>`)
        .join('')}</div>`;
    }
    if (d.recipes && d.recipes.length) {
      html += `<div class="d-block"><h4>示例配方（4 格）</h4>${d.recipes
        .map((c, i) => `<div class="recipe-line"><span class="idx">${i + 1}</span><span>${esc(c.text)}</span></div>`)
        .join('')}</div>`;
    }
    if (d.effect_tags && d.effect_tags.length) {
      html += `<div class="d-block"><h4>效果标签</h4><div class="chips">${d.effect_tags
        .map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div></div>`;
    }
    if (d.notes) {
      html += `<div class="d-block"><h4>备注</h4><div style="font-size:13px;color:var(--text-dim)">${esc(d.notes)}</div></div>`;
    }
    if (d.wiki && d.wiki.url) {
      const isPage = d.wiki.kind === 'page';
      html += `<div class="d-block"><h4>中文 Wiki</h4>
        <a class="wiki-btn" href="${esc(d.wiki.url)}" target="_blank" rel="noopener noreferrer">
          ${esc(d.wiki.title)} ↗
        </a>
        <div style="font-size:11.5px;color:var(--text-faint);margin-top:6px">
          ${isPage
            ? 'dontstarve.wiki.gg · 中文站对应条目'
            : '中文站暂无该条目的独立页面，点击将在站内搜索'}
        </div></div>`;
    }
    html += `<div class="d-block"><h4>数据来源</h4><div style="font-size:12px;color:var(--text-faint)">${esc(d.data_source || 'scripts')}</div></div>`;
    html += '</div>';
    return html;
  }

  async function showDetail(id, targetSel) {
    const pane = $(targetSel || '#detailPane');
    pane.innerHTML = '<div class="loading">加载中…</div>';
    try {
      const d = await api('/api/detail?id=' + encodeURIComponent(id));
      pane.innerHTML = detailHtml(d);
      state.detailId = d.id;
    } catch (err) {
      pane.innerHTML = `<div class="empty">${esc(err.message)}</div>`;
    }
  }

  /* ---------------------------------------------------------------- 检索 */
  function initSearch() {
    const input = $('#searchInput');
    const run = debounce(async () => {
      const q = input.value.trim();
      const box = $('#searchResults');
      if (!q) {
        box.innerHTML = '';
        $('#searchHint').textContent = '支持别名与错别字；输入「回血」「保暖」这类词会提示转到推荐。';
        return;
      }
      box.innerHTML = '<div class="loading">检索中…</div>';
      const params = new URLSearchParams({ q, limit: '60' });
      const kind = $('#searchKind').value;
      const type = $('#searchType').value;
      const cat = $('#searchCategory').value;
      if (kind) params.set('kind', kind);
      if (type) params.set('type', type);
      if (cat) params.set('category', cat);
      try {
        const data = await api('/api/search?' + params.toString());
        if (data.need) {
          $('#searchHint').innerHTML =
            `「${esc(data.need.name_zh)}」是一个<b>需求</b>而不是某个具体食物 —— ` +
            `<a href="#" id="needJump" style="color:var(--accent-2)">按这个需求看推荐 →</a>`;
          const jump = $('#needJump');
          if (jump) {
            jump.addEventListener('click', (e) => {
              e.preventDefault();
              switchView('recommend');
              state.recNeeds = new Set([data.need.id]);
              renderNeedChips();
              $('#recRun').click();
            });
          }
        } else {
          $('#searchHint').textContent =
            '支持别名与错别字；输入「回血」「保暖」这类词会提示转到推荐。';
        }
        if (!data.hits.length) {
          box.innerHTML = '<div class="empty">没有匹配的条目</div>';
          return;
        }
        paintCards(box, data.hits);
        if (data.hits.length === 1) showDetail(data.hits[0].id, '#detailPane');
      } catch (err) {
        box.innerHTML = `<div class="empty">${esc(err.message)}</div>`;
      }
    }, 170);

    input.addEventListener('input', run);
    ['#searchKind', '#searchType', '#searchCategory'].forEach((sel) =>
      $(sel).addEventListener('change', run));
    document.addEventListener('keydown', (e) => {
      if (e.key === '/' && document.activeElement.tagName !== 'INPUT'
          && document.activeElement.tagName !== 'SELECT') {
        e.preventDefault();
        switchView('search');
        input.focus();
      }
    });
  }

  /* ---------------------------------------------------------------- 烹饪锅 */
  function initCook() {
    state.cookSlots = new Array(state.meta.max_slots || 4).fill(null);

    const render = () => {
      const n = state.meta.max_slots || 4;
      $('#cookSlots').innerHTML = state.cookSlots.map((it, i) => {
        if (!it) return `<div class="slot" data-i="${i}"><span class="s-empty">第 ${i + 1} 格<br>空</span></div>`;
        return `<div class="slot filled" data-i="${i}">
          <span class="s-del" data-del="${i}" title="移除">×</span>
          <span class="s-name">${esc(it.name_zh)}</span>
          <span class="s-en">${esc(it.name_en)}</span>
        </div>`;
      }).join('');
      const filled = state.cookSlots.filter(Boolean).length;
      $('#cookSlotsInfo').textContent = `当前 ${filled} / ${n} 格。`;
      $$('#cookSlots .s-del').forEach((el) => el.addEventListener('click', (e) => {
        e.stopPropagation();
        state.cookSlots[Number(el.dataset.del)] = null;
        render();
      }));
    };

    attachChooser('#cookPicker', '#cookDropdown', (it) => {
      const idx = state.cookSlots.findIndex((x) => !x);
      if (idx < 0) { toast('4 个格子都满了，先移除一格', true); return; }
      state.cookSlots[idx] = it;
      render();
    });

    $('#cookClear').addEventListener('click', () => {
      state.cookSlots = new Array(state.meta.max_slots || 4).fill(null);
      render();
      $('#cookResult').innerHTML = '';
    });

    $('#cookRun').addEventListener('click', async () => {
      const names = state.cookSlots.filter(Boolean).map((x) => x.id);
      if (!names.length) { toast('先往锅里放点食材', true); return; }
      try {
        const data = await api('/api/cook', {
          method: 'POST',
          body: { names, portable: $('#cookPortable').checked },
        });
        renderCookResult(data);
      } catch (err) { toast(err.message, true); }
    });

    render();
    state.renderCook = render;
  }

  function renderCookResult(data) {
    const box = $('#cookResult');
    const tags = data.tags.length
      ? data.tags.map((t) => `<span class="pill">${esc(t.tag)} ${num(t.value)}</span>`).join('')
      : '<span class="pill">（没有任何食物值）</span>';

    let html = `<div class="panel">
      <div class="panel-head"><h2>食物值合计</h2></div>
      <div class="tag-row">${tags}</div>`;
    if (data.empty_slots) {
      html += `<p class="hint">注意：烹饪锅需要放满 4 格，当前还空着 ${data.empty_slots} 格（按缺格计算，结果可能与游戏不同）。</p>`;
    }
    if (data.unknown && data.unknown.length) {
      html += `<p class="hint">无法识别的食材：${esc(data.unknown.join('、'))}</p>`;
    }
    html += '</div>';

    if (!data.candidates.length) {
      html += `<div class="result-hero warn"><h3>没有任何配方成立</h3>
        <div class="rh-sub">正常情况下游戏里不会出现这种组合。</div></div>`;
    } else if (data.is_tie) {
      html += `<div class="result-hero warn">
        <h3>优先级并列！</h3>
        <div class="rh-sub">游戏里会从下面这些产物中等概率随机取一个。</div>
        <div class="cards" style="margin-top:14px">
          ${data.candidates.map((c) => cardHtml(c)).join('')}
        </div></div>`;
    } else {
      const c = data.candidates[0];
      html += `<div class="result-hero">
        <h3>${esc(c.name_zh)}</h3>
        <div class="rh-sub">${esc(c.name_en)} · 优先级 ${num(c.priority)} ·
          ${esc(c.kind_zh)} · ${esc(c.perish_text)}</div>
        <div class="tag-row">${statPills(c.stats)}</div>
        <div class="row-actions">
          <button class="btn" id="cookDetail">查看这条的完整资料</button>
        </div>
      </div>`;
    }
    box.innerHTML = html;
    const btn = $('#cookDetail');
    if (btn) btn.addEventListener('click', () => {
      switchView('search');
      $('#searchInput').value = data.candidates[0].name_zh;
      $('#searchResults').innerHTML = cardHtml(data.candidates[0]);
      $('#searchResults').firstChild.classList.add('selected');
      $('#searchResults').firstChild.addEventListener('click', () =>
        showDetail(data.candidates[0].id, '#detailPane'));
      showDetail(data.candidates[0].id, '#detailPane');
    });
  }

  /* ---------------------------------------------------------------- 推荐 */
  function renderNeedChips() {
    const box = $('#recNeeds');
    box.innerHTML = state.meta.needs.map((n) => {
      const on = state.recNeeds.has(n.id) ? ' on' : '';
      return `<span class="chip${on}" data-need="${esc(n.id)}" title="${esc(n.aliases.join('、'))}">${esc(n.name_zh)}</span>`;
    }).join('');
    Array.from(box.children).forEach((el) => el.addEventListener('click', () => {
      const id = el.dataset.need;
      if (state.recNeeds.has(id)) state.recNeeds.delete(id); else state.recNeeds.add(id);
      renderNeedChips();
    }));
  }

  function renderRecHave() {
    const box = $('#recHave');
    if (!state.recHave.length) {
      box.innerHTML = '<span class="hint" style="margin:0">（没有添加现有食材）</span>';
      return;
    }
    box.innerHTML = state.recHave.map((it, i) =>
      `<span class="chip on">${esc(it.name_zh)}<span class="x" data-i="${i}">×</span></span>`).join('');
    Array.from(box.querySelectorAll('.x')).forEach((el) => el.addEventListener('click', () => {
      state.recHave.splice(Number(el.dataset.i), 1);
      renderRecHave();
    }));
  }

  function initRecommend() {
    $('#recCharacter').innerHTML = '<option value="">（不指定）</option>'
      + state.meta.characters.map((c) =>
        `<option value="${esc(c.id)}">${esc(c.name_zh)}（${esc(c.name_en)}）</option>`).join('');
    renderNeedChips();
    renderRecHave();

    attachChooser('#recPicker', '#recDropdown', (it) => {
      if (state.recHave.some((x) => x.id === it.id)) { toast('已经加过这个了'); return; }
      state.recHave.push(it);
      renderRecHave();
    });

    $('#recClear').addEventListener('click', () => {
      state.recNeeds = new Set();
      state.recHave = [];
      $('#recCharacter').value = '';
      renderNeedChips();
      renderRecHave();
      $('#recResult').innerHTML = '';
    });

    $('#recRun').addEventListener('click', async () => {
      $('#recResult').innerHTML = '<div class="loading">计算中…</div>';
      try {
        const data = await api('/api/recommend', {
          method: 'POST',
          body: {
            character: $('#recCharacter').value || null,
            needs: Array.from(state.recNeeds),
            have: state.recHave.map((x) => x.id),
            top: Number($('#recTop').value),
          },
        });
        renderRecommend(data);
      } catch (err) {
        $('#recResult').innerHTML = `<div class="empty">${esc(err.message)}</div>`;
      }
    });
  }

  function renderRecommend(data) {
    const head = [];
    if (data.character) head.push(`角色：${esc(data.character.name_zh)}`);
    if (data.needs.length) head.push('需求：' + data.needs.map((n) => esc(n.name_zh)).join('、'));
    if (data.have.length) head.push('现有食材：' + data.have.map((h) => esc(h.name_zh)).join('、'));

    if (!data.results.length) {
      $('#recResult').innerHTML = '<div class="panel"><div class="empty">没有符合条件的推荐</div></div>';
      return;
    }
    const maxScore = Math.max(...data.results.map((r) => r.score)) || 1;

    $('#recResult').innerHTML = `<div class="panel">
      <div class="panel-head"><h2>推荐结果</h2>
        <span class="hint" style="margin:0">${head.join('　|　') || '未指定条件，按综合收益排序'}</span></div>
      <div class="rank-list">
        ${data.results.map((r, i) => {
          const e = r.entity;
          const pct = Math.max(6, Math.round((r.score / maxScore) * 100));
          const reasons = r.reasons.map((t) => {
            const cls = /满足/.test(t) ? 'hit' : (/就能做/.test(t) ? 'good' : '');
            return `<span class="reason ${cls}">${esc(t)}</span>`;
          }).join('');
          const recipe = r.recipe ? `<div class="r-recipe">示例配方：${esc(r.recipe.text)}</div>` : '';
          return `<div class="rank" data-id="${esc(e.id)}">
            <div class="r-no ${i === 0 ? 'top' : ''}">${i + 1}</div>
            <div>
              <div class="r-name">${esc(e.name_zh)}
                <span class="pill ${e.kind === 'dish' ? 'kind-dish' : 'kind-ingredient'}">${esc(e.kind_zh)}</span>
                ${e.food_type_zh ? `<span class="pill">${esc(e.food_type_zh)}</span>` : ''}
                ${(e.favorite_of || []).length ? `<span class="pill fav">★ ${esc(e.favorite_of.join('、'))}</span>` : ''}
              </div>
              <div class="c-tags" style="margin-top:6px">${statPills(e.stats)}
                <span class="pill">保质 ${esc(e.perish_text)}</span></div>
              <div class="r-reasons">${reasons}</div>
              ${recipe}
            </div>
            <div class="score-wrap">
              <div class="score-val">${r.score.toFixed(3)}</div>
              <div class="score-bar"><i style="width:${pct}%"></i></div>
            </div>
          </div>`;
        }).join('')}
      </div></div>`;

    $$('#recResult .rank').forEach((el) => el.addEventListener('click', () => {
      switchView('search');
      $('#searchInput').value = '';
      showDetail(el.dataset.id, '#detailPane');
      $('#searchResults').innerHTML = '';
    }));
  }

  /* ---------------------------------------------------------------- 组合 */
  function renderComboHave() {
    const box = $('#comboHave');
    if (!state.comboHave.size) {
      box.innerHTML = '<span class="hint" style="margin:0">（还没有添加食材，重复添加同一种表示数量）</span>';
      return;
    }
    box.innerHTML = Array.from(state.comboHave.entries()).map(([id, n]) => {
      const it = state.ingredients.find((x) => x.id === id) || { name_zh: id };
      return `<span class="chip on" data-id="${esc(id)}">${esc(it.name_zh)}
        <span class="cnt">×${n}</span><span class="x" data-id="${esc(id)}">×</span></span>`;
    }).join('');
    Array.from(box.querySelectorAll('.x')).forEach((el) => el.addEventListener('click', () => {
      const id = el.dataset.id;
      const n = (state.comboHave.get(id) || 0) - 1;
      if (n <= 0) state.comboHave.delete(id); else state.comboHave.set(id, n);
      renderComboHave();
    }));
  }

  function initCombos() {
    renderComboHave();
    attachChooser('#comboPicker', '#comboDropdown', (it) => {
      state.comboHave.set(it.id, (state.comboHave.get(it.id) || 0) + 1);
      renderComboHave();
    });
    $('#comboClear').addEventListener('click', () => {
      state.comboHave.clear();
      renderComboHave();
      $('#comboResult').innerHTML = '';
    });
    $('#comboRun').addEventListener('click', async () => {
      const have = [];
      state.comboHave.forEach((n, id) => { for (let i = 0; i < n; i += 1) have.push(id); });
      if (have.length < 4) { toast('至少要 4 个食材才能凑一锅', true); return; }
      $('#comboResult').innerHTML = '<div class="loading">枚举组合中…</div>';
      try {
        const data = await api('/api/combos', { method: 'POST', body: { have, top: 14 } });
        renderCombos(data);
      } catch (err) {
        $('#comboResult').innerHTML = `<div class="empty">${esc(err.message)}</div>`;
      }
    });
  }

  function renderCombos(data) {
    if (!data.results.length) {
      $('#comboResult').innerHTML = '<div class="panel"><div class="empty">这批食材凑不出任何配方</div></div>';
      return;
    }
    const maxScore = Math.max(...data.results.map((r) => r.score)) || 1;
    $('#comboResult').innerHTML = `<div class="panel">
      <div class="panel-head"><h2>可行组合</h2>
        <span class="hint" style="margin:0">共 ${data.results.length} 种产物</span></div>
      <div class="rank-list">
        ${data.results.map((r, i) => {
          const e = r.entity;
          const pct = Math.max(6, Math.round((r.score / maxScore) * 100));
          return `<div class="rank" data-id="${esc(e.id)}">
            <div class="r-no ${i === 0 ? 'top' : ''}">${i + 1}</div>
            <div>
              <div class="r-name">${esc(e.name_zh)}
                <span class="pill kind-dish">料理</span>
                ${e.food_type_zh ? `<span class="pill">${esc(e.food_type_zh)}</span>` : ''}
              </div>
              <div class="c-tags" style="margin-top:6px">${statPills(e.stats)}</div>
              <div class="r-recipe">食材组合：${esc(r.combo.text)}</div>
              <div class="r-reasons">
                <span class="reason">约占组合 ${esc(r.prob_text)}</span>
                ${r.reasons
                  .filter((t) => !/用这批食材能做出/.test(t))
                  .map((t) => `<span class="reason hit">${esc(t)}</span>`).join('')}
              </div>
            </div>
            <div class="score-wrap">
              <div class="score-val">${r.score.toFixed(3)}</div>
              <div class="score-bar"><i style="width:${pct}%"></i></div>
            </div>
          </div>`;
        }).join('')}
      </div></div>`;
    $$('#comboResult .rank').forEach((el) => el.addEventListener('click', () => {
      switchView('search');
      $('#searchResults').innerHTML = '';
      showDetail(el.dataset.id, '#detailPane');
    }));
  }

  /* ---------------------------------------------------------------- 数据库 */
  async function loadDatabase() {
    const params = new URLSearchParams({ limit: '400' });
    if ($('#dbKind').value) params.set('kind', $('#dbKind').value);
    if ($('#dbType').value) params.set('type', $('#dbType').value);
    if ($('#dbDiet').value) params.set('diet', $('#dbDiet').value);
    if ($('#dbEffect').value) params.set('effect', $('#dbEffect').value);
    const q = $('#dbQuery').value.trim();
    if (q) params.set('query', q);
    params.set('sort', $('#dbSort').value);

    const tbody = $('#dbTable tbody');
    tbody.innerHTML = '<tr><td colspan="10" class="loading">加载中…</td></tr>';
    try {
      const data = await api('/api/browse?' + params.toString());
      tbody.innerHTML = data.items.map((c) => {
        const s = c.stats;
        return `<tr data-id="${esc(c.id)}">
          <td>${esc(c.name_zh)}</td>
          <td style="color:var(--text-faint)">${esc(c.name_en)}</td>
          <td class="c-id">${esc(c.id)}</td>
          <td>${esc(c.kind_zh)}</td>
          <td>${esc(c.food_type_zh || '')}</td>
          <td class="num">${num(s.hunger)}</td>
          <td class="num ${s.sanity > 0 ? 'pos' : (s.sanity < 0 ? 'neg' : '')}">${signed(s.sanity)}</td>
          <td class="num ${s.health > 0 ? 'pos' : (s.health < 0 ? 'neg' : '')}">${signed(s.health)}</td>
          <td>${esc(c.perish_text)}</td>
          <td class="num">${num(c.stack_limit)}</td>
        </tr>`;
      }).join('');
      $('#dbCount').textContent = `共 ${data.total} 条（最多显示 400 条），点击任意一行查看详情。`;
      Array.from(tbody.querySelectorAll('tr')).forEach((tr) => tr.addEventListener('click', () => {
        Array.from(tbody.querySelectorAll('tr')).forEach((x) => x.classList.remove('selected'));
        tr.classList.add('selected');
        showDetail(tr.dataset.id, '#dbDetail');
      }));
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="10" class="empty">${esc(err.message)}</td></tr>`;
    }
  }

  function initDatabase() {
    ['#dbKind', '#dbType', '#dbDiet', '#dbEffect', '#dbSort'].forEach((sel) =>
      $(sel).addEventListener('change', loadDatabase));
    $('#dbQuery').addEventListener('input', debounce(loadDatabase, 200));
    $('#dbClear').addEventListener('click', () => {
      $('#dbQuery').value = '';
      loadDatabase();
    });
  }

  /* ---------------------------------------------------------------- 角色 */
  function renderCharacters() {
    $('#charGrid').innerHTML = state.meta.characters.map((c) => {
      const fav = c.favorite_name
        ? `<a data-food="${esc(c.favorite_food)}">${esc(c.favorite_name)}</a>
           <span class="pill">饱食 ×${num(c.affinity_multiplier)}</span>`
        : '<span style="color:var(--text-faint)">没有最喜欢的食物</span>';
      const diet = (c.diet_rules || []).map((rule) => {
        const r = state.meta.diet_rules[rule];
        return r ? `<span class="pill neg">${esc(r.name_zh)}</span>` : '';
      }).join(' ');
      return `<div class="char-card">
        <div class="cc-head"><span class="cc-name">${esc(c.name_zh)}</span>
          <span class="cc-en">${esc(c.name_en)}</span>${diet}</div>
        <div class="cc-fav">最喜欢的食物：${fav}</div>
        <div class="cc-note">${esc(c.notes || '')}</div>
      </div>`;
    }).join('');
    $$('#charGrid [data-food]').forEach((a) => a.addEventListener('click', () => {
      switchView('search');
      showDetail(a.dataset.food, '#detailPane');
    }));
  }

  /* ---------------------------------------------------------------- 机制 */
  function renderMechanics() {
    $('#mechanicsDoc').innerHTML = `
      <h2>烹饪锅机制速查</h2>
      <h3>1. 判定流程</h3>
      <ul>
        <li>烹饪锅固定 <b>4 格</b>，放入 4 个食材后等待「烹饪时间」产出一份料理。</li>
        <li>每个食材带一组<b>食物值</b>（肉/鱼/蔬菜/水果/蛋/乳制品/甜味剂/脂肪/怪物食物/装饰/魔法/不可食用，
            另有「冰」「种子」两个辅助值），4 个食材的食物值<b>相加</b>。</li>
        <li>所有配方检查自己声明的条件（例如「肉 ≥3 且不含不可食用」）。成立的全部配方中，取
            <b>优先级 priority 最高</b>的一组。</li>
        <li>最高优先级若有多条并列，按权重随机出一个（本工具按等权模拟，并明确提示"并列"）。</li>
        <li>所有配方都不成立时，兜底产物是<b>湿哒哒的糊糊</b>（优先级 -10）。</li>
        <li>料理不能再放进烹饪锅；沃利的便携烹饪锅额外解锁 11 道专属料理。</li>
      </ul>

      <h3>2. 食物类型（12 类）</h3>
      <p>游戏里的 FOODTYPE 是配方判定的分类基础：</p>
      <table>
        <tr><th>肉</th><th>鱼</th><th>蔬菜</th><th>水果</th><th>蛋</th><th>乳制品</th></tr>
        <tr><td>meat</td><td>fish</td><td>veggie</td><td>fruit</td><td>egg</td><td>dairy</td></tr>
        <tr><th>甜味剂</th><th>脂肪</th><th>怪物食物</th><th>装饰</th><th>魔法</th><th>不可食用</th></tr>
        <tr><td>sweetener</td><td>fat</td><td>monster</td><td>decoration</td><td>magic</td><td>inedible</td></tr>
      </table>

      <h3>3. 档位换算（tuning.lua）</h3>
      <table>
        <tr><th>档位</th><th>生命</th><th>饱食</th><th>理智</th><th>保质</th></tr>
        <tr><td>tiny</td><td>1</td><td>9.375</td><td>5</td><td>—</td></tr>
        <tr><td>small</td><td>3</td><td>12.5</td><td>10</td><td>—</td></tr>
        <tr><td>medsmall</td><td>8</td><td>18.75</td><td>—</td><td>—</td></tr>
        <tr><td>med</td><td>20</td><td>25</td><td>15</td><td>10 天</td></tr>
        <tr><td>medlarge</td><td>30</td><td>—</td><td>20</td><td>—</td></tr>
        <tr><td>large</td><td>40</td><td>37.5</td><td>33</td><td>15 天</td></tr>
        <tr><td>huge</td><td>60</td><td>75</td><td>50</td><td>—</td></tr>
        <tr><td>morehuge</td><td>75</td><td>100</td><td>—</td><td>—</td></tr>
        <tr><td>superhuge</td><td>100</td><td>150</td><td>—</td><td>—</td></tr>
      </table>
      <p class="hint">烹饪时长 = 配方里的 cooktime × 20 秒。堆叠上限默认 20，显式设为
        <code>STACK_SIZE_SMALLITEM</code> 的为 40。</p>

      <h3>4. 最喜欢的食物</h3>
      <p>每个角色有 1 个最喜欢的食物，吃它时饱食度按倍率结算，效果等价于<b>额外 +15 饱食</b>，
        额外部分同样受新鲜度影响。倍率由食物的饱食度档位决定：</p>
      <table>
        <tr><th>原饱食</th><td>9.375</td><td>12.5</td><td>25</td><td>37.5</td><td>75</td><td>150</td></tr>
        <tr><th>倍率</th><td>2.6</td><td>2.2</td><td>1.6</td><td>1.4</td><td>1.2</td><td>1.1</td></tr>
      </table>

      <h3>5. 推荐是怎么算的</h3>
      <ul>
        <li>需求不直接对应字段，而是映射到一组「效果」。例如「回复生命」同时接受
            <code>直接回复生命</code> 与 <code>持续回复生命</code>（彩虹糖豆），这就是"一种需求多种特点"。</li>
        <li>每种效果按量纲折算到 0~1 的强度，再用
            <code>0.80×需求命中 + 0.30×覆盖度 + 0.18×综合收益 + 0.10×省食材</code> 打分。</li>
        <li>角色最喜欢的食物、以及"用现有食材就能做"只作为<b>加分项</b>，不会过滤掉其他食物。</li>
        <li>只有明确的饮食禁忌才做硬过滤：薇格弗德只吃肉与甜点，沃特不吃肉类。</li>
      </ul>

      <h3>6. 数据来源</h3>
      <p>数值以《饥荒：联机版》游戏脚本为一手来源
        （<code>cooking.lua</code> / <code>preparedfoods.lua</code> / <code>tuning.lua</code> /
        <code>prefabs/*.lua</code>），并用 Don't Starve Wiki 的表格交叉核对。
        配方判定式是把游戏原始的 Lua <code>test</code> 表达式逐字转译执行的，
        因此烹饪结果与游戏一致。</p>
    `;
  }

  /* ---------------------------------------------------------------- 初始化 */
  async function loadDefaultDishes() {
    const box = $('#searchResults');
    try {
      const data = await api('/api/browse?kind=dish&limit=120');
      paintCards(box, data.items);
      $('#searchHint').textContent =
        `共 ${data.total} 道料理。输入关键词开始检索；点任意卡片看完整资料；`
        + `按「/」键可以快速回到搜索框。`;
    } catch (err) {
      box.innerHTML = '';
    }
  }

  async function boot() {
    initTheme();
    try {
      const [meta, ing] = await Promise.all([api('/api/meta'), api('/api/ingredients')]);
      state.meta = meta;
      state.ingredients = ing.items;

      const c = meta.counts;
      $('#metaCounts').textContent =
        `${c.ingredients} 食材 · ${c.dishes} 料理 · ${c.characters} 角色`;

      // 填充食物类型与分类下拉
      const typeOptions = meta.food_types.core.concat(meta.food_types.extended);
      const typeHtml = typeOptions.map((t) =>
        `<option value="${esc(t.id)}">${esc(t.name_zh)}（${esc(t.id)}）</option>`).join('');
      $('#searchType').insertAdjacentHTML('beforeend', typeHtml);
      $('#dbType').insertAdjacentHTML('beforeend', typeHtml);
      $('#searchCategory').insertAdjacentHTML('beforeend',
        meta.categories.map((x) => `<option value="${esc(x)}">${esc(x)}</option>`).join(''));
      $('#dbDiet').insertAdjacentHTML('beforeend',
        meta.diet_filters.filter((f) => f.id).map((f) =>
          `<option value="${esc(f.id)}">${esc(f.name_zh)}</option>`).join(''));
      $('#dbEffect').insertAdjacentHTML('beforeend',
        meta.effect_filters.filter((f) => f.id).map((f) =>
          `<option value="${esc(f.id)}">${esc(f.name_zh)}</option>`).join(''));

      initTabs();
      initSearch();
      initCook();
      initRecommend();
      initCombos();
      initDatabase();
      window.addEventListener('hashchange', () => { if (!hashLock) applyHash(); });

      if (location.hash && location.hash.length > 1) {
        await applyHash();
      } else {
        switchView('search');
        await loadDefaultDishes();
      }
    } catch (err) {
      document.body.insertAdjacentHTML('afterbegin',
        `<div class="panel" style="margin:20px;border-color:var(--red)">
           <b style="color:var(--red)">界面初始化失败</b>
           <div class="hint">${esc(err.message)}</div>
           <div class="hint">请确认是通过 <code>python main.py web</code> 打开的这个页面。</div>
         </div>`);
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
