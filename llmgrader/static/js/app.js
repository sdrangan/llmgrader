// Grade/Admin selection sync implemented
console.log("UI loaded.");

//
// ---------------------------
//  COURSE SCOPING
// ---------------------------
//
// Every request for course content goes to /c/<course_id>/..., and the id
// comes from the path the page was served on -- never from a stored
// preference.  index.html renders it into window.LLMGRADER_COURSE_ID
// (plans/multicourse.md, decision 5).
//
// Portal-wide endpoints -- /api/models, /api/auth/session, /api/courses,
// /admin/* -- stay unprefixed and are fetched as-is.
const COURSE_ID = (window.LLMGRADER_COURSE_ID || "").trim();
const IS_DEFAULT_COURSE = window.LLMGRADER_IS_DEFAULT_COURSE === true;

function courseUrl(path) {
    if (!COURSE_ID) {
        // No course in the page: only reachable if index.html was rendered
        // outside a course route.  Sending the bare path lets the server
        // answer or 404 rather than producing "/c//units".
        return path;
    }
    return `/c/${encodeURIComponent(COURSE_ID)}${path}`;
}

//
// GLOBAL STATE
//
let currentUnitQtags = [];          // list of qtags
let currentUnitItems = {};          // dict: qtag -> question object
let currentUnitName = null;         // current unit name
let currentStudentSolutions = {};   // dict: qtag -> student solution
let currentQtagName = null;
let currentUnitLinks = {};          // dict: qtag -> the address that opens it
let currentActiveView = null;
let lastValidationAlert = null;

function maybeShowValidationAlert(message) {
    if (!message) {
        lastValidationAlert = null;
        return;
    }
    if (message === lastValidationAlert) {
        return;
    }
    lastValidationAlert = message;
    alert(message);
}

// The model slate comes from GET /api/models; llmgrader/services/models.py is
// the source of truth. MODEL_PROVIDER is {model id: provider}.
var MODEL_PROVIDER = {};
let MODEL_CATALOG = [];        // full specs, already ordered simple -> standard -> complex
let TIER_DEFAULTS = {};        // {provider: {tier: model id}}
let DEFAULT_PROVIDER = "openai";
let modelCatalogPromise = null;

const GRADE_POLL_INTERVAL_MS = 1000;
// Longer than the server gives any grade: a project's is 300 seconds, and a little more to finish.
const GRADE_MAX_POLL_DURATION_SECONDS = 360;

function loadModelCatalog() {
    if (!modelCatalogPromise) {
        modelCatalogPromise = fetch("/api/models")
            .then(resp => {
                if (!resp.ok) throw new Error(`GET /api/models failed: ${resp.status}`);
                return resp.json();
            })
            .then(data => {
                MODEL_CATALOG = Array.isArray(data.models) ? data.models : [];
                TIER_DEFAULTS = data.tier_defaults || {};
                DEFAULT_PROVIDER = data.default_provider || "openai";
                const providers = {};
                MODEL_CATALOG.forEach(spec => { providers[spec.id] = spec.provider; });
                MODEL_PROVIDER = providers;
                return MODEL_CATALOG;
            })
            .catch(err => {
                console.error("Could not load the model list:", err);
                modelCatalogPromise = null;   // let the next caller retry
                return [];
            });
    }
    return modelCatalogPromise;
}
window.loadModelCatalog = loadModelCatalog;

function getModelSpec(modelId) {
    return MODEL_CATALOG.find(spec => spec.id === modelId) || null;
}

// ---------------------------
//  PROVIDERS AND THEIR KEYS
// ---------------------------
// Keyed by ModelSpec.provider.  storageKey is where this browser keeps the
// student's own key; adminPref is the shared key's name in admin preferences.
const LLM_PROVIDERS = {
    openai:    { label: "OpenAI", storageKey: "openai_api_key",    adminPref: "openaiApiKey" },
    anthropic: { label: "Claude", storageKey: "anthropic_api_key", adminPref: "anthropicApiKey" },
};
window.LLM_PROVIDERS = LLM_PROVIDERS;

function getApiKey(provider) {
    return localStorage.getItem(LLM_PROVIDERS[provider].storageKey) || "";
}

// A key pasted in the wrong field. Advice only: key formats change.
function apiKeyWarning(provider, key) {
    const isClaudeKey = key.startsWith("sk-ant-");
    if (provider === "openai" && isClaudeKey) return "This looks like a Claude key.";
    if (provider === "anthropic" && key && !isClaudeKey) return "Claude keys usually start with sk-ant-.";
    return "";
}

// Whose models are the defaults when the student has not said: Claude if that
// is the only key they have.
function providerForKeys(keys) {
    return keys.anthropic && !keys.openai ? "anthropic" : DEFAULT_PROVIDER;
}

function savedPreferredProvider() {
    const saved = localStorage.getItem("preferredProvider");
    return LLM_PROVIDERS[saved] ? saved : null;
}

function preferredProvider() {
    return savedPreferredProvider()
        || providerForKeys({ openai: getApiKey("openai"), anthropic: getApiKey("anthropic") });
}

function tierDefault(provider, tier) {
    return (TIER_DEFAULTS[provider] || {})[tier] || (TIER_DEFAULTS[DEFAULT_PROVIDER] || {})[tier] || "";
}

// The model a question starts with. A course that names a model gets it, a
// course that names a tier gets that tier's default from `provider`, and
// otherwise it is the student's own choice, or the simple default.
function modelForQuestion(qdata, provider, choice) {
    const tier = qdata && qdata.preferred_tier;
    const named = qdata && !tier && qdata.preferred_model_resolved;
    if (named && MODEL_PROVIDER[named]) return named;
    if (!tier && choice && MODEL_PROVIDER[choice]) return choice;

    const model = tierDefault(provider, tier || "simple");
    const spec = getModelSpec(model);
    const needsSearch = ((qdata && qdata.tools) || []).includes("web_search");
    if (needsSearch && spec && !spec.supports_web_search) {
        return tierDefault(DEFAULT_PROVIDER, spec.tier);
    }
    return model;
}

function currentQuestionData() {
    const dropdown = document.getElementById("question-number");
    return (dropdown && currentUnitItems && currentUnitItems[dropdown.value]) || null;
}

function setModelSelection(modelId) {
    const modelSelect = document.getElementById("model-select");
    if (!modelSelect || !MODEL_PROVIDER[modelId]) return;
    modelSelect.value = modelId;
    modelSelect.dataset.provider = MODEL_PROVIDER[modelId];
    updateModelHelp(modelId);
}

// Guidance is the reason offering three models is reasonable, so show it
// rather than making the student read the docs to pick.
function updateModelHelp(modelId) {
    const help = document.getElementById("model-help");
    if (!help) return;
    const spec = getModelSpec(modelId);
    help.textContent = spec ? spec.notes : "";
}

async function populateModelSelect() {
    const modelSelect = document.getElementById("model-select");
    if (!modelSelect) return;

    await loadModelCatalog();

    modelSelect.innerHTML = "";
    Object.entries(LLM_PROVIDERS).forEach(([provider, info]) => {
        const group = document.createElement("optgroup");
        group.label = info.label;
        MODEL_CATALOG.filter(spec => spec.provider === provider).forEach(spec => {
            const opt = document.createElement("option");
            opt.value = spec.id;
            // Label only: the full notes sentence overflows the Preferences
            // modal, and it is already shown by updateModelHelp() under the
            // select and on hover below.
            opt.textContent = spec.label;
            opt.title = spec.notes || "";
            group.appendChild(opt);
        });
        if (group.children.length) modelSelect.appendChild(group);
    });
}

// sessionState[unitName][qtag] = {
//     student_solution: "...",
//     selected_part: "all",
//     required: true,
//     partial_credit: false,
//     tools: [],
//     solution_images: [],   // array of base64 data URI strings attached by the student
//     parts: {
//         [part_label]: {
//             result: "",
//             points: null,
//             max_points: null,
//             point_parts: null,
//             max_point_parts: null,
//             result_parts: null,
//             feedback: "",
//             full_explanation: ""
//         }
//     }
// }
let sessionState = {};

// Create menu system on page load
document.addEventListener("DOMContentLoaded", () => {
    initializeMenuSystem();
    // The select is filled from /api/models, so the saved-selection pass has
    // to wait for the fetch.
    populateModelSelect().then(initializeModelSelection);
    initializeAdminPreferencesModal();
    initializeApiKeyWizard();
    loadView("grade");   // or whatever your default view is
});

function initializeModelSelection() {
    const modelSelect = document.getElementById("model-select");
    if (!modelSelect) {
        return;
    }

    // Shown at once; kept only when Preferences is saved (menu.js).
    if (!modelSelect.dataset.modelSelectionBound) {
        modelSelect.addEventListener("change", () => setModelSelection(modelSelect.value));
        modelSelect.dataset.modelSelectionBound = "true";
    }

    // The first question may have rendered before the menu was filled.
    applyQuestionModel();
}

//
// ---------------------------
//  SESSION STATE PERSISTENCE
// ---------------------------
// Saved work is namespaced per course as a SEPARATE key -- not a third level
// of nesting inside one key -- so one course's state can be cleared without
// touching another's, and so the quota failure in saveSessionState degrades
// per course instead of globally (plans/multicourse.md, decision 7).
const LEGACY_SESSION_KEY = "llmgrader_session";
const LEGACY_SELECTED_UNIT_KEY = "selectedUnit";

function sessionStateKey() {
    return COURSE_ID ? `${LEGACY_SESSION_KEY}:${COURSE_ID}` : LEGACY_SESSION_KEY;
}

function selectedUnitKey() {
    return COURSE_ID ? `${LEGACY_SELECTED_UNIT_KEY}:${COURSE_ID}` : LEGACY_SELECTED_UNIT_KEY;
}

