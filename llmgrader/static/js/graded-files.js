//
// ---------------------------
//  THE FILES THAT WERE GRADED
// ---------------------------
// The files of each question's last graded upload, kept in this browser for the
// Gradescope download.  The portal keeps only their names and hashes, so without
// these a person could not look at the work.
//
// A browser may refuse the storage or clear it.  Then the download has no files,
// and says so; grading never depends on it.
const GradedFiles = (() => {
    const DATABASE = "llmgrader_files";
    const STORE = "graded";
    const course = () => (window.LLMGRADER_COURSE_ID || "").trim();

    function open() {
        return new Promise((resolve, reject) => {
            const request = indexedDB.open(DATABASE, 1);
            request.onupgradeneeded = () => request.result.createObjectStore(STORE);
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
    }

    async function run(mode, action) {
        const db = await open();
        try {
            return await new Promise((resolve, reject) => {
                const transaction = db.transaction(STORE, mode);
                const request = action(transaction.objectStore(STORE));
                transaction.oncomplete = () => resolve(request.result);
                transaction.onabort = transaction.onerror = () => reject(transaction.error);
            });
        } finally {
            db.close();
        }
    }

    // Keep an upload in place of the last one, or none after a grade from a link.
    // *answer* is the saved answer, which names the files with their hashes.
    async function keep(unit, qtag, answer, files) {
        const key = [course(), unit, qtag];
        try {
            if (files?.paths) {
                const entries = files.paths.map((path, n) => ({ path, blob: files.blobs[n] }));
                await run("readwrite", store => store.put({ answer, files: entries }, key));
            } else {
                await run("readwrite", store => store.delete(key));
            }
        } catch (e) {
            console.warn("The graded files could not be kept in this browser:", e);
        }
    }

    // [{path, blob}] of the upload that *answer* describes, or null if they are not here.
    async function get(unit, qtag, answer) {
        try {
            const found = await run("readonly", store => store.get([course(), unit, qtag]));
            return found?.answer === answer ? found.files : null;
        } catch (e) {
            console.warn("The graded files could not be read:", e);
            return null;
        }
    }

    return { keep, get };
})();
