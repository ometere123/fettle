const state = {
  project: null,
  files: [],
  currentPath: null,
  digest: null,
  original: "",
  creating: false,
  toastTimer: null,
  searchTimer: null
};

const $ = (id) => document.getElementById(id);
const fileList = $("file-list");
const editor = $("editor");
let runnerJobId = null;
let runnerTimer = null;

async function refreshRunner() {
  if (!runnerJobId) return;
  try {
    const job = await api(`/v1/runner/job?id=${encodeURIComponent(runnerJobId)}`);
    const active = ["queued", "running"].includes(job.status);
    $("context-runner").textContent = job.status;
    $("runner-mini-state").textContent = job.status;
    $("runner-banner-state").textContent = `TEST ${job.status.toUpperCase()}`;
    $("runner-detail").textContent = `Job ${job.id} · ${job.status}${job.recovery ? ` · ${job.recovery}` : ""}`;
    $("runner-output").textContent = job.result ? JSON.stringify(job.result, null, 2) : "Output available when the job finishes.";
    $("runner-cancel").disabled = !active;
    $("runner-recover").disabled = job.status !== "interrupted";
    $("runner-start").disabled = active;
    if (active) runnerTimer = window.setTimeout(refreshRunner, 1000);
  } catch (error) { $("runner-detail").textContent = `Runner status unavailable: ${error.message}`; }
}

$("runner-start").addEventListener("click", async () => {
  if (!window.confirm("Run this project's Python tests in the local sandbox? Review the project code before allowing execution.")) return;
  try {
    const job = await api("/v1/runner/start", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({allow_project_code: true, timeout_seconds: 120})});
    runnerJobId = job.id;
    sessionStorage.setItem("fettle.runner.job", job.id);
    window.clearTimeout(runnerTimer);
    await refreshRunner();
  } catch (error) { $("runner-detail").textContent = `Could not start: ${error.message}`; }
});
$("runner-cancel").addEventListener("click", async () => {
  try {
    await api("/v1/runner/cancel", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: runnerJobId})});
    window.clearTimeout(runnerTimer);
    await refreshRunner();
  } catch (error) { $("runner-detail").textContent = `Could not cancel: ${error.message}`; }
});
$("runner-recover").addEventListener("click", async () => {
  if (!window.confirm("Start a fresh sandbox test job for this interrupted run? Review the project code before allowing execution.")) return;
  try {
    const job = await api("/v1/runner/recover", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: runnerJobId, allow_project_code: true})});
    runnerJobId = job.id;
    sessionStorage.setItem("fettle.runner.job", job.id);
    await refreshRunner();
  } catch (error) { $("runner-detail").textContent = `Could not recover: ${error.message}`; }
});

