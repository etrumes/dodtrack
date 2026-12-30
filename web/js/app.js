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
  historyFilterSprintId: "",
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
const dodList = document.getElementById("dodList");
const sprintList = document.getElementById("sprintList");
const sprintTitle = document.getElementById("sprintTitle");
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
const historySprintFilter = document.getElementById("historySprintFilter");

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
  dodList.innerHTML = detail.dod
    .map(
      (item) =>
        `<li>${item.mandatory ? "Obligatorio" : "Opcional"}: ${item.description} (${item.iso_characteristic})</li>`
    )
    .join("");
  sprintList.innerHTML = detail.sprints
    .map(
      (sprint) =>
        `<li data-sprint-id="${sprint.id}" class="${
          sprint.id === state.selectedSprintId ? "active" : ""
        }">${sprint.name}</li>`
    )
    .join("");
  sprintList.querySelectorAll("li").forEach((item) => {
    item.addEventListener("click", async () => {
      state.selectedSprintId = item.dataset.sprintId;
      if (historySprintFilter) {
        historySprintFilter.value = state.selectedSprintId;
        state.historyFilterSprintId = state.selectedSprintId;
        renderHistoryList();
      }
      await loadSprintDetail(state.selectedSprintId);
      sprintList.querySelectorAll("li").forEach((node) => node.classList.remove("active"));
      item.classList.add("active");
    });
  });
  populateHistorySprintFilter(detail.sprints);
  const firstSprint = detail.sprints[0];
  if (firstSprint) {
    state.selectedSprintId = firstSprint.id;
    await loadSprintDetail(firstSprint.id);
    const active = sprintList.querySelector(`[data-sprint-id="${firstSprint.id}"]`);
    if (active) active.classList.add("active");
  } else {
    sprintTitle.textContent = "Sin sprint";
    metricsBox.innerHTML = "";
    storiesBox.innerHTML = "<p class='hint'>Crea un sprint para empezar.</p>";
    renderActions();
  }
  await loadReportHistory(projectId);
}

function formatHistoryDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" });
}

function populateHistorySprintFilter(sprints) {
  if (!historySprintFilter) return;
  const current = state.historyFilterSprintId;
  historySprintFilter.innerHTML =
    `<option value="">Todos los sprints</option>` +
    (sprints || [])
      .map(
        (sprint) =>
          `<option value="${sprint.id}"${sprint.id === current ? " selected" : ""}>${sprint.name}</option>`,
      )
      .join("");
  if (!historySprintFilter.dataset.bound) {
    historySprintFilter.dataset.bound = "1";
    historySprintFilter.addEventListener("change", () => {
      state.historyFilterSprintId = historySprintFilter.value;
      renderHistoryList();
    });
  }
}

function renderHistoryList() {
  if (!historyList) return;
  const filterId = state.historyFilterSprintId;
  const entries = (state.historyEntries || []).filter(
    (entry) => !filterId || entry.sprint_id === filterId,
  );
  if (!state.historyEntries.length) {
    historyList.innerHTML = "<li class='hint'>Aún no hay reportes guardados.</li>";
    return;
  }
  if (!entries.length) {
    historyList.innerHTML = "<li class='hint'>No hay reportes para este sprint.</li>";
    return;
  }
  historyList.innerHTML = entries
    .map(
      (entry) => `
        <li>
          <strong>${entry.sprint_name}</strong>
          <span>DoD ${entry.cumplimientoDoD}% · Retrabajo ${entry.tasaRetrabajo}%</span>
          <span>${entry.format.toUpperCase()} · ${formatHistoryDate(entry.created_at)} · ${entry.user_name}</span>
          <button type="button" class="ghost" data-history-id="${entry.id}" data-format="${entry.format}">
            Volver a descargar
          </button>
        </li>`,
    )
    .join("");
  historyList.querySelectorAll("button[data-history-id]").forEach((button) => {
    button.addEventListener("click", () =>
      downloadHistoryEntry(button.dataset.historyId, button.dataset.format),
    );
  });
}

async function loadReportHistory(projectId) {
  const canHistory = hasAction("history");
  historyPanel?.classList.toggle("hidden", !canHistory);
  if (!canHistory || !projectId) {
    state.historyEntries = [];
    if (historyList) historyList.innerHTML = "";
    return;
  }
  try {
    const data = await api(`/api/projects/${projectId}/report-history`);
    state.historyEntries = data.entries || [];
    renderHistoryList();
  } catch (_error) {
    state.historyEntries = [];
    historyList.innerHTML = "<li class='hint'>No se pudo cargar el historial.</li>";
  }
}

async function loadSprintDetail(sprintId) {
  const detail = await api(`/api/sprints/${sprintId}`);
  state.sprintDetail = detail;
  sprintTitle.textContent = detail.sprint.name;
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
    await loadReportHistory(state.selectedProjectId);
    window.alert("Reporte guardado en el historial del proyecto.");
  } catch (_error) {
    window.alert("No se pudo guardar el reporte en el historial.");
  }
}

async function downloadHistoryEntry(historyId, format = "json") {
  const response = await fetch(
    `/api/report-history/${historyId}/download?format=${encodeURIComponent(format)}`,
    { headers: { Authorization: `Bearer ${state.token}` } },
  );
  if (!response.ok) {
    window.alert("No se pudo descargar la copia del historial");
    return;
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename=\"?([^\"]+)\"?/i);
  anchor.download = match?.[1] || `dodtrack-historial.${format === "xlsx" ? "xlsx" : format}`;
  anchor.click();
  URL.revokeObjectURL(url);
}

async function exportReport(sprintId, format = "json") {
  const response = await fetch(
    `/api/sprints/${sprintId}/report?format=${encodeURIComponent(format)}&archive=1`,
    { headers: { Authorization: `Bearer ${state.token}` } },
  );
  if (!response.ok) {
    window.alert("No se pudo exportar el reporte");
    return;
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename=\"?([^\"]+)\"?/i);
  anchor.download = match?.[1] || `dodtrack-sprint.${format === "xlsx" ? "xlsx" : format}`;
  anchor.click();
  URL.revokeObjectURL(url);
  await loadReportHistory(state.selectedProjectId);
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
