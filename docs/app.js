const state = {
  data: null,
  activeCategory: "全部",
  search: "",
  importantOnly: false,
  timeFilter: "all",
  basketIds: new Set(JSON.parse(localStorage.getItem("wechat_basket_ids") || "[]")),
};

const els = {
  siteTitle: document.getElementById("site-title"),
  siteDesc: document.getElementById("site-desc"),
  updatedAt: document.getElementById("updated-at"),
  pinnedSection: document.getElementById("pinned-section"),
  pinnedCount: document.getElementById("pinned-count"),
  pinnedGrid: document.getElementById("pinned-grid"),
  categoryTabs: document.getElementById("category-tabs"),
  searchInput: document.getElementById("search-input"),
  importantOnly: document.getElementById("important-only"),
  timeFilter: document.getElementById("time-filter"),
  resultCount: document.getElementById("result-count"),
  newsGrid: document.getElementById("news-grid"),
  themeToggle: document.getElementById("theme-toggle"),
  basketFab: document.getElementById("basket-fab"),
  basketCount: document.getElementById("basket-count"),
  basketModal: document.getElementById("basket-modal"),
  basketBackdrop: document.getElementById("basket-backdrop"),
  basketClose: document.getElementById("basket-close"),
  basketList: document.getElementById("basket-list"),
  basketClear: document.getElementById("basket-clear"),
  copyMarkdown: document.getElementById("copy-markdown"),
  copyWechatPrompt: document.getElementById("copy-wechat-prompt"),
  toast: document.getElementById("toast"),
};

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(msg) {
  els.toast.textContent = msg;
  els.toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => els.toast.classList.add("hidden"), 2400);
}

function formatTime(isoStr) {
  if (!isoStr) return "";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return isoStr;
  const diffMin = Math.floor((Date.now() - dt.getTime()) / 60000);
  if (diffMin < 1) return "刚刚";
  if (diffMin < 60) return `${diffMin} 分钟前`;
  if (diffMin < 1440) return `${Math.floor(diffMin / 60)} 小时前`;
  return dt.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function saveBasket() {
  localStorage.setItem("wechat_basket_ids", JSON.stringify([...state.basketIds]));
  updateBasketUI();
}

function getBasketItems() {
  if (!state.data) return [];
  return state.data.items.filter((it) => state.basketIds.has(it.id));
}

function updateBasketUI() {
  const items = getBasketItems();
  els.basketCount.textContent = items.length;
  els.basketFab.classList.toggle("hidden", items.length === 0);

  if (items.length === 0) {
    els.basketList.innerHTML = `<p style="color:var(--text-subtle);text-align:center;">素材篮为空</p>`;
    return;
  }

  els.basketList.innerHTML = items
    .map(
      (it) => `
      <div class="basket-item">
        <div>
          <div class="basket-item-title">[${escapeHtml(it.category)}] ${escapeHtml(it.title_zh)}</div>
          <div class="basket-item-meta">${escapeHtml(it.author || it.source_name)} · ${formatTime(it.published_at)}</div>
        </div>
        <button class="btn btn-ghost btn-sm" data-remove-id="${escapeHtml(it.id)}">移除</button>
      </div>
    `
    )
    .join("");

  els.basketList.querySelectorAll("[data-remove-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.basketIds.delete(btn.dataset.removeId);
      saveBasket();
      renderNews();
    });
  });
}

function formatSingleMarkdown(it) {
  return [
    `### ${it.title_zh}`,
    `- 分类：${it.category} | 重要度：${"★".repeat(it.importance || 3)}`,
    `- 来源：${it.author || it.source_name}`,
    `- 摘要：${it.summary_zh}`,
    `- 原文链接：${it.url}`,
  ].join("\n");
}

async function copyText(text, successMsg) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(successMsg);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    showToast(successMsg);
  }
}

