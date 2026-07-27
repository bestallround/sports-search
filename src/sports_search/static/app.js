const form = document.querySelector("#search-form");
const input = document.querySelector("#search-input");
const searchButton = document.querySelector("#search-button");
const aiSummarySwitch = document.querySelector("#ai-summary-switch");
const resultSection = document.querySelector("#result-section");
const resultTitle = document.querySelector("#result-title");
const metaList = document.querySelector("#meta-list");
const understoodQuery = document.querySelector("#understood-query");
const cardsContainer = document.querySelector("#cards");
const emptyState = document.querySelector("#empty-state");
const errorMessage = document.querySelector("#error-message");
const rawResponse = document.querySelector("#raw-response");
const rawJson = document.querySelector("#raw-json");
const AI_SUMMARY_STORAGE_KEY = "sports-search.ai-summary";

const TYPE_LABELS = {
  player_card: "PLAYER",
  team_card: "TEAM",
  match_card: "MATCH",
  article_card: "ARTICLE",
};

const FIELD_LABELS = {
  team: "소속",
  position: "포지션",
  nationality: "국적",
  league: "리그",
  country: "국가",
  city: "연고지",
  sport: "종목",
  status: "상태",
  minute: "경기 시간",
  started_at: "경기 시작",
  doc_type: "분류",
};

const MATCH_SCORE_FIELDS = new Set([
  "home_team",
  "away_team",
  "home_score",
  "away_score",
]);

let activeRequest;

function createElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function setLoading(isLoading) {
  searchButton.disabled = isLoading;
  searchButton.querySelector("span").textContent = isLoading ? "검색 중" : "검색";
}

function resetResult(query) {
  resultSection.hidden = false;
  resultTitle.textContent = `"${query}" 검색 결과`;
  metaList.replaceChildren();
  understoodQuery.replaceChildren();
  cardsContainer.replaceChildren();
  emptyState.hidden = true;
  errorMessage.hidden = true;
  rawResponse.hidden = true;
  rawResponse.open = false;
  rawJson.textContent = "";
}

function renderMeta(meta = {}) {
  const items = [
    ["응답", Number.isFinite(meta.took_ms) ? `${meta.took_ms}ms` : "-"],
    ["경로", meta.route || "-"],
    ["소스", Array.isArray(meta.sources) && meta.sources.length ? meta.sources.join(", ") : "-"],
  ];

  const fragment = document.createDocumentFragment();
  items.forEach(([label, value]) => {
    const chip = createElement("span", "meta-chip", label);
    chip.append(createElement("strong", "", value));
    fragment.append(chip);
  });
  metaList.replaceChildren(fragment);
}

function renderUnderstood(understood = {}) {
  const intent = createElement("span");
  intent.append("인식한 의도 ");
  intent.append(createElement("strong", "", understood.intent || "unknown"));

  const confidence = createElement("span");
  const confidenceValue =
    typeof understood.confidence === "number"
      ? `${Math.round(understood.confidence * 100)}%`
      : "-";
  confidence.append("신뢰도 ");
  confidence.append(createElement("strong", "", confidenceValue));

  const keywordList = createElement("span", "keyword-list");
  const keywords = Array.isArray(understood.keywords) ? understood.keywords : [];
  keywordList.append("키워드 ");
  if (keywords.length) {
    keywords.forEach((keyword) => {
      keywordList.append(createElement("span", "keyword", `#${keyword}`));
    });
  } else {
    keywordList.append(createElement("strong", "", "-"));
  }

  understoodQuery.replaceChildren(intent, confidence, keywordList);
}

