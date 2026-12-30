const state = {
  token: localStorage.getItem("dodtrack_token") || "",
  user: null,
  board: null,
  users: [],
  projects: [],
  projectDetail: null,
  sprintDetail: null,
  selectedProjectId: "",
  selectedSprintId: "",
  historyEntries: [],
  historyMeta: { total: 0, page: 1, pages: 1, limit: 20 },
  historyFilters: {
    sprint_id: "",
    sprint_number: "",
    q: "",
    date_from: "",
    date_to: "",
    user_q: "",
    sprint_status: "",
  },
  historyResultsVisible: false,
  projectBoard: null,
  olderSprintPage: 1,
  selectedOlderSprintId: "",
};

const ONBOARDING_TITLE = "Onboarding y ayuda contextual";

const DOD_TEMPLATE = [
  ["La historia cumple sus criterios de aceptación", "Adecuación funcional", true],
  ["Existen pruebas y el resultado está registrado", "Fiabilidad", true],
  ["Otro desarrollador revisó el cambio", "Mantenibilidad", true],
  ["No quedan defectos críticos abiertos", "Fiabilidad", true],
  ["Se revisaron permisos y datos sensibles", "Seguridad", true],
  ["La documentación de la historia está actualizada", "Mantenibilidad", true],
  ["El cambio se integró en la rama acordada", "Compatibilidad", false],
  ["El tiempo de la operación principal está medido", "Eficiencia de desempeño", false],
];

const loginSection = document.getElementById("loginSection");
const appSection = document.getElementById("appSection");
const loginForm = document.getElementById("loginForm");
const loginError = document.getElementById("loginError");
const sessionBox = document.getElementById("sessionBox");
const projectSelect = document.getElementById("projectSelect");
const projectMeta = document.getElementById("projectMeta");
const memberList = document.getElementById("memberList");
const roleHint = document.getElementById("roleHint");
const boardTitle = document.getElementById("boardTitle");
const actionBar = document.getElementById("actionBar");
const onboardingBox = document.getElementById("onboardingBox");
const openSprintsBox = document.getElementById("openSprintsBox");
const closedSprintsPanel = document.getElementById("closedSprintsPanel");
const closedSprintTabs = document.getElementById("closedSprintTabs");
const closedSprintBox = document.getElementById("closedSprintBox");
const closedSprintPager = document.getElementById("closedSprintPager");
const closedSprintPrev = document.getElementById("closedSprintPrev");
const closedSprintNext = document.getElementById("closedSprintNext");
const closedSprintPageLabel = document.getElementById("closedSprintPageLabel");
const storyTemplate = document.getElementById("storyTemplate");
const logoutBtn = document.getElementById("logoutBtn");
const adminPanel = document.getElementById("adminPanel");
const managePanel = document.getElementById("managePanel");
const userForm = document.getElementById("userForm");
const userList = document.getElementById("userList");
const projectForm = document.getElementById("projectForm");
const sprintForm = document.getElementById("sprintForm");
const dodForm = document.getElementById("dodForm");
const dodEditor = document.getElementById("dodEditor");
const historyPanel = document.getElementById("historyPanel");
const historyList = document.getElementById("historyList");
const historySearchQuery = document.getElementById("historySearchQuery");
const historyResults = document.getElementById("historyResults");
const historyApplyFilters = document.getElementById("historyApplyFilters");
const historyClosedSprints = document.getElementById("historyClosedSprints");
const historyOpenSprints = document.getElementById("historyOpenSprints");
const historyStatusHint = document.getElementById("historyStatusHint");
const historyClearFilters = document.getElementById("historyClearFilters");
const historySummary = document.getElementById("historySummary");
const historyPager = document.getElementById("historyPager");
const historyPrevPage = document.getElementById("historyPrevPage");
const historyNextPage = document.getElementById("historyNextPage");
const historyPageLabel = document.getElementById("historyPageLabel");
const historyDateFrom = document.getElementById("historyDateFrom");
const historyDateTo = document.getElementById("historyDateTo");
const historyUserFilter = document.getElementById("historyUserFilter");

async function api(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const response = await fetch(path, { ...options, headers });
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch (_error) {
    data = { detail: text };
  }
  if (!response.ok) {
    const detail = data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message || "No se pudo completar la operación";
    const error = new Error(message);
    error.status = response.status;
    error.payload = detail;
    throw error;
  }
  return data;
}