// Adopt the pre-namespacing key on first load under a course.
//
// Students have real graded work under the legacy key, and losing it on deploy
// day is the most visible way this change can fail -- for people who have no
// way to diagnose it.  So copy it across and LEAVE THE LEGACY KEY IN PLACE for
// one release: a student who loads the old build again (a cached page, a
// rollback) still finds their work where that build looks for it.
//
// Only ever runs when the namespaced key is absent, so it cannot overwrite
// newer per-course work with a stale copy.
//
// And only for the DEFAULT course.  The legacy key was written when the portal
// served exactly one course, so the work in it belongs to that course and no
// other.  Without this check, a course added later (phase 6) would adopt the
// first course's saved work the first time a returning student opened it --
// and because sessionState is keyed by unit name and qtag, any unit whose name
// appears in both courses ("Unit 1: Introduction") would show that student
// their other course's answer.
function migrateLegacyStorage(storage, legacyKey, scopedKey) {
    if (!COURSE_ID || !IS_DEFAULT_COURSE || legacyKey === scopedKey) return;
    try {
        if (storage.getItem(scopedKey) !== null) return;
        const legacy = storage.getItem(legacyKey);
        if (legacy === null) return;
        storage.setItem(scopedKey, legacy);
        console.log(`Adopted ${legacyKey} into ${scopedKey}; the legacy key is left in place.`);
    } catch (e) {
        console.warn("Could not migrate saved work to the per-course key:", e);
    }
}

function loadSessionState() {
    migrateLegacyStorage(localStorage, LEGACY_SESSION_KEY, sessionStateKey());
    const stored = localStorage.getItem(sessionStateKey());
    if (stored) {
        try {
            sessionState = JSON.parse(stored);
            sessionStateRaw = stored;
            console.log("Session state loaded from localStorage");
        } catch (e) {
            console.error("Failed to parse session state:", e);
            sessionState = {};
        }
    } else {
        sessionState = {};
    }
}

// Two tabs on one course share one saved entry, and a save writes all of it.
// So a tab must take in what the others have saved before it changes anything:
// a tab that wrote back the copy it loaded would erase answers typed elsewhere
// since.  Links that open a question in a new tab make two tabs ordinary.
//
// sessionStateRaw is the text this tab last read or wrote, so the common case,
// nothing changed, costs one string comparison.
let sessionStateRaw = null;
let sessionStateUnsaved = false;    // a save failed: memory is ahead of storage

function refreshSessionState() {
    if (sessionStateUnsaved) return;    // reading back would lose that work
    const stored = localStorage.getItem(sessionStateKey());
    if (stored === null || stored === sessionStateRaw) return;
    try {
        sessionState = JSON.parse(stored);
        sessionStateRaw = stored;
    } catch (e) {
        console.error("Failed to parse session state:", e);
    }
}

function saveSessionState() {
    try {
        const text = JSON.stringify(sessionState);
        localStorage.setItem(sessionStateKey(), text);
        sessionStateRaw = text;
        sessionStateUnsaved = false;
        console.log("Session state saved to localStorage");
    } catch (e) {
        sessionStateUnsaved = true;
        console.warn("Failed to save session state (storage quota may be exceeded):", e);
    }
}

// Another tab saved: show it here too, if it touches what is on screen.  The
// browser sends this event only to the tabs that did not make the change.
window.addEventListener("storage", (event) => {
    if (event.storageArea !== localStorage || event.key !== sessionStateKey()) return;
    const before = sessionState[currentUnitName]?.[currentQtagName];
    refreshSessionState();
    if (currentActiveView === "dashboard") {
        loadDashboardUnit(currentUnitName);
    } else if (currentActiveView === "grade") {
        showChangesFromAnotherTab(before, sessionState[currentUnitName]?.[currentQtagName]);
    }
});

function showChangesFromAnotherTab(before, after) {
    if (!after) return;
    const differs = (field) => JSON.stringify(before?.[field]) !== JSON.stringify(after[field]);
    const solBox = document.getElementById("student-solution");
    if (solBox && differs("student_solution")) {
        solBox.value = answerText(after, currentQuestionData()) || "";
        syncSolutionTextareaSizing(solBox);
    }
    if (differs("solution_images")) {
        renderSolutionImagePreviews(currentUnitName, currentQtagName);
    }
    if (differs("parts")) {
        restorePartUI(currentQtagName, document.getElementById("part-select").value);
    }
}

// What the answer box holds.  A question answered with files keeps a link
// there: after an upload, the saved answer names the files, and the link that
// the student had is kept beside it.
function answerText(saved, qdata) {
    const answer = saved.student_solution || "";
    if (!qdata?.submission || !answer.startsWith("Uploaded from ")) return answer;
    return saved.github_link || "";
}

// The saved record of one question, as last saved by any tab.  A later call
// may return a new object, so do not hold one across an await.
function getSessionData(unitName, qtag) {
    refreshSessionState();
    if (!sessionState[unitName]) {
        sessionState[unitName] = {};
    }
    if (!sessionState[unitName][qtag]) {
        sessionState[unitName][qtag] = {
            student_solution: "",
            selected_part: "all",
            required: true,
            partial_credit: false,
            tools: [],
            parts: {},
            solution_images: []
        };
    }
    if (!sessionState[unitName][qtag].selected_part) {
        sessionState[unitName][qtag].selected_part = "all";
    }
    // Ensure parts object exists
    if (!sessionState[unitName][qtag].parts) {
        sessionState[unitName][qtag].parts = {};
    }
    if (!Array.isArray(sessionState[unitName][qtag].tools)) {
        sessionState[unitName][qtag].tools = [];
    }
    if (!Array.isArray(sessionState[unitName][qtag].solution_images)) {
        sessionState[unitName][qtag].solution_images = [];
    }
    return sessionState[unitName][qtag];
}

function syncQuestionMetadataToSession(unitName, items) {
    let changed = false;
    Object.entries(items || {}).forEach(([qtag, qdata]) => {
        const sessionData = getSessionData(unitName, qtag);
        const required = qdata?.required !== false;
        const partialCredit = qdata?.partial_credit === true;
        const tools = Array.isArray(qdata?.tools) ? [...qdata.tools] : [];

        if (sessionData.required !== required) {
            sessionData.required = required;
            changed = true;
        }
        if (sessionData.partial_credit !== partialCredit) {
            sessionData.partial_credit = partialCredit;
            changed = true;
        }
        const existingTools = Array.isArray(sessionData.tools) ? sessionData.tools : [];
        if (JSON.stringify(existingTools) !== JSON.stringify(tools)) {
            sessionData.tools = tools;
            changed = true;
        }
    });

    if (changed) {
        saveSessionState();
    }
}

function createEmptyCachedGradeResult() {
    return {
        result: "",
        points: null,
        max_points: null,
        point_parts: null,
        max_point_parts: null,
        result_parts: null,
        feedback: "",
        full_explanation: "",
        tokens_in: null,
        tokens_out: null,
        signed: null
    };
}

function getCachedPartResult(sessionData, partLabel) {
    const cachedPart = sessionData.parts?.[partLabel];
    if (!cachedPart) {
        return null;
    }

    return {
        result: cachedPart.result ?? cachedPart.grade_status ?? "",
        points: cachedPart.points ?? cachedPart.grade_points ?? null,
        max_points: cachedPart.max_points ?? cachedPart.grade_max_points ?? null,
        point_parts: cachedPart.point_parts ?? null,
        max_point_parts: cachedPart.max_point_parts ?? null,
        result_parts: cachedPart.result_parts ?? null,
        feedback: cachedPart.feedback ?? "",
        full_explanation: cachedPart.full_explanation ?? cachedPart.explanation ?? "",
        tokens_in: cachedPart.tokens_in ?? null,
        tokens_out: cachedPart.tokens_out ?? null
    };
}

function updateSessionData(unitName, qtag, updates, partLabel = null) {
    const data = getSessionData(unitName, qtag);
    
    // If partLabel is provided, update the part-specific data
    if (partLabel) {
        if (!data.parts[partLabel]) {
            data.parts[partLabel] = createEmptyCachedGradeResult();
        }
        Object.assign(data.parts[partLabel], updates);
    } else {
        // Otherwise, update qtag-level data (e.g., student_solution)
        Object.assign(data, updates);
    }
    
    saveSessionState();
}

function pruneSessionState(unitName, currentQtags) {
    refreshSessionState();
    // Remove any qtags from sessionState[unit] that are not in currentQtags
    if (!sessionState[unitName]) {
        return; // Nothing to prune
    }
    
    const existingQtags = Object.keys(sessionState[unitName]);
    const currentQtagSet = new Set(currentQtags);
    
    let pruned = false;
    existingQtags.forEach(qtag => {
        if (!currentQtagSet.has(qtag)) {
            console.log(`Pruning stale qtag: ${qtag} from unit: ${unitName}`);
            delete sessionState[unitName][qtag];
            pruned = true;
        }
    });
    
    if (pruned) {
        saveSessionState();
        console.log(`Session state pruned for unit: ${unitName}`);
    }
}


//
// ---------------------------
//  VIEW LOADING
// ---------------------------
async function loadView(name) {
    try {
        const response = await fetch(`/static/views/${name}.html`);
        const html = await response.text();

        document.getElementById("view-container").innerHTML = html;

        // Update global active view state
        currentActiveView = name;
        
        // Set the active view state (updates body attribute and dropdown visibility)
        if (typeof setActiveView === 'function') {
            setActiveView(name);
        }
        
        initializeView(name);
    } catch (error) {
        console.error(`Failed to load view: ${name}`, error);
    }
}

function initializeView(name) {
    if (name === "grade") {
        // Reattach grade view event listeners, splitters, dropdowns
        initializeGradeView();
    } else if (name === "admin") {
        // Reattach admin view dropdowns and splitters
        initializeAdminView();
    } else if (name === "dashboard") {
        // Initialize dashboard view
        initializeDashboardView();
    } else if (name === "analytics") {
        // Initialize analytics view
        initializeAnalyticsView();
    }
}