function getFilteredItems(ignoreCategory = false) {
  if (!state.data) return [];
  const now = Date.now();
  const q = state.search.trim().toLowerCase();

  return state.data.items.filter((it) => {
    if (!ignoreCategory && state.activeCategory !== "全部" && it.category !== state.activeCategory) {
      return false;
    }
    if (state.importantOnly && (it.importance || 0) < 4) {
      return false;
    }
    if (state.timeFilter !== "all") {
      const ts = new Date(it.published_at).getTime();
      const limits = { "24h": 86400e3, "72h": 3 * 86400e3, "7d": 7 * 86400e3 };
      if (!Number.isNaN(ts) && now - ts > (limits[state.timeFilter] || Infinity)) {
        return false;
      }
    }
    if (q) {
      const hay = [
        it.title_zh,
        it.summary_zh,
        it.original_title,
        it.author,
        it.source_name,
        ...(it.tags || []),
      ]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderCategories() {
  const baseItems = getFilteredItems(true);
  const counts = { 全部: baseItems.length };
  const cats = ["全部", ...(state.data.categories || [])];

  for (const it of baseItems) {
    counts[it.category] = (counts[it.category] || 0) + 1;
  }

  els.categoryTabs.innerHTML = cats
    .map(
      (cat) => `
      <button
        type="button"
        class="cat-tab ${state.activeCategory === cat ? "active" : ""}"
        data-cat="${escapeHtml(cat)}"
      >
        <span>${escapeHtml(cat)}</span>
        <span class="cat-count">${counts[cat] || 0}</span>
      </button>
    `
    )
    .join("");

  els.categoryTabs.querySelectorAll(".cat-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeCategory = btn.dataset.cat;
      renderAll();
    });
  });
}

function renderNews() {
  const items = getFilteredItems(false);
  els.resultCount.textContent = `${items.length} 条新闻`;

  if (items.length === 0) {
    els.newsGrid.innerHTML = `<div class="empty-state">当前筛选条件下暂无新闻，试试切换分类或清空搜索词。</div>`;
    return;
  }

  els.newsGrid.innerHTML = items
    .map((it) => {
      const inBasket = state.basketIds.has(it.id);
      const stars = "★".repeat(Math.max(1, Math.min(5, Number(it.importance || 3))));
      const tagsHtml = (it.tags || [])
        .map((t) => `<span class="tag">#${escapeHtml(t)}</span>`)
        .join("");
      const origBlock = it.original_text
        ? `<details><summary class="orig-toggle">查看英文/原文</summary><p class="orig-text">${escapeHtml(it.original_text)}</p></details>`
        : "";

      return `
      <article class="news-card ${inBasket ? "selected" : ""}">
        <div class="card-top">
          <div class="card-badges">
            <span class="cat-badge">${escapeHtml(it.category || "其他")}</span>
            <span class="stars" title="重要度 ${it.importance || 3}/5">${stars}</span>
          </div>
          <span class="card-time">${formatTime(it.published_at)}</span>
        </div>

        <h2 class="card-title">
          <a href="${escapeHtml(it.url || "#")}" target="_blank" rel="noopener">${escapeHtml(it.title_zh)}</a>
        </h2>

        <p class="card-summary">${escapeHtml(it.summary_zh)}</p>
        ${origBlock}

        ${tagsHtml ? `<div class="card-tags">${tagsHtml}</div>` : ""}

        <div class="card-footer">
          <span class="source-label" title="${escapeHtml(it.source_name || "")}">${escapeHtml(it.author || it.source_name)}</span>
          <div class="card-actions">
            <button type="button" class="btn btn-ghost btn-sm" data-copy-id="${escapeHtml(it.id)}">复制素材</button>
            <button
              type="button"
              class="btn ${inBasket ? "btn-primary" : "btn-secondary"} btn-sm"
              data-basket-id="${escapeHtml(it.id)}"
            >
              ${inBasket ? "已加入素材篮" : "+ 素材篮"}
            </button>
          </div>
        </div>
      </article>
    `;
    })
    .join("");

  els.newsGrid.querySelectorAll("[data-copy-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = state.data.items.find((x) => x.id === btn.dataset.copyId);
      if (item) copyText(formatSingleMarkdown(item), "已复制单条新闻素材");
    });
  });

  els.newsGrid.querySelectorAll("[data-basket-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.basketId;
      if (state.basketIds.has(id)) {
        state.basketIds.delete(id);
      } else {
        state.basketIds.add(id);
      }
      saveBasket();
      renderNews();
    });
  });
}

