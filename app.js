const state = {
  articles: [],
  clientCount: 0,
  grain: "month",
  horizon: "all",
  type: "all",
  year: "all",
  month: "all",
  client: "all",
  categories: [],
  search: "",
  shown: 24,
  expandedWebsites: false,
};

const $ = (selector) => document.querySelector(selector);
const formatNumber = new Intl.NumberFormat("en-US");
const BYLINE_MILESTONE = 1000;
const BYLINE_CELEBRATION_MAX = 1050;
const BYLINE_MILESTONE_KEY = "portfolio-byline-milestone-1000";
let confettiLibraryPromise;
const formatDate = (date) => new Intl.DateTimeFormat("en", { month: "short", year: "numeric", timeZone: "UTC" }).format(date);
const escaped = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const dateOf = (value) => {
  if (value === null || value === undefined || value === "") return null;
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? null : date;
};
const effectiveDate = (article) =>
  dateOf(article.originalPublicationDate)
  || dateOf(article.publishedAt)
  || dateOf(article.addedAt);
const periodKey = (date, grain) => grain === "year"
  ? `${date.getUTCFullYear()}`
  : `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, "0")}`;
const niceAxis = (maximum, targetIntervals = 4) => {
  const rawStep = Math.max(1, maximum) / targetIntervals;
  const magnitude = 10 ** Math.floor(Math.log10(rawStep));
  const fraction = rawStep / magnitude;
  const factor = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 2.5 ? 2.5 : fraction <= 5 ? 5 : 10;
  const step = factor * magnitude;
  const upper = Math.ceil(maximum / step) * step;
  const count = Math.round(upper / step);
  return {
    maximum: upper || step,
    ticks: Array.from({ length: count + 1 }, (_, index) => Number((index * step).toFixed(2))),
  };
};

function initTheme() {
  const saved = localStorage.getItem("portfolio-theme");
  const theme = saved || "dark";
  document.documentElement.dataset.theme = theme;
  $("#theme-label").textContent = theme === "dark" ? "Dark" : "Light";
  $("#theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("portfolio-theme", next);
    $("#theme-label").textContent = next === "dark" ? "Dark" : "Light";
  });
}

function renderMetrics(data) {
  const byline = data.articles.filter((article) => !article.ghostwriting).length;
  const ghost = data.articles.length - byline;
  $("#metric-total").textContent = formatNumber.format(data.articles.length);
  $("#metric-byline").textContent = formatNumber.format(byline);
  $("#metric-ghost").textContent = formatNumber.format(ghost);
  $("#metric-reach").textContent = `${formatNumber.format(Math.round((data.clientCount + 5) / 10) * 10)}+`;
  const generated = dateOf(data.generatedAt);
  $("#updated-label").textContent = generated
    ? `DATA UPDATED ${generated.toLocaleDateString("en", { month: "short", day: "numeric", year: "numeric" }).toUpperCase()}`
    : "DATA SNAPSHOT";
  return byline;
}

function celebrateBylineMilestone(byline) {
  const metric = $("#metric-byline")?.closest(".metric");
  if (byline >= BYLINE_MILESTONE) metric?.classList.add("milestone-achieved");

  const testMode = new URLSearchParams(window.location.search).get("celebrate") === "1000";
  const inCelebrationWindow = byline >= BYLINE_MILESTONE && byline <= BYLINE_CELEBRATION_MAX;
  if (!testMode && !inCelebrationWindow) return;
  if (!testMode) {
    try {
      if (localStorage.getItem(BYLINE_MILESTONE_KEY)) return;
      localStorage.setItem(BYLINE_MILESTONE_KEY, "shown");
    } catch {
      // The milestone should still be celebrated when browser storage is unavailable.
    }
  }

  const message = document.createElement("div");
  message.className = "toast milestone-toast";
  message.setAttribute("role", "status");
  message.setAttribute("aria-live", "polite");
  message.innerHTML = "🤩 <strong>1,000 articles</strong> under my name! A milestone worth celebrating 🎊";
  document.body.append(message);
  window.setTimeout(() => message.remove(), 5000);
  if (metric) {
    scrollToMilestone(metric);
    metric.classList.remove("milestone-highlight");
    void metric.offsetWidth;
    metric.classList.add("milestone-highlight");
  }

  loadConfettiLibrary()
    .then((confetti) => {
      confetti({
        particleCount: 150,
        spread: 105,
        startVelocity: 48,
        origin: { y: 0.68 },
        disableForReducedMotion: !testMode,
      });
      window.setTimeout(() => {
        confetti({
          particleCount: 90,
          spread: 125,
          startVelocity: 38,
          origin: { y: 0.68 },
          disableForReducedMotion: !testMode,
        });
      }, 250);
    })
    .catch(() => {
      // Keep the milestone message visible if the CDN is unavailable.
    });
}