function initVerticalDivider(dividerId) {
    const divider = document.getElementById(dividerId);
    if (!divider) return;

    const row = divider.closest(".layout-row");
    if (!row) return;

    const columns = row.querySelectorAll(":scope > .column");
    const leftCol = columns[0];
    const rightCol = columns[1];
    if (!leftCol || !rightCol) return;

    const storageKey = `llmgrader:divider:${dividerId}:leftWidth`;
    const storedWidth = Number(localStorage.getItem(storageKey));

    const applyWidth = (width) => {
        const rect = row.getBoundingClientRect();
        const min = 200;
        const max = rect.width - 200;
        const clamped = Math.max(min, Math.min(max, width));
        leftCol.style.flex = `0 0 ${clamped}px`;
    };

    if (Number.isFinite(storedWidth)) {
        applyWidth(storedWidth);
    }

    let isDragging = false;

    divider.addEventListener("mousedown", () => {
        isDragging = true;
    });

    document.addEventListener("mouseup", () => {
        if (!isDragging) return;
        isDragging = false;
        const leftWidth = leftCol.getBoundingClientRect().width;
        localStorage.setItem(storageKey, String(leftWidth));
    });

    document.addEventListener("mousemove", (e) => {
        if (!isDragging) return;
        const rect = row.getBoundingClientRect();
        const offset = e.clientX - rect.left;
        applyWidth(offset);
    });
}

// Re-initialize grade view whenever the mobile/desktop breakpoint is crossed
if (!window._gradeMediaListenerAttached) {
    window._gradeMediaListenerAttached = true;
    window.matchMedia("(max-width: 768px)").addEventListener("change", () => {
        if (currentActiveView === "grade") {
            initializeGradeView();
        } else if (currentActiveView === "admin") {
            initializeAdminView();
        }
    });
}

function initializeGradeView() {
    if (isMobile()) {
        initializeGradeViewMobile();
    } else {
        initializeGradeViewDesktop();
    }
    initializeGradeDropdowns();
    restoreGradeState();
}

function isMobile() {
    return window.innerWidth <= 768;
}

function initializeGradeViewDesktop() {
    console.log("Initializing Grade View for desktop layout.");

    // Ensure desktop columns and dividers are visible (may have been hidden by mobile init)
    document.querySelectorAll(".layout-row > .column").forEach(col => col.style.display = "");
    const vDiv = document.getElementById("grade-vertical-divider");
    if (vDiv) vDiv.style.display = "";
    const hDiv = document.querySelector(".divider");
    if (hDiv) hDiv.style.display = "";

    const thinking = document.getElementById("grade-thinking");
    if (thinking) document.getElementById("feedback-box")?.before(thinking);
    moveSolutionComposerTo("desktop-solution-container");
    moveGradeStatusTo("desktop-grade-result-container");

    // Reattach horizontal divider (question/solution splitter)
    const grade_hdivider = document.querySelector(".divider");
    const topPanel = document.getElementById("grade-question-panel");
    const bottomPanel = document.getElementById("grade-solution-panel");

    if (grade_hdivider && topPanel && bottomPanel) {
        let dragging = false;

        grade_hdivider.addEventListener("mousedown", () => {
            dragging = true;
            document.body.style.userSelect = "none";
        });

        document.addEventListener("mouseup", () => {
            dragging = false;
            document.body.style.userSelect = "";
        });

        document.addEventListener("mousemove", (e) => {
            if (!dragging) return;

            const containerHeight = grade_hdivider.parentElement.offsetHeight;
            const newTopHeight = e.clientY - grade_hdivider.parentElement.offsetTop;

            if (newTopHeight < 100 || newTopHeight > containerHeight - 100) return;

            topPanel.style.flex = `0 0 ${newTopHeight}px`;
            bottomPanel.style.flex = `1`;
        });
    }

    // Reattach grade_vdivider controls left/right split in Grade view
    console.log("Initializing Grade View vertical divider.");
    initVerticalDivider("grade-vertical-divider");
}

function mirrorQuestionWhenReady() {
    const q = document.getElementById("question-text");
    const mq = document.getElementById("mobile-question-text");
    if (!q || !mq) return;

    // Copy immediately if already loaded
    if (q.innerHTML.trim().length > 0) {
        mq.innerHTML = q.innerHTML;
    }

    // Watch for future updates
    const observer = new MutationObserver(() => {
        mq.innerHTML = q.innerHTML;
    });

    observer.observe(q, { childList: true, subtree: true });
}

function syncSolutionTextareaSizing(el) {
    if (!el) {
        return;
    }

    if (isMobile()) {
        el.style.height = "auto";
        el.style.height = `${el.scrollHeight}px`;
        return;
    }

    el.style.height = "";
}

function formatGradeNumber(value) {
    if (value === null || value === undefined || value === "") {
        return "--";
    }
    const num = Number(value);
    if (!Number.isFinite(num)) {
        return String(value);
    }
    return Number.isInteger(num) ? String(num) : String(num);
}

function getGradeStatusText(result) {
    return result === "pass" ? "Correct" :
        result === "fail" ? "Incorrect" :
        result === "partial" ? "Partial" :
        result === "error" ? "Error" :
        "Not graded";
}

function getGradeStatusClass(result) {
    return result === "pass" ? "status-correct" :
        result === "fail" ? "status-incorrect" :
        result === "partial" ? "status-partial" :
        result === "error" ? "status-error" :
        "status-not-graded";
}

function getQuestionMaxPoints(qdata, partLabel) {
    const parts = qdata?.parts || [];
    if (parts.length === 0) {
        return null;
    }
    if (!partLabel || partLabel === "all") {
        return parts.reduce((sum, part) => sum + Number(part.points || 0), 0);
    }
    const matchedPart = parts.find(part => part.part_label === partLabel);
    return matchedPart ? Number(matchedPart.points || 0) : null;
}

function setGradeSummaryDisplay({ result = "", points = null, maxPoints = null, requiredLabel = "" }) {
    const statusText = getGradeStatusText(result);
    const statusClass = getGradeStatusClass(result);
    const scoreText = maxPoints === null || maxPoints === undefined || maxPoints === ""
        ? formatGradeNumber(points)
        : `${formatGradeNumber(points)} / ${formatGradeNumber(maxPoints)}`;

    const gradeStatus = document.getElementById("grade-status");
    const mobileGradeStatus = document.getElementById("mobile-grade-status");
    const gradePoints = document.getElementById("grade-points");
    const mobileGradePoints = document.getElementById("mobile-grade-points");
    const gradeRequirement = document.getElementById("grade-requirement");

    if (gradeStatus) {
        gradeStatus.textContent = statusText;
        gradeStatus.className = `${statusClass} flex-content`;
    }
    if (mobileGradeStatus) {
        mobileGradeStatus.textContent = statusText;
        mobileGradeStatus.className = statusClass;
    }
    if (gradePoints) {
        gradePoints.textContent = scoreText;
    }
    if (mobileGradePoints) {
        mobileGradePoints.textContent = scoreText;
    }
    if (gradeRequirement) {
        gradeRequirement.textContent = requiredLabel;
    }
}