function roleLabel(role) {
  return {
    admin: "Administrador",
    scrum_master: "Scrum Master",
    developer: "Desarrollador",
    product_owner: "Product Owner",
  }[role] || role;
}

function hasAction(action) {
  return (state.board?.actions || []).includes(action);
}

function showLogin() {
  loginSection.classList.remove("hidden");
  appSection.classList.add("hidden");
  sessionBox.classList.add("hidden");
}

function showApp() {
  loginSection.classList.add("hidden");
  appSection.classList.remove("hidden");
  sessionBox.classList.remove("hidden");
}

async function bootstrap() {
  if (!state.token) {
    showLogin();
    return;
  }
  try {
    const me = await api("/api/me");
    applySession(me);
    await afterLogin();
  } catch (_error) {
    localStorage.removeItem("dodtrack_token");
    state.token = "";
    showLogin();
  }
}

function applySession(payload) {
  state.user = payload.user;
  state.projects = payload.projects || [];
  state.board = payload.board;
}

function renderSession() {
  sessionBox.innerHTML = `
    <strong>${state.user.name}</strong>
    <div>${roleLabel(state.user.role)}</div>
    <div>${state.user.email}</div>
  `;
  boardTitle.textContent = state.board?.title || "Proyecto";
  roleHint.textContent = `Sesión activa como ${roleLabel(state.user.role)}. ${state.board?.title || ""}`;
}

async function afterLogin() {
  bindHistoryControls();
  renderSession();
  renderRolePanels();
  if (hasAction("users")) {
    await loadUsers();
  } else if (hasAction("projects") || hasAction("dod") || hasAction("sprints")) {
    await loadUsers();
  }
  await loadProjects();
  showApp();
}

function renderRolePanels() {
  adminPanel.classList.toggle("hidden", !hasAction("users"));
  managePanel.classList.toggle("hidden", !(hasAction("projects") || hasAction("dod") || hasAction("sprints")));
  projectForm.classList.toggle("hidden", !hasAction("projects"));
  sprintForm.classList.toggle("hidden", !hasAction("sprints"));
  dodForm.classList.toggle("hidden", !hasAction("dod"));
  renderDodEditor();
}

function fillUserSelects() {
  const options = state.users
    .map((user) => `<option value="${user.id}">${user.name} — ${roleLabel(user.role)}</option>`)
    .join("");
  ["scrum_master", "developer", "product_owner"].forEach((role) => {
    const select = projectForm.elements[role];
    const filtered = state.users.filter((user) => user.role === role);
    select.innerHTML = filtered
      .map((user) => `<option value="${user.id}">${user.name}</option>`)
      .join("") || options;
  });
}

async function loadUsers() {
  if (!["admin", "scrum_master"].includes(state.user.role)) {
    return;
  }
  state.users = await api("/api/users");
  userList.innerHTML = state.users
    .map((user) => `<li>${user.name} — ${roleLabel(user.role)} — ${user.email}</li>`)
    .join("");
  fillUserSelects();
}

function renderDodEditor() {
  dodEditor.innerHTML = DOD_TEMPLATE.map(
    ([description, iso, mandatory], index) => `
      <label class="dod-row">
        <input type="checkbox" name="mandatory-${index}" ${mandatory ? "checked" : ""} />
        <span>${description}</span>
        <small>${iso}</small>
      </label>
    `
  ).join("");
}

async function loadProjects() {
  const all = await api("/api/projects");
  state.projects = all;
  projectSelect.innerHTML = state.projects
    .map((project) => `<option value="${project.id}">${project.name}</option>`)
    .join("");
  state.selectedProjectId = state.projects[0]?.id || "";
  if (state.selectedProjectId) {
    await loadProjectDetail(state.selectedProjectId);
  } else {
    projectMeta.textContent = "No hay proyectos visibles para este rol.";
    if (onboardingBox) onboardingBox.innerHTML = "";
  }
}

