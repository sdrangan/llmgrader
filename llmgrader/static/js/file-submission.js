//
// ---------------------------
//  FILE SUBMISSIONS
// ---------------------------
// Where the files of a <submission> come from: a link to GitHub, public or
// private, a folder or a zip (plans/file_submissions.md).
//
// A folder and a zip are read here.  Only the files that the question can use
// are sent, so the rest of a folder never leaves the computer, and the portal
// never opens a zip.  The server checks everything again.
const FileSubmission = (() => {
    const MAX_TOTAL_BYTES = 20_000_000;     // as lab_rules.py
    const MAX_ZIP_BYTES = 200_000_000;      // the zip itself, which may hold more than is asked for
    const MAX_MODULES = 10;                 // as lab_submission.py
    const NAMES = { github: "GitHub link", "private-github": "Private GitHub", folder: "Folder", zip: "Zip file" };

    // {unit: {folder | zip: {name, files: Map(path -> {size, read})}}}.  By unit,
    // since a lab's questions share one folder.  Only in memory: a browser's
    // storage is too small for it, so a reload asks again.
    const chosen = {};
    let shown = null;       // the question on screen: {unit, qtag, question}
    let drawing = 0;        // to drop a list that is finished too late

    const usedBy = (label, names) => label === "all" || !names?.length || names.includes(label);
    const isUpload = source => source === "folder" || source === "zip";

    // Every source that this student may use.  The server names more for an admin.
    function sourcesOf(submission) {
        return [...submission.sources, ...(submission.admin_sources || [])];
    }

    function currentSource() {
        const all = sourcesOf(shown.question.submission);
        const saved = getSessionData(shown.unit, shown.qtag).submission_source;
        return all.includes(saved) ? saved : all[0];
    }

    // ------------------------------------------------------------ choosing

    // The paths that a question could ask for, to find the right folder with.
    function askedFor(question) {
        return question.submission.files.flatMap(f => [f.path, f.alt]).filter(Boolean);
    }

    // The lab's folder in *files*: "" if that is where the files are, or the only
    // folder at the top of a zip.
    function rootOf(files, asked) {
        if (asked.some(path => files.has(path))) return "";
        const tops = new Set([...files.keys()].map(path => path.includes("/") ? path.split("/")[0] + "/" : ""));
        return tops.size === 1 ? [...tops][0] : "";
    }

    // Another folder that seems to have the files, when the chosen one has none.
    function betterFolder(files, asked) {
        const found = {};
        for (const path of files.keys()) {
            for (const want of asked) {
                if (path.endsWith("/" + want)) {
                    const folder = path.slice(0, -want.length - 1);
                    found[folder] = (found[folder] || 0) + 1;
                }
            }
        }
        return Object.keys(found).sort((a, b) => found[b] - found[a] || a.length - b.length)[0];
    }

    function fromFolder(list) {
        const files = new Map();
        for (const file of list) {
            const path = file.webkitRelativePath.split("/").slice(1).join("/");
            files.set(path, { size: file.size, read: () => file.arrayBuffer() });
        }
        return { name: list[0].webkitRelativePath.split("/")[0], files };
    }

    async function fromZip(file, asked) {
        if (file.size > MAX_ZIP_BYTES) {
            throw new Error("That zip is too large. Make one with only the files that are listed.");
        }
        let zip;
        try {
            zip = await JSZip.loadAsync(file);
        } catch (e) {
            throw new Error(/encrypted/i.test(e.message)
                ? "That zip has a password. Make one without it."
                : "That file is not a zip that can be opened.");
        }
        let files = new Map();
        zip.forEach((path, entry) => {
            // JSZip turns ../lab.py into lab.py.  A name that leads out of the zip is not used at all.
            const original = entry.unsafeOriginalName ?? path;
            if (entry.dir || original.startsWith("/") || original.split(/[\\/]/).includes("..")) return;
            if (path.startsWith("__MACOSX/") || path.endsWith(".DS_Store")) return;
            files.set(path, { size: entry._data?.uncompressedSize ?? null, read: () => unpack(entry) });
        });
        const root = rootOf(files, asked);
        files = new Map([...files].map(([path, entry]) => [path.slice(root.length), entry]));
        return { name: file.name, files };
    }

    // A zip can hold a huge file in a few bytes, and can say a wrong size, so count what comes out.
    function unpack(entry) {
        return new Promise((resolve, reject) => {
            const chunks = [];
            let size = 0;
            const stream = entry.internalStream("uint8array");
            stream.on("data", chunk => {
                size += chunk.length;
                if (size > MAX_TOTAL_BYTES) {
                    stream.pause();
                    chunks.length = 0;
                    reject(new Error(`${entry.name} is too large.`));
                    return;
                }
                chunks.push(chunk);
            });
            stream.on("error", reject);
            stream.on("end", () => resolve(new Blob(chunks).arrayBuffer()));
            stream.resume();
        });
    }

    async function choose(source, list) {
        if (!list.length) return;
        const { unit, question } = shown;
        const asked = askedFor(question);
        const choice = source === "folder" ? fromFolder(list) : await fromZip(list[0], asked);
        (chosen[unit] ??= {})[source] = choice;
    }

    // ------------------------------------------------- what would be sent

    // {send: [{path, size, read, why}], missing: [text]} for one part of a question.
    async function select(question, choice, part) {
        const { files } = choice;
        const send = [], missing = [], listed = new Set();
        for (const f of question.submission.files.filter(f => usedBy(part, f.parts))) {
            const paths = [f.path, f.alt].filter(Boolean);
            paths.forEach(path => listed.add(path));
            const path = paths.find(p => files.has(p));
            if (path) send.push({ path, ...files.get(path) });
            else missing.push(paths.join(" or "));
        }
        const checks = question.checks;
        if (checks && checks.items.some(c => usedBy(part, c.part ? [c.part] : []))) {
            const record = `results_final/${checks.part}.json`;
            const entry = files.get(record);
            if (!entry) {
                missing.push(`${record} (what the checks found)`);
            } else {
                send.push({ path: record, ...entry, why: "what the checks found" });
                for (const path of await modulesIn(entry, listed)) {
                    if (files.has(path)) {
                        send.push({ path, ...files.get(path), why: "used by your code when the checks ran" });
                    }
                }
            }
        }
        return { send, missing };
    }

    // The student's own modules that the checks ran with: the server compares them
    // to tell whether the results are current.  The same ones that it looks for.
    async function modulesIn(entry, listed) {
        try {
            const record = JSON.parse(new TextDecoder().decode(await entry.read()));
            return Object.keys(record.files)
                .filter(path => path.endsWith(".py") && !listed.has(path))
                .sort().slice(0, MAX_MODULES);
        } catch (e) {
            return [];      // the server says what is wrong with it
        }
    }

    // What to send with a request to grade: {source}, with {github_token} for a private
    // repository, and {paths, blobs} for an upload.
    async function collect(unit, qtag, question, part, link) {
        shown = { unit, qtag, question };
        const source = currentSource();
        if (source === "private-github") {
            const repository = GithubTokens.repositoryOf(link);
            if (!repository) throw new Error("Paste the link to your folder on GitHub first.");
            const github_token = GithubTokens.find(repository);
            if (!github_token) {
                throw new Error(`There is no token for ${repository}. Add one in File > Preferences, under Private repositories.`);
            }
            return { source, github_token };
        }
        if (!isUpload(source)) return { source };
        const choice = chosen[unit]?.[source];
        if (!choice) {
            throw new Error(source === "zip" ? "Choose your zip file first." : "Choose your folder first.");
        }
        const { send } = await select(question, choice, part);
        if (!send.length) throw new Error(`None of the files are in ${choice.name}.`);
        const tooLarge = `The files add up to more than ${MAX_TOTAL_BYTES / 1e6} MB. Make them smaller, and choose them again.`;
        if (send.reduce((sum, f) => sum + (f.size || 0), 0) > MAX_TOTAL_BYTES) throw new Error(tooLarge);
        const blobs = [];
        let total = 0;
        for (const f of send) {
            let data;
            try {
                data = await f.read();
            } catch (e) {
                if (!(e instanceof DOMException)) throw e;
                // The browser lets a page read a file only as it was when it was chosen.
                throw new Error(`${f.path} changed after you chose the ${source}. Choose it again.`);
            }
            total += data.byteLength;
            if (total > MAX_TOTAL_BYTES) throw new Error(tooLarge);
            blobs.push(new Blob([data]));
        }
        return { source, paths: send.map(f => f.path), blobs };
    }

    // -------------------------------------------------------------- the page

    function element(tag, text, className) {
        const e = document.createElement(tag);
        if (text) e.textContent = text;
        if (className) e.className = className;
        return e;
    }

    function sizeText(bytes) {
        if (bytes === null) return "";
        return bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1e6).toFixed(1)} MB`;
    }

    // Show how to hand in the question's files, or nothing for a typed answer.
    function show(unit, qtag, question) {
        const panel = document.getElementById("file-submission");
        const composer = document.getElementById("solution-composer");
        if (!panel || !composer) return;
        panel.replaceChildren();
        shown = question?.submission ? { unit, qtag, question } : null;
        const source = shown && currentSource();
        composer.classList.toggle("upload", isUpload(source));
        if (question?.tools?.includes("repository")) {
            panel.append(privateNote("Put the link to your GitHub repository in your answer. If it is private, the portal "
                + "reads it with the token that you saved for it. "));
        }
        if (!shown) return;

        const all = sourcesOf(question.submission);
        if (all.length > 1) panel.append(sourceMenu(all, source));
        if (isUpload(source)) panel.append(...picker(source));
        if (source === "private-github") {
            panel.append(privateNote("Paste the link to the folder in your private repository. The portal reads it with "
                + "the token that you saved for that repository. "));
        }
    }

    function redraw() {
        if (shown) show(shown.unit, shown.qtag, shown.question);
    }

    function privateNote(text) {
        const note = element("p", text, "submission-list");
        const button = element("button", "Private repositories…", "submission-choose");
        button.type = "button";
        button.addEventListener("click", () => {
            document.getElementById("preferences-menu-item").click();
            document.getElementById("github-tokens").open = true;
        });
        note.append(button);
        return note;
    }

    function sourceMenu(all, source) {
        const row = element("div", "", "submission-sources");
        row.setAttribute("role", "radiogroup");
        row.setAttribute("aria-label", "Submit from");
        row.append(element("span", "Submit from:"));
        for (const name of all) {
            const label = element("label");
            const input = element("input");
            input.type = "radio";
            input.name = "submission-source";
            input.value = name;
            input.checked = name === source;
            input.addEventListener("change", () => {
                updateSessionData(shown.unit, shown.qtag, { submission_source: name });
                redraw();
            });
            const admin = !shown.question.submission.sources.includes(name);
            label.append(input, ` ${NAMES[name]}${admin ? " (admin only)" : ""}`);
            row.append(label);
        }
        return row;
    }

    function picker(source) {
        const input = element("input");
        input.type = "file";
        input.hidden = true;
        input.id = "submission-files-input";
        if (source === "folder") input.webkitdirectory = true;
        else input.accept = ".zip,application/zip";

        const choice = chosen[shown.unit]?.[source];
        const what = source === "folder" ? "folder" : "zip file";
        const button = element("button", choice ? `Choose the ${what} again` : `Choose the ${what}`, "submission-choose");
        button.type = "button";
        button.addEventListener("click", () => input.click());
        const row = element("div");
        row.append(button);
        if (choice) row.append(" ", element("strong", choice.name));

        const list = element("div", "", "submission-list");
        list.setAttribute("aria-live", "polite");
        input.addEventListener("change", async () => {
            try {
                await choose(source, input.files);
                redraw();
            } catch (e) {
                list.replaceChildren(element("p", e.message, "submission-problem"));
            }
        });
        if (choice) {
            drawList(list, choice);
        } else {
            list.append(element("p", source === "folder"
                ? "Choose the folder that holds the files. Your browser may say that it uploads the whole folder, "
                  + "but only the files that the question needs are sent. You will see which."
                : "Only the files that the question needs are taken out of the zip and sent. You will see which."));
        }
        return [row, input, list];
    }

    async function drawList(list, choice) {
        const mine = ++drawing;
        const { question } = shown;
        const part = document.getElementById("part-select")?.value || "all";
        const { send, missing } = await select(question, choice, part);
        if (mine !== drawing) return;
        const found = [];
        const asked = askedFor(question);
        const better = asked.some(path => choice.files.has(path)) ? null : betterFolder(choice.files, asked);
        if (better) {
            found.push(element("p", `The files seem to be in ${better}. Choose that folder instead.`, "submission-problem"));
        }
        if (send.length) {
            found.push(element("p", part === "all" ? "These files will be sent:" : `These files will be sent for part ${part}:`));
            const ul = element("ul");
            for (const f of send) {
                const li = element("li");
                li.append(element("code", f.path), ` ${sizeText(f.size)}${f.why ? `, ${f.why}` : ""}`);
                ul.append(li);
            }
            found.push(ul);
        }
        if (missing.length) found.push(element("p", `Not found: ${missing.join(", ")}`, "submission-problem"));
        if (send.length) {
            found.push(element("p", "After you change a file, choose it again here."));
        }
        list.replaceChildren(...found);
    }

    return { show, redraw, collect, isUpload, sourcesOf };
})();