function escapeHtml(text) {
    return String(text)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

function renderMarkdown(markdownText) {
    const safeMarkdown = escapeHtml(markdownText ?? "");
    if (window.marked && typeof window.marked.parse === "function") {
        return window.marked.parse(safeMarkdown, { gfm: true, breaks: true });
    }
    return safeMarkdown.replace(/\n/g, "<br>");
}

// Typeset math, if MathJax actually loaded.
//
// index.html sets window.MathJax to a *configuration object* before the CDN
// script runs, which is how MathJax is meant to be configured -- but it means
// `if (window.MathJax)` is true even when cdn.jsdelivr.net never answered.
// The object is there; the library is not.  Calling typesetPromise then throws
// a TypeError synchronously, and in the grading path that unwinds into the
// catch around the whole request: the server graded the answer, and the
// student sees an error string instead of their result (and the grade is not
// saved to session state, because that happens after this call).
//
// So guard on the method, the way the marked check above guards on
// marked.parse.  Never throws and never rejects: math that does not typeset is
// a cosmetic problem, and nothing here is worth failing a grade over.
function typesetMath(elements) {
    const mathjax = window.MathJax;
    if (!mathjax || typeof mathjax.typesetPromise !== "function") {
        return Promise.resolve();
    }
    try {
        return Promise.resolve(mathjax.typesetPromise(elements)).catch(() => {});
    } catch (err) {
        console.warn("MathJax typesetting failed:", err);
        return Promise.resolve();
    }
}

function renderMarkdownInto(element, markdownText) {
    if (!element) return;
    element.innerHTML = renderMarkdown(markdownText);
    typesetMath([element]);
}

// Append the token counts as a footer *node* inside the feedback box rather
// than as text in the feedback string: the string is what gets written to the
// database and exported, and token usage is already counted on the submission
// row.  Appending a child also means the mobile mirror picks it up for free.
function appendTokenUsage(element, tokensIn, tokensOut) {
    if (!element) return;
    const inCount = Number(tokensIn) || 0;
    const outCount = Number(tokensOut) || 0;
    if (!inCount && !outCount) return;

    const footer = document.createElement("div");
    footer.className = "token-usage";
    footer.textContent =
        `Tokens: ${inCount.toLocaleString()} in / ${outCount.toLocaleString()} out`;
    element.appendChild(footer);
}

function mirrorFeedbackWhenReady() {
    const fb = document.getElementById("feedback-box");
    const mfb = document.getElementById("mobile-feedback-box");

    if (fb && mfb) {
        mfb.innerHTML = fb.innerHTML;
        new MutationObserver(() => { mfb.innerHTML = fb.innerHTML; })
            .observe(fb, { childList: true, characterData: true, subtree: true });
    }
}

function initializeGradeViewMobile() {
    console.log("Initializing Grade View for mobile layout.");
    // Hide desktop layout
    document.querySelectorAll(".column").forEach(col => col.style.display = "none");
    const hDiv = document.querySelector(".divider");
    const vDiv = document.getElementById("grade-vertical-divider");
    if (hDiv) hDiv.style.display = "none";
    if (vDiv) vDiv.style.display = "none";

    // Show mobile tabs
    const tabs = document.querySelector(".mobile-tabs");
    if (tabs) tabs.classList.remove("mobile-hidden");

    // Mirror desktop content into mobile panels
    const q = document.getElementById("question-text");
    const mq = document.getElementById("mobile-question-text");
    if (q && mq) mq.innerHTML = q.innerHTML;

    const fb = document.getElementById("feedback-box");
    const mfb = document.getElementById("mobile-feedback-box");
    if (fb && mfb) mfb.innerHTML = fb.innerHTML;

    const thinking = document.getElementById("grade-thinking");
    if (thinking && mfb) mfb.before(thinking);

    // Show first panel
    showMobilePanel("question");
    moveSolutionComposerTo("mobile-solution-container");
    mirrorQuestionWhenReady();
    mirrorFeedbackWhenReady();

    // Tab switching
    document.querySelectorAll(".mobile-tabs button").forEach(btn => {
        btn.addEventListener("click", () => {
            const panel = btn.getAttribute("data-panel");
            showMobilePanel(panel);
        });
    });
}

function showMobilePanel(name) {
    document.querySelectorAll(".mobile-panel").forEach(p => {
        p.classList.add("mobile-hidden");
    });
    const active = document.getElementById(`mobile-${name}`);
    if (active) active.classList.remove("mobile-hidden");

    document.querySelectorAll(".mobile-tabs button").forEach(btn => {
        btn.classList.toggle("active", btn.getAttribute("data-panel") === name);
    });

    if (name === "solution") {
        requestAnimationFrame(() => {
            syncSolutionTextareaSizing(document.getElementById("student-solution"));
        });
    }
}

function moveSolutionComposerTo(containerId) {
    const composer = document.getElementById("solution-composer");
    const container = document.getElementById(containerId);
    if (!composer || !container) return;
    if (composer.parentElement !== container) {
        container.appendChild(composer);
    }
    composer.style.display = "";

    // Wire up auto-expand and keyboard shortcut (safe to call multiple times)
    const solTextarea = document.getElementById("student-solution");
    if (solTextarea && !solTextarea._composerBound) {
        solTextarea._composerBound = true;
        solTextarea.addEventListener("keydown", (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                e.preventDefault();
                gradeCurrentQuestion();
            }
        });
    }
    syncSolutionTextareaSizing(solTextarea);
}

function moveSolutionTextareaTo(containerId) {
    const sol = document.getElementById("student-solution");
    const container = document.getElementById(containerId);
    if (sol && container && sol.parentElement !== container) {
        container.appendChild(sol);
    }
}

function moveGradeButtonTo(containerId) {
    const btn = document.getElementById("grade-button");
    const container = document.getElementById(containerId);
    if (btn && container && btn.parentElement !== container) {
        container.appendChild(btn);
    }
}

function moveGradeStatusTo(containerId) {
    const block = document.querySelector(".grade-status-container");
    const container = document.getElementById(containerId);
    if (block && container && block.parentElement !== container) {
        container.appendChild(block);
    }
}

function initializeGradeDropdowns() {
    if (currentUnitName && currentUnitQtags.length > 0) {
        populateQuestionDropdown(currentUnitQtags, currentQtagName);
    }

    // Initialize global selection state from Grade View dropdowns
    const unitSelect = document.getElementById("unit-select");
    const questionSelect = document.getElementById("question-number");

    if (unitSelect && questionSelect) {
        currentUnitName = unitSelect.value;
        currentQtagName = questionSelect.value;
    }
}

function restoreGradeState() {
    // After populating, restore the correct question from global state
    const qSelect = document.getElementById("question-number");
    if (qSelect && currentQtagName && currentUnitQtags.includes(currentQtagName)) {
        qSelect.value = currentQtagName;
        displayQuestion(currentQtagName);
        refreshQuestionAddress();       // another view may have moved on
    }
}

// Admin View now matches Grade View layout and splitter behavior
function initializeAdminView() {
    if (isMobile()) {
        initializeAdminViewMobile();
    } else {
        initializeAdminViewDesktop();
    }
    setupAdminDropdowns();
}

function initializeAdminViewMobile() {
    const adminView = document.getElementById("admin-view");
    if (!adminView) return;
    // Hide desktop columns and dividers
    adminView.querySelectorAll(".layout-row > .column").forEach(col => col.style.display = "none");
    const vDiv = document.getElementById("admin-vertical-divider");
    const hDiv = adminView.querySelector(".divider");
    if (vDiv) vDiv.style.display = "none";
    if (hDiv) hDiv.style.display = "none";
    // Show mobile tabs
    const tabs = adminView.querySelector(".mobile-tabs");
    if (tabs) tabs.classList.remove("mobile-hidden");
    // Show first panel
    showAdminMobilePanel("question");
    // Wire tab clicks
    adminView.querySelectorAll(".mobile-tabs button").forEach(btn => {
        btn.addEventListener("click", () => {
            showAdminMobilePanel(btn.getAttribute("data-panel"));
        });
    });
}

function initializeAdminViewDesktop() {
    const adminView = document.getElementById("admin-view");
    if (!adminView) return;
    // Restore desktop columns and dividers
    adminView.querySelectorAll(".layout-row > .column").forEach(col => col.style.display = "");
    const vDiv = document.getElementById("admin-vertical-divider");
    const hDiv = adminView.querySelector(".divider");
    if (vDiv) vDiv.style.display = "";
    if (hDiv) hDiv.style.display = "";
    // Hide mobile tabs and panels
    const tabs = adminView.querySelector(".mobile-tabs");
    if (tabs) tabs.classList.add("mobile-hidden");
    adminView.querySelectorAll(".mobile-panel").forEach(p => p.classList.add("mobile-hidden"));
    setupAdminSplitters();
}

function showAdminMobilePanel(name) {
    document.querySelectorAll("#admin-view .mobile-panel").forEach(p => p.classList.add("mobile-hidden"));
    document.getElementById(`admin-mobile-${name}`)?.classList.remove("mobile-hidden");
    document.querySelectorAll("#admin-view .mobile-tabs button").forEach(btn => {
        btn.classList.toggle("active", btn.getAttribute("data-panel") === name);
    });
}

function setupAdminDropdowns() {
    const unitSelect = document.getElementById("admin-unit-select");
    const qSelect = document.getElementById("admin-question-select");

    if (!unitSelect || !qSelect) return;

    // Populate units from currentUnitQtags data
    // We'll need to fetch units first
    fetch(courseUrl("/units")).then(r => r.json()).then(payload => {
        const items = Array.isArray(payload) ? payload : (payload.items || []);

        if (!Array.isArray(items)) {
            console.error("Unexpected /units payload", payload);
            return;
        }

        unitSelect.innerHTML = items.map(item => {
            if (item.type === "section") {
                return `<option value="" disabled style="font-weight:bold;color:#888">&mdash; ${item.name} &mdash;</option>`;
            }
            return `<option value="${item.name}">${item.name}</option>`;
        }).join("");

        const unitNames = items.filter(i => i.type === "unit").map(i => i.name);
        if (unitNames.includes(currentUnitName)) {
            unitSelect.value = currentUnitName;
        } else if (unitNames.length > 0) {
            unitSelect.value = unitNames[0];
        }

        unitSelect.addEventListener("change", () => {
            if (!unitSelect.value) return; // ignore section separators
            currentUnitName = unitSelect.value;
            populateAdminQuestions();
            displayAdminCurrent();
        });

        qSelect.addEventListener("change", () => {
            currentQtagName = qSelect.value;
            displayAdminCurrent();
        });

        if (unitNames.length > 0) {
            populateAdminQuestions();
        }
    }).catch(err => {
        console.error("Failed to load admin units", err);
    });
}

function updateAdminPartialCreditIndicator(questionData) {
    const indicator = document.getElementById("admin-partial-credit-indicator");
    if (!indicator) return;

    const isPartial = questionData?.partial_credit === true;
    indicator.textContent = isPartial ? "Partial" : "Binary";
    indicator.className = `admin-mode-badge ${isPartial ? "admin-mode-partial" : "admin-mode-binary"}`;
    indicator.title = isPartial
        ? "Selected question uses partial-credit grading"
        : "Selected question uses binary pass/fail grading";
}

function populateAdminQuestions() {
    const unit = document.getElementById("admin-unit-select").value;
    const qSelect = document.getElementById("admin-question-select");

    if (!unit) return;

    // Fetch unit data
    fetch(courseUrl(`/unit/${unit}`)).then(r => r.json()).then(data => {
        qSelect.innerHTML = data.qtags.map(qtag => `<option value="${qtag}">${qtag}</option>`).join("");

        // ⭐ ADD THESE TWO LINES
        currentUnitQtags = data.qtags;
        currentUnitItems = data.items;
        currentUnitLinks = data.links || {};

        // If the currentQtagName is not in this unit, fall back to the first qtag
        if (!data.qtags.includes(currentQtagName)) {
            qSelect.value = data.qtags[0];
            currentQtagName = data.qtags[0];   // <-- CRITICAL FIX
        } else {
            qSelect.value = currentQtagName;
        }

        updateAdminPartialCreditIndicator(data.items[currentQtagName]);

        // <-- REQUIRED to sync Admin → Grade
        displayAdminCurrent();
    });
}