async function loadProjectDetail(projectId) {
  const detail = await api(`/api/projects/${projectId}`);
  state.projectDetail = detail;
  state.selectedProjectId = projectId;
  const mandatory = detail.dod.filter((item) => item.mandatory).length;
  projectMeta.textContent = `Estado: ${detail.project.status}. DoD: ${detail.dod.length} ítems, ${mandatory} obligatorios.`;
  memberList.innerHTML = detail.members
    .map((member) => `<li>${member.name} — ${roleLabel(member.project_role)}</li>`)
    .join("");
  const sprints = [...(detail.sprints || [])].sort(
    (a, b) => (b.sequence_number || 0) - (a.sequence_number || 0),
  );
  const active = sprints.find((sprint) => sprint.status === "open") || sprints[0];
  state.selectedSprintId = active?.id || "";
  state.olderSprintPage = 1;
  state.selectedOlderSprintId = "";
  await loadProjectBoard(projectId);
  resetHistoryPanel();
  refreshHistoryPanelVisibility();
}

async function loadProjectBoard(projectId) {
  const params = new URLSearchParams();
  params.set("older_page", String(state.olderSprintPage || 1));
  if (state.selectedOlderSprintId) {
    params.set("older_sprint_id", state.selectedOlderSprintId);
  }
  try {
    state.projectBoard = await api(`/api/projects/${projectId}/board?${params}`);
  } catch (_error) {
    state.projectBoard = null;
    if (onboardingBox) onboardingBox.innerHTML = "<p class='hint'>No se pudo cargar el tablero.</p>";
    if (openSprintsBox) openSprintsBox.innerHTML = "";
    return;
  }
  const meta = state.projectBoard.older_meta || {};
  if (meta.selected_id) state.selectedOlderSprintId = meta.selected_id;
  const firstOpen = state.projectBoard.recent_sprints?.[0]?.sprint?.id;
  if (firstOpen) state.selectedSprintId = firstOpen;
  renderProjectBoard();
  renderActions();
}

function renderProjectBoard() {
  const board = state.projectBoard;
  if (!board) return;

  if (onboardingBox) {
    onboardingBox.innerHTML = "";
    if (board.onboarding_story) {
      const label = document.createElement("p");
      label.className = "hint";
      label.textContent = "Historia destacada";
      onboardingBox.appendChild(label);
      appendStoryCard(board.onboarding_story, onboardingBox, { featured: true });
    }
  }

  if (openSprintsBox) {
    openSprintsBox.innerHTML = "";
    const recentSprints = board.recent_sprints || [];
    if (!recentSprints.length && !board.onboarding_story) {
      openSprintsBox.innerHTML = "<p class='hint'>Crea un sprint para empezar.</p>";
    } else {
      recentSprints.forEach((detail) => renderSprintSection(detail, openSprintsBox));
    }
  }

  const olderMeta = board.older_meta || {};
  const olderTotal = olderMeta.total ?? 0;
  closedSprintsPanel?.classList.toggle("hidden", olderTotal === 0);
  if (olderTotal > 0) {
    renderOlderSprintChrome(board);
    if (closedSprintBox && board.older_sprint_detail) {
      closedSprintBox.innerHTML = "";
      renderSprintSection(board.older_sprint_detail, closedSprintBox, { older: true });
    }
  } else if (closedSprintBox) {
    closedSprintBox.innerHTML = "";
  }
}

function renderSprintSection(detail, container, options = {}) {
  const wrap = document.createElement("section");
  wrap.className = "sprint-section";
  const head = document.createElement("div");
  head.className = "sprint-section-head";
  const title = document.createElement("h3");
  title.textContent = detail.sprint.name;
  head.appendChild(title);
  head.appendChild(renderMetricsRow(detail.metrics));
  wrap.appendChild(head);
  const list = document.createElement("div");
  list.className = "stories";
  const stories = (detail.stories || []).filter(
    (story) => options.featured || story.title !== ONBOARDING_TITLE,
  );
  if (!stories.length) {
    list.innerHTML = "<p class='hint'>No hay historias en este sprint.</p>";
  } else {
    stories.forEach((story) => appendStoryCard(story, list));
  }
  wrap.appendChild(list);
  container.appendChild(wrap);
}

