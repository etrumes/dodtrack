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
  historyFilters: { sprint_id: "", sprint_number: "", q: "" },
  historyResultsVisible: false,
};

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
const sprintSelect = document.getElementById("sprintSelect");
const sprintPickerWrap = document.getElementById("sprintPickerWrap");
const roleHint = document.getElementById("roleHint");
const boardTitle = document.getElementById("boardTitle");
const metricsBox = document.getElementById("metricsBox");
const actionBar = document.getElementById("actionBar");
const exportHint = document.getElementById("exportHint");
const storiesBox = document.getElementById("storiesBox");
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
const historyCurrentSprint = document.getElementById("historyCurrentSprint");
const historyClearFilters = document.getElementById("historyClearFilters");
const historySummary = document.getElementById("historySummary");
const historyPager = document.getElementById("historyPager");
const historyPrevPage = document.getElementById("historyPrevPage");
const historyNextPage = document.getElementById("historyNextPage");
const historyPageLabel = document.getElementById("historyPageLabel");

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
    storiesBox.innerHTML = "";
    metricsBox.innerHTML = "";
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
  renderSprintPicker(detail.sprints || []);
  const keepSprint = detail.sprints?.some((sprint) => sprint.id === state.selectedSprintId);
  const firstSprint = detail.sprints?.[0];
  if (firstSprint) {
    if (!keepSprint) state.selectedSprintId = firstSprint.id;
    if (sprintSelect) sprintSelect.value = state.selectedSprintId;
    await loadSprintDetail(state.selectedSprintId);
  } else {
    state.selectedSprintId = "";
    if (sprintSelect) sprintSelect.innerHTML = "";
    sprintPickerWrap?.classList.add("hidden");
    metricsBox.innerHTML = "";
    storiesBox.innerHTML = "<p class='hint'>Crea un sprint para empezar.</p>";
    renderActions();
  }
  resetHistoryPanel();
  refreshHistoryPanelVisibility();
}

function renderSprintPicker(sprints) {
  if (!sprintSelect) return;
  sprintPickerWrap?.classList.toggle("hidden", !sprints.length);
  sprintSelect.innerHTML = sprints
    .map((sprint) => `<option value="${sprint.id}">${sprint.name}</option>`)
    .join("");
  if (!sprintSelect.dataset.bound) {
    sprintSelect.dataset.bound = "1";
    sprintSelect.addEventListener("change", async () => {
      state.selectedSprintId = sprintSelect.value;
      if (state.selectedSprintId) await loadSprintDetail(state.selectedSprintId);
    });
  }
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
  state.historyFilters = { sprint_id: "", sprint_number: "", q: "" };
  state.historyMeta.page = 1;
  if (historySearchQuery) historySearchQuery.value = "";
  if (historyList) historyList.innerHTML = "";
  if (historySummary) historySummary.textContent = "";
  historyResults?.classList.add("hidden");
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
  const { sprint_id, sprint_number, q } = state.historyFilters;
  if (sprint_id) params.set("sprint_id", sprint_id);
  if (sprint_number) params.set("sprint_number", String(sprint_number));
  if (q) params.set("q", q);
  return params.toString();
}

function applyHistoryFiltersFromForm(resetPage = true) {
  state.historyFilters = parseHistorySearchInput(historySearchQuery?.value);
  if (resetPage) state.historyMeta.page = 1;
  state.historyResultsVisible = true;
}

function clearHistoryFilters() {
  state.historyFilters = { sprint_id: "", sprint_number: "", q: "" };
  state.historyMeta.page = 1;
  if (historySearchQuery) historySearchQuery.value = "";
  state.historyResultsVisible = true;
}

function filterHistoryBySelectedSprint() {
  const sprint = state.projectDetail?.sprints?.find((item) => item.id === state.selectedSprintId);
  if (!sprint) return;
  state.historyFilters = {
    sprint_id: sprint.id,
    sprint_number: sprint.sequence_number ? String(sprint.sequence_number) : "",
    q: "",
  };
  state.historyMeta.page = 1;
  if (historySearchQuery) {
    historySearchQuery.value = sprint.sequence_number
      ? String(sprint.sequence_number)
      : sprint.name;
  }
  state.historyResultsVisible = true;
}

function renderHistoryList() {
  if (!historyList) return;
  if (!state.historyResultsVisible) {
    historyResults?.classList.add("hidden");
    return;
  }
  historyResults?.classList.remove("hidden");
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
  historyCurrentSprint?.addEventListener("click", async () => {
    filterHistoryBySelectedSprint();
    await loadReportHistory(state.selectedProjectId, 1);
  });
  historyPrevPage?.addEventListener("click", async () => {
    if (state.historyMeta.page <= 1) return;
    await loadReportHistory(state.selectedProjectId, state.historyMeta.page - 1);
  });
  historyNextPage?.addEventListener("click", async () => {
    if (state.historyMeta.page >= state.historyMeta.pages) return;
    await loadReportHistory(state.selectedProjectId, state.historyMeta.page + 1);
  });
}