function displayAdminCurrent() {
    displayAdminQuestion(currentUnitName, currentQtagName);
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatNotesHtml(text) {
    const escaped = escapeHtml(text || "").trim();
    if (!escaped) {
        return '<div class="admin-other-notes-body">None.</div>';
    }
    return `<div class="admin-other-notes-body">${escaped.replace(/\n/g, "<br>")}</div>`;
}

function formatRubricScoreCell(question, rubric) {
    if (rubric?.scored === false) {
        return "feedback only";
    }
    if (question?.partial_credit === true) {
        const adjustment = Number(rubric?.point_adjustment ?? 0);
        const prefix = adjustment > 0 ? "+" : "";
        return `${prefix}${adjustment}`;
    }

    const conditionType = rubric?.condition_type || "positive";
    const action = rubric?.action || "fail";
    return `${conditionType} -> ${action}`;
}

function buildAdminRubricsHtml(question) {
    const rubrics = question?.rubrics || {};
    const rubricEntries = Object.entries(rubrics);
    if (rubricEntries.length === 0) {
        return "";
    }

    const rows = rubricEntries.map(([rubricId, rubric]) => {
        const label = rubric?.display_text || rubric?.condition || rubricId;
        const part = rubric?.part || "all";
        const condition = rubric?.condition || "";
        const notes = rubric?.notes || "";
        const scoreCell = formatRubricScoreCell(question, rubric);
        const notesPrefix = notes ? `<strong>Notes:</strong> ${escapeHtml(notes)}` : "";
        const detailsHtml = [
            `<strong>${escapeHtml(label)}</strong>`,
            `<span>${escapeHtml(rubricId)}, ${escapeHtml(scoreCell)}</span>`,
        ].join("<br>");
        const conditionNotesHtml = [
            `<div>${escapeHtml(condition)}</div>`,
            notesPrefix ? `<div class="admin-rubric-notes">${notesPrefix}</div>` : "",
        ].join("");

        return `
            <tr>
                <td>${escapeHtml(part)}</td>
                <td>${detailsHtml}</td>
                <td>${conditionNotesHtml}</td>
            </tr>
        `;
    }).join("");

    return `
        <div class="admin-rubrics-block">
            <table>
                <tbody>${rows}</tbody>
            </table>
        </div>
    `;
}

function buildAdminOtherNotesHtml(question) {
    const notesHtml = formatNotesHtml(question?.grading_notes || "");
    const extraLines = [];

    if (question?.partial_credit === true && question?.rubric_total) {
        extraLines.push(`<div><strong>rubric_total:</strong> ${escapeHtml(question.rubric_total)}</div>`);
    }

    const groups = Array.isArray(question?.rubric_groups) ? question.rubric_groups : [];
    if (groups.length > 0) {
        const groupsText = groups
            .map(group => `${group.type || "group"}: ${(group.ids || []).join(", ")}`)
            .join("; ");
        extraLines.push(`<div><strong>Rubric groups:</strong> ${escapeHtml(groupsText)}</div>`);
    }

    return `
        <div class="admin-other-notes-block">
            <div class="admin-other-notes-label"><strong>Other grading notes:</strong></div>
            ${notesHtml}
            ${extraLines.join("")}
        </div>
    `;
}

function buildAdminGradingNotesHtml(question) {
    const rubricsHtml = buildAdminRubricsHtml(question);
    const otherNotesHtml = buildAdminOtherNotesHtml(question);
    return `${rubricsHtml}${otherNotesHtml}`;
}

// Admin View: Display selected question with reference solution and grading notes
function displayAdminQuestion(unit, qtag) {
    Promise.all([
        fetch(courseUrl(`/unit/${unit}`)).then(r => r.json()),
        fetch(courseUrl(`/unit/${unit}/${qtag}/solution`)).then(r => r.json()),
    ]).then(([unitData, solnData]) => {
        const q = unitData.items[qtag];
        if (!q) return;

        const fullQ = { ...q, ...solnData };

        updateAdminPartialCreditIndicator(q);

        const gradingNotesHtml = buildAdminGradingNotesHtml(fullQ);

        document.getElementById("admin-question-text").innerHTML = q.question_text || "";
        document.getElementById("admin-solution-text").innerHTML = fullQ.solution || "";
        document.getElementById("admin-grading-notes").innerHTML = gradingNotesHtml;

        // Mirror into mobile panels if on mobile
        if (isMobile()) {
            const mq = document.getElementById("admin-mobile-question-text");
            const ms = document.getElementById("admin-mobile-solution-text");
            const mn = document.getElementById("admin-mobile-grading-notes");
            if (mq) mq.innerHTML = q.question_text || "";
            if (ms) ms.innerHTML = fullQ.solution || "";
            if (mn) mn.innerHTML = gradingNotesHtml;
        }

        typesetMath();
    });
}

function setupAdminSplitters() {
    // Horizontal divider (question/solution splitter)
    const hdivider = document.querySelector("#admin-view .divider");
    const topPanel = document.getElementById("admin-question-panel");
    const bottomPanel = document.getElementById("admin-solution-panel");

    if (hdivider && topPanel && bottomPanel) {
        let dragging = false;

        hdivider.addEventListener("mousedown", () => {
            dragging = true;
            document.body.style.userSelect = "none";
        });

        document.addEventListener("mouseup", () => {
            dragging = false;
            document.body.style.userSelect = "";
        });

        document.addEventListener("mousemove", (e) => {
            if (!dragging) return;

            const containerHeight = hdivider.parentElement.offsetHeight;
            const newTopHeight = e.clientY - hdivider.parentElement.offsetTop;

            if (newTopHeight < 100 || newTopHeight > containerHeight - 100) return;

            topPanel.style.flex = `0 0 ${newTopHeight}px`;
            bottomPanel.style.flex = `1`;
        });
    }

    // Vertical divider (left/right column splitter)
    initVerticalDivider("admin-vertical-divider");
}

//
// ---------------------------
//  UNIT LOADING
// ---------------------------
document.addEventListener("DOMContentLoaded", () => {
    loadSessionState();
    loadView("grade").then(() => {
        loadUnits();
    });
});

// ---------------------------
//  QUESTION ADDRESSES
// ---------------------------
// /c/<course>/q/<unit>/<question> opens one question (plans/html_materials.md,
// section 7).  The server resolves it and says in LLMGRADER_OPEN_QUESTION what
// it found.  Once a question has been opened by address or chosen in a menu,
// the address names the one on screen: a refresh keeps the student's place, and
// copying the address shares the question.  The course's own address is left
// alone until then, so a bookmark of the course stays one.
let openQuestion = window.LLMGRADER_OPEN_QUESTION || null;     // used once, by loadUnits

function showQuestionAddress() {
    const link = currentUnitLinks[currentQtagName];
    // Only the view that shows the question: an address that opens the grade
    // view should not be on screen in the admin or dashboard view.
    if (link && currentActiveView === "grade") {
        history.replaceState(null, "", link);
    }
}

// For a change the student did not make: correct an address that names a
// question, but do not turn the course's own address into one.
function refreshQuestionAddress() {
    if (window.location.pathname.startsWith(courseUrl("/q/"))) {
        showQuestionAddress();
    }
}

function showLinkNotice(message) {
    const notice = document.getElementById("link-notice");
    if (!notice) return;
    document.getElementById("link-notice-text").textContent = message;
    document.getElementById("link-notice-close").onclick = () => notice.classList.add("hidden");
    notice.classList.remove("hidden");
}

// Keeps the banner in step with the loaded course package. The server renders
// the same values into the page, so this only matters after an admin uploads a
// new package without reloading.
function updateBanner(course) {
    if (!course) return;

    const titleEl = document.getElementById("banner-title");
    if (titleEl && course.title) titleEl.textContent = course.title;

    const instructorsEl = document.getElementById("banner-instructors");
    if (instructorsEl) {
        const instructors = (course.instructors || "").trim();
        instructorsEl.textContent = instructors;
        instructorsEl.style.display = instructors ? "" : "none";
    }
}

async function loadUnits() {
    const resp = await fetch(courseUrl("/units"));
    const payload = await resp.json();
    const items = Array.isArray(payload) ? payload : (payload.items || []);

    maybeShowValidationAlert(payload.validation_alert);
    updateBanner(payload.course);

    const dropdown = document.getElementById("unit-select");
    dropdown.innerHTML = "";

    items.forEach(item => {
        const opt = document.createElement("option");
        if (item.type === "section") {
            opt.value = "";
            opt.textContent = `\u2014 ${item.name} \u2014`;
            opt.disabled = true;
            opt.style.fontWeight = "bold";
            opt.style.color = "#888";
        } else {
            opt.value = item.name;
            opt.textContent = item.name;
        }
        dropdown.appendChild(opt);
    });

    const unitNames = items.filter(i => i.type === "unit").map(i => i.name);

    if (unitNames.length > 0) {
        migrateLegacyStorage(sessionStorage, LEGACY_SELECTED_UNIT_KEY, selectedUnitKey());
        const savedUnit = sessionStorage.getItem(selectedUnitKey());
        const linked = openQuestion;
        openQuestion = null;
        if (linked?.error) {
            showLinkNotice(`${linked.error} Choose one from the menus.`);
            history.replaceState(null, "", courseUrl("/"));
        }
        if (linked?.unit && unitNames.includes(linked.unit)) {
            dropdown.value = linked.unit;
            sessionStorage.setItem(selectedUnitKey(), linked.unit);
            await loadUnit(linked.unit, linked.qtag);
        } else if (savedUnit && unitNames.includes(savedUnit)) {
            dropdown.value = savedUnit;
            await loadUnit(savedUnit);   // <-- IMPORTANT
        } else {
            dropdown.value = unitNames[0];
            await loadUnit(unitNames[0]);    // <-- IMPORTANT
        }

        // NOW the Grade View dropdowns exist and are populated
        const unitSelect = document.getElementById("unit-select");
        const questionSelect = document.getElementById("question-number");

        if (unitSelect && questionSelect) {
            currentUnitName = unitSelect.value;
            currentQtagName = questionSelect.value;
        }
    }

    const unitSelect = dropdown;
    dropdown.onchange = async () => {
        if (!dropdown.value) return; // ignore clicks on section separators
        sessionStorage.setItem(selectedUnitKey(), dropdown.value);
        currentUnitName = unitSelect.value;
        await loadUnit(dropdown.value);
        showQuestionAddress();
    };
}

async function loadUnit(unitName, selectedQtag = null) {
    const resp = await fetch(courseUrl(`/unit/${unitName}`));
    const data = await resp.json();

    currentUnitName = unitName;
    currentUnitQtags = data.qtags;
    currentUnitItems = data.items;
    currentUnitLinks = data.links || {};
    syncQuestionMetadataToSession(unitName, data.items);

    // Prune stale qtags from session state
    pruneSessionState(unitName, data.qtags);

    // Update the question dropdown.  This will be ignored if
    // we are in a view with no question dropdown (e.g., Dashboard)
    populateQuestionDropdown(currentUnitQtags, selectedQtag);

    if (currentActiveView === "dashboard") {
        loadDashboardUnit(unitName);
    }
    
}


//
// ---------------------------
//  RESTORE PART UI
// ---------------------------
function restorePartUI(qtag, partLabel) {
    // Get session data for the question
    const sessionData = getSessionData(currentUnitName, qtag);
    
    // Get part-specific data if available
    const partKey = partLabel === "all" ? "all" : partLabel;
    const partData = partKey ? getCachedPartResult(sessionData, partKey) : null;
    
    const feedbackBox = document.getElementById("feedback-box");
    
    // Restore from part-specific data if available
    if (partData) {
        if (partData.feedback) {
            renderMarkdownInto(feedbackBox, partData.feedback);
            appendTokenUsage(feedbackBox, partData.tokens_in, partData.tokens_out);
        } else {
            renderMarkdownInto(feedbackBox, "Not yet graded. No feedback yet.");
        }
        
        setGradeSummaryDisplay({
            result: partData.result || "",
            points: partData.points ?? null,
            maxPoints: partData.max_points ?? getQuestionMaxPoints(currentUnitItems[qtag], partLabel),
            requiredLabel: currentUnitItems[qtag]?.required === false ? "optional" : "required"
        });
    } else {
        // No part data available - show default state
        renderMarkdownInto(feedbackBox, "Not yet graded. No feedback yet.");
        setGradeSummaryDisplay({
            result: "",
            points: null,
            maxPoints: getQuestionMaxPoints(currentUnitItems[qtag], partLabel),
            requiredLabel: currentUnitItems[qtag]?.required === false ? "optional" : "required"
        });
    }
}

//
// ---------------------------
//  DISPLAY QUESTION
// ---------------------------
function displayQuestion(qtag) {
    const questionBox = document.getElementById("question-text");
    if (!questionBox) {
        // We are not a view with a question box — abort cleanly
        return;
    }

    showGradeThinking("");   // it was about the question shown before

    console.log("Displaying question:", qtag);
    const qdata = currentUnitItems[qtag];
    if (!qdata) {
        // Abort cleanly if qtag not found (e.g., due to stale session state)
        console.warn(`Question data not found for qtag: ${qtag}`);
        return;
    }

    // Update question text
    questionBox.innerHTML = qdata.question_text || "";
    showLabFiles(questionBox, qdata.submission, qdata.checks);
    
    // Trigger MathJax rendering if it actually loaded
    typesetMath();

    // Restore session state for this question
    const sessionData = getSessionData(currentUnitName, qtag);

    // Update student solution - prefer session state, then fall back to loaded file
    const solBox = document.getElementById("student-solution");
    solBox.value = answerText(sessionData, qdata) ||
                   currentStudentSolutions[qtag]?.solution || "";
    syncSolutionTextareaSizing(solBox);

    // Restore solution image thumbnails and wire the attach button
    initSolutionImageAttach();
    renderSolutionImagePreviews(currentUnitName, qtag);


    // ---------------------------
    // Update PART DROPDOWN
    // ---------------------------
    const partSelect = document.getElementById("part-select");
    partSelect.innerHTML = "";

    const parts = qdata.parts || [];

    // Always include "All"
    const optAll = document.createElement("option");
    optAll.value = "all";
    optAll.textContent = "All";
    partSelect.appendChild(optAll);

    parts.forEach(p => {
        const opt = document.createElement("option");
        opt.value = p.part_label;
        opt.textContent = p.part_label;
        partSelect.appendChild(opt);
    });

    const savedPart = sessionData.selected_part || "all";
    const validPartValues = new Set(["all", ...parts.map(p => p.part_label)]);
    partSelect.value = validPartValues.has(savedPart) ? savedPart : "all";

    // Add event listener for part selection changes
    partSelect.onchange = () => {
        updateSessionData(currentUnitName, qtag, {
            selected_part: partSelect.value
        });
        showGradeThinking("");
        restorePartUI(qtag, partSelect.value);
        FileSubmission.redraw();
    };

    // Restore grading UI from session state for the currently selected part
    restorePartUI(qtag, partSelect.value);
    FileSubmission.show(currentUnitName, qtag, qdata);  // after the part menu, which its list follows

    applyQuestionModel();
}


// A question answered with files: show the list under the question, and make
// the answer box a field for a link.  file-submission.js shows the other sources.
function showLabFiles(questionBox, submission, checks) {
    document.getElementById("solution-composer")?.classList.toggle("lab", Boolean(submission));
    const solBox = document.getElementById("student-solution");
    if (solBox) {
        solBox.dataset.typedPlaceholder ??= solBox.placeholder;
        solBox.placeholder = submission
            ? "https://github.com/<you>/<repository>/tree/main/<folder>"
            : solBox.dataset.typedPlaceholder;
    }
    if (!submission) return;

    // Which of the question's parts something is for, if it is not for all of them.
    const ofParts = parts => parts?.length ? ` (part${parts.length > 1 ? "s" : ""} ${parts.join(", ")})` : "";
    const box = document.createElement("div");
    box.className = "lab-files";
    const intro = document.createElement("p");
    const linkOnly = submission.sources.join() === "github";
    intro.textContent = linkOnly
        ? "Submit a link to a folder in your public GitHub repository. "
          + "The portal reads these files from it, so push them first:"
        : "Submit one folder with these files:";
    const list = document.createElement("ul");
    submission.files.forEach(f => {
        const item = document.createElement("li");
        [f.path, f.alt].filter(Boolean).forEach((path, i) => {
            if (i > 0) item.append(" or ");
            const code = document.createElement("code");
            code.textContent = path;
            item.append(code);
        });
        item.append(`: ${f.description}${ofParts(f.parts)}`);
        list.append(item);
    });
    const help = document.createElement("a");
    help.href = `https://sdrangan.github.io/llmgrader/docs/student/${linkOnly ? "lab" : "files"}.html`;
    help.target = "_blank";
    help.rel = "noopener";
    help.textContent = linkOnly ? "How to do a lab" : "How to submit files";
    box.append(intro, list);
    if (checks) {
        const about = document.createElement("p");
        about.textContent = "This question has checks that run on your computer. The portal reads what they found from "
            + `results_final/${checks.part}.json, so run check and copy_results before you ${linkOnly ? "push" : "submit"}. They look at:`;
        const items = document.createElement("ul");
        checks.items.forEach(c => {
            const item = document.createElement("li");
            item.textContent = c.description + ofParts(c.part ? [c.part] : []);
            items.append(item);
        });
        box.append(about, items);
    }
    box.append(help);
    questionBox.append(box);
}


// Select the model the current question starts with. It deliberately does not
// lock the dropdown: a student using their own API key is entitled to pick a
// stronger model for this question.
function applyQuestionModel() {
    // The catalog may still be in flight when the first question renders, and
    // the question may change before it arrives, so read the question then.
    loadModelCatalog().then(() => {
        setModelSelection(modelForQuestion(
            currentQuestionData(), preferredProvider(), sessionStorage.getItem("selectedModel")
        ));
    });
}


//
// ---------------------------
//  QUESTION DROPDOWN
// ---------------------------
function populateQuestionDropdown(qtags, selectedQtag = null) {
    const dropdown = document.getElementById("question-number");
    if (!dropdown) {
        // We are in a view with no question dropdown — abort cleanly
        return;
    }

    dropdown.innerHTML = "";

    qtags.forEach(qtag => {
        const opt = document.createElement("option");
        opt.value = qtag;
        // Required questions carry a "* " prefix so the required set is
        // visible without clicking through every question.  The marker has to
        // live in the text: macOS hands the popup to the OS and the mobile
        // pickers are fully native, so per-option CSS is ignored on both.
        // The value stays the bare qtag -- it is the identity key for session
        // state, results.json and the Gradescope submission.
        const required = currentUnitItems[qtag]?.required !== false;
        opt.textContent = required ? `* ${qtag}` : qtag;
        dropdown.appendChild(opt);
    });

    if (qtags.length > 0) {
        let qtagToUse = qtags[0];

        if (selectedQtag && qtags.includes(selectedQtag)) {
            qtagToUse = selectedQtag;
        }

        dropdown.value = qtagToUse;
        displayQuestion(qtagToUse);
        currentQtagName = qtagToUse;   // keep global in sync
    }

    dropdown.onchange = () => {
        displayQuestion(dropdown.value);
        currentQtagName = dropdown.value;
        showQuestionAddress();
    };

    // sessionState save/restore wiring restored after UI refactor
    // Add event listener to save student solution on input
    // This code only runs if the student-solution textarea exists
    const solBox = document.getElementById("student-solution");
    if (solBox) {
        solBox.addEventListener("input", () => {
            const qtag = dropdown.value;
            if (currentUnitName && qtag) {
                // Save student solution at qtag level (not per-part)
                updateSessionData(currentUnitName, qtag, {
                    student_solution: solBox.value
                }, null);
            }
            syncSolutionTextareaSizing(solBox);
        });
    }
}


//
// ---------------------------
//  SOLUTION IMAGE ATTACHMENTS
// ---------------------------
const MAX_SOLUTION_IMAGES = 5;
const MAX_IMAGE_DIMENSION = 800; // px — longest side before encoding

/**
 * Resize an image File to at most MAX_IMAGE_DIMENSION on its longest side,
 * then return a base64 data URI via a Promise.
 */
function resizeAndEncodeImage(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (evt) => {
            const img = new Image();
            img.onload = () => {
                let { width, height } = img;
                if (width > MAX_IMAGE_DIMENSION || height > MAX_IMAGE_DIMENSION) {
                    if (width >= height) {
                        height = Math.round((height / width) * MAX_IMAGE_DIMENSION);
                        width = MAX_IMAGE_DIMENSION;
                    } else {
                        width = Math.round((width / height) * MAX_IMAGE_DIMENSION);
                        height = MAX_IMAGE_DIMENSION;
                    }
                }
                const canvas = document.createElement("canvas");
                canvas.width = width;
                canvas.height = height;
                canvas.getContext("2d").drawImage(img, 0, 0, width, height);
                resolve(canvas.toDataURL("image/jpeg", 0.85));
            };
            img.onerror = reject;
            img.src = evt.target.result;
        };
        reader.onerror = reject;
        reader.readAsDataURL(file);
    });
}