function renderMetricsRow(metrics) {
  const grid = document.createElement("div");
  grid.className = "metrics-grid metrics-grid-compact";
  grid.innerHTML = `
    <div class="metric-card"><span>DoD</span><strong>${metrics.cumplimientoDoD}%</strong></div>
    <div class="metric-card"><span>Retrabajo</span><strong>${metrics.tasaRetrabajo}%</strong></div>
    <div class="metric-card"><span>Cerradas</span><strong>${metrics.historiasCerradas}</strong></div>
  `;
  return grid;
}

function renderOlderSprintChrome(board) {
  const meta = board.older_meta || {};
  const tabs = board.older_sprints || [];
  if (closedSprintTabs) {
    closedSprintTabs.innerHTML = "";
    tabs.forEach((sprint) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `ghost${sprint.id === meta.selected_id ? " active" : ""}`;
      const seq = sprint.sequence_number != null ? `#${sprint.sequence_number}` : "";
      btn.textContent = `${seq} ${sprint.name}`.trim();
      btn.addEventListener("click", async () => {
        state.selectedOlderSprintId = sprint.id;
        await loadProjectBoard(state.selectedProjectId);
      });
      closedSprintTabs.appendChild(btn);
    });
  }
  const pages = meta.pages ?? 1;
  const page = meta.page ?? 1;
  closedSprintPager?.classList.toggle("hidden", pages <= 1);
  if (closedSprintPageLabel) {
    closedSprintPageLabel.textContent = `Página ${page} / ${pages}`;
  }
  if (closedSprintPrev) closedSprintPrev.disabled = page <= 1;
  if (closedSprintNext) closedSprintNext.disabled = page >= pages;
}

function bindClosedSprintControls() {
  if (closedSprintsPanel?.dataset.bound) return;
  if (closedSprintsPanel) closedSprintsPanel.dataset.bound = "1";
  closedSprintPrev?.addEventListener("click", async () => {
    if (state.olderSprintPage <= 1) return;
    state.olderSprintPage -= 1;
    state.selectedOlderSprintId = "";
    await loadProjectBoard(state.selectedProjectId);
  });
  closedSprintNext?.addEventListener("click", async () => {
    const pages = state.projectBoard?.older_meta?.pages ?? 1;
    if (state.olderSprintPage >= pages) return;
    state.olderSprintPage += 1;
    state.selectedOlderSprintId = "";
    await loadProjectBoard(state.selectedProjectId);
  });
}

async function refreshProjectBoard() {
  if (state.selectedProjectId) await loadProjectBoard(state.selectedProjectId);
}

function parseHistorySearchInput(raw) {
  const trimmed = String(raw || "").trim();
  if (/^\d+$/.test(trimmed)) {
    return { sprint_id: "", sprint_number: trimmed, q: "" };
  }
  return { sprint_id: "", sprint_number: "", q: trimmed };
}

function resetHistoryPanel() {
  state.historyResultsVisible = false;
  state.historyEntries = [];
  state.historyFilters = {
    sprint_id: "",
    sprint_number: "",
    q: "",
    date_from: "",
    date_to: "",
    user_q: "",
    sprint_status: "",
  };
  state.historyMeta.page = 1;
  if (historySearchQuery) historySearchQuery.value = "";
  if (historyDateFrom) historyDateFrom.value = "";
  if (historyDateTo) historyDateTo.value = "";
  if (historyUserFilter) historyUserFilter.value = "";
  if (historyList) historyList.innerHTML = "";
  if (historySummary) historySummary.textContent = "";
  historyResults?.classList.add("hidden");
  updateHistoryStatusUI();
}

function refreshHistoryPanelVisibility() {
  const canHistory = hasAction("history");
  historyPanel?.classList.toggle("hidden", !canHistory);
}

function formatHistoryDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" });
}

function historyQueryParams(page = state.historyMeta.page) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("limit", String(state.historyMeta.limit || 20));
  const { sprint_id, sprint_number, q, date_from, date_to, user_q, sprint_status } =
    state.historyFilters;
  if (sprint_id) params.set("sprint_id", sprint_id);
  if (sprint_number) params.set("sprint_number", String(sprint_number));
  if (q) params.set("q", q);
  if (date_from) params.set("date_from", date_from);
  if (date_to) params.set("date_to", date_to);
  if (user_q) params.set("user_q", user_q);
  if (sprint_status === "open" || sprint_status === "closed") {
    params.set("sprint_status", sprint_status);
  }
  return params.toString();
}