function renderPinned() {
  if (!state.data || !els.pinnedSection) return;
  const pinnedItems = state.data.items.filter(
    (it) => it.pinned === true || it.category === "福利优惠"
  );

  if (pinnedItems.length === 0) {
    els.pinnedSection.classList.add("hidden");
    return;
  }

  els.pinnedSection.classList.remove("hidden");
  els.pinnedCount.textContent = `${pinnedItems.length} 条置顶`;

  els.pinnedGrid.innerHTML = pinnedItems
    .slice(0, 6)
    .map((it) => {
      const inBasket = state.basketIds.has(it.id);
      const isDeal = it.category === "福利优惠";
      const badgeLabel = isDeal ? "🎁 免费额度/优惠" : "🔥 重点置顶";
      return `
      <article class="pinned-card ${inBasket ? "selected" : ""}">
        <div class="card-top">
          <div class="card-badges">
            <span class="pin-pill">${badgeLabel}</span>
            <span class="cat-badge">${escapeHtml(it.category || "其他")}</span>
          </div>
          <span class="card-time">${formatTime(it.published_at)}</span>
        </div>
        <h3 class="card-title">
          <a href="${escapeHtml(it.url || "#")}" target="_blank" rel="noopener">${escapeHtml(it.title_zh)}</a>
        </h3>
        <p class="card-summary">${escapeHtml(it.summary_zh)}</p>
        <div class="card-footer">
          <span class="source-label" title="${escapeHtml(it.source_name || "")}">${escapeHtml(it.author || it.source_name)}</span>
          <div class="card-actions">
            <button type="button" class="btn btn-ghost btn-sm" data-copy-id="${escapeHtml(it.id)}">复制</button>
            <button
              type="button"
              class="btn ${inBasket ? "btn-primary" : "btn-secondary"} btn-sm"
              data-basket-id="${escapeHtml(it.id)}"
            >
              ${inBasket ? "已在素材篮" : "+ 素材篮"}
            </button>
          </div>
        </div>
      </article>
    `;
    })
    .join("");

  els.pinnedGrid.querySelectorAll("[data-copy-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = state.data.items.find((x) => x.id === btn.dataset.copyId);
      if (item) copyText(formatSingleMarkdown(item), "已复制置顶新闻素材");
    });
  });

  els.pinnedGrid.querySelectorAll("[data-basket-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.basketId;
      if (state.basketIds.has(id)) {
        state.basketIds.delete(id);
      } else {
        state.basketIds.add(id);
      }
      saveBasket();
      renderAll();
    });
  });
}

function renderAll() {
  renderPinned();
  renderCategories();
  renderNews();
  updateBasketUI();
}

function initTheme() {
  const saved = localStorage.getItem("news_theme");
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  const theme = saved || (prefersDark ? "dark" : "light");
  document.documentElement.dataset.theme = theme;

  els.themeToggle.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("news_theme", next);
  });
}

function initEvents() {
  els.searchInput.addEventListener("input", (e) => {
    state.search = e.target.value;
    renderAll();
  });
  els.importantOnly.addEventListener("change", (e) => {
    state.importantOnly = e.target.checked;
    renderAll();
  });
  els.timeFilter.addEventListener("change", (e) => {
    state.timeFilter = e.target.value;
    renderAll();
  });

  const closeModal = () => els.basketModal.classList.add("hidden");
  els.basketFab.addEventListener("click", () => els.basketModal.classList.remove("hidden"));
  els.basketClose.addEventListener("click", closeModal);
  els.basketBackdrop.addEventListener("click", closeModal);

  els.basketClear.addEventListener("click", () => {
    state.basketIds.clear();
    saveBasket();
    renderNews();
    closeModal();
  });

  els.copyMarkdown.addEventListener("click", () => {
    const md = getBasketItems().map(formatSingleMarkdown).join("\n\n---\n\n");
    copyText(md, "已复制全部选中素材（Markdown）");
  });

  els.copyWechatPrompt.addEventListener("click", () => {
    const md = getBasketItems().map(formatSingleMarkdown).join("\n\n");
    const prompt = [
      "请根据以下我筛选出的最新新闻素材，帮我撰写一篇适合微信公众号发布的深度资讯合集文章：",
      "要求：",
      "1. 提供 3 个高点击率但不标题党的公众号备选标题；",
      "2. 开头用 100 字左右做今日核心趋势导读；",
      "3. 正文按主题分小节展开，语言流畅专业、有观点提炼，避免生硬机翻；",
      "4. 结尾加一段简洁的总结与互动提问；",
      "5. 保留每条新闻的参考来源。",
      "",
      "以下是素材：",
      md,
    ].join("\n");
    copyText(prompt, "已复制公众号写作 Prompt，直接发给 Gemini 即可成稿");
  });
}

async function boot() {
  initTheme();
  initEvents();

  try {
    const resp = await fetch(`./data/news.json?t=${Date.now()}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.data = await resp.json();

    document.title = state.data.site_title || "我的推特新闻情报站";
    els.siteTitle.textContent = state.data.site_title || "我的推特新闻情报站";
    if (state.data.site_description) {
      els.siteDesc.textContent = state.data.site_description;
    }
    els.updatedAt.textContent = `最近更新：${formatTime(state.data.updated_at)}`;
    renderAll();
  } catch (err) {
    els.newsGrid.innerHTML = `
      <div class="empty-state">
        暂未加载到新闻数据（${escapeHtml(err.message)}）。<br/>
        请先运行 <code>python scripts/update_news.py --demo</code> 生成数据，并使用本地静态服务器预览。
      </div>
    `;
  }
}

boot();