async function addSolutionImagesFromFiles(files, unitName, qtag) {
    if (!unitName || !qtag) return 0;
    if (currentUnitItems[qtag]?.submission) return 0;   // a lab's images are in its folder

    const imageFiles = Array.from(files || []).filter(file =>
        file && typeof file.type === "string" && file.type.startsWith("image/")
    );
    if (imageFiles.length === 0) return 0;

    let addedCount = 0;

    for (const file of imageFiles) {
        if (getSessionData(unitName, qtag).solution_images.length >= MAX_SOLUTION_IMAGES) {
            alert(`You can attach at most ${MAX_SOLUTION_IMAGES} images per question.`);
            break;
        }
        try {
            const dataUri = await resizeAndEncodeImage(file);
            getSessionData(unitName, qtag).solution_images.push(dataUri);
            saveSessionState();
            addedCount += 1;
        } catch (err) {
            console.error("Failed to encode image:", err);
        }
    }

    if (addedCount > 0) {
        renderSolutionImagePreviews(unitName, qtag);
    }

    return addedCount;
}

/**
 * Render thumbnail previews for the current qtag's solution images.
 */
function renderSolutionImagePreviews(unitName, qtag) {
    const container = document.getElementById("solution-image-previews");
    if (!container) return;
    container.innerHTML = "";

    const sessionData = getSessionData(unitName, qtag);
    const images = sessionData.solution_images || [];

    images.forEach((dataUri, index) => {
        const wrapper = document.createElement("div");
        wrapper.className = "solution-thumb-wrapper";

        const img = document.createElement("img");
        img.src = dataUri;
        img.alt = `Attached image ${index + 1}`;
        wrapper.appendChild(img);

        const removeBtn = document.createElement("button");
        removeBtn.className = "solution-thumb-remove";
        removeBtn.textContent = "×";
        removeBtn.title = "Remove image";
        removeBtn.addEventListener("click", () => {
            const images = getSessionData(unitName, qtag).solution_images;
            const position = images.indexOf(dataUri);
            if (position !== -1) images.splice(position, 1);
            saveSessionState();
            renderSolutionImagePreviews(unitName, qtag);
        });
        wrapper.appendChild(removeBtn);

        container.appendChild(wrapper);
    });
}