function scrollToMilestone(element) {
  const targetTop = element.getBoundingClientRect().top + window.scrollY
    - (window.innerHeight - element.offsetHeight) / 2;
  const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
  const destination = Math.max(0, Math.min(targetTop, maxScroll));
  const start = window.scrollY;
  const distance = destination - start;
  const startTime = performance.now();
  const duration = 1000;
  const root = document.documentElement;
  const previousScrollBehavior = root.style.scrollBehavior;
  root.style.scrollBehavior = "auto";
  function animateScroll(now) {
    const progress = Math.min((now - startTime) / duration, 1);
    const eased = 1 - (1 - progress) ** 3;
    window.scrollTo(0, start + distance * eased);
    if (progress < 1) {
      window.requestAnimationFrame(animateScroll);
    } else {
      root.style.scrollBehavior = previousScrollBehavior;
    }
  }
  window.requestAnimationFrame(animateScroll);
}

function loadConfettiLibrary() {
  if (typeof window.confetti === "function") return Promise.resolve(window.confetti);
  if (confettiLibraryPromise) return confettiLibraryPromise;
  confettiLibraryPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://cdn.jsdelivr.net/npm/canvas-confetti@1.9.3/dist/confetti.browser.min.js";
    script.async = true;
    script.onload = () => typeof window.confetti === "function"
      ? resolve(window.confetti)
      : reject(new Error("Confetti library did not initialize."));
    script.onerror = () => reject(new Error("Could not load the confetti library."));
    document.head.append(script);
  });
  return confettiLibraryPromise;
}

function getFiltered() {
  const query = state.search.trim().toLocaleLowerCase();
  return state.articles.filter((article) => {
    if (state.type === "byline" && article.ghostwriting) return false;
    if (state.type === "ghostwriting" && !article.ghostwriting) return false;
    const date = effectiveDate(article);
    if (state.year !== "all" && (!date || date.getUTCFullYear() !== Number(state.year))) return false;
    if (state.month !== "all" && (!date || periodKey(date, "month") !== state.month)) return false;
    if (state.client !== "all" && article.client !== state.client) return false;
    if (state.categories.length && !article.categories.some((category) => state.categories.includes(formatCategoryLabel(category)))) return false;
    if (query && !article.title.toLocaleLowerCase().includes(query)) return false;
    return true;
  });
}

function buildSelects() {
  const years = [...new Set(state.articles.map((article) => effectiveDate(article)?.getUTCFullYear()).filter(Boolean))].sort((a, b) => b - a);
  $("#year-filter").innerHTML = `<option value="all">Every year</option>${years.map((year) => `<option value="${year}">${year}</option>`).join("")}`;
  const clients = [...new Set(state.articles.map((article) => article.client))].sort((a, b) => a.localeCompare(b));
  $("#client-filter").innerHTML = `<option value="all">Every client</option>${clients.map((client) => `<option value="${escaped(client)}">${escaped(client)}</option>`).join("")}`;
  const categories = [...new Set(state.articles.flatMap((article) => article.categories.map(formatCategoryLabel)))]
    .sort((a, b) => a.localeCompare(b));
  $("#topic-filter-menu").innerHTML = categories.map((category) => `
    <label class="topic-filter-option">
      <input type="checkbox" value="${escaped(category)}" />
      <span>${escaped(category)}</span>
    </label>`).join("");
}

function timelineGroups({ cumulative = false } = {}) {
  const groups = new Map();
  for (const article of state.articles) {
    const date = effectiveDate(article);
    if (!date) continue;
    const key = periodKey(date, state.grain);
    if (!groups.has(key)) groups.set(key, { key, date, byline: 0, ghost: 0 });
    const group = groups.get(key);
    article.ghostwriting ? group.ghost++ : group.byline++;
  }
  const sorted = [...groups.values()].sort((a, b) => a.key.localeCompare(b.key));
  let cutoff = null;
  if (state.horizon !== "all" && sorted.length) {
    const latest = sorted.at(-1).date;
    cutoff = new Date(Date.UTC(latest.getUTCFullYear() - Number(state.horizon), latest.getUTCMonth(), 1));
  }
  if (!cumulative) return cutoff ? sorted.filter((group) => group.date >= cutoff) : sorted;
  let byline = 0;
  let ghost = 0;
  const accumulated = sorted.map((group) => {
    byline += group.byline;
    ghost += group.ghost;
    return { ...group, byline, ghost };
  });
  return cutoff ? accumulated.filter((group) => group.date >= cutoff) : accumulated;
}