function displayValue(key, value) {
  if (key === "minute" && Number.isFinite(value)) return `${value}분`;
  if (key === "started_at" && value) {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) {
      return new Intl.DateTimeFormat("ko-KR", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
    }
  }
  if (value && typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function renderFields(fields = {}, excluded = new Set()) {
  const list = createElement("ul", "field-list");
  Object.entries(fields)
    .filter(([key, value]) => {
      return !excluded.has(key) && value !== null && value !== undefined && value !== "";
    })
    .slice(0, 5)
    .forEach(([key, value]) => {
      const item = createElement("li");
      item.append(createElement("b", "", FIELD_LABELS[key] || key));
      item.append(displayValue(key, value));
      list.append(item);
    });
  return list.childElementCount ? list : null;
}

function renderScoreboard(fields) {
  const hasTeams = fields.home_team || fields.away_team;
  if (!hasTeams) return null;

  const board = createElement("div", "match-scoreboard");
  board.append(createElement("span", "match-team", fields.home_team || "HOME"));

  const homeScore = fields.home_score ?? "-";
  const awayScore = fields.away_score ?? "-";
  board.append(createElement("strong", "match-numbers", `${homeScore} : ${awayScore}`));
  board.append(createElement("span", "match-team", fields.away_team || "AWAY"));
  return board;
}

function safeSourceUrl(value) {
  if (!value) return null;
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

function renderCard(card, index) {
  const type = card.type || "article_card";
  const article = createElement(
    "article",
    `result-card ${type.replace("_", "-")}`,
  );
  article.style.animationDelay = `${Math.min(index * 70, 280)}ms`;

  const topLine = createElement("div", "card-topline");
  const typeWrap = createElement("div", "card-type");
  typeWrap.append(TYPE_LABELS[type] || type.replaceAll("_", " ").toUpperCase());
  if (type === "match_card" && card.fields?.status === "live") {
    typeWrap.append(createElement("span", "live-badge", "LIVE"));
  }
  topLine.append(typeWrap);

  if (typeof card.score === "number") {
    topLine.append(createElement("span", "card-score", `score ${card.score.toFixed(3)}`));
  }
  article.append(topLine);
  article.append(createElement("h3", "", card.title || "제목 없음"));

  const summaryBlock = createElement("div", "card-summary-block");
  if (card.ai_summarized) {
    summaryBlock.append(createElement("span", "ai-summary-badge", "AI 요약"));
  }
  summaryBlock.append(
    createElement("p", "card-summary", card.summary || "요약 정보가 없습니다."),
  );
  article.append(summaryBlock);

  const fields = card.fields && typeof card.fields === "object" ? card.fields : {};
  if (type === "match_card") {
    const scoreboard = renderScoreboard(fields);
    if (scoreboard) article.append(scoreboard);
  }

  const fieldList = renderFields(
    fields,
    type === "match_card" ? MATCH_SCORE_FIELDS : new Set(),
  );
  if (fieldList) article.append(fieldList);

  const sourceUrl = safeSourceUrl(card.source_url);
  if (sourceUrl) {
    const link = createElement("a", "card-link", "원문 보기 ↗");
    link.href = sourceUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    article.append(link);
  }

  return article;
}

function renderResponse(data) {
  renderMeta(data.meta);
  renderUnderstood(data.understood);

  const cards = Array.isArray(data.cards) ? data.cards : [];
  if (!cards.length) {
    emptyState.hidden = false;
  } else {
    const fragment = document.createDocumentFragment();
    cards.forEach((card, index) => fragment.append(renderCard(card, index)));
    cardsContainer.replaceChildren(fragment);
  }

  rawJson.textContent = JSON.stringify(data, null, 2);
  rawResponse.hidden = false;
}

function apiErrorMessage(payload, status) {
  if (typeof payload?.detail === "string") return payload.detail;
  if (Array.isArray(payload?.detail)) {
    return payload.detail.map((item) => item.msg).filter(Boolean).join(", ");
  }
  return `검색 요청에 실패했습니다. (${status})`;
}

function isAiSummaryEnabled() {
  return Boolean(aiSummarySwitch?.checked);
}

function syncAiSummarySwitch() {
  if (!aiSummarySwitch) return;
  aiSummarySwitch.setAttribute(
    "aria-checked",
    aiSummarySwitch.checked ? "true" : "false",
  );
  try {
    localStorage.setItem(
      AI_SUMMARY_STORAGE_KEY,
      aiSummarySwitch.checked ? "1" : "0",
    );
  } catch {
    // Ignore storage failures (private mode, quota, etc.).
  }
}

function restoreAiSummarySwitch() {
  if (!aiSummarySwitch) return;
  try {
    const saved = localStorage.getItem(AI_SUMMARY_STORAGE_KEY);
    if (saved === "1") aiSummarySwitch.checked = true;
    if (saved === "0") aiSummarySwitch.checked = false;
  } catch {
    // Keep default (off).
  }
  syncAiSummarySwitch();
}

function buildSearchUrl(query) {
  const params = new URLSearchParams();
  params.set("q", query);
  if (isAiSummaryEnabled()) params.set("ai_summary", "1");
  return `?${params.toString()}`;
}

async function performSearch(query) {
  activeRequest?.abort();
  const request = new AbortController();
  activeRequest = request;

  resetResult(query);
  setLoading(true);
  resultSection.scrollIntoView({ behavior: "smooth", block: "start" });

  try {
    const response = await fetch("/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        ai_summary: isAiSummaryEnabled(),
      }),
      signal: request.signal,
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok) throw new Error(apiErrorMessage(payload, response.status));
    if (!payload || typeof payload !== "object") {
      throw new Error("API 응답 형식을 확인할 수 없습니다.");
    }
    renderResponse(payload);
    history.replaceState(null, "", buildSearchUrl(query));
  } catch (error) {
    if (error.name === "AbortError") return;
    errorMessage.textContent =
      error instanceof TypeError
        ? "서버에 연결할 수 없습니다. API 실행 상태를 확인해 주세요."
        : error.message;
    errorMessage.hidden = false;
  } finally {
    if (activeRequest === request) setLoading(false);
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const query = input.value.trim();
  if (query) performSearch(query);
});

aiSummarySwitch?.addEventListener("change", syncAiSummarySwitch);

document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => {
    const query = button.dataset.query;
    input.value = query;
    performSearch(query);
  });
});

restoreAiSummarySwitch();

const initialParams = new URLSearchParams(location.search);
if (initialParams.get("ai_summary") === "1" && aiSummarySwitch) {
  aiSummarySwitch.checked = true;
  syncAiSummarySwitch();
}
const initialQuery = initialParams.get("q")?.trim();
if (initialQuery) {
  input.value = initialQuery.slice(0, 500);
  performSearch(input.value);
}