function applyHistoryFiltersFromForm(resetPage = true) {
  const parsed = parseHistorySearchInput(historySearchQuery?.value);
  const sprintStatus = state.historyFilters.sprint_status || "";
  state.historyFilters = {
    ...parsed,
    date_from: historyDateFrom?.value || "",
    date_to: historyDateTo?.value || "",
    user_q: historyUserFilter?.value?.trim() || "",
    sprint_status: sprintStatus,
  };
  if (resetPage) state.historyMeta.page = 1;
  state.historyResultsVisible = true;
}

function clearHistoryFilters() {
  state.historyFilters = {
    sprint_id: "",
    sprint_number: "",
    q: "",
    date_from: "",
    date_to: "",
    user_q: "",
    sprint_status: "",
  };
  state.historyMeta.page = 1;
  if (historySearchQuery) historySearchQuery.value = "";
  if (historyDateFrom) historyDateFrom.value = "";
  if (historyDateTo) historyDateTo.value = "";
  if (historyUserFilter) historyUserFilter.value = "";
  state.historyResultsVisible = true;
  updateHistoryStatusUI();
}

function updateHistoryStatusUI() {
  const status = state.historyFilters.sprint_status;
  historyClosedSprints?.classList.toggle("active", status === "closed");
  historyOpenSprints?.classList.toggle("active", status === "open");
  if (!historyStatusHint) return;
  if (status === "closed") {
    historyStatusHint.textContent = "Mostrando historial de sprints cerrados.";
    historyStatusHint.classList.remove("hidden");
  } else if (status === "open") {
    historyStatusHint.textContent = "Mostrando historial de sprints no cerrados.";
    historyStatusHint.classList.remove("hidden");
  } else {
    historyStatusHint.textContent = "";
    historyStatusHint.classList.add("hidden");
  }
}

async function filterHistoryBySprintStatus(status) {
  if (status !== "open" && status !== "closed") return;
  state.historyFilters = {
    sprint_id: "",
    sprint_number: "",
    q: "",
    date_from: historyDateFrom?.value || "",
    date_to: historyDateTo?.value || "",
    user_q: historyUserFilter?.value?.trim() || "",
    sprint_status: status,
  };
  const parsed = parseHistorySearchInput(historySearchQuery?.value);
  state.historyFilters.sprint_number = parsed.sprint_number;
  state.historyFilters.q = parsed.q;
  state.historyMeta.page = 1;
  state.historyResultsVisible = true;
  updateHistoryStatusUI();
  await loadReportHistory(state.selectedProjectId, 1);
}

function renderHistoryList() {
  if (!historyList) return;
  if (!state.historyResultsVisible) {
    historyResults?.classList.add("hidden");
    return;
  }
  historyResults?.classList.remove("hidden");
  updateHistoryStatusUI();
  const entries = state.historyEntries || [];
  const { total, page, pages } = state.historyMeta;
  if (historySummary) {
    historySummary.textContent = total
      ? `${total} reporte(s) · página ${page} de ${pages}`
      : "Sin resultados con los filtros actuales.";
  }
  historyPager?.classList.toggle("hidden", pages <= 1);
  if (historyPageLabel) historyPageLabel.textContent = `Página ${page} / ${pages}`;
  if (historyPrevPage) historyPrevPage.disabled = page <= 1;
  if (historyNextPage) historyNextPage.disabled = page >= pages;

  if (!entries.length) {
    historyList.innerHTML = "<li class='hint'>No hay reportes que coincidan.</li>";
    return;
  }
  historyList.innerHTML = entries
    .map((entry) => {
      const seq =
        entry.sprint_sequence != null ? `Sprint #${entry.sprint_sequence} · ` : "";
      return `
        <li>
          <strong>${seq}${entry.sprint_name}</strong>
          <span>DoD ${entry.cumplimientoDoD}% · Retrabajo ${entry.tasaRetrabajo}%</span>
          <span>${entry.format.toUpperCase()} · ${formatHistoryDate(entry.created_at)} · ${entry.user_name}</span>
          <div class="history-item-actions">
            <select data-history-format="${entry.id}" aria-label="Formato de descarga">
              <option value="pdf">PDF</option>
              <option value="xlsx">Excel</option>
              <option value="csv">CSV</option>
              <option value="json">JSON</option>
            </select>
            <button type="button" class="ghost" data-history-id="${entry.id}">
              Descargar
            </button>
          </div>
        </li>`;
    })
    .join("");
  historyList.querySelectorAll("button[data-history-id]").forEach((button) => {
    button.addEventListener("click", () => {
      const formatSelect = historyList.querySelector(
        `select[data-history-format="${button.dataset.historyId}"]`,
      );
      downloadHistoryEntry(button.dataset.historyId, formatSelect?.value || "pdf");
    });
  });
  historyList.querySelectorAll("select[data-history-format]").forEach((select) => {
    const entry = entries.find((item) => item.id === select.dataset.historyFormat);
    if (entry?.format) select.value = entry.format;
  });
}

