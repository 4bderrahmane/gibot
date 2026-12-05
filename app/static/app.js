const state = {
    threadId: null,
    busy: false,
    mermaidText: "",
};

const els = {
    statusDot: document.getElementById("statusDot"),
    statusText: document.getElementById("statusText"),
    statusMeta: document.getElementById("statusMeta"),
    chunkCountBadge: document.getElementById("chunkCountBadge"),
    docList: document.getElementById("docList"),
    sourceFilter: document.getElementById("sourceFilter"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("fileInput"),
    uploadFeedback: document.getElementById("uploadFeedback"),
    apiKeyBanner: document.getElementById("apiKeyBanner"),
    threadPill: document.getElementById("threadPill"),
    chatFeed: document.getElementById("chatFeed"),
    welcomeScreen: document.getElementById("welcomeScreen"),
    chatForm: document.getElementById("chatForm"),
    messageInput: document.getElementById("messageInput"),
    sendBtn: document.getElementById("sendBtn"),
    newChatBtn: document.getElementById("newChatBtn"),
    reindexBtn: document.getElementById("reindexBtn"),
    viewGraphBtn: document.getElementById("viewGraphBtn"),
    graphModal: document.getElementById("graphModal"),
    closeModalBtn: document.getElementById("closeModalBtn"),
    mermaidCode: document.getElementById("mermaidCode"),
    copyMermaidBtn: document.getElementById("copyMermaidBtn"),
};

function escapeHtml(str) {
    return String(str)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

function renderMarkdown(raw) {
    const escaped = escapeHtml(raw);
    const lines = escaped.split("\n");
    let html = "";
    let listTag = null;

    const closeList = () => {
        if (listTag) {
            html += `</${listTag}>`;
            listTag = null;
        }
    };

    const formatInline = (text) =>
        text
            .replace(/`([^`]+)`/g, "<code>$1</code>")
            .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
            .replace(/\*([^*]+)\*/g, "<em>$1</em>")
            .replace(/\[(\d+)\]/g, '<span class="cite-chip">[$1]</span>');

    for (const line of lines) {
        const trimmed = line.trim();
        if (/^[-*]\s+/.test(trimmed)) {
            if (listTag !== "ul") {
                closeList();
                html += "<ul>";
                listTag = "ul";
            }
            html += `<li>${formatInline(trimmed.replace(/^[-*]\s+/, ""))}</li>`;
        } else if (/^\d+\.\s+/.test(trimmed)) {
            if (listTag !== "ol") {
                closeList();
                html += "<ol>";
                listTag = "ol";
            }
            html += `<li>${formatInline(trimmed.replace(/^\d+\.\s+/, ""))}</li>`;
        } else if (/^#{1,4}\s+/.test(trimmed)) {
            closeList();
            html += `<p><strong>${formatInline(trimmed.replace(/^#{1,4}\s+/, ""))}</strong></p>`;
        } else {
            closeList();
            if (trimmed.length > 0) {
                html += `<p>${formatInline(trimmed)}</p>`;
            }
        }
    }
    closeList();
    return html || "<p></p>";
}

async function fetchHealth() {
    try {
        const res = await fetch("/api/v1/health");
        const data = await res.json();
        els.chunkCountBadge.textContent = `${data.indexed_chunks} chunks`;

        if (data.llm_configured) {
            els.statusDot.className = "dot ok";
            els.statusText.textContent = `Ready · ${data.llm_model}`;
            els.apiKeyBanner.hidden = true;
        } else {
            els.statusDot.className = "dot warn";
            els.statusText.textContent = "API Key Needed";
            els.apiKeyBanner.hidden = false;
        }

        els.statusMeta.textContent =
            `LLM: ${data.llm_provider} (${data.llm_model}) · ` +
            `Embed: ${data.embedding_provider} · ` +
            `Docs: ${data.indexed_documents}`;
    } catch (err) {
        els.statusDot.className = "dot err";
        els.statusText.textContent = "Backend unreachable";
        els.statusMeta.textContent = String(err);
    }
}

async function fetchDocuments() {
    try {
        const res = await fetch("/api/v1/documents");
        const data = await res.json();
        els.chunkCountBadge.textContent = `${data.total_chunks} chunks`;

        const previousFilter = els.sourceFilter.value;
        els.sourceFilter.innerHTML = '<option value="">All indexed documents</option>';
        for (const doc of data.documents) {
            const opt = document.createElement("option");
            opt.value = doc.source;
            opt.textContent = doc.source;
            els.sourceFilter.appendChild(opt);
        }
        els.sourceFilter.value = previousFilter;

        if (!data.documents.length) {
            els.docList.innerHTML =
                '<li class="doc-empty">No documents indexed yet. Upload a PDF/MD file above.</li>';
            return;
        }

        els.docList.innerHTML = "";
        for (const doc of data.documents) {
            const li = document.createElement("li");
            li.className = "doc-item";
            const pageLabel = doc.pages ? ` · ${doc.pages}p` : "";
            li.innerHTML = `
        <div class="doc-info">
          <div class="doc-name" title="${escapeHtml(doc.source)}">${escapeHtml(doc.source)}</div>
          <div class="doc-meta">${escapeHtml(doc.file_type.toUpperCase())} · ${doc.chunk_count} chunks${pageLabel}</div>
        </div>
        <button class="doc-del" title="Remove document" data-source="${escapeHtml(doc.source)}">✕</button>
      `;
            els.docList.appendChild(li);
        }

        els.docList.querySelectorAll(".doc-del").forEach((btn) => {
            btn.addEventListener("click", async () => {
                const src = btn.dataset.source;
                if (!confirm(`Remove "${src}" from the Qdrant index?`)) return;
                await fetch(`/api/v1/documents/${encodeURIComponent(src)}`, {method: "DELETE"});
                await Promise.all([fetchDocuments(), fetchHealth()]);
            });
        });
    } catch (err) {
        els.docList.innerHTML = `<li class="doc-empty">Error loading docs: ${escapeHtml(err)}</li>`;
    }
}

function showUploadFeedback(msg, isError = false) {
    els.uploadFeedback.textContent = msg;
    els.uploadFeedback.className = isError ? "upload-feedback error" : "upload-feedback";
    els.uploadFeedback.hidden = false;
    setTimeout(() => {
        els.uploadFeedback.hidden = true;
    }, 5000);
}

async function uploadFile(file) {
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    showUploadFeedback(`Indexing ${file.name}...`);
    try {
        const res = await fetch("/api/v1/documents/ingest", {
            method: "POST",
            body: formData,
        });
        const data = await res.json();
        if (!res.ok) {
            showUploadFeedback(data.detail || "Upload failed.", true);
            return;
        }
        showUploadFeedback(data.message);
        await Promise.all([fetchDocuments(), fetchHealth()]);
    } catch (err) {
        showUploadFeedback(`Upload error: ${err}`, true);
    }
}

function hideWelcome() {
    if (els.welcomeScreen) {
        els.welcomeScreen.hidden = true;
    }
}

function appendUserMessage(text) {
    hideWelcome();
    const row = document.createElement("div");
    row.className = "msg-row user";
    row.innerHTML = `<div class="msg-bubble">${escapeHtml(text)}</div>`;
    els.chatFeed.appendChild(row);
    els.chatFeed.scrollTop = els.chatFeed.scrollHeight;
}

function createAssistantMessageShell() {
    hideWelcome();
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.innerHTML = `
    <div class="msg-bubble">
      <div class="trace-bar">
        <span class="trace-step active">Starting LangGraph...</span>
      </div>
      <div class="msg-content"></div>
      <div class="citations-mount"></div>
    </div>
  `;
    els.chatFeed.appendChild(row);
    els.chatFeed.scrollTop = els.chatFeed.scrollHeight;
    return {
        traceBar: row.querySelector(".trace-bar"),
        content: row.querySelector(".msg-content"),
        citationsMount: row.querySelector(".citations-mount"),
    };
}

function renderTrace(traceBar, steps, activeLabel = null) {
    const pills = steps.map((step) => {
        let cls = "trace-step";
        if (step === "rewrite_query") cls += " rewrite";
        if (step === "refuse") cls += " refuse";
        return `<span class="${cls}">${escapeHtml(step)}</span>`;
    });
    if (activeLabel) {
        pills.push(`<span class="trace-step active">${escapeHtml(activeLabel)}</span>`);
    }
    traceBar.innerHTML = pills.join("");
}

function renderCitations(mount, citations) {
    if (!citations || !citations.length) return;
    const cards = citations
        .map((c) => {
            const pagePart = c.page ? ` · p. ${c.page}` : "";
            const secPart = c.section ? ` · ${escapeHtml(c.section)}` : "";
            return `
        <div class="citation-card">
          <div class="citation-head">[${c.index}] ${escapeHtml(c.source)}${pagePart}${secPart}</div>
          <div class="citation-excerpt">${escapeHtml(c.excerpt)}</div>
        </div>
      `;
        })
        .join("");
    mount.innerHTML = `
    <details class="citations-box" open>
      <summary>Sources (${citations.length} verified passages)</summary>
      <div class="citation-list">${cards}</div>
    </details>
  `;
}

async function sendQuestion(question) {
    if (state.busy || !question.trim()) return;
    state.busy = true;
    els.sendBtn.disabled = true;

    appendUserMessage(question);
    const shell = createAssistantMessageShell();
    const steps = [];
    let accumulated = "";

    try {
        const res = await fetch("/api/v1/chat/stream", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                message: question,
                thread_id: state.threadId,
                source_filter: els.sourceFilter.value || null,
            }),
        });

        if (!res.ok) {
            const errData = await res.json().catch(() => ({detail: res.statusText}));
            throw new Error(errData.detail || `HTTP ${res.status}`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        const processEventBlock = (block) => {
            if (!block.trim()) return;
            let eventName = "message";
            const dataLines = [];
            for (const line of block.split("\n")) {
                if (line.startsWith("event:")) eventName = line.slice(6).trim();
                else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
            }
            if (!dataLines.length) return;
            const payload = JSON.parse(dataLines.join("\n"));

            if (eventName === "meta" && payload.thread_id) {
                state.threadId = payload.thread_id;
                els.threadPill.textContent = `Thread · ${payload.thread_id.slice(0, 8)}`;
            } else if (eventName === "status") {
                if (payload.node) steps.push(payload.node);
                renderTrace(shell.traceBar, steps.slice(0, -1), payload.label || payload.node);
            } else if (eventName === "token") {
                accumulated += payload.content || "";
                shell.content.innerHTML = renderMarkdown(accumulated);
                els.chatFeed.scrollTop = els.chatFeed.scrollHeight;
            } else if (eventName === "done") {
                const finalSteps = payload.steps && payload.steps.length ? payload.steps : steps;
                renderTrace(shell.traceBar, finalSteps);
                renderCitations(shell.citationsMount, payload.citations || []);
                els.chatFeed.scrollTop = els.chatFeed.scrollHeight;
            } else if (eventName === "error") {
                renderTrace(shell.traceBar, steps);
                shell.content.innerHTML = `<div class="error-msg">${escapeHtml(payload.detail || "Unknown error")}</div>`;
            }
        };

        while (true) {
            const {value, done} = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, {stream: true});
            const parts = buffer.split("\n\n");
            buffer = parts.pop() || "";
            for (const part of parts) processEventBlock(part);
        }
        if (buffer.trim()) processEventBlock(buffer);
    } catch (err) {
        shell.content.innerHTML = `<div class="error-msg">${escapeHtml(err.message || err)}</div>`;
    } finally {
        state.busy = false;
        els.sendBtn.disabled = false;
        els.messageInput.focus();
    }
}

