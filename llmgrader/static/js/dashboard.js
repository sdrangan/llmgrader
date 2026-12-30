// Dashboard JavaScript

function getSessionPartResult(partData) {
    if (!partData) {
        return "";
    }
    return partData.result ?? partData.grade_status ?? "";
}

function getSessionPartExplanation(partData) {
    if (!partData) {
        return "";
    }
    return partData.full_explanation ?? partData.explanation ?? "";
}

function getQuestionTotalPoints(questionData) {
    const parts = questionData?.parts || [];
    return parts.reduce((sum, part) => {
        return sum + Number(part.points || 0);
    }, 0);
}

function getQuestionMaxPointsByPart(questionData) {
    const parts = questionData?.parts || [];
    const byPart = {};
    parts.forEach(part => {
        byPart[part.part_label] = Number(part.points || 0);
    });
    return byPart;
}

function getRequiredQtags(unitItems) {
    return Object.keys(unitItems || {}).filter(qtag => {
        const questionData = unitItems[qtag];
        return questionData && questionData.required !== false;
    });
}

function getRequiredAnsweredQtags(unitName, sessionState, unitItems) {
    const unitData = sessionState[unitName] || {};
    return getRequiredQtags(unitItems).filter(qtag => {
        const qdata = unitData[qtag];
        return qdata && qdata.parts && Object.keys(qdata.parts).length > 0;
    });
}

// One question's score and feedback, for the table.  The submission's are worked
// out on the portal, by question_result in services/submission_results.py; a test
// holds the two together.
function buildQuestionResult(qtag, qdata, questionData = null) {
    const partMaxPoints = getQuestionMaxPointsByPart(questionData);
    const totalQuestionPoints = getQuestionTotalPoints(questionData);
    const parts = qdata?.parts || {};
    const allPart = parts.all || null;
    const otherPartLabels = (questionData?.parts || [])
        .map(part => part.part_label)
        .filter(partLabel => partLabel !== 'all');

    const scoreAll = Number(allPart?.points ?? 0);
    const scoreOther = otherPartLabels.reduce((sum, partLabel) => {
        return sum + Number(parts[partLabel]?.points ?? 0);
    }, 0);

    const allMaxScore = Number(allPart?.max_points ?? partMaxPoints.all ?? totalQuestionPoints);
    const otherMaxScore = otherPartLabels.reduce((sum, partLabel) => {
        return sum + Number(parts[partLabel]?.max_points ?? partMaxPoints[partLabel] ?? 0);
    }, 0);
    const fallbackMaxScore = allMaxScore || otherMaxScore || totalQuestionPoints;

    if (!qdata || Object.keys(parts).length === 0) {
        return {
            selectedPart: qdata?.selected_part || 'all',
            score: 0,
            maxScore: fallbackMaxScore,
            output: '',
            feedback: '',
            explanation: ''
        };
    }

    if (allPart && scoreAll >= scoreOther) {
        const outputLines = [
            `[all] Feedback: ${allPart.feedback ?? ''}`,
            `[all] Explanation: ${getSessionPartExplanation(allPart)}`
        ];

        return {
            selectedPart: 'all',
            score: scoreAll,
            maxScore: fallbackMaxScore,
            output: outputLines.join('\n'),
            feedback: allPart.feedback ?? '',
            explanation: getSessionPartExplanation(allPart)
        };
    }

    const outputLines = [];
    const feedbackBlocks = [];
    const explanationBlocks = [];

    otherPartLabels.forEach(partLabel => {
        const partData = parts[partLabel] || {};
        const feedback = partData.feedback ?? '';
        const explanation = getSessionPartExplanation(partData);

        outputLines.push(`[${partLabel}] Feedback: ${feedback}`);
        outputLines.push(`[${partLabel}] Explanation: ${explanation}`);
        feedbackBlocks.push(`[${partLabel}] ${feedback}`);
        explanationBlocks.push(`[${partLabel}] ${explanation}`);
    });

    return {
        selectedPart: qdata?.selected_part || otherPartLabels.join(', ') || 'all',
        score: scoreOther,
        maxScore: fallbackMaxScore,
        output: outputLines.join('\n'),
        feedback: feedbackBlocks.join('\n'),
        explanation: explanationBlocks.join('\n')
    };
}

function initializeDashboardView() {
    const downloadBtn = document.getElementById("download-submission-btn");
    if (downloadBtn) {
        downloadBtn.addEventListener("click", downloadSubmission);
    }

    const unitName = document.getElementById("unit-select").value;
    if (unitName) {
        loadDashboardUnit(unitName);
    }
}

