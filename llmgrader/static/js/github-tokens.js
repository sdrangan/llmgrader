//
// ---------------------------
//  PRIVATE REPOSITORIES
// ---------------------------
// The student's GitHub tokens, one for each repository (plans/file_submissions.md).
//
// They stay in this browser.  One is sent only with a request to grade from that
// repository, or to test it, and the server keeps none.
const GithubTokens = (() => {
    const KEY = "github_tokens";        // [{repository: "owner/repo", token}]
    const POLL_MS = 700;
    const POLLS = 60;
    // Pages of GitHub's own that look like a repository, as in services/repository.py.
    const NOT_OWNERS = ["apps", "features", "marketplace", "orgs", "settings", "sponsors", "topics", "users"];

    function saved() {
        try {
            const list = JSON.parse(localStorage.getItem(KEY) || "[]");
            return Array.isArray(list) ? list.filter(e => e?.repository && e?.token) : [];
        } catch (e) {
            return [];
        }
    }

    // "owner/repo" from that, or from a link to it or to a folder in it.  Null for anything else.
    function repositoryOf(text) {
        const path = text.trim().replace(/^(?:https:\/\/)?(?:www\.)?github\.com\//i, "").split(/[?#]/)[0];
        const [owner, name, ...rest] = path.split("/").filter(Boolean);
        const repo = name?.replace(/\.git$/, "");
        if (!/^[\w.-]+$/.test(owner || "") || !/^[\w.-]+$/.test(repo || "")) return null;
        return rest.length && rest[0] !== "tree" ? null : `${owner}/${repo}`;
    }

    // The entry for one repository.  The whole name has to match, whatever its capitals:
    // ada/work must never be given the token of ada/work-solutions.
    function find(repository) {
        const wanted = repository.toLowerCase();
        return saved().find(e => e.repository.toLowerCase() === wanted) || null;
    }

    // The entry for the repository that an answer in words links to, as repository.find_link
    // on the server reads it.  Null if there is no entry, or if it is not clear which
    // repository is meant: then the server says what to write.
    function inAnswer(text) {
        const names = part => [...part.matchAll(/(?<![\w.@/-])(?:https?:\/\/)?(?:www\.)?github\.com\/([^\s<>()\[\]"'`|\\]+)/gi)]
            .map(m => m[1].split(/[?#]/)[0].replace(/[.,;:!*_~]+$/, "").split("/").slice(0, 2).join("/"))
            .map(repositoryOf).filter(n => n && !NOT_OWNERS.includes(n.split("/")[0].toLowerCase()));
        const chosen = [...text.matchAll(/^[\s>*_#-]*repository[\s*_]*:(.*)$/gim)].flatMap(m => names(m[1]));
        const found = new Map((chosen.length ? chosen : names(text)).map(n => [n.toLowerCase(), n]));
        return found.size === 1 ? find([...found.values()][0]) : null;
    }

    // ------------------------------------------------------ in Preferences

    const rows = () => [...document.querySelectorAll("#github-token-list .github-token")];

    function values(row) {
        return {
            repository: row.querySelector(".github-token-repository").value.trim(),
            token: row.querySelector(".github-token-value").value.trim(),
        };
    }

    function say(row, text, problem = false) {
        const status = row.querySelector(".github-token-status");
        status.textContent = text;
        status.classList.toggle("submission-problem", problem);
    }

    // What is wrong with a row, or null.
    function problemWith({ repository, token }) {
        if (!repositoryOf(repository)) return "Write the repository as owner/name.";
        if (!token) return "Paste the token.";
        if (!/^\w{20,255}$/.test(token)) return "That is not a GitHub token. It starts with github_pat_.";
        return null;
    }

    function addRow(entry = { repository: "", token: "" }) {
        const row = document.createElement("div");
        row.className = "github-token";
        const input = (type, name, label, value) => {
            const e = document.createElement("input");
            Object.assign(e, { type, className: name, placeholder: label, value, autocomplete: "off", spellcheck: false });
            e.setAttribute("aria-label", label);
            e.addEventListener("input", () => say(row, tokenWarning(values(row).token)));
            return e;
        };
        const button = (text, action) => {
            const e = document.createElement("button");
            Object.assign(e, { type: "button", textContent: text, className: "key-toggle-btn" });
            e.addEventListener("click", () => action(e));
            return e;
        };
        const status = document.createElement("div");
        status.className = "github-token-status";
        status.setAttribute("role", "status");
        row.append(
            input("text", "github-token-repository", "owner/repository", entry.repository),
            input("password", "github-token-value", "Token", entry.token),
            button("Test", e => test(row, e)),
            button("Remove", () => row.remove()),
            status);
        document.getElementById("github-token-list").append(row);
        return row;
    }

    function tokenWarning(token) {
        return /^gh[a-z]_/.test(token)
            ? "This token may open all of your repositories. A fine-grained one, for this repository only, is safer." : "";
    }

    async function test(row, button) {
        const entry = values(row);
        const problem = problemWith(entry);
        if (problem) return say(row, problem, true);
        button.disabled = true;
        say(row, "Testing...");
        try {
            const started = await fetch("/api/github-tokens/test", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ repository: repositoryOf(entry.repository), token: entry.token }),
            });
            const { test_id, error } = await started.json();
            if (!started.ok) throw new Error(error);
            for (let n = 0; n < POLLS; n++) {
                await new Promise(resolve => setTimeout(resolve, POLL_MS));
                const result = await (await fetch(`/api/github-tokens/test/${test_id}`)).json();
                if (result.error) throw new Error(result.error);
                if (result.status !== "running") return say(row, result.message, result.status !== "ok");
            }
            throw new Error("GitHub did not answer. Try again in a minute.");
        } catch (e) {
            say(row, e.message || "The test did not finish. Try again.", true);
        } finally {
            button.disabled = false;
        }
    }

    // Show what is saved, when Preferences opens.
    function open() {
        document.getElementById("github-token-list")?.replaceChildren();
        saved().forEach(addRow);
    }

    // Keep the rows as they are now.  False, with the reason shown, if one is not complete.
    function save() {
        const list = [], names = new Set();
        let good = true;
        for (const row of rows()) {
            const entry = values(row);
            if (!entry.repository && !entry.token) continue;
            const repository = repositoryOf(entry.repository);
            const twice = names.has(repository?.toLowerCase()) ? "This repository is listed twice." : null;
            const problem = problemWith(entry) || twice;
            if (problem) {
                say(row, problem, true);
                row.scrollIntoView({ block: "nearest" });
                good = false;
                continue;
            }
            names.add(repository.toLowerCase());
            list.push({ repository, token: entry.token });
        }
        if (good && list.length) localStorage.setItem(KEY, JSON.stringify(list));
        else if (good) localStorage.removeItem(KEY);
        return good;
    }

    document.getElementById("github-token-add")?.addEventListener("click", () => {
        addRow().querySelector("input").focus();
    });

    return { find, inAnswer, repositoryOf, open, save };
})();