// Event bindings
els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = els.messageInput.value.trim();
    if (!q) return;
    els.messageInput.value = "";
    els.messageInput.style.height = "auto";
    sendQuestion(q);
});

els.messageInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        els.chatForm.requestSubmit();
    }
});

els.messageInput.addEventListener("input", () => {
    els.messageInput.style.height = "auto";
    els.messageInput.style.height = `${Math.min(els.messageInput.scrollHeight, 150)}px`;
});

document.querySelectorAll(".prompt-card").forEach((card) => {
    card.addEventListener("click", () => {
        const prompt = card.dataset.prompt;
        if (prompt) sendQuestion(prompt);
    });
});

els.newChatBtn.addEventListener("click", () => {
    state.threadId = null;
    els.threadPill.textContent = "New Thread";
    els.chatFeed.querySelectorAll(".msg-row").forEach((el) => el.remove());
    if (els.welcomeScreen) els.welcomeScreen.hidden = false;
    els.messageInput.focus();
});

els.fileInput.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    uploadFile(file);
    e.target.value = "";
});

els.dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.dropzone.classList.add("dragover");
});

els.dropzone.addEventListener("dragleave", () => {
    els.dropzone.classList.remove("dragover");
});

els.dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropzone.classList.remove("dragover");
    const file = e.dataTransfer?.files?.[0];
    uploadFile(file);
});