function renderTimeline() {
  const host = $("#timeline-chart");
  const groups = timelineGroups();
  if (!groups.length) {
    host.innerHTML = '<div class="empty-state">No date data to chart yet.</div>';
    return;
  }
  const width = Math.max(630, host.clientWidth || 630);
  const height = 250;
  const margin = { top: 15, right: 12, bottom: 30, left: 34 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const maxValue = Math.max(1, ...groups.map((group) => group.byline + group.ghost));
  const scale = niceAxis(maxValue);
  const max = scale.maximum;
  const step = plotWidth / groups.length;
  const barWidth = Math.max(3, Math.min(state.grain === "year" ? 36 : 20, step * 0.62));
  const y = (value) => margin.top + plotHeight - (value / max) * plotHeight;
  const grids = scale.ticks.map((value) => {
    const position = y(value);
    return `<line x1="${margin.left}" x2="${width - margin.right}" y1="${position}" y2="${position}" stroke="var(--line)" stroke-dasharray="${value ? "2 4" : "none"}"/><text x="${margin.left - 8}" y="${position + 3}" text-anchor="end" fill="var(--muted)" font-size="10" font-family="DM Mono,monospace">${value}</text>`;
  }).join("");
  const bars = groups.map((group, index) => {
    const x = margin.left + step * index + (step - barWidth) / 2;
    const total = group.byline + group.ghost;
    const bylineHeight = Math.max(group.byline ? 1 : 0, (group.byline / max) * plotHeight);
    const ghostHeight = Math.max(group.ghost ? 1 : 0, (group.ghost / max) * plotHeight);
    const bylineY = margin.top + plotHeight - bylineHeight;
    const ghostY = bylineY - ghostHeight;
    const label = state.grain === "year" ? group.key : formatDate(group.date);
    const tooltip = `${label}: ${formatNumber.format(total)} articles (${group.byline} byline, ${group.ghost} ghostwritten)`;
    const month = state.grain === "month" ? group.key.split("-")[1] : "";
    const axisLabel = state.grain === "year" ? label : (month === "01" || index === groups.length - 1 ? label : "");
    const anchor = index === groups.length - 1 ? "end" : "middle";
    const axis = axisLabel ? `<text x="${x + barWidth / 2}" y="${height - 7}" text-anchor="${anchor}" fill="var(--muted)" font-size="10" font-family="DM Mono,monospace">${escaped(axisLabel)}</text>` : "";
    return `<g class="chart-bar" tabindex="0" role="button" aria-label="${escaped(tooltip)}" data-period="${group.key}" data-grain="${state.grain}"><title>${escaped(tooltip)}</title><rect x="${x}" y="${bylineY}" width="${barWidth}" height="${bylineHeight}" rx="2" fill="var(--byline)"/><rect x="${x}" y="${ghostY}" width="${barWidth}" height="${ghostHeight}" rx="2" fill="var(--chart-secondary)"/>${axis}</g>`;
  }).join("");
  host.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Articles published over time">${grids}${bars}</svg>`;
  host.querySelectorAll(".chart-bar").forEach((bar) => {
    const apply = () => {
      applyPeriod(bar.dataset.period);
    };
    bar.addEventListener("click", apply);
    bar.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); apply(); }
    });
  });
  $("#timeline-start").textContent = groups[0].key;
  $("#timeline-end").textContent = groups.at(-1).key;
}

