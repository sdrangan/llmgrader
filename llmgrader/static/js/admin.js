// ── Model allowlist ──────────────────────────────────────────────────────────

// ── API Key Setup Wizard ──────────────────────────────────────────────────

const KEY_IS_PRIVATE = `Your key is stored only in your browser. It is sent
            with each grading request and is not saved on the LLM Grader server.`;

// How to get a key, per provider (ModelSpec.provider).
const WIZARD_KEY_STEPS = {
    openai: {
        name: "OpenAI",
        article: "an",
        steps: `
                <li>Visit <a href="https://platform.openai.com/api-keys" target="_blank">
                    https://platform.openai.com/api-keys</a>.</li>
                <li>Log in, or create a free OpenAI account.</li>
                <li>Click <strong>Create new secret key</strong>, give it a name,
                    and click <strong>Create secret key</strong>.</li>
                <li>Copy the key &mdash; it starts with <code>sk-</code>.
                    <em>You won’t be able to see it again after closing the dialog.</em></li>`,
        note: ""
    },
    anthropic: {
        name: "Claude",
        article: "a",
        steps: `
                <li>Visit the Claude Console,
                    <a href="https://platform.claude.com/" target="_blank">https://platform.claude.com/</a>.</li>
                <li>Log in, or create an account.</li>
                <li>Open <strong>API keys</strong>, create a key and give it a name.</li>
                <li>Copy the key &mdash; it starts with <code>sk-ant-</code>.
                    <em>You won’t be able to see it again after closing the dialog.</em></li>`,
        note: `<p>Grading is paid for with API credits in the Console, not by a
            claude.ai subscription. Some paid plans include a monthly amount of
            API credits.</p>`
    }
};

function wizardSteps(provider) {
    const { name, article, steps, note } = WIZARD_KEY_STEPS[provider] || WIZARD_KEY_STEPS.openai;
    return [
        {
            title: "Why do I need an API key?",
            body: `
            <p>LLM Grader uses AI models to grade your submissions, and you have chosen
            one from ${name}. A limited number of tokens may be available for free for
            community usage on certain models.</p>
            <p>To use the grading service when these tokens are exceeded, or on
            models not covered by the community service, you need a personal
            <strong>${name} API key</strong>. ${KEY_IS_PRIVATE}</p>
            <p>Click <strong>Next</strong> to learn how to get one.</p>
        `
        },
        {
            title: `Create ${article} ${name} API key`,
            body: `
            <ol>${steps}
            </ol>
            ${note}
            <p>Once you have copied the key, click <strong>Next</strong>.</p>
        `
        },
        {
            title: "Enter your key in LLM Grader",
            body: `
            <ol>
                <li>Open <strong>File &rarr; Preferences</strong> in LLM Grader.</li>
                <li>Paste your key into the <strong>${name} API Key</strong> field.</li>
                <li>Click <strong>Save</strong>.</li>
            </ol>
            <p>${KEY_IS_PRIVATE}</p>
        `
        },
        {
            title: "You\u2019re all set!",
            body: `
            <p>Once you have saved your API key, click <strong>Grade</strong> again
            to grade your submission.</p>
            <p>If you ever need to update your key, open
            <strong>File &rarr; Preferences</strong>.</p>
        `
        }
    ];
}

let _wizardSteps = wizardSteps("openai");
let _wizardStep = 0;
let _wizardReason = null;

function openApiKeyWizard(reason, provider) {
    _wizardSteps = wizardSteps(provider);
    _wizardStep = 0;
    _wizardReason = (reason && reason.trim()) ? reason.trim() : null;
    _renderWizardStep();
    document.getElementById("api-key-wizard-modal").style.display = "flex";
}

function _renderWizardStep() {
    const step = _wizardSteps[_wizardStep];
    document.getElementById("wizard-title").textContent = step.title;

    let bodyHtml = step.body;
    if (_wizardStep === 0 && _wizardReason) {
        bodyHtml = `<p>${_wizardReason}</p>\n` + bodyHtml;
    }
    document.getElementById("wizard-body").innerHTML = bodyHtml;

    const indicator = document.getElementById("wizard-step-indicator");
    if (indicator) indicator.textContent = `Step ${_wizardStep + 1} of ${_wizardSteps.length}`;

    const backBtn = document.getElementById("wizard-back-btn");
    const nextBtn = document.getElementById("wizard-next-btn");
    backBtn.disabled = _wizardStep === 0;
    nextBtn.textContent = _wizardStep === _wizardSteps.length - 1 ? "Finish" : "Next";
}