function calculateQuestionStatus(unitName, qtag, questionData) {
    const sessionData = sessionState[unitName]?.[qtag];
    const totalPoints = getQuestionTotalPoints(questionData);

    let hasAttempts = false;
    if (sessionData && sessionData.parts) {
        hasAttempts = Object.keys(sessionData.parts).length > 0;
    }

    if (!sessionData || !sessionData.parts || Object.keys(sessionData.parts).length === 0) {
        return {
            completedParts: [],
            earnedPoints: 0,
            totalPoints: totalPoints,
            isComplete: false,
            hasAttempts: false
        };
    }

    const questionResult = buildQuestionResult(qtag, sessionData, questionData);
    const allPartData = sessionData.parts.all || null;
    const scoreAll = Number(allPartData?.points ?? 0);
    const otherPartLabels = (questionData.parts || [])
        .map(part => part.part_label)
        .filter(partLabel => partLabel !== 'all');
    const scoreOther = otherPartLabels.reduce((sum, partLabel) => {
        return sum + Number(sessionData.parts?.[partLabel]?.points ?? 0);
    }, 0);

    let completedPartsDisplay = [];
    if (allPartData && scoreAll >= scoreOther) {
        completedPartsDisplay = ['all'];
    } else {
        completedPartsDisplay = otherPartLabels.filter(partLabel => {
            const partData = sessionData.parts?.[partLabel];
            return Number(partData?.points ?? 0) > 0 || !!getSessionPartResult(partData);
        });
    }

    const earnedPoints = Number(questionResult.score ?? 0);
    const displayedTotalPoints = Number(questionResult.maxScore ?? totalPoints);

    console.log(`Status for ${qtag}: earned ${earnedPoints}/${displayedTotalPoints} points, completed parts: ${completedPartsDisplay.join(', ')}, has attempts: ${hasAttempts}`);

    return {
        completedParts: completedPartsDisplay,
        earnedPoints: earnedPoints,
        totalPoints: displayedTotalPoints,
        isComplete: earnedPoints === displayedTotalPoints && displayedTotalPoints > 0,
        hasAttempts: hasAttempts
    };
}

function getPointsClass(earnedPoints, totalPoints, hasAttempts) {
    if (earnedPoints === 0 && !hasAttempts) {
        return 'points-none';
    } else if (earnedPoints === 0 && hasAttempts) {
        return 'points-attempted-zero';
    } else if (earnedPoints > 0 && earnedPoints < totalPoints) {
        return 'points-partial';
    } else if (earnedPoints === totalPoints && totalPoints > 0) {
        return 'points-full';
    }
    return '';
}

async function loadDashboardUnit(unitName) {
    if (!unitName) return;

    try {
        const response = await fetch(courseUrl(`/unit/${unitName}`));
        const data = await response.json();

        const tableBody = document.getElementById('dashboard-table-body');
        tableBody.innerHTML = '';

        if (!data.qtags || data.qtags.length === 0) {
            tableBody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: #888;">No questions in this unit.</td></tr>';
            document.getElementById('total-all-points').textContent = '0/0';
            document.getElementById('total-all-points').className = 'points-none';
            document.getElementById('total-required-points').textContent = '0/0';
            document.getElementById('total-required-points').className = 'points-none';
            return;
        }

        let totalAllEarned = 0;
        let totalAllPossible = 0;
        let totalRequiredEarned = 0;
        let totalRequiredPossible = 0;
        let hasAnyAttempts = false;
        let hasAnyRequiredAttempts = false;

        data.qtags.forEach(qtag => {
            const questionData = data.items[qtag];
            const status = calculateQuestionStatus(unitName, qtag, questionData);
            const isRequired = questionData.required !== false;

            const row = document.createElement('tr');

            const qtagCell = document.createElement('td');
            qtagCell.textContent = qtag;
            row.appendChild(qtagCell);

            const requiredCell = document.createElement('td');
            requiredCell.textContent = questionData.required === false ? 'false' : 'true';
            row.appendChild(requiredCell);

            const completedCell = document.createElement('td');
            completedCell.textContent = status.completedParts.length > 0
                ? status.completedParts.join(', ')
                : '—';
            row.appendChild(completedCell);

            const pointsCell = document.createElement('td');
            pointsCell.textContent = `${status.earnedPoints}/${status.totalPoints}`;
            const pointsClass = getPointsClass(status.earnedPoints, status.totalPoints, status.hasAttempts);
            if (pointsClass) {
                pointsCell.classList.add(pointsClass);
            }
            row.appendChild(pointsCell);

            tableBody.appendChild(row);

            totalAllEarned += status.earnedPoints;
            totalAllPossible += status.totalPoints;
            if (status.hasAttempts) hasAnyAttempts = true;

            if (isRequired) {
                totalRequiredEarned += status.earnedPoints;
                totalRequiredPossible += status.totalPoints;
                if (status.hasAttempts) hasAnyRequiredAttempts = true;
            }
        });

        const totalAllCell = document.getElementById('total-all-points');
        totalAllCell.textContent = `${totalAllEarned}/${totalAllPossible}`;
        totalAllCell.className = getPointsClass(totalAllEarned, totalAllPossible, hasAnyAttempts);

        const totalRequiredCell = document.getElementById('total-required-points');
        totalRequiredCell.textContent = `${totalRequiredEarned}/${totalRequiredPossible}`;
        totalRequiredCell.className = getPointsClass(totalRequiredEarned, totalRequiredPossible, hasAnyRequiredAttempts);
    } catch (error) {
        console.error('Failed to load unit data:', error);
        const tableBody = document.getElementById('dashboard-table-body');
        tableBody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: #f00;">Error loading data.</td></tr>';
    }
}