async function loadSprintDetail(sprintId) {
  const detail = await api(`/api/sprints/${sprintId}`);
  state.sprintDetail = detail;
  if (sprintSelect && sprintSelect.value !== sprintId) {
    sprintSelect.value = sprintId;
  }
  renderMetrics(detail.metrics);
  renderActions();
  renderStories(detail.stories);
}

function renderMetrics(metrics) {
  metricsBox.innerHTML = `
    <div class="metric-card"><span>Cumplimiento DoD</span><strong>${metrics.cumplimientoDoD}%</strong></div>
    <div class="metric-card"><span>Tasa de retrabajo</span><strong>${metrics.tasaRetrabajo}%</strong></div>
    <div class="metric-card"><span>Historias cerradas</span><strong>${metrics.historiasCerradas}</strong></div>
    <div class="metric-card"><span>Verificación (ms)</span><strong>${metrics.tiempoVerificacionMs}</strong></div>
  `;
}

function renderActions() {
  actionBar.innerHTML = "";
  const sprintId = state.selectedSprintId;
  const canExport =
    sprintId && ["product_owner", "scrum_master", "admin"].includes(state.user.role);
  exportHint?.classList.toggle("hidden", !canExport);
  if (["developer", "scrum_master", "admin"].includes(state.user.role) && sprintId) {
    const storyBtn = document.createElement("button");
    storyBtn.type = "button";
    storyBtn.textContent = "Agregar historia";
    storyBtn.addEventListener("click", () => addStory(sprintId));
    actionBar.appendChild(storyBtn);
  }
  if (canExport) {
    const exportWrap = document.createElement("div");
    exportWrap.className = "export-actions";
    const formatSelect = document.createElement("select");
    formatSelect.setAttribute("aria-label", "Formato de exportación");
    [
      ["json", "JSON"],
      ["csv", "CSV"],
      ["xlsx", "Excel"],
      ["pdf", "PDF"],
    ].forEach(([value, label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      formatSelect.appendChild(option);
    });
    const saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.className = "ghost";
    saveBtn.textContent = "Guardar en historial";
    saveBtn.addEventListener("click", () => archiveReport(sprintId, formatSelect.value));

    const exportBtn = document.createElement("button");
    exportBtn.type = "button";
    exportBtn.className = "ghost";
    exportBtn.textContent = "Descargar";
    exportBtn.addEventListener("click", () => exportReport(sprintId, formatSelect.value));
    exportWrap.append(formatSelect, saveBtn, exportBtn);
    actionBar.appendChild(exportWrap);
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
  await loadSprintDetail(sprintId);
}

async function archiveReport(sprintId, format = "json") {
  try {
    await api(`/api/sprints/${sprintId}/report/archive?format=${encodeURIComponent(format)}`, {
      method: "POST",
    });
    filterHistoryBySelectedSprint();
    await loadReportHistory(state.selectedProjectId);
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
  if (ok) {
    filterHistoryBySelectedSprint();
    await loadReportHistory(state.selectedProjectId);
  }
}

function canVerify() {
  return ["developer", "scrum_master", "admin"].includes(state.user.role);
}

function renderStories(stories) {
  storiesBox.innerHTML = "";
  if (!stories.length) {
    storiesBox.innerHTML = "<p class='hint'>No hay historias en este sprint.</p>";
    return;
  }
  stories.forEach((story) => {
    const node = storyTemplate.content.firstElementChild.cloneNode(true);
    node.querySelector(".story-title").textContent = story.title;
    node.querySelector(".story-status").textContent =
      story.status === "closed" ? "Cerrada" : "En curso";
    node.querySelector(".badge.compliance").textContent = `${story.compliance}% DoD`;
    node.querySelector(".badge.compliance").classList.toggle("closed", story.status === "closed");
    node.querySelector(".badge.reopen").textContent = `${story.reopen_count} reaperturas`;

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
          await loadSprintDetail(state.selectedSprintId);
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
    if (canVerify()) {
      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.textContent = "Solicitar cierre";
      closeBtn.disabled = story.status === "closed";
      closeBtn.addEventListener("click", async () => {
        try {
          await api(`/api/stories/${story.id}/close`, { method: "POST" });
        } catch (error) {
          const flash = document.createElement("div");
          flash.className = "flash";
          flash.textContent = error.message;
          actions.appendChild(flash);
          return;
        }
        await loadSprintDetail(state.selectedSprintId);
      });
      actions.appendChild(closeBtn);
    }

    if (story.status === "closed" && canVerify()) {
      const reopenBtn = document.createElement("button");
      reopenBtn.type = "button";
      reopenBtn.className = "warn";
      reopenBtn.textContent = "Registrar retrabajo";
      reopenBtn.addEventListener("click", async () => {
        const reason = window.prompt("Motivo de la reapertura");
        if (!reason) return;
        await api(`/api/stories/${story.id}/reopen`, {
          method: "POST",
          body: JSON.stringify({ reason, hours: 1 }),
        });
        await loadSprintDetail(state.selectedSprintId);
      });
      actions.appendChild(reopenBtn);
    }

    if (hasAction("acceptance") && story.status !== "closed") {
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
        await loadSprintDetail(state.selectedSprintId);
      });
      actions.appendChild(acceptBtn);
    }

    storiesBox.appendChild(node);
  });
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

bootstrap();