function _closeWizard() {
    document.getElementById("api-key-wizard-modal").style.display = "none";
}

function initializeApiKeyWizard() {
    const modal = document.getElementById("api-key-wizard-modal");
    if (!modal || modal.dataset.initialized === "true") return;

    document.getElementById("wizard-back-btn").addEventListener("click", () => {
        if (_wizardStep > 0) { _wizardStep--; _renderWizardStep(); }
    });

    document.getElementById("wizard-next-btn").addEventListener("click", () => {
        if (_wizardStep < _wizardSteps.length - 1) {
            _wizardStep++;
            _renderWizardStep();
        } else {
            _closeWizard();
        }
    });

    document.getElementById("wizard-cancel-btn").addEventListener("click", _closeWizard);

    modal.addEventListener("click", (e) => {
        if (e.target === modal) _closeWizard();
    });

    modal.dataset.initialized = "true";
}

window.openApiKeyWizard = openApiKeyWizard;
window.initializeApiKeyWizard = initializeApiKeyWizard;

// ──────────────────────────────────────────────────────────

let adminAllowedModels = [];

function adminKeyInput(provider) {
    return document.getElementById(`admin-${provider}-token`);
}

async function renderAdminModelList(allowedModels) {
    const container = document.getElementById("admin-model-list");
    if (!container) return;

    // app.js fetches the slate from /api/models.
    const catalog = window.loadModelCatalog ? await window.loadModelCatalog() : [];
    container.innerHTML = "";

    Object.entries(window.LLM_PROVIDERS).forEach(([provider, info]) => {
        const heading = document.createElement("div");
        heading.style.cssText = "margin-top:8px; font-weight:bold;";
        heading.textContent = info.label;

        // Allowing a model does nothing until its provider has a shared key.
        const note = document.createElement("span");
        note.id = `admin-${provider}-no-key`;
        note.style.cssText = "margin-left:8px; font-weight:normal; font-size:0.85em; color:#666;";
        const input = adminKeyInput(provider);
        const showNote = () => {
            note.textContent = input.value.trim() ? "" : "No shared key, so students need their own.";
        };
        input.oninput = showNote;
        showNote();
        heading.appendChild(note);
        container.appendChild(heading);

        catalog.filter(spec => spec.provider === provider).forEach(spec => {
            const row = document.createElement("div");
            row.className = "model-row";
            row.style.cssText = "display:flex; align-items:center; gap:8px; margin:4px 0;";

            const checkbox = document.createElement("input");
            checkbox.type = "checkbox";
            checkbox.id = `admin-allow-${spec.id}`;
            checkbox.className = "model-allowed-checkbox";
            checkbox.dataset.model = spec.id;
            checkbox.checked = allowedModels.includes(spec.id);

            const lbl = document.createElement("label");
            lbl.htmlFor = checkbox.id;
            lbl.textContent = spec.label;
            lbl.title = spec.id;
            lbl.style.cssText = "font-weight:normal; margin:0;";

            row.appendChild(checkbox);
            row.appendChild(lbl);
            container.appendChild(row);
        });
    });
}

// ── Admin Preferences Modal ───────────────────────────────────────────────────

async function saveAdminPreferences(closeModal) {
    const checkboxes = document.querySelectorAll("#admin-model-list .model-allowed-checkbox");
    const allowedModels = Array.from(checkboxes)
        .filter(cb => cb.checked)
        .map(cb => cb.dataset.model);

    const limitRaw  = document.getElementById("admin-token-limit")?.value;
    const period    = document.getElementById("admin-token-period")?.value || "unlimited";

    const prefs = {
        allowedModels: allowedModels,
        tokenLimit: {
            limit:  limitRaw !== undefined && limitRaw !== "" ? Number(limitRaw) : 0,
            period: period
        }
    };

    Object.entries(window.LLM_PROVIDERS).forEach(([provider, info]) => {
        prefs[info.adminPref] = adminKeyInput(provider).value.trim();
    });

    await fetch("/api/admin/preferences", {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify(prefs)
    });

    closeModal();
}