async function loadReportHistory(projectId, page = state.historyMeta.page) {
  refreshHistoryPanelVisibility();
  if (!hasAction("history") || !projectId || !state.historyResultsVisible) {
    if (!state.historyResultsVisible) renderHistoryList();
    return;
  }
  try {
    const data = await api(
      `/api/projects/${projectId}/report-history?${historyQueryParams(page)}`,
    );
    state.historyEntries = data.entries || [];
    state.historyMeta = {
      total: data.total ?? 0,
      page: data.page ?? 1,
      pages: data.pages ?? 1,
      limit: data.limit ?? 20,
    };
    renderHistoryList();
  } catch (_error) {
    state.historyEntries = [];
    historyList.innerHTML = "<li class='hint'>No se pudo cargar el historial.</li>";
  }
}

function bindHistoryControls() {
  if (!historyPanel || historyPanel.dataset.bound) return;
  historyPanel.dataset.bound = "1";
  historyApplyFilters?.addEventListener("click", async () => {
    applyHistoryFiltersFromForm(true);
    await loadReportHistory(state.selectedProjectId, 1);
  });
  historyClearFilters?.addEventListener("click", async () => {
    clearHistoryFilters();
    await loadReportHistory(state.selectedProjectId, 1);
  });
  historyClosedSprints?.addEventListener("click", () => filterHistoryBySprintStatus("closed"));
  historyOpenSprints?.addEventListener("click", () => filterHistoryBySprintStatus("open"));
  historyPrevPage?.addEventListener("click", async () => {
    if (state.historyMeta.page <= 1) return;
    await loadReportHistory(state.selectedProjectId, state.historyMeta.page - 1);
  });
  historyNextPage?.addEventListener("click", async () => {
    if (state.historyMeta.page >= state.historyMeta.pages) return;
    await loadReportHistory(state.selectedProjectId, state.historyMeta.page + 1);
  });
}

function renderActions() {
  actionBar.innerHTML = "";
  const sprintId = state.selectedSprintId;
  if (["developer", "scrum_master", "admin"].includes(state.user?.role) && sprintId) {
    const storyBtn = document.createElement("button");
    storyBtn.type = "button";
    storyBtn.textContent = "Agregar historia al sprint activo";
    storyBtn.addEventListener("click", () => addStory(sprintId));
    actionBar.appendChild(storyBtn);
  }
}

async function addStory(sprintId) {
  const title = window.prompt("Título de la historia");
  if (!title) return;
  await api(`/api/sprints/${sprintId}/stories`, {
    method: "POST",
    body: JSON.stringify({
      title,
      points: 3,
      acceptance_criteria: [`Criterio funcional para ${title}`],
    }),
  });
  await refreshProjectBoard();
}

async function registerWork(storyId) {
  try {
    await api(`/api/stories/${storyId}/register-work`, { method: "POST" });
    window.alert("Trabajo registrado y copia guardada en el historial.");
    if (hasAction("history")) {
      state.historyResultsVisible = true;
      await loadReportHistory(state.selectedProjectId);
    }
  } catch (error) {
    window.alert(error.message || "No se pudo registrar el trabajo.");
  }
  await refreshProjectBoard();
}

async function archiveReport(sprintId, format = "json") {
  try {
    await api(`/api/sprints/${sprintId}/report/archive?format=${encodeURIComponent(format)}`, {
      method: "POST",
    });
    if (hasAction("history")) await filterHistoryBySprintStatus("open");
    window.alert("Reporte guardado en el historial del proyecto.");
  } catch (_error) {
    window.alert("No se pudo guardar el reporte en el historial.");
  }
}