function wrapText(text, width = 80) {
    if (!text) return '';

    const words = text.split(/\s+/);
    const lines = [];
    let currentLine = '';

    words.forEach(word => {
        if ((currentLine + ' ' + word).length <= width) {
            currentLine = currentLine ? currentLine + ' ' + word : word;
        } else {
            if (currentLine) lines.push(currentLine);
            currentLine = word;
        }
    });

    if (currentLine) lines.push(currentLine);
    return lines.join('\n');
}

// The saved grades of a unit's questions, as the portal takes them back: what it
// gave, with its signature.
function gradesToSubmit(unitName, sessionState, unitItems) {
    const unitData = sessionState[unitName] || {};
    const grades = {};
    getRequiredQtags(unitItems).forEach(qtag => {
        Object.entries(unitData[qtag]?.parts || {}).forEach(([partLabel, part]) => {
            grades[qtag] = grades[qtag] || {};
            grades[qtag][partLabel] = {
                result: getSessionPartResult(part),
                points: part.points ?? null,
                max_points: part.max_points ?? null,
                feedback: part.feedback ?? '',
                full_explanation: getSessionPartExplanation(part),
                signed: part.signed ?? null
            };
        });
    });
    return grades;
}

// Add each uploaded answer's files to the zip, as files/<qtag>/<path>, for a person
// to look at.  results.json has their hashes.  Returns the questions whose files are
// no longer here, of those that are to be handed in.
async function addGradedFiles(zip, unitName, unitData, items) {
    const absent = [];
    for (const [qtag, saved] of Object.entries(unitData)) {
        const answer = saved?.student_solution || "";
        if (!items[qtag]?.submission || !answer.startsWith("Uploaded from ")) continue;
        const files = await GradedFiles.get(unitName, qtag, answer);
        if (files) files.forEach(({ path, blob }) => zip.file(`files/${qtag}/${path}`, blob));
        else if (items[qtag].required !== false) absent.push(qtag);
    }
    return absent;
}

async function downloadSubmission() {
    const unitName = document.getElementById('unit-select').value;

    if (!unitName) {
        alert('Please select a unit first.');
        return;
    }

    try {
        const response = await fetch(courseUrl(`/unit/${unitName}`));
        const data = await response.json();
        if (!data.items) {
            alert('No question data found for this unit.');
            return;
        }

        const requiredAnsweredQtags = getRequiredAnsweredQtags(unitName, sessionState, data.items);
        if (requiredAnsweredQtags.length === 0) {
            alert(
                'You must answer at least one required question before downloading a submission.'
            );
            return;
        }

        // The portal checks the grades, and writes and signs the results.
        const made = await fetch(courseUrl(`/api/submission/${encodeURIComponent(unitName)}`), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ grades: gradesToSubmit(unitName, sessionState, data.items) }),
        });
        const results = await made.json().catch(() => ({}));
        if (!made.ok) {
            alert(`No submission was made. ${results.error || made.statusText}`);
            return;
        }

        const zip = new JSZip();
        zip.file('results.json', results.results_json);
        zip.file('results.txt', results.results_txt);
        if (results.signature) zip.file('signature.txt', results.signature);

        // Add solution images as separate files: images/<qtag>/<index>.<ext>
        const unitData = sessionState[unitName] || {};
        Object.keys(unitData).forEach(qtag => {
            const images = unitData[qtag]?.solution_images || [];
            images.forEach((dataUri, index) => {
                const match = dataUri.match(/^data:([^;]+);base64,(.+)$/);
                if (!match) {
                    console.warn(`Skipping malformed solution image for ${qtag}[${index}]`);
                    return;
                }
                const mimeType = match[1];
                const b64data = match[2];
                const ext = mimeType.split('/')[1] || 'png';
                zip.file(`images/${qtag}/${index}.${ext}`, b64data, { base64: true });
            });
        });

        const absent = await addGradedFiles(zip, unitName, unitData, data.items);

        const zipBlob = await zip.generateAsync({ type: 'blob' });
        const url = URL.createObjectURL(zipBlob);
        const a = document.createElement('a');
        a.href = url;
        // A plain name: unit titles run long, and results.txt names the unit
        // inside the zip for anyone who needs to tell two downloads apart.
        a.download = 'submission.zip';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);

        console.log(`Downloaded submission for unit: ${unitName}`);
        if (absent.length) {
            alert(`The download has your grades, but not the files that you uploaded for: ${absent.join(", ")}. `
                + "They are not in this browser any more. To include them, choose them again, press Grade, "
                + "and download again.");
        }
    } catch (error) {
        console.error('Failed to generate submission:', error);
        alert('Failed to generate submission. Please try again.');
    }
}