function renderAdminUsers(admins) {
    const list = document.getElementById("admin-user-list");
    if (!list) return;
    list.innerHTML = "";

    admins.forEach((admin) => {
        const item = document.createElement("li");
        const label = document.createElement("span");
        label.textContent = admin.name ? `${admin.name} (${admin.email})` : admin.email;
        item.appendChild(label);

        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.textContent = "Remove";
        removeBtn.className = "modal-btn";
        removeBtn.style.marginLeft = "8px";
        removeBtn.addEventListener("click", async () => {
            try {
                const resp = await fetch(`/api/admin/users/${encodeURIComponent(admin.email)}`, {
                    method: "DELETE"
                });
                const payload = await resp.json().catch(() => ({}));
                if (!resp.ok) {
                    alert(payload.error || "Failed to remove admin user");
                    return;
                }
                await loadAdminUsers();
            } catch (err) {
                alert("Failed to remove admin user");
            }
        });
        item.appendChild(removeBtn);
        list.appendChild(item);
    });
}

async function loadAdminUsers() {
    const resp = await fetch("/api/admin/users");
    const payload = await resp.json().catch(() => ({}));
    if (!resp.ok) {
        throw new Error(payload.error || "Failed to load admin users");
    }
    renderAdminUsers(Array.isArray(payload.admins) ? payload.admins : []);
}

function initializeAdminPreferencesModal() {
    const adminPreferencesMenuItem = document.getElementById("admin-preferences-menu-item");
    const adminPreferencesModal = document.getElementById("admin-preferences-modal");
    const adminPreferencesCancelBtn = document.getElementById("admin-preferences-cancel-btn");
    const adminPreferencesSaveBtn = document.getElementById("admin-preferences-save-btn");
    const adminUserEmailInput = document.getElementById("admin-user-email-input");
    const adminUserAddBtn = document.getElementById("admin-user-add-btn");

    if (!adminPreferencesMenuItem || !adminPreferencesModal) {
        return;
    }

    if (adminPreferencesModal.dataset.initialized === "true") {
        return;
    }

    const closeAdminPreferencesModal = () => {
        adminPreferencesModal.style.display = "none";
    };

    adminPreferencesMenuItem.addEventListener("click", async () => {
        try {
            const resp = await fetch("/api/admin/preferences");
            const prefs = await resp.json();

            Object.entries(window.LLM_PROVIDERS).forEach(([provider, info]) => {
                adminKeyInput(provider).value = prefs[info.adminPref] ?? "";
            });

            const limitInput = document.getElementById("admin-token-limit");
            if (limitInput) limitInput.value = prefs.tokenLimit?.limit ?? 0;

            const periodSelect = document.getElementById("admin-token-period");
            if (periodSelect) {
                periodSelect.value = prefs.tokenLimit?.period ?? "unlimited";
                // A period the grader does not know sets no limit, so show that.
                if (!periodSelect.value) periodSelect.value = "unlimited";
            }

            adminAllowedModels = Array.isArray(prefs.allowedModels) ? prefs.allowedModels : [];
            await loadAdminUsers();
        } catch (e) {
            adminAllowedModels = [];
            renderAdminUsers([]);
        }

        await renderAdminModelList(adminAllowedModels);
        adminPreferencesModal.style.display = "flex";
    });

    if (adminUserAddBtn) {
        adminUserAddBtn.addEventListener("click", async () => {
            const email = (adminUserEmailInput?.value || "").trim();
            if (!email) return;
            try {
                const resp = await fetch("/api/admin/users", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email })
                });
                const payload = await resp.json().catch(() => ({}));
                if (!resp.ok) {
                    alert(payload.error || "Failed to add admin user");
                    return;
                }
                if (adminUserEmailInput) adminUserEmailInput.value = "";
                await loadAdminUsers();
            } catch (err) {
                alert("Failed to add admin user");
            }
        });
    }

    if (adminPreferencesCancelBtn) {
        adminPreferencesCancelBtn.addEventListener("click", () => {
            closeAdminPreferencesModal();
        });
    }

    adminPreferencesModal.addEventListener("click", (event) => {
        if (event.target === adminPreferencesModal) {
            closeAdminPreferencesModal();
        }
    });

    adminPreferencesModal.dataset.initialized = "true";

    if (adminPreferencesSaveBtn) {
        adminPreferencesSaveBtn.addEventListener("click", () => {
            saveAdminPreferences(closeAdminPreferencesModal);
        });
    }
}

window.initializeAdminPreferencesModal = initializeAdminPreferencesModal;