els.reindexBtn.addEventListener("click", async () => {
    els.reindexBtn.disabled = true;
    els.reindexBtn.textContent = "Re-indexing...";
    try {
        const res = await fetch("/api/v1/documents/reindex", {method: "POST"});
        const data = await res.json();
        showUploadFeedback(`Re-indexed ${data.reindexed_files} files (${data.total_chunks} chunks).`);
        await Promise.all([fetchDocuments(), fetchHealth()]);
    } catch (err) {
        showUploadFeedback(`Re-index failed: ${err}`, true);
    } finally {
        els.reindexBtn.disabled = false;
        els.reindexBtn.textContent = "Re-index data/raw/";
    }
});

els.viewGraphBtn.addEventListener("click", async () => {
    els.graphModal.hidden = false;
    if (!state.mermaidText) {
        try {
            const res = await fetch("/api/v1/graph/mermaid");
            const data = await res.json();
            state.mermaidText = data.mermaid;
            els.mermaidCode.textContent = state.mermaidText;
        } catch (err) {
            els.mermaidCode.textContent = `Error loading graph: ${err}`;
        }
    }
});

els.closeModalBtn.addEventListener("click", () => {
    els.graphModal.hidden = true;
});

els.graphModal.addEventListener("click", (e) => {
    if (e.target === els.graphModal) els.graphModal.hidden = true;
});

els.copyMermaidBtn.addEventListener("click", async () => {
    if (!state.mermaidText) return;
    await navigator.clipboard.writeText(state.mermaidText);
    els.copyMermaidBtn.textContent = "Copied!";
    setTimeout(() => (els.copyMermaidBtn.textContent = "Copy Mermaid"), 1800);
});

// Boot
fetchHealth();
fetchDocuments();