function showToast(message, isError = false) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("visible");
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => toast.classList.remove("visible"), 3600);
}

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", cache: "no-store", ...options });
  const value = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = value?.error?.message || `Request failed (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return value;
}

$("academy-check").addEventListener("click", async () => {
  const button = $("academy-check");
  button.disabled = true;
  $("academy-result").textContent = "Running local CPU check…";
  try {
    const result = await api("/v1/academy/check", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lesson_id: "first-transform" })
    });
    $("academy-result").textContent = result.status === "passed"
      ? `Passed · ${result.evaluation.policy} · ${result.source_digest}`
      : `Not matched · actual response: ${JSON.stringify(result.actual)}`;
  } catch (error) {
    $("academy-result").textContent = `Check could not run: ${error.message}`;
  } finally {
    button.disabled = false;
  }
});

async function connect() {
  const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
  if (token) {
    history.replaceState(null, "", window.location.pathname + window.location.search);
    await api("/v1/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token })
    });
  }
  const [project, files] = await Promise.all([api("/v1/project"), api("/v1/files")]);
  state.project = project;
  state.files = files.files;
  renderProject();
  renderFiles(state.files);
  runnerJobId = sessionStorage.getItem("fettle.runner.job");
  if (runnerJobId) await refreshRunner();
  if (state.files.length) await openFile(state.files[0]);
  else renderEmpty();
  $("statusbar-message").textContent = "Local project ready";
}

function renderProject() {
  const manifest = state.project.manifest;
  const network = manifest.network;
  $("project-name").textContent = manifest.name;
  $("heading-name").textContent = manifest.name;
  $("project-root").textContent = state.project.root;
  $("network-label").textContent = network.mode === "local" ? "Local" : network.mode;
  $("context-project-name").textContent = manifest.name;
  $("context-project-id").textContent = manifest.project_id;
  $("context-network").textContent = network.mode;
  $("context-chain").textContent = network.genesis_hash || "Chain identity not selected";
  $("context-runner").textContent = state.project.runner?.status || "Not started";
  $("runner-mini-state").textContent = state.project.runner?.status === "ready" ? "Connected" : "Not started";
  $("runner-banner-state").textContent = state.project.runner?.status === "ready" ? "RUNNER CONNECTED" : "RUNNER NOT STARTED";
  $("context-project-id").title = state.project.manifest_digest;
  $("fettle-version").textContent = "local";
}

function renderFiles(paths, matches = null) {
  fileList.replaceChildren();
  $("file-count").textContent = String(paths.length);
  if (!paths.length) {
    const empty = document.createElement("p");
    empty.className = "file-dir";
    empty.textContent = matches ? "No matching files" : "No visible files";
    fileList.append(empty);
    return;
  }
  for (const value of paths) {
    const path = typeof value === "string" ? value : value.path;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "file-item";
    button.setAttribute("role", "option");
    button.setAttribute("aria-selected", path === state.currentPath ? "true" : "false");
    button.title = path;
    const icon = document.createElement("span");
    icon.className = "file-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = path.split(".").pop().slice(0, 3).toUpperCase();
    const label = document.createElement("span");
    label.className = "file-name";
    label.textContent = matches && value.line ? `${path}:${value.line}` : path;
    button.append(icon, label);
    button.addEventListener("click", () => openFile(path));
    fileList.append(button);
  }
}

function renderEmpty() {
  state.currentPath = null;
  state.digest = null;
  state.original = "";
  state.creating = false;
  $("empty-editor").hidden = false;
  $("editor-wrap").hidden = true;
  $("breadcrumbs").lastElementChild.textContent = "No file selected";
  $("save-state").textContent = "No file open";
  $("context-file").textContent = "—";
  $("context-digest").textContent = "No content digest";
  $("save-button").disabled = true;
}

async function openFile(path, force = false) {
  if (!force && isDirty() && !window.confirm("Discard the unsaved editor changes and open another file?")) return;
  try {
    const value = await api(`/v1/file?path=${encodeURIComponent(path)}`);
    state.currentPath = value.path;
    state.digest = value.digest;
    state.original = value.content;
    state.creating = false;
    editor.value = value.content;
    $("empty-editor").hidden = true;
    $("editor-wrap").hidden = false;
    $("breadcrumbs").lastElementChild.textContent = value.path;
    $("language-label").textContent = (value.path.split(".").pop() || "text").toUpperCase().slice(0, 10);
    $("digest-label").textContent = value.digest;
    $("context-file").textContent = value.path;
    $("context-digest").textContent = value.digest;
    updateDirtyState();
    renderFiles(state.files);
    editor.focus({ preventScroll: true });
  } catch (error) {
    showToast(error.message, true);
  }
}

function isDirty() {
  return Boolean(state.currentPath) && editor.value !== state.original;
}

function updateDirtyState() {
  const dirty = isDirty();
  $("save-button").disabled = !dirty && !state.creating;
  $("save-state").textContent = state.creating ? "New file" : dirty ? "Unsaved changes" : "Saved";
  $("save-state").classList.toggle("dirty", dirty);
  $("save-state").classList.remove("error");
  $("dirty-label").textContent = dirty ? "Unsaved" : "Saved";
  $("line-count").textContent = `${Math.max(1, editor.value.split("\n").length)} lines`;
}

async function saveFile() {
  if (!state.currentPath || (!isDirty() && !state.creating)) return;
  const headers = { "Content-Type": "application/json" };
  if (state.creating) headers["If-None-Match"] = "*";
  else headers["If-Match"] = state.digest;
  try {
    const result = await api("/v1/file", {
      method: "PUT",
      headers,
      body: JSON.stringify({ path: state.currentPath, content: editor.value })
    });
    state.original = editor.value;
    state.digest = result.digest;
    state.creating = false;
    $("digest-label").textContent = result.digest;
    $("context-digest").textContent = result.digest;
    $("statusbar-message").textContent = "Saved to local project";
    if (!state.files.includes(state.currentPath)) {
      state.files.push(state.currentPath);
      state.files.sort();
    }
    renderFiles(state.files);
    updateDirtyState();
    showToast(`Saved ${state.currentPath}`);
  } catch (error) {
    $("save-state").textContent = error.status === 409 ? "Save conflict" : "Save failed";
    $("save-state").classList.add("error");
    $("statusbar-message").textContent = error.message;
    showToast(error.status === 409 ? `${error.message} Your editor text is still here.` : error.message, true);
  }
}

async function createFile() {
  const path = window.prompt("Project-relative file path (for example, src/task.py)");
  if (!path) return;
  state.currentPath = path;
  state.digest = null;
  state.original = "";
  state.creating = true;
  editor.value = "";
  $("empty-editor").hidden = true;
  $("editor-wrap").hidden = false;
  $("breadcrumbs").lastElementChild.textContent = path;
  $("language-label").textContent = (path.split(".").pop() || "text").toUpperCase().slice(0, 10);
  $("digest-label").textContent = "New file";
  $("context-file").textContent = path;
  $("context-digest").textContent = "Not saved yet";
  editor.focus();
  updateDirtyState();
  $("save-button").disabled = false;
  await saveFile();
}

async function saveDraft() {
  if (!state.currentPath) return showToast("Open a file before saving a draft.", true);
  try {
    await api("/v1/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: state.currentPath, content: editor.value })
    });
    $("statusbar-message").textContent = "Draft stored in .fettle/drafts";
    showToast("Draft saved locally. The project file is unchanged.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function recoverDraft() {
  if (!state.currentPath) return showToast("Open a file before recovering a draft.", true);
  try {
    await api("/v1/draft/recover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: state.currentPath })
    });
    await openFile(state.currentPath, true);
    $("statusbar-message").textContent = "Draft recovered to the project file";
    showToast("Draft recovered. Review the saved file before running it.");
  } catch (error) {
    showToast(`${error.message} Current file was preserved.`, true);
  }
}

async function reloadFile() {
  if (!state.currentPath) return showToast("Select a file first.");
  if (isDirty() && !window.confirm("Discard unsaved changes and reload from disk?")) return;
  await openFile(state.currentPath);
}

async function runSearch(query) {
  if (!query.trim()) return renderFiles(state.files);
  try {
    const result = await api("/v1/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query })
    });
    renderFiles(result.matches, result.matches);
  } catch (error) {
    showToast(error.message, true);
  }
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("fettle-studio-theme", theme);
  $("theme-button").setAttribute("aria-label", `Color theme: ${theme}. Switch theme`);
}

function initTheme() {
  const saved = localStorage.getItem("fettle-studio-theme");
  setTheme(["system", "light", "dark"].includes(saved) ? saved : "system");
  $("theme-button").addEventListener("click", () => {
    const current = document.documentElement.dataset.theme;
    setTheme(current === "system" ? "light" : current === "light" ? "dark" : "system");
  });
}

$("save-button").addEventListener("click", saveFile);
$("new-file-button").addEventListener("click", createFile);
$("empty-new-file").addEventListener("click", createFile);
$("reload-button").addEventListener("click", reloadFile);
$("draft-button").addEventListener("click", saveDraft);
$("recover-button").addEventListener("click", recoverDraft);
editor.addEventListener("input", updateDirtyState);
$("search-input").addEventListener("input", (event) => {
  window.clearTimeout(state.searchTimer);
  state.searchTimer = window.setTimeout(() => runSearch(event.target.value), 180);
});
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
    event.preventDefault();
    saveFile();
  }
  if (event.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
    event.preventDefault();
    $("search-input").focus();
  }
});
initTheme();
connect().catch((error) => {
  $("statusbar-message").textContent = "Studio connection required";
  showToast(`${error.message}. Start a fresh session with fettle studio.`, true);
});