/**
 * Wire up the attach button and file input for solution images.
 * Called once per grade-view load (guarded against double-binding).
 */
function initSolutionImageAttach() {
    const attachBtn = document.getElementById("solution-attach-btn");
    const fileInput = document.getElementById("solution-image-input");
    const solutionBox = document.getElementById("student-solution");
    if (!attachBtn || !fileInput) return;
    if (attachBtn._attachBound) return;
    attachBtn._attachBound = true;

    attachBtn.addEventListener("click", () => {
        fileInput.value = "";   // allow re-selecting the same file
        fileInput.click();
    });

    fileInput.addEventListener("change", async () => {
        const dropdown = document.getElementById("question-number");
        if (!dropdown || !currentUnitName) return;
        const qtag = dropdown.value;
        await addSolutionImagesFromFiles(fileInput.files, currentUnitName, qtag);
    });

    if (solutionBox && !solutionBox._imagePasteBound) {
        solutionBox._imagePasteBound = true;
        solutionBox.addEventListener("paste", async (event) => {
            const clipboardItems = Array.from(event.clipboardData?.items || []);
            const imageFiles = clipboardItems
                .filter(item => item.kind === "file" && item.type.startsWith("image/"))
                .map(item => item.getAsFile())
                .filter(Boolean);

            if (imageFiles.length === 0) {
                return;
            }

            const dropdown = document.getElementById("question-number");
            if (!dropdown || !currentUnitName) {
                return;
            }

            event.preventDefault();
            await addSolutionImagesFromFiles(imageFiles, currentUnitName, dropdown.value);
        });
    }
}


//
// ---------------------------
//  GRADE CURRENT QUESTION
// ---------------------------
// What a running job is doing, in words.  The server sends only a stage and
// a rubric item's number.
function gradeStageLabel(progress) {
    switch (progress?.stage) {
        case "files": return "Reading your files";
        case "reading": return `Reading your repository, ${progress.files} file${progress.files === 1 ? "" : "s"} so far`;
        case "explanation": return "Writing the explanation";
        case "feedback": return "Writing the feedback";
        case "rubric": return `Checking rubric item ${progress.item} of ${progress.items}`;
        default: return "Thinking";
    }
}

// The model's thinking, which the server sends only to an admin, or for a
// question with <show_thinking>.  As text, never as HTML, and never saved with
// the session.  While the job is live it is open in place of the last feedback;
// after that it is a closed section above the new one.
function showGradeThinking(text, live = false) {
    const panel = document.getElementById("grade-thinking");
    const box = document.getElementById("grade-thinking-text");
    if (!panel || !box) return;
    setGradeThinkingLive(live && Boolean(text));
    panel.hidden = !text;
    if (box.textContent === (text || "")) return;
    const following = box.scrollTop + box.clientHeight >= box.scrollHeight - 5;
    box.textContent = text || "";
    if (following) box.scrollTop = box.scrollHeight;
}

function setGradeThinkingLive(live) {
    const panel = document.getElementById("grade-thinking");
    const label = document.getElementById("grade-thinking-label");
    if (!panel || !label) return;
    // Only on a change, so that one the reader opened or closed stays so.
    if (panel.classList.contains("live") !== live) {
        panel.classList.toggle("live", live);
        panel.open = live;
    }
    const forStudents = currentUnitItems?.[document.getElementById("question-number")?.value]?.show_thinking;
    label.textContent = (live ? "Claude's thinking" : "Show thinking")
        + (forStudents ? "" : " (only admins see this)");
}