function applyPeriod(period) {
  state.year = period.slice(0, 4);
  state.month = period.length > 4 ? period : "all";
  $("#year-filter").value = state.year;
  renderAll();
  $("#article-list").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderEvolution() {
  const host = $("#evolution-chart");
  const groups = timelineGroups({ cumulative: true });
  if (!groups.length) {
    host.innerHTML = '<div class="empty-state">No date data to chart yet.</div>';
    return;
  }
  const width = Math.max(630, host.clientWidth || 630);
  const height = 220;
  const margin = { top: 16, right: 12, bottom: 28, left: 36 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const totals = groups.map((group) => group.byline + group.ghost);
  const scale = niceAxis(Math.max(1, ...totals));
  const max = scale.maximum;
  const x = (index) => margin.left + (groups.length === 1 ? plotWidth / 2 : (index / (groups.length - 1)) * plotWidth);
  const y = (value) => margin.top + plotHeight - (value / max) * plotHeight;
  const points = groups.map((group, index) => `${x(index)},${y(group.byline + group.ghost)}`);
  const baseline = margin.top + plotHeight;
  const areaPath = `M ${points[0]} L ${points.slice(1).join(" L ")} L ${x(groups.length - 1)},${baseline} L ${x(0)},${baseline} Z`;
  const linePath = `M ${points.join(" L ")}`;
  const grids = scale.ticks.map((value) => {
    const position = y(value);
    return `<line x1="${margin.left}" x2="${width - margin.right}" y1="${position}" y2="${position}" stroke="var(--line)" stroke-dasharray="${value ? "2 4" : "none"}"/><text x="${margin.left - 8}" y="${position + 3}" text-anchor="end" fill="var(--muted)" font-size="10" font-family="DM Mono,monospace">${value}</text>`;
  }).join("");
  const labels = groups.map((group, index) => {
    const label = state.grain === "year" ? group.key : formatDate(group.date);
    const month = state.grain === "month" ? group.key.split("-")[1] : "";
    const show = state.grain === "year" || month === "01" || index === groups.length - 1;
    const anchor = index === groups.length - 1 ? "end" : "middle";
    return show ? `<text x="${x(index)}" y="${height - 6}" text-anchor="${anchor}" fill="var(--muted)" font-size="10" font-family="DM Mono,monospace">${escaped(label)}</text>` : "";
  }).join("");
  const markers = groups.map((group, index) => {
    const total = group.byline + group.ghost;
    const label = state.grain === "year" ? group.key : formatDate(group.date);
    const period = group.key;
    const tooltip = `${label}: ${formatNumber.format(total)} cumulative articles`;
    return `<g class="evolution-point" data-period="${period}" tabindex="0" role="button" aria-label="${escaped(tooltip)}"><title>${escaped(tooltip)}</title><circle cx="${x(index)}" cy="${y(total)}" r="11" fill="transparent"/><circle cx="${x(index)}" cy="${y(total)}" r="3.7" fill="var(--surface)" stroke="var(--chart-primary)" stroke-width="2"/></g>`;
  }).join("");
  host.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Cumulative portfolio article count over time"><defs><linearGradient id="evolution-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="var(--chart-primary)"/><stop offset="1" stop-color="var(--chart-primary)" stop-opacity="0"/></linearGradient></defs>${grids}<path class="evolution-area" d="${areaPath}"/><path class="evolution-line" d="${linePath}"/>${markers}${labels}</svg>`;
  host.querySelectorAll(".evolution-point").forEach((marker) => {
    const choose = () => applyPeriod(marker.dataset.period);
    marker.addEventListener("click", choose);
    marker.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); }
    });
  });
  $("#evolution-start").textContent = groups[0].key;
  $("#evolution-end").textContent = groups.at(-1).key;
}

function renderBreakdowns() {
  const websites = new Map();
  const topics = new Map();
  const outletCounts = new Map([["Company blogs", 0], ["Medium", 0], ["Dev.to", 0], ["Substack", 0], ["HackerNoon", 0], ["Kaggle", 0], ["Other", 0]]);
  for (const article of state.articles) {
    if (!websites.has(article.client)) {
      websites.set(article.client, {
        name: article.client,
        count: 0,
        authorPages: new Map(),
      });
    }
    const website = websites.get(article.client);
    website.count += 1;
    if (article.authorUrl) {
      const current = website.authorPages.get(article.authorUrl) ?? {
        count: 0,
        ownBlog: article.platformKind === "own_blog",
      };
      current.count += 1;
      current.ownBlog ||= article.platformKind === "own_blog";
      website.authorPages.set(article.authorUrl, current);
    }
    for (const topic of article.categories) {
      const label = formatCategoryLabel(topic);
      topics.set(label, (topics.get(label) ?? 0) + 1);
    }
    const outlet = article.platformKind === "own_blog"
      ? "Company blogs"
      : /medium/i.test(article.platform) ? "Medium"
        : /dev\.to/i.test(article.platform) ? "Dev.to"
        : /substack/i.test(article.platform) ? "Substack"
          : /hackernoon/i.test(article.platform) ? "HackerNoon"
            : /kaggle/i.test(article.platform) ? "Kaggle" : "Other";
    outletCounts.set(outlet, (outletCounts.get(outlet) ?? 0) + 1);
  }
  const websiteRows = [...websites.values()]
    .map((website) => ({
      ...website,
      authorUrl: [...website.authorPages.entries()]
        .sort((a, b) => Number(b[1].ownBlog) - Number(a[1].ownBlog) || b[1].count - a[1].count)[0]?.[0] ?? null,
    }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
  const outletRows = [...outletCounts]
    .map(([name, count]) => ({ name, count }))
    .filter((item) => item.name === "Other" || item.count > 0)
    .sort((a, b) => {
      if (a.name === "Other") return 1;
      if (b.name === "Other") return -1;
      return b.count - a.count || a.name.localeCompare(b.name);
    });
  const topicRows = [...topics].map(([name, count]) => ({ name, count }))
    .sort((a, b) => {
      const aIsOther = /^(other|others|miscellaneous|uncategorized)$/i.test(a.name);
      const bIsOther = /^(other|others|miscellaneous|uncategorized)$/i.test(b.name);
      if (aIsOther !== bIsOther) return aIsOther ? 1 : -1;
      return b.count - a.count || a.name.localeCompare(b.name);
    });
  renderWebsiteTable(websiteRows);
  renderTypeList(outletRows);
  renderTopicHistogram(topicRows);
}

function renderWebsiteTable(websites) {
  const shown = state.expandedWebsites ? websites : websites.slice(0, 8);
  $("#client-chart-more").hidden = websites.length <= 8;
  $("#client-chart-more").textContent = state.expandedWebsites
    ? "Show top 8 ↑" : `Show all ${websites.length} clients ↓`;
  if (!shown.length) {
    $("#client-table").innerHTML = '<div class="bar-empty">No clients in this selection.</div>';
    return;
  }
  $("#client-table").innerHTML = `<div class="client-table-scroll"><table class="client-table">
    <thead><tr><th scope="col">Client</th><th scope="col">Author page</th><th scope="col">Articles</th></tr></thead>
    <tbody>${shown.map((website) => {
      const authorPage = website.authorUrl
        ? `<a class="author-page-link" href="${escaped(website.authorUrl)}" target="_blank" rel="noreferrer" aria-label="Open ${escaped(website.name)}'s author page"><span class="author-page-label">${escaped(website.name)}'s author page ↗</span><i class="fa-solid fa-arrow-up-right-from-square author-page-mobile-icon" aria-hidden="true"></i></a>`
        : '<span class="no-author-page">—</span>';
      return `<tr><th scope="row">${escaped(website.name)}</th><td>${authorPage}</td><td>${formatNumber.format(website.count)}</td></tr>`;
    }).join("")}</tbody>
  </table></div>`;
}

function renderTypeList(types) {
  const max = Math.max(1, ...types.map((item) => item.count));
  $("#type-list").innerHTML = types.map((item, index) => `
    <article class="type-row">
      <span class="type-rank">${String(index + 1).padStart(2, "0")}</span>
      <div class="type-main"><strong>${escaped(item.name)}</strong><span class="type-track"><i style="--width:${(item.count / max) * 100}%"></i></span></div>
      <span class="type-count">${formatNumber.format(item.count)} <small>articles</small></span>
    </article>`).join("");
}

function renderTopicHistogram(topics) {
  const max = Math.max(1, ...topics.map((item) => item.count));
  $("#topic-histogram").innerHTML = topics.map((item) => `
    <div class="topic-row">
      <span class="topic-name">${escaped(item.name)}</span>
      <span class="topic-track"><i style="--width:${(item.count / max) * 100}%"></i></span>
      <span class="topic-count">${formatNumber.format(item.count)}</span>
    </div>`).join("");
}

function formatCategoryLabel(value) {
  const preferred = {
    ai: "AI", api: "API", apis: "APIs", aws: "AWS", ci: "CI", cd: "CD", css: "CSS",
    devops: "DevOps", html: "HTML", http: "HTTP", json: "JSON", mysql: "MySQL",
    nosql: "NoSQL", php: "PHP", postgresql: "PostgreSQL", seo: "SEO", sql: "SQL",
    ui: "UI", ux: "UX", xml: "XML",
  };
  return String(value).trim().replace(/[-_]+/g, " ").replace(/\s+/g, " ").split(" ")
    .map((word) => preferred[word.toLocaleLowerCase()] ?? `${word[0]?.toLocaleUpperCase() ?? ""}${word.slice(1)}`)
    .join(" ");
}
function renderHighlights() {
  const dated = state.articles
    .map((article) => effectiveDate(article))
    .filter(Boolean)
    .sort((a, b) => a - b);
  const months = new Map();
  const years = new Map();
  for (const date of dated) {
    const monthKey = periodKey(date, "month");
    const yearKey = String(date.getUTCFullYear());
    months.set(monthKey, (months.get(monthKey) ?? 0) + 1);
    years.set(yearKey, (years.get(yearKey) ?? 0) + 1);
  }
  const busiestMonth = [...months].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).at(0);
  const busiestYear = [...years].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).at(0);
  $("#stat-month").textContent = busiestMonth
    ? formatDate(new Date(`${busiestMonth[0]}-02T00:00:00Z`)) : "—";
  $("#stat-month-count").textContent = busiestMonth ? `${formatNumber.format(busiestMonth[1])} articles` : "—";
  $("#stat-year").textContent = busiestYear?.[0] ?? "—";
  $("#stat-year-count").textContent = busiestYear ? `${formatNumber.format(busiestYear[1])} articles` : "—";
  $("#stat-active-years").textContent = `${formatNumber.format(years.size)}+`;
  $("#stat-average").textContent = years.size
    ? formatNumber.format(Math.round(dated.length / years.size)) : "—";

  const domains = new Set(state.articles.map((article) => article.platformDomain).filter(Boolean));
  $("#stat-domains").textContent = formatNumber.format(domains.size);

  if (dated.length) {
    const first = dated[0];
    const last = dated.at(-1);
    const monthSpan = (last.getUTCFullYear() - first.getUTCFullYear()) * 12
      + last.getUTCMonth() - first.getUTCMonth() + 1;
    $("#stat-monthly-average").textContent = (dated.length / monthSpan).toFixed(1);
  } else {
    $("#stat-monthly-average").textContent = "—";
  }

  const personalPlatforms = new Set(["dev.to", "hackernoon.com", "medium.com"]);
  const personalCount = state.articles.filter((article) =>
    personalPlatforms.has(String(article.platformDomain).toLowerCase())
  ).length;
  const externalCount = state.articles.filter((article) =>
    article.platformKind === "own_blog"
  ).length;
  const classifiedCount = personalCount + externalCount;
  $("#stat-external-share").textContent = classifiedCount
    ? `${Math.round((externalCount / classifiedCount) * 100)}%` : "—";
  $("#stat-external-foot").textContent = classifiedCount
    ? `${Math.round((personalCount / classifiedCount) * 100)}% on Medium, Dev.to, and HackerNoon`
    : "No classified articles";

  const clientArticleCounts = new Map();
  for (const article of state.articles) {
    clientArticleCounts.set(article.client, (clientArticleCounts.get(article.client) ?? 0) + 1);
  }
  const repeatClients = [...clientArticleCounts.values()].filter((count) => count > 1).length;
  $("#stat-repeat-client-share").textContent = clientArticleCounts.size
    ? `${Math.round((repeatClients / clientArticleCounts.size) * 100)}%` : "—";
}

function articleBadges(article) {
  const platform = article.platformKind === "own_blog" ? "Blog" : article.platform;
  const badges = [`<span class="badge platform">${escaped(platform || "Platform")}</span>`, article.ghostwriting
    ? '<span class="badge ghost">GHOSTWRITTEN</span>'
    : '<span class="badge byline">BYLINE</span>'];
  if (!article.online) badges.push('<span class="badge offline">OFFLINE</span>');
  return badges.join("");
}

function renderArticles() {
  const filtered = getFiltered().sort((a, b) => (effectiveDate(b)?.valueOf() ?? 0) - (effectiveDate(a)?.valueOf() ?? 0));
  $("#result-count").textContent = `${formatNumber.format(filtered.length)} ${filtered.length === 1 ? "article" : "articles"}`;
  const visible = filtered.slice(0, state.shown);
  const host = $("#article-list");
  if (!visible.length) {
    host.innerHTML = '<div class="empty-state">Nothing found. Try a different search or reset your filters.</div>';
  } else {
    host.innerHTML = visible.map((article) => {
      const date = effectiveDate(article);
      const dateLabel = date ? formatDate(date) : "Date n/a";
      const dateSource = article.originalPublicationDate
        ? "Original Medium publication date"
        : article.publishedAt ? "Published date" : "Portfolio added date";
      const categories = article.categories.slice(0, 2).map((category) => `<span class="article-category">${escaped(formatCategoryLabel(category))}</span>`).join('<span class="article-meta-sep">·</span>');
      const badges = articleBadges(article);
      return `<article class="article-row">
        <div class="article-main">
          <a class="article-title" href="${escaped(article.url)}" target="_blank" rel="noreferrer">${escaped(article.title)}</a>
          <div class="article-meta">${badges}${categories ? `${badges ? '<span class="article-meta-sep">·</span>' : ""}${categories}` : ""}</div>
        </div>
        <span class="article-platform"><a href="${escaped(article.platformUrl)}" target="_blank" rel="noreferrer">${escaped(article.client)}</a></span>
        <time class="article-date" datetime="${escaped(date?.toISOString() ?? "")}" title="${dateSource}">${dateLabel}</time>
      </article>`;
    }).join("");
  }
  $("#load-more").classList.toggle("hidden", filtered.length <= state.shown);
  const chips = [];
  if (state.type !== "all") chips.push(state.type === "byline" ? "Under my name" : "Ghostwritten");
  if (state.year !== "all") chips.push(state.year);
  if (state.month !== "all") chips.push(formatDate(new Date(`${state.month}-02T12:00:00`)));
  if (state.client !== "all") chips.push(state.client);
  chips.push(...state.categories);
  if (state.search) chips.push(`Search: ${state.search}`);
  $("#active-filters").innerHTML = chips.map((chip) => `<span class="filter-chip">${escaped(chip)}</span>`).join("");
  $("#active-filters").classList.toggle("hidden", !chips.length);
}

function renderAll() {
  renderTimeline();
  renderEvolution();
  renderBreakdowns();
  renderHighlights();
  renderArticles();
  positionChartsAtLatest();
}

function positionChartsAtLatest() {
  if (!window.matchMedia("(max-width: 760px)").matches) return;
  document.querySelectorAll(".timeline-scroll").forEach((chart) => {
    chart.scrollLeft = chart.scrollWidth;
  });
}

function bindControls() {
  $("#timeline-grain").addEventListener("click", (event) => {
    const button = event.target.closest("[data-grain]");
    if (!button) return;
    setTimelineGrain(button.dataset.grain);
  });
  $("#timeline-horizon").addEventListener("click", (event) => {
    const button = event.target.closest("[data-horizon]");
    if (!button) return;
    state.horizon = button.dataset.horizon;
    if (["1", "3"].includes(state.horizon)) setTimelineGrain("month");
    $("#timeline-horizon").querySelectorAll("button").forEach((item) => {
      const selected = item === button;
      item.classList.toggle("selected", selected);
      item.setAttribute("aria-pressed", String(selected));
    });
    renderTimeline();
    renderEvolution();
  });
  $("#search-input").addEventListener("input", (event) => {
    state.search = event.target.value;
    state.shown = 24;
    renderArticles();
  });
  $("#type-filter").addEventListener("change", (event) => { state.type = event.target.value; state.shown = 24; renderAll(); });
  $("#year-filter").addEventListener("change", (event) => { state.year = event.target.value; state.month = "all"; state.shown = 24; renderAll(); });
  $("#client-filter").addEventListener("change", (event) => { state.client = event.target.value; renderAll(); });
  $("#topic-filter-menu").addEventListener("change", () => {
    state.categories = [...$("#topic-filter-menu").querySelectorAll('input:checked')].map((input) => input.value);
    $("#topic-filter-label").textContent = state.categories.length
      ? `Topics (${state.categories.length})`
      : "Every topic";
    state.shown = 24;
    renderAll();
  });
  $("#topic-filter-toggle").addEventListener("click", () => {
    const expanded = $("#topic-filter-toggle").getAttribute("aria-expanded") === "true";
    $("#topic-filter-toggle").setAttribute("aria-expanded", String(!expanded));
    $("#topic-filter-menu").classList.toggle("hidden", expanded);
  });
  document.addEventListener("click", (event) => {
    if (event.target.closest("#topic-filter")) return;
    $("#topic-filter-toggle").setAttribute("aria-expanded", "false");
    $("#topic-filter-menu").classList.add("hidden");
  });
  $("#topic-filter").addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    $("#topic-filter-toggle").setAttribute("aria-expanded", "false");
    $("#topic-filter-menu").classList.add("hidden");
    $("#topic-filter-toggle").focus();
  });
  $("#client-chart-more").addEventListener("click", () => { state.expandedWebsites = !state.expandedWebsites; renderBreakdowns(); });
  $("#clear-filters").addEventListener("click", () => {
    Object.assign(state, { type: "all", year: "all", month: "all", client: "all", categories: [], search: "", shown: 24 });
    $("#type-filter").value = "all"; $("#year-filter").value = "all"; $("#client-filter").value = "all"; $("#topic-filter-menu").querySelectorAll('input:checked').forEach((input) => { input.checked = false; }); $("#topic-filter-label").textContent = "Every topic"; $("#topic-filter-toggle").setAttribute("aria-expanded", "false"); $("#topic-filter-menu").classList.add("hidden"); $("#search-input").value = "";
    renderAll();
  });
  $("#load-more").addEventListener("click", () => { state.shown += 24; renderArticles(); });
  let resizeTimer;
  window.addEventListener("resize", () => {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(() => {
      renderTimeline();
      renderEvolution();
      positionChartsAtLatest();
    }, 100);
  });
}

function setTimelineGrain(grain) {
  state.grain = grain;
  $("#timeline-grain").querySelectorAll("button").forEach((item) => {
    const selected = item.dataset.grain === grain;
    item.classList.toggle("selected", selected);
    item.setAttribute("aria-pressed", String(selected));
  });
  renderTimeline();
  renderEvolution();
}

async function start() {
  initTheme();
  bindControls();
  try {
  const data = await loadPortfolioDatabase();
    state.articles = data.articles;
    state.clientCount = data.clientCount;
    buildSelects();
    const byline = renderMetrics(data);
    renderAll();
    document.body.classList.remove("is-loading");
    $("#page-loader").remove();
    celebrateBylineMilestone(byline);
  } catch (error) {
    $("#updated-label").textContent = "DATA SNAPSHOT NOT FOUND";
    $("#article-list").innerHTML = `<div class="empty-state">Could not load the SQLite portfolio database. Serve the repository over HTTP so the dashboard can read <code>data/portfolio.sqlite3</code>.<br /><small>${escaped(error.message)}</small></div>`;
    document.body.classList.remove("is-loading");
    $("#page-loader").remove();
  }
}

async function loadPortfolioDatabase() {
  if (!window.initSqlJs) {
    await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.10.3/sql-wasm.js";
      script.onload = resolve;
      script.onerror = () => reject(new Error("Could not load the SQLite WASM runtime."));
      document.head.append(script);
    });
  }
  const SQL = await window.initSqlJs({
    locateFile: (filename) => `https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.10.3/${filename}`,
  });
  // The SQLite file changes independently of the page assets; don't let browsers
  // reuse a cached snapshot after a portfolio sync.
  const response = await fetch("./data/portfolio.sqlite3", { cache: "no-store" });
  if (!response.ok) throw new Error(`Database request failed (${response.status})`);
  const database = new SQL.Database(new Uint8Array(await response.arrayBuffer()));
  try {
  const articleColumns = database.exec("PRAGMA table_info(articles)")[0]?.values ?? [];
    const hasOriginalDate = articleColumns.some((column) => column[1] === "original_publication_date");
    const platformColumns = database.exec("PRAGMA table_info(platforms)")[0]?.values ?? [];
    const hasAuthorUrl = platformColumns.some((column) => column[1] === "author_url");
    const hasPlatformUrl = platformColumns.some((column) => column[1] === "url");
    const originalDateSelect = hasOriginalDate
      ? "a.original_publication_date AS originalPublicationDate"
      : "NULL AS originalPublicationDate";
    const authorUrlSelect = hasAuthorUrl ? "p.author_url AS authorUrl" : "NULL AS authorUrl";
    const platformUrlSelect = hasPlatformUrl
      ? "p.url AS platformUrl"
      : "('https://' || p.domain || '/') AS platformUrl";
    const articles = database.exec(`
      SELECT a.string_id AS id, a.title, a.url, a.added_at AS addedAt,
             a.published_at AS publishedAt,
               ${originalDateSelect}, a.categories, ${authorUrlSelect}, ${platformUrlSelect},
               a.ghostwriting, a.online, c.name AS client, p.name AS platform, p.domain AS platformDomain,
             p.kind AS platformKind
      FROM articles a
      JOIN clients c ON c.string_id = a.client_id
      JOIN platforms p ON p.string_id = a.platform_id
      WHERE a.translation_only = 0 AND a.partial = 0
      ORDER BY a.added_at, a.string_id
    `)[0]?.values ?? [];
    const fields = ["id", "title", "url", "addedAt", "publishedAt", "originalPublicationDate", "categories", "authorUrl", "platformUrl", "ghostwriting", "online", "client", "platform", "platformDomain", "platformKind"];
    const records = articles.map((row) => {
      const article = Object.fromEntries(fields.map((field, index) => [field, row[index]]));
      try { article.categories = JSON.parse(article.categories ?? "[]"); } catch { article.categories = []; }
      article.ghostwriting = Boolean(article.ghostwriting);
      article.online = Boolean(article.online);
      return article;
    });
    const scalar = (sql) => database.exec(sql)[0]?.values[0][0] ?? 0;
    return {
      articles: records,
      clientCount: scalar(
        "SELECT COUNT(DISTINCT client_id) FROM articles WHERE translation_only = 0 AND partial = 0",
      ),
      generatedAt: scalar("SELECT MAX(record_updated_at) FROM articles"),
    };
  } finally {
    database.close();
  }
}

start();