async function triggerFileDownload(response, fallbackName) {
  if (!response.ok) {
    let detail = "No se pudo descargar el archivo";
    try {
      const payload = await response.json();
      if (typeof payload?.detail === "string") detail = payload.detail;
    } catch (_error) {
      /* respuesta no JSON */
    }
    window.alert(detail);
    return false;
  }
  const buffer = await response.arrayBuffer();
  const type = response.headers.get("content-type") || "application/octet-stream";
  const blob = new Blob([buffer], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename=\"?([^\"]+)\"?/i);
  anchor.download = match?.[1] || fallbackName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  return true;
}

async function downloadHistoryEntry(historyId, format = "pdf") {
  const response = await fetch(
    `/api/report-history/${historyId}/download?format=${encodeURIComponent(format)}`,
    { headers: { Authorization: `Bearer ${state.token}` } },
  );
  await triggerFileDownload(
    response,
    `dodtrack-historial.${format === "xlsx" ? "xlsx" : format}`,
  );
}

async function exportReport(sprintId, format = "json") {
  const response = await fetch(
    `/api/sprints/${sprintId}/report?format=${encodeURIComponent(format)}&archive=1`,
    { headers: { Authorization: `Bearer ${state.token}` } },
  );
  const ok = await triggerFileDownload(
    response,
    `dodtrack-sprint.${format === "xlsx" ? "xlsx" : format}`,
  );
  if (ok && hasAction("history")) {
    await filterHistoryBySprintStatus("open");
  }
}

function canVerify() {
  return ["developer", "scrum_master", "admin"].includes(state.user.role);
}

function appendStoryCard(story, container, options = {}) {
  const node = storyTemplate.content.firstElementChild.cloneNode(true);
  if (options.featured) node.classList.add("story-featured");
  node.querySelector(".story-title").textContent = story.title;
    node.querySelector(".story-status").textContent =
      story.status === "closed" ? "Cerrada" : "En curso";
    node.querySelector(".badge.compliance").textContent = `${story.compliance}% DoD`;
    node.querySelector(".badge.compliance").classList.toggle("closed", story.status === "closed");
    node.querySelector(".badge.reopen").textContent = `${story.reopen_count} reaperturas`;
    if (story.work_registered) {
      const reg = document.createElement("span");
      reg.className = "badge registered";
      reg.textContent = "Registrado";
      node.querySelector(".story-badges").appendChild(reg);
    }

  const checks = node.querySelector(".checks");
  (story.checklist || []).forEach((item) => {
      const row = document.createElement("div");
      row.className = `check-row ${item.verified ? "done" : ""}`;
      const labelPrefix = item.target_type === "dod" ? "DoD" : "Aceptación";
      const meta =
        item.target_type === "dod"
          ? `${item.iso_characteristic} · ${item.mandatory ? "Obligatorio" : "Opcional"}`
          : "Criterio de aceptación";
      row.innerHTML = `
        <div>
          <strong>${labelPrefix}: ${item.description}</strong>
          <small>${meta}</small>
        </div>
      `;
      if (canVerify() && story.status !== "closed") {
        const input = document.createElement("input");
        input.type = "text";
        input.placeholder = "Evidencia";
        input.value = item.evidence || "";
        const passBtn = document.createElement("button");
        passBtn.type = "button";
        passBtn.textContent = "Cumple";
        const failBtn = document.createElement("button");
        failBtn.type = "button";
        failBtn.className = "ghost";
        failBtn.textContent = "No cumple";
        const send = async (result) => {
          const evidence = input.value.trim();
          if (evidence.length < 3) return;
          await api(`/api/stories/${story.id}/verify`, {
            method: "POST",
            body: JSON.stringify({
              target_type: item.target_type,
              target_id: item.target_id,
              result,
              evidence,
            }),
          });
          await refreshProjectBoard();
        };
        passBtn.addEventListener("click", () => send(true));
        failBtn.addEventListener("click", () => send(false));
        row.append(input, passBtn, failBtn);
      } else if (item.verified) {
        const ok = document.createElement("span");
        ok.textContent = item.evidence || "Verificado";
        row.appendChild(ok);
      }
      checks.appendChild(row);
    });

    const actions = node.querySelector(".story-actions");
    const storyOpen = story.status !== "closed";
    if (canVerify() && storyOpen) {
      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.textContent = "Solicitar cierre";
      closeBtn.addEventListener("click", async () => {
        try {
          await api(`/api/stories/${story.id}/close`, { method: "POST" });
          if (hasAction("history")) {
            state.historyResultsVisible = true;
            await loadReportHistory(state.selectedProjectId);
          }
        } catch (error) {
          const flash = document.createElement("div");
          flash.className = "flash";
          flash.textContent = error.message;
          actions.appendChild(flash);
          return;
        }
        await refreshProjectBoard();
      });
      const registerBtn = document.createElement("button");
      registerBtn.type = "button";
      registerBtn.className = "ghost";
      registerBtn.textContent = "Registrar trabajo";
      registerBtn.addEventListener("click", () => registerWork(story.id));
      actions.append(closeBtn, registerBtn);
    } else if (story.status === "closed") {
      const note = document.createElement("p");
      note.className = "hint";
      note.textContent = "Cierre registrado automáticamente en el historial.";
      actions.appendChild(note);
    }

    if (hasAction("acceptance") && storyOpen) {
      const acceptBtn = document.createElement("button");
      acceptBtn.type = "button";
      acceptBtn.className = "ghost";
      acceptBtn.textContent = "Agregar criterio de aceptación";
      acceptBtn.addEventListener("click", async () => {
        const description = window.prompt("Criterio de aceptación");
        if (!description) return;
        await api(`/api/stories/${story.id}/acceptance`, {
          method: "POST",
          body: JSON.stringify({ description }),
        });
        await refreshProjectBoard();
      });
      actions.appendChild(acceptBtn);
    }

    container.appendChild(node);
}

function renderStories(stories) {
  /* compat: historias se renderizan vía appendStoryCard en el tablero */
  void stories;
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginError.classList.add("hidden");
  const formData = new FormData(loginForm);
  try {
    const result = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: formData.get("email"),
        password: formData.get("password"),
      }),
    });
    state.token = result.token;
    localStorage.setItem("dodtrack_token", state.token);
    const me = await api("/api/me");
    applySession({ ...me, board: result.board || me.board });
    await afterLogin();
  } catch (error) {
    loginError.textContent = error.message;
    loginError.classList.remove("hidden");
  }
});

userForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(userForm);
  await api("/api/users", {
    method: "POST",
    body: JSON.stringify({
      name: formData.get("name"),
      email: formData.get("email"),
      password: formData.get("password"),
      role: formData.get("role"),
    }),
  });
  userForm.reset();
  await loadUsers();
});

projectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(projectForm);
  await api("/api/projects", {
    method: "POST",
    body: JSON.stringify({
      name: formData.get("name"),
      members: [
        { user_id: formData.get("scrum_master"), role: "scrum_master" },
        { user_id: formData.get("developer"), role: "developer" },
        { user_id: formData.get("product_owner"), role: "product_owner" },
      ],
    }),
  });
  projectForm.reset();
  await loadProjects();
});

sprintForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(sprintForm);
  await api(`/api/projects/${state.selectedProjectId}/sprints`, {
    method: "POST",
    body: JSON.stringify({ name: formData.get("name") }),
  });
  sprintForm.reset();
  await loadProjectDetail(state.selectedProjectId);
});

dodForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const items = DOD_TEMPLATE.map(([description, iso], index) => ({
    description,
    iso_characteristic: iso,
    mandatory: dodForm.querySelector(`[name="mandatory-${index}"]`).checked,
  }));
  await api(`/api/projects/${state.selectedProjectId}/dod`, {
    method: "PUT",
    body: JSON.stringify({ items }),
  });
  await loadProjectDetail(state.selectedProjectId);
});

projectSelect.addEventListener("change", async (event) => {
  await loadProjectDetail(event.target.value);
});

logoutBtn.addEventListener("click", async () => {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (_error) {
    /* session already closed */
  }
  localStorage.removeItem("dodtrack_token");
  state.token = "";
  state.user = null;
  showLogin();
});

bindClosedSprintControls();
bootstrap();