async function gradeCurrentQuestion(allowMissing = false) {
    const dropdown = document.getElementById("question-number");
    const qtag = dropdown.value;

    const studentSolution = document.getElementById("student-solution").value;
    const partSelect = document.getElementById("part-select");
    const selectedPart = partSelect.value;

    const timeout = Number(document.getElementById("timeout-input").value);
    const model = document.getElementById("model-select").value;
    const provider = MODEL_PROVIDER[model];


    // Each provider gets its own key and never another's.
    if (!LLM_PROVIDERS[provider]) {
        alert(`No API key is configured for the "${provider || "unknown"}" provider. Please choose a different model.`);
        return;
    }
    const apiKey = getApiKey(provider);

    let gradeAnyway = false;
    const gradeBtn = document.getElementById("grade-button");
    const liveStatus = document.getElementById("grade-live-status");
    gradeBtn.disabled = true;
    gradeBtn.textContent = "Grading...";
    if (liveStatus) {
        liveStatus.textContent = "Starting grading job...";
    }
    showGradeThinking("");
    const gradedUnit = currentUnitName;

    try {
        const sessionData = getSessionData(currentUnitName, qtag);
        const solutionImages = sessionData.solution_images || [];
        const question = currentUnitItems[qtag];
        const files = question?.submission
            ? await FileSubmission.collect(gradedUnit, qtag, question, selectedPart, studentSolution) : null;
        const fields = {
            unit: gradedUnit,
            qtag: qtag,
            student_solution: studentSolution,
            part_label: selectedPart,
            model: model,
            api_key : apiKey,
            provider: provider,
            timeout: timeout,
            // An answer in files has no images beside it, though some may be saved from before.
            solution_images: files ? [] : solutionImages,
            allow_missing: allowMissing
        };
        if (files) fields.source = files.source;
        const token = files ? files.github_token
            : question?.tools?.includes("repository") && GithubTokens.inAnswer(studentSolution);
        if (token) fields.github_token = token;
        let body = null;
        if (files?.paths) {
            // An upload: the fields and the paths as JSON, then the files in the same order.
            body = new FormData();
            body.append("payload", JSON.stringify({ ...fields, student_solution: "", paths: files.paths }));
            files.blobs.forEach(blob => body.append("file", blob, "file"));
            if (liveStatus) liveStatus.textContent = "Sending your files...";
        }
        const startResp = await fetch(courseUrl("/grade/jobs"), body
            ? { method: "POST", body }
            : { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(fields) });

        const startData = await startResp.json();
        if (startResp.status === 409 && liveStatus) {
            liveStatus.textContent = "Grading is already in progress. Waiting for the active job...";
        } else if (!startResp.ok) {
            throw new Error(startData.error || "Failed to start grading job.");
        }

        const jobId = startData.job_id;
        if (!jobId) {
            throw new Error("Grading job start response did not include a job id.");
        }

        if (
            startResp.status === 409
            && (startData.unit !== currentUnitName || startData.qtag !== qtag || startData.part_label !== selectedPart)
        ) {
            if (liveStatus) {
                // A 409 is now always this student's own job (the server keys
                // the check by session), so name it as theirs rather than
                // leaving them wondering who else is grading.
                liveStatus.textContent = "Your grading job for a different question is still running. Please wait for it to finish.";
            }
            return;
        }

        const startedAt = Date.now();
        while (true) {
            const statusResp = await fetch(courseUrl(`/grade/jobs/${encodeURIComponent(jobId)}`));
            const statusData = await statusResp.json();

            if (!statusResp.ok) {
                throw new Error(statusData.error || "Failed to read grading job status.");
            }

            if (currentUnitName === gradedUnit && document.getElementById("question-number")?.value === qtag
                    && document.getElementById("part-select")?.value === selectedPart) {
                showGradeThinking(statusData.thinking, ["queued", "running"].includes(statusData.status));
            }

            const elapsedSeconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
            if (elapsedSeconds > GRADE_MAX_POLL_DURATION_SECONDS) {
                throw new Error("Grading is taking too long to complete. Please retry.");
            }
            if (statusData.status === "queued") {
                if (liveStatus) {
                    liveStatus.textContent = `Queued... ${elapsedSeconds}s elapsed.`;
                }
                await new Promise(resolve => setTimeout(resolve, GRADE_POLL_INTERVAL_MS));
                continue;
            }

            if (statusData.status === "running") {
                if (liveStatus) {
                    liveStatus.textContent = `${gradeStageLabel(statusData.progress)}... ${elapsedSeconds}s elapsed.`;
                }
                await new Promise(resolve => setTimeout(resolve, GRADE_POLL_INTERVAL_MS));
                continue;
            }

            if (statusData.status === "timed_out") {
                throw new Error(statusData.error || "Grading timed out.");
            }

            // A lab with files missing: nothing was graded, or paid for, yet.
            if (statusData.status === "incomplete") {
                const problems = (statusData.file_problems || []).map(p => `- ${p}`).join("\n");
                gradeAnyway = confirm(
                    `Not graded yet. These files are not ready:\n\n${problems}\n\n`
                    + (FileSubmission.isUpload(files?.source)
                        ? "Choose Cancel to fix them and choose them again, or OK to grade without them."
                        : "Choose Cancel to fix and push them, or OK to grade without them."));
                if (liveStatus) liveStatus.textContent = "Not graded: some files are not ready.";
                break;
            }

            if (statusData.status === "error") {
                throw new Error(statusData.error || "Grading failed.");
            }

            if (statusData.status !== "done") {
                throw new Error(`Unexpected grading job state: ${statusData.status}`);
            }

            // If the backend signals that the user needs an API key, launch the wizard
            if (statusData.full_explanation === "__START_API_KEY_WALKTHROUGH__") {
                if (typeof openApiKeyWizard === "function") openApiKeyWizard(statusData.feedback || "", provider);
                if (liveStatus) {
                    liveStatus.textContent = "";
                }
                return;
            }

            setGradeSummaryDisplay({
                result: statusData.result || "",
                points: statusData.points ?? null,
                maxPoints: statusData.max_points ?? getQuestionMaxPoints(currentUnitItems[qtag], selectedPart),
                requiredLabel: currentUnitItems[qtag]?.required === false ? "optional" : "required"
            });
            const feedbackBox = document.getElementById("feedback-box");
            renderMarkdownInto(feedbackBox, statusData.feedback);
            appendTokenUsage(feedbackBox, statusData.tokens_in, statusData.tokens_out);

            // Save student solution at qtag level
            updateSessionData(currentUnitName, qtag, {
                student_solution: statusData.submitted || studentSolution,
                ...(statusData.submitted ? { github_link: studentSolution } : {}),
                selected_part: selectedPart,
                required: currentUnitItems[qtag]?.required !== false,
                partial_credit: currentUnitItems[qtag]?.partial_credit === true
            });

            // Not waited for: the grade does not depend on it.
            if (question?.submission) GradedFiles.keep(gradedUnit, qtag, statusData.submitted, files);

            // Save grading results per part
            const partToSave = selectedPart === "all" ? "all" : selectedPart;
            updateSessionData(currentUnitName, qtag, {
                result: statusData.result || "",
                points: statusData.points ?? null,
                max_points: statusData.max_points ?? null,
                point_parts: statusData.point_parts ?? null,
                max_point_parts: statusData.max_point_parts ?? null,
                result_parts: statusData.result_parts ?? null,
                feedback: statusData.feedback || "",
                full_explanation: statusData.full_explanation || "",
                tokens_in: statusData.tokens_in ?? null,
                tokens_out: statusData.tokens_out ?? null,
                // Shows the portal, when a submission is made, that it gave this grade.
                signed: statusData.signed ?? null
            }, partToSave);

            if (liveStatus) {
                liveStatus.textContent = `Done in ${elapsedSeconds}s.`;
                setTimeout(() => {
                    if (liveStatus.textContent.startsWith("Done in")) {
                        liveStatus.textContent = "";
                    }
                }, 4000);
            }
            return;
        }
    } catch (err) {
        console.error("Grade request failed:", err);
        alert(err.message || "Grading failed.");
        if (liveStatus) {
            liveStatus.textContent = err.message || "Grading failed.";
        }
    } finally {
        setGradeThinkingLive(false);   // however it ended, the feedback is shown again
        gradeBtn.disabled = false;
        gradeBtn.textContent = "Grade";
    }
    if (gradeAnyway) await gradeCurrentQuestion(true);
}


//
// ---------------------------
//  UNIT RELOADING
// ---------------------------
async function reloadUnitData() {
    console.log("Reloading all units...");

    const res = await fetch(courseUrl("/reload"), { method: "POST" });
    const data = await res.json();

    if (data.status === "ok") {
        console.log("Units reloaded.");
        const qtag = currentQtagName;

        await loadUnits();

        const unitName = document.getElementById("unit-select").value;
        if (unitName) {
            await loadUnit(unitName, qtag);
            refreshQuestionAddress();
        }
    }
}


//
// ---------------------------
//  AFTER A PACKAGE LOAD
// ---------------------------
// Redraws the view on screen from the package an admin just loaded.  Load
// Course Package is in the Admin view, which has its own unit and question
// menus: loadUnits() fills the Grade view's, and fails where they are absent.
// Typed answers are in the session state and are not touched.
async function refreshAfterPackageLoad() {
    if (currentActiveView === "grade") {
        const qtag = currentQtagName;
        const unit = currentUnitName;
        await loadUnits();
        if (unit === currentUnitName) await loadUnit(unit, qtag);
        return true;
    }

    const payload = await fetch(courseUrl("/units")).then(r => r.json());
    const items = Array.isArray(payload) ? payload : (payload.items || []);
    maybeShowValidationAlert(payload.validation_alert);
    updateBanner(payload.course);
    const unitNames = items.filter(i => i.type === "unit").map(i => i.name);
    if (unitNames.length > 0 && !unitNames.includes(currentUnitName)) {
        currentUnitName = unitNames[0];       // the one on screen is gone
    }
    if (currentActiveView !== "analytics") await loadView(currentActiveView);
    return true;
}


//
// ---------------------------
//  SAVE/LOAD RESULTS
// ---------------------------
function saveResultsForUnit() {
    if (!currentUnitName) {
        alert("No unit selected.");
        return;
    }

    // Get session state for current unit
    const unitData = sessionState[currentUnitName] || {};
    const jsonString = JSON.stringify(unitData, null, 2);

    // Create blob and download
    const blob = new Blob([jsonString], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${currentUnitName}_results.json`;
    a.click();
    URL.revokeObjectURL(url);

    console.log(`Saved results for unit: ${currentUnitName}`);
}

// Set up load results file handler
document.addEventListener("DOMContentLoaded", () => {
    const fileInput = document.getElementById("load-results-file");
    if (fileInput) {
        fileInput.addEventListener("change", async (event) => {
            const file = event.target.files[0];
            if (!file) return;

            if (!currentUnitName) {
                alert("No unit selected.");
                return;
            }

            try {
                const text = await file.text();
                const data = JSON.parse(text);

                // Assign loaded data to current unit
                refreshSessionState();
                sessionState[currentUnitName] = data;
                saveSessionState();

                console.log(`Loaded results for unit: ${currentUnitName}`);

                // Refresh UI with current question
                const dropdown = document.getElementById("question-number");
                const currentQtag = dropdown.value;
                if (currentQtag) {
                    displayQuestion(currentQtag);
                }

                alert("Results loaded successfully.");
            } catch (e) {
                console.error("Failed to load results:", e);
                alert("Failed to load results. Please check the file format.");
            }

            // Reset file input
            event.target.value = "";
        });
    }
});

function updateEditMenuState() {
    const active = document.activeElement;

    const isEditable =
        active &&
        (active.tagName === "INPUT" ||
         active.tagName === "TEXTAREA" ||
         active.isContentEditable);

    document.getElementById("menu-cut").disabled = !isEditable;
    document.getElementById("menu-copy").disabled = !isEditable;
    document.getElementById("menu-delete").disabled = !isEditable;

    // Paste is always enabled — browser will handle permission
    document.getElementById("menu-paste").disabled = false;
}

document.addEventListener("DOMContentLoaded", () => {

    document.getElementById("about-button").addEventListener("click", () => {
        document.getElementById("about-modal").classList.remove("hidden");
    });

    document.getElementById("about-close").addEventListener("click", () => {
        document.getElementById("about-modal").classList.add("hidden");
    });

});

