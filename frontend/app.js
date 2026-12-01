(() => {
  "use strict";

  const state = {
    currentPage: "home",
    documents: [],
    activeDocId: null,
    summaryMode: "short",
    activeConversationId: null,
    messages: [],
    conversations: [],
    selectedImageFile: null,
    selectedImageUrl: null,
    homePendingFile: null,
    reportData: null,
    activeReportTab: "full_report",
    isSendingChat: false,
    isAnalyzingImage: false,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  /* ============================================================
     UTILITIES
     ============================================================ */
  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInlineMarkdown(str) {
    return escapeHtml(str)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatDate(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function showToast(message, type = "info") {
    const container = $("#toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 4200);
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, options);
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const detail = (data && (data.detail || data.message)) || `Request failed (${resp.status})`;
      throw new Error(detail);
    }
    return data;
  }

  function triggerDownload(filename, text) {
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  /* ============================================================
     NAVIGATION & RESPONSIVE SIDEBAR
     ============================================================ */
  function navigateTo(pageName) {
    state.currentPage = pageName;
    $$(".page-view").forEach((el) => el.classList.remove("active"));
    const target = $(`#page-${pageName}`);
    if (target) target.classList.add("active");

    $$(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.page === pageName);
    });

    closeMobileSidebar();

    if (pageName === "history") {
      loadHistoryList();
    } else if (pageName === "settings") {
      loadSettings();
    } else if (pageName === "workspace") {
      renderWorkspaceDocContext();
    }
  }

  function openMobileSidebar() {
    $("#sidebar").classList.add("open");
    $("#sidebar-backdrop").classList.remove("hidden");
  }

  function closeMobileSidebar() {
    $("#sidebar").classList.remove("open");
    $("#sidebar-backdrop").classList.add("hidden");
  }

  /* ============================================================
     HEALTH STATUS
     ============================================================ */
  async function checkHealth() {
    const pills = $$(".js-status-pill");
    try {
      const data = await apiJson("/health");
      pills.forEach((pill) => {
        pill.classList.remove("offline", "degraded");
        const txt = pill.querySelector(".status-text");
        if (data.status === "ok") {
          txt.textContent = "Online";
          pill.title = `Backend Online • Model: ${data.model} • Gemini Key: ${
            data.gemini_configured ? "Configured" : "Not configured"
          }`;
        } else {
          pill.classList.add("degraded");
          txt.textContent = "Degraded";
        }
      });
      return data;
    } catch {
      pills.forEach((pill) => {
        pill.classList.remove("degraded");
        pill.classList.add("offline");
        pill.querySelector(".status-text").textContent = "Offline";
      });
      return null;
    }
  }

  /* ============================================================
     DOCUMENTS & SUMMARIZATION
     ============================================================ */
  function getActiveDoc() {
    return state.documents.find((d) => d.id === state.activeDocId) || null;
  }

  async function loadDocuments() {
    try {
      const docs = await apiJson("/api/documents");
      state.documents = Array.isArray(docs) ? docs : [];
      if (state.activeDocId && !state.documents.some((d) => d.id === state.activeDocId)) {
        state.activeDocId = state.documents.length ? state.documents[0].id : null;
      } else if (!state.activeDocId && state.documents.length) {
        state.activeDocId = state.documents[0].id;
      }
      renderDocumentList();
      renderAnalysisCard();
      renderWorkspaceDocContext();
    } catch (err) {
      showToast(`Failed to load documents: ${err.message}`, "error");
    }
  }

  function renderDocumentList() {
    const container = $("#document-list");
    container.innerHTML = "";

    if (!state.documents.length) {
      const empty = document.createElement("div");
      empty.className = "empty-doc-hint";
      empty.id = "empty-doc-hint";
      empty.textContent =
        "No PDF uploaded yet. Upload a PDF to extract text, build search chunks, and generate a summary.";
      container.appendChild(empty);
      return;
    }

    state.documents.forEach((doc) => {
      const row = document.createElement("div");
      row.className = `doc-row${doc.id === state.activeDocId ? " active" : ""}`;
      row.dataset.docId = doc.id;

      const isOcrWarn = doc.status === "ocr_required";
      row.innerHTML = `
        <div class="doc-row-left">
          <span class="pdf-badge">PDF</span>
          <div class="doc-meta">
            <div class="doc-name" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</div>
            <div class="doc-sub">${formatBytes(doc.file_size_bytes)} • ${doc.page_count} page${doc.page_count === 1 ? "" : "s"}</div>
          </div>
        </div>
        <div class="doc-row-actions">
          <span class="doc-check-circle${isOcrWarn ? " warn" : ""}" title="${isOcrWarn ? "OCR required" : "Indexed"}">
            ${
              isOcrWarn
                ? "!"
                : '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>'
            }
          </span>
          <button class="doc-delete-btn" type="button" title="Delete document" aria-label="Delete ${escapeHtml(doc.filename)}">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
          </button>
        </div>
      `;

      row.addEventListener("click", (e) => {
        if (e.target.closest(".doc-delete-btn")) return;
        state.activeDocId = doc.id;
        renderDocumentList();
        renderAnalysisCard();
        renderWorkspaceDocContext();
      });

      const delBtn = row.querySelector(".doc-delete-btn");
      delBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        await deleteDocumentById(doc.id, doc.filename);
      });

      container.appendChild(row);
    });
  }

  function renderAnalysisCard() {
    const card = $("#analysis-card");
    const titleEl = $("#analysis-status-title");
    const headingEl = $("#analysis-summary-heading");
    const textEl = $("#analysis-summary-text");
    const metaBadge = $("#analysis-meta-badge");
    const reportBtn = $("#view-full-report-btn");
    const doc = getActiveDoc();

    card.classList.remove("analysis-empty", "analysis-error");

    if (!doc) {
      card.classList.add("analysis-empty");
      titleEl.textContent = "Ready for Analysis";
      headingEl.textContent = "Summary:";
      textEl.textContent =
        "Upload a PDF document above to extract pages, index chunks for RAG, and view a Gemini-generated summary here.";
      metaBadge.classList.add("hidden");
      reportBtn.disabled = true;
      return;
    }

    if (doc.status === "ocr_required") {
      card.classList.add("analysis-error");
      titleEl.textContent = "No Extractable Text";
      headingEl.textContent = "OCR Notice:";
      textEl.textContent =
        doc.status_message ||
        "This PDF does not contain extractable text (it may be scanned images). OCR is not yet supported.";
      metaBadge.classList.add("hidden");
      reportBtn.disabled = true;
      return;
    }

    metaBadge.textContent = `${doc.chunk_count} chunks • ${doc.page_count}p`;
    metaBadge.classList.remove("hidden");
    reportBtn.disabled = false;

    const mode = state.summaryMode;
    let bodyText = "";
    if (mode === "short") {
      headingEl.textContent = "Summary:";
      bodyText = doc.short_summary || doc.status_message || "Click a mode chip or View Full Report to generate a Gemini summary.";
    } else if (mode === "detailed") {
      headingEl.textContent = "Detailed Summary:";
      bodyText = doc.detailed_summary || "Click to generate a detailed summary with Gemini.";
    } else if (mode === "key_points") {
      headingEl.textContent = "Key Points:";
      bodyText = doc.key_points && doc.key_points.length
        ? doc.key_points.map((pt) => `• ${pt}`).join("\n")
        : "Click to extract key bullet points with Gemini.";
    }

    if (doc.short_summary || doc.detailed_summary || (doc.key_points && doc.key_points.length)) {
      titleEl.textContent = "Analysis Completed!";
    } else {
      card.classList.add("analysis-empty");
      titleEl.textContent = "Indexed (Summary Pending)";
    }

    textEl.textContent = bodyText;
  }

  function renderWorkspaceDocContext() {
    const pill = $("#active-chat-doc-pill");
    const scope = $("#rag-scope-select").value;
    const doc = getActiveDoc();

    if (scope === "all" && state.documents.length > 0) {
      pill.textContent = `All Docs (${state.documents.length})`;
      pill.classList.remove("hidden");
    } else if (doc) {
      pill.textContent = doc.filename;
      pill.classList.remove("hidden");
    } else {
      pill.classList.add("hidden");
    }
  }

  async function switchSummaryMode(mode) {
    state.summaryMode = mode;
    $$("#summary-mode-chips .mini-chip").forEach((chip) => {
      chip.classList.toggle("active", chip.dataset.mode === mode);
    });

    const doc = getActiveDoc();
    if (!doc || doc.status === "ocr_required") {
      renderAnalysisCard();
      return;
    }

    const needsFetch =
      (mode === "short" && !doc.short_summary) ||
      (mode === "detailed" && !doc.detailed_summary) ||
      (mode === "key_points" && (!doc.key_points || !doc.key_points.length));

    if (!needsFetch) {
      renderAnalysisCard();
      return;
    }

    $("#analysis-status-title").textContent = "Generating Summary...";
    $("#analysis-summary-text").textContent = "Contacting Gemini to synthesize document content...";

    try {
      const res = await apiJson(`/api/summarize/${doc.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      });
      doc.short_summary = res.short_summary || doc.short_summary;
      doc.detailed_summary = res.detailed_summary || doc.detailed_summary;
      doc.key_points = res.key_points || doc.key_points;
      doc.definitions = res.definitions || doc.definitions;
      doc.conclusions = res.conclusions || doc.conclusions;
      doc.full_report = res.full_report || doc.full_report;
      renderAnalysisCard();
    } catch (err) {
      showToast(err.message, "error");
      renderAnalysisCard();
    }
  }

  async function deleteDocumentById(docId, filename) {
    try {
      await apiJson(`/api/documents/${docId}`, { method: "DELETE" });
      showToast(`Deleted "${filename}"`, "success");
      await loadDocuments();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function setUploadProgress(visible, pct = 0, label = "Uploading...") {
    const wrap = $("#upload-progress-wrap");
    if (!visible) {
      wrap.classList.add("hidden");
      $("#upload-progress-bar").style.width = "0%";
      return;
    }
    wrap.classList.remove("hidden");
    $("#upload-progress-text").textContent = label;
    $("#upload-progress-pct").textContent = `${Math.round(pct)}%`;
    $("#upload-progress-bar").style.width = `${Math.min(100, Math.max(0, pct))}%`;
  }

  async function handleFileSelection(file) {
    if (!file) return;
    const lower = file.name.toLowerCase();

    // Route images straight to the Image Analysis panel
    if (lower.endsWith(".jpg") || lower.endsWith(".jpeg") || lower.endsWith(".png")) {
      navigateTo("workspace");
      await setAndAnalyzeImageFile(file);
      return;
    }

    if (!lower.endsWith(".pdf")) {
      showToast("Unsupported file format. Upload a PDF document or JPG/PNG image.", "error");
      return;
    }

    setUploadProgress(true, 12, `Uploading ${file.name}...`);

    try {
      const result = await new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", "/api/documents/upload");

        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) {
            const pct = 10 + (ev.loaded / ev.total) * 55;
            setUploadProgress(true, pct, `Uploading ${file.name}...`);
          }
        };

        xhr.upload.onload = () => {
          setUploadProgress(true, 80, "Extracting pages & analyzing with Gemini...");
        };

        xhr.onload = () => {
          let payload = null;
          try {
            payload = JSON.parse(xhr.responseText);
          } catch {
            payload = null;
          }
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(payload);
          } else {
            reject(new Error((payload && payload.detail) || `Upload failed (${xhr.status})`));
          }
        };

        xhr.onerror = () => reject(new Error("Network error during file upload."));

        const formData = new FormData();
        formData.append("file", file);
        xhr.send(formData);
      });

      setUploadProgress(true, 100, "Complete!");
      setTimeout(() => setUploadProgress(false), 600);

      if (result && result.document) {
        state.activeDocId = result.document.id;
        state.summaryMode = "short";
        $$("#summary-mode-chips .mini-chip").forEach((c) => c.classList.toggle("active", c.dataset.mode === "short"));
        await loadDocuments();
        if (result.warning) {
          showToast(result.warning, "error");
        } else {
          showToast(`Processed "${result.document.filename}" (${result.document.page_count} pages).`, "success");
        }
      }
    } catch (err) {
      setUploadProgress(false);
      showToast(err.message, "error");
    }
  }

  /* ============================================================
     FULL REPORT MODAL
     ============================================================ */
  async function openFullReportModal(forceRegenerate = false) {
    const doc = getActiveDoc();
    if (!doc) {
      showToast("Please upload and select a PDF document first.", "error");
      return;
    }

    const modal = $("#report-modal");
    const body = $("#report-modal-body");
    $("#report-modal-title").textContent = `Full Analysis Report — ${doc.filename}`;
    $("#report-modal-subtitle").textContent = `${doc.page_count} pages • ${doc.chunk_count} indexed chunks`;
    modal.classList.remove("hidden");

    if (!forceRegenerate && doc.full_report && doc.detailed_summary) {
      state.reportData = doc;
      renderReportTab();
      return;
    }

    body.textContent = "Generating comprehensive structured report with Gemini... Please wait.";
    try {
      const res = await apiJson(`/api/summarize/${doc.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "full_report", force_regenerate: forceRegenerate }),
      });
      Object.assign(doc, res);
      state.reportData = doc;
      renderAnalysisCard();
      renderReportTab();
    } catch (err) {
      body.textContent = `Could not generate report: ${err.message}`;
      showToast(err.message, "error");
    }
  }

  function renderReportTab() {
    const body = $("#report-modal-body");
    const data = state.reportData;
    if (!data) return;

    const tab = state.activeReportTab;
    if (tab === "short") {
      body.textContent = data.short_summary || "No short summary available.";
    } else if (tab === "detailed") {
      body.textContent = data.detailed_summary || "No detailed summary available.";
    } else if (tab === "key_points") {
      body.textContent = data.key_points?.length
        ? data.key_points.map((x, i) => `${i + 1}. ${x}`).join("\n")
        : "No key points extracted.";
    } else if (tab === "definitions") {
      body.textContent = data.definitions?.length
        ? data.definitions.map((x) => `• ${x}`).join("\n")
        : "No definitions extracted.";
    } else if (tab === "conclusions") {
      body.textContent = data.conclusions || "No conclusions available.";
    } else {
      body.textContent = data.full_report || data.detailed_summary || data.short_summary || "No report generated yet.";
    }
  }

  /* ============================================================
     RAG CHATBOT
     ============================================================ */
  function formatAssistantHtml(rawText) {
    const lines = String(rawText || "").split(/\r?\n/);
    let html = "";
    let listItems = [];

    const flushList = () => {
      if (!listItems.length) return;
      html += '<ul class="assistant-check-list">';
      listItems.forEach((item) => {
        html += `<li><span class="green-check-box">✓</span><span>${formatInlineMarkdown(item)}</span></li>`;
      });
      html += "</ul>";
      listItems = [];
    };

    lines.forEach((line) => {
      const trimmed = line.trim();
      if (!trimmed) {
        flushList();
        return;
      }
      const bulletMatch = trimmed.match(/^(?:[-*•✓✔✅]|\d+[.)])\s+(.*)$/);
      if (bulletMatch) {
        listItems.push(bulletMatch[1]);
      } else {
        flushList();
        html += `<p>${formatInlineMarkdown(trimmed)}</p>`;
      }
    });
    flushList();
    return html || `<p>${formatInlineMarkdown(rawText)}</p>`;
  }

  function renderChatMessages() {
    const container = $("#chat-messages");
    container.innerHTML = "";

    if (!state.messages.length) {
      const welcome = document.createElement("div");
      welcome.className = "chat-welcome-state";
      welcome.id = "chat-welcome-state";
      welcome.innerHTML = `
        <div class="ai-avatar-circle">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M12 2L14.6 9.4L22 12L14.6 14.6L12 22L9.4 14.6L2 12L9.4 9.4L12 2Z" fill="#00E5FF"/></svg>
        </div>
        <div class="assistant-bubble">
          <p>Upload a PDF document and ask any question. I retrieve relevant document chunks via TF-IDF + cosine similarity and answer strictly from your uploaded documents with page citations.</p>
        </div>
      `;
      container.appendChild(welcome);
      return;
    }

    state.messages.forEach((msg) => {
      if (msg.role === "user") {
        const row = document.createElement("div");
        row.className = "user-msg-row";
        row.innerHTML = `
          <div class="user-bubble">
            <span class="user-bubble-icon">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
            </span>
            <span>${escapeHtml(msg.content)}</span>
          </div>
        `;
        container.appendChild(row);
      } else {
        const row = document.createElement("div");
        row.className = "assistant-msg-row";

        let sourcesHtml = "";
        if (msg.sources && msg.sources.length) {
          const seen = new Set();
          const chips = [];
          msg.sources.forEach((s) => {
            const key = `${s.filename}:${s.page_number}`;
            if (!seen.has(key)) {
              seen.add(key);
              chips.push(`<span class="source-chip" title="${escapeHtml(s.snippet)}">${escapeHtml(s.filename)} • Page ${s.page_number}</span>`);
            }
          });
          sourcesHtml = `<div class="sources-strip"><span class="sources-label">Sources:</span>${chips.join("")}</div>`;
        }

        row.innerHTML = `
          <div class="ai-avatar-circle">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M12 2L14.6 9.4L22 12L14.6 14.6L12 22L9.4 14.6L2 12L9.4 9.4L12 2Z" fill="#00E5FF"/></svg>
          </div>
          <div class="assistant-bubble">
            ${formatAssistantHtml(msg.content)}
            ${sourcesHtml}
            <div class="msg-actions">
              <button class="msg-action-btn js-copy-btn" type="button" title="Copy response" aria-label="Copy response">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>
              </button>
              <button class="msg-action-btn js-like-btn ${msg.feedback === "like" ? "active-like" : ""}" type="button" title="Like response" aria-label="Like response">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2h0a3.13 3.13 0 0 1 3 3.88Z"/></svg>
              </button>
              <button class="msg-action-btn js-dislike-btn ${msg.feedback === "dislike" ? "active-dislike" : ""}" type="button" title="Dislike response" aria-label="Dislike response">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22h0a3.13 3.13 0 0 1-3-3.88Z"/></svg>
              </button>
              <button class="msg-action-btn js-download-btn" type="button" title="Download response" aria-label="Download response">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              </button>
            </div>
          </div>
        `;

        row.querySelector(".js-copy-btn").addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(msg.content);
            showToast("Response copied to clipboard.", "success");
          } catch {
            showToast("Clipboard copy permission unavailable.", "error");
          }
        });

        row.querySelector(".js-like-btn").addEventListener("click", () => toggleFeedback(msg, "like"));
        row.querySelector(".js-dislike-btn").addEventListener("click", () => toggleFeedback(msg, "dislike"));
        row.querySelector(".js-download-btn").addEventListener("click", () => {
          const citations = (msg.sources || [])
            .map((s) => `- ${s.filename} (Page ${s.page_number})`)
            .join("\n");
          const exportText = citations ? `${msg.content}\n\nSources:\n${citations}` : msg.content;
          triggerDownload(`assistant-response-${msg.id || Date.now()}.txt`, exportText);
          showToast("Downloaded response.", "success");
        });

        container.appendChild(row);
      }
    });

    container.scrollTop = container.scrollHeight;
  }

  async function toggleFeedback(msg, kind) {
    if (!msg.id) return;
    const nextValue = msg.feedback === kind ? null : kind;
    try {
      const updated = await apiJson(`/api/chat/messages/${msg.id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback: nextValue }),
      });
      msg.feedback = updated.feedback;
      renderChatMessages();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function appendChatLoadingIndicator(question) {
    const container = $("#chat-messages");
    const welcome = $("#chat-welcome-state");
    if (welcome) welcome.remove();

    const userRow = document.createElement("div");
    userRow.className = "user-msg-row";
    userRow.innerHTML = `
      <div class="user-bubble">
        <span class="user-bubble-icon">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
        </span>
        <span>${escapeHtml(question)}</span>
      </div>
    `;
    container.appendChild(userRow);

    const loadingRow = document.createElement("div");
    loadingRow.className = "assistant-msg-row js-chat-loading";
    loadingRow.innerHTML = `
      <div class="ai-avatar-circle">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M12 2L14.6 9.4L22 12L14.6 14.6L12 22L9.4 14.6L2 12L9.4 9.4L12 2Z" fill="#00E5FF"/></svg>
      </div>
      <div class="assistant-bubble">
        <div class="typing-dots"><span></span><span></span><span></span></div>
      </div>
    `;
    container.appendChild(loadingRow);
    container.scrollTop = container.scrollHeight;
  }

  async function sendRagQuestion(questionText) {
    const clean = (questionText || "").trim();
    if (!clean || state.isSendingChat) return;

    state.isSendingChat = true;
    $("#workspace-send-btn").disabled = true;
    $("#home-send-btn").disabled = true;

    appendChatLoadingIndicator(clean);

    const scope = $("#rag-scope-select").value;
    const payload = {
      message: clean,
      conversation_id: state.activeConversationId,
      document_id: scope === "selected" ? state.activeDocId : null,
      document_ids: scope === "all" && state.documents.length ? state.documents.map((d) => d.id) : null,
    };

    try {
      const res = await apiJson("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      state.activeConversationId = res.conversation_id;
      state.messages.push(res.user_message, res.assistant_message);
      renderChatMessages();
    } catch (err) {
      showToast(err.message, "error");
      // Remove loading bubble and restore message list cleanly
      renderChatMessages();
    } finally {
      state.isSendingChat = false;
      $("#workspace-send-btn").disabled = false;
      $("#home-send-btn").disabled = false;
    }
  }

  /* ============================================================
     IMAGE ANALYSIS
     ============================================================ */
  function setImagePrompt(promptText) {
    const clean = (promptText || "").trim() || "Describe this image and its key elements.";
    $("#image-prompt-input").value = clean;
    $("#image-active-prompt-text").textContent = clean;
    $$(".img-chip").forEach((chip) => {
      chip.classList.toggle("active", chip.dataset.imgPrompt === clean);
    });
  }

  async function setAndAnalyzeImageFile(file) {
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".jpg") && !lower.endsWith(".jpeg") && !lower.endsWith(".png")) {
      showToast("Image Analysis supports JPG, JPEG, and PNG files only.", "error");
      return;
    }

    if (state.selectedImageUrl) {
      URL.revokeObjectURL(state.selectedImageUrl);
    }
    state.selectedImageFile = file;
    state.selectedImageUrl = URL.createObjectURL(file);

    const imgEl = $("#image-preview-img");
    imgEl.src = state.selectedImageUrl;
    imgEl.classList.remove("hidden");
    $("#image-empty-placeholder").classList.add("hidden");

    await runImageAnalysis();
  }

  async function runImageAnalysis() {
    if (!state.selectedImageFile) {
      showToast("Please upload a JPG or PNG image first.", "error");
      return;
    }
    if (state.isAnalyzingImage) return;

    const prompt = ($("#image-prompt-input").value || "").trim() || "Describe this image and its key elements.";
    setImagePrompt(prompt);

    state.isAnalyzingImage = true;
    $("#analyze-image-btn").disabled = true;
    const outputEl = $("#image-analysis-output");
    outputEl.innerHTML = `<div class="typing-dots"><span></span><span></span><span></span></div>`;

    try {
      const formData = new FormData();
      formData.append("file", state.selectedImageFile);
      formData.append("prompt", prompt);

      const res = await apiJson("/api/images/analyze", {
        method: "POST",
        body: formData,
      });

      outputEl.innerHTML = formatImageAnalysisHtml(res.analysis);
    } catch (err) {
      outputEl.innerHTML = `<p style="color:#FDA4AF;">${escapeHtml(err.message)}</p>`;
      showToast(err.message, "error");
    } finally {
      state.isAnalyzingImage = false;
      $("#analyze-image-btn").disabled = false;
    }
  }

  function formatImageAnalysisHtml(raw) {
    const lines = String(raw || "").split(/\r?\n/);
    let html = "";
    let bullets = [];

    const flush = () => {
      if (!bullets.length) return;
      html += '<ul class="green-dot-list">';
      bullets.forEach((b) => {
        html += `<li><span>${formatInlineMarkdown(b)}</span></li>`;
      });
      html += "</ul>";
      bullets = [];
    };

    lines.forEach((line) => {
      const t = line.trim();
      if (!t) {
        flush();
        return;
      }
      const m = t.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (m) {
        bullets.push(m[1]);
      } else {
        flush();
        html += `<p>${formatInlineMarkdown(t)}</p>`;
      }
    });
    flush();
    return html || `<p>${formatInlineMarkdown(raw)}</p>`;
  }

  /* ============================================================
     CHAT HISTORY PAGE
     ============================================================ */
  async function loadHistoryList() {
    try {
      const convos = await apiJson("/api/history");
      state.conversations = Array.isArray(convos) ? convos : [];
      renderHistoryList();
    } catch (err) {
      showToast(`Failed to load chat history: ${err.message}`, "error");
    }
  }

  function renderHistoryList() {
    const container = $("#history-list");
    const filter = ($("#history-search-input").value || "").trim().toLowerCase();
    container.innerHTML = "";

    const items = state.conversations.filter((c) => c.title.toLowerCase().includes(filter));

    if (!items.length) {
      container.innerHTML = `
        <div class="panel-card settings-card">
          <h3>No Conversations Found</h3>
          <p class="settings-note">Start chatting with your documents in the workspace and your conversations will be saved automatically in SQLite.</p>
        </div>
      `;
      return;
    }

    items.forEach((c) => {
      const card = document.createElement("div");
      card.className = "history-card";
      card.innerHTML = `
        <div>
          <h3 class="history-card-title">${escapeHtml(c.title)}</h3>
          <div class="history-card-meta">${formatDate(c.updated_at)} • ${c.message_count} messages</div>
        </div>
        <p class="history-card-preview">${escapeHtml(c.last_message_preview || "No messages yet.")}</p>
        <div class="history-card-actions">
          <button class="view-report-btn js-open-convo" type="button">Open Conversation</button>
          <button class="danger-btn js-del-convo" type="button">Delete</button>
        </div>
      `;

      card.querySelector(".js-open-convo").addEventListener("click", () => openConversation(c.id));
      card.querySelector(".js-del-convo").addEventListener("click", () => deleteConversation(c.id));
      container.appendChild(card);
    });
  }

  async function openConversation(conversationId) {
    try {
      const detail = await apiJson(`/api/history/${conversationId}`);
      state.activeConversationId = detail.id;
      state.messages = detail.messages || [];
      if (detail.document_id && state.documents.some((d) => d.id === detail.document_id)) {
        state.activeDocId = detail.document_id;
        renderDocumentList();
        renderAnalysisCard();
      }
      navigateTo("workspace");
      renderChatMessages();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function deleteConversation(conversationId) {
    try {
      await apiJson(`/api/history/${conversationId}`, { method: "DELETE" });
      if (state.activeConversationId === conversationId) {
        state.activeConversationId = null;
        state.messages = [];
        renderChatMessages();
      }
      showToast("Conversation deleted.", "success");
      await loadHistoryList();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* ============================================================
     SETTINGS PAGE
     ============================================================ */
  async function loadSettings() {
    const [settingsData, healthData] = await Promise.all([
      apiJson("/api/settings").catch(() => null),
      checkHealth(),
    ]);

    if (settingsData) {
      $("#set-app-name").textContent = settingsData.app_name;
      $("#set-app-env").textContent = settingsData.app_env;
      $("#set-gemini-model").textContent = settingsData.gemini_model;
      $("#set-storage-backend").textContent = settingsData.storage_backend;
      $("#set-max-upload").textContent = `${settingsData.max_upload_size_mb} MB`;
      $("#set-api-status").textContent = settingsData.api_configured ? "Configured" : "Not Configured";
      $("#set-api-status").style.color = settingsData.api_configured ? "#00D99A" : "#FDA4AF";
      $("#set-masked-key").textContent = settingsData.masked_api_key;
      $("#set-doc-count").textContent = String(settingsData.document_count);
      $("#set-conv-count").textContent = String(settingsData.conversation_count);
    }

    $("#set-backend-health").textContent = healthData ? `Online (DB: ${healthData.database})` : "Offline";
  }

  function applyTheme(themeName) {
    document.body.classList.remove("theme-default", "theme-midnight");
    document.body.classList.add(themeName === "midnight" ? "theme-midnight" : "theme-default");
    localStorage.setItem("genai_assistant_theme", themeName);
    $$(".theme-choice").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.theme === themeName);
    });
  }

  /* ============================================================
     HOME ACTIONS
     ============================================================ */
  async function handleHomeSend() {
    const input = $("#home-chat-input");
    const text = (input.value || "").trim();
    const pendingFile = state.homePendingFile;

    if (pendingFile) {
      state.homePendingFile = null;
      $("#home-attachment-badge").classList.add("hidden");
      navigateTo("workspace");
      await handleFileSelection(pendingFile);
    }

    if (!text) {
      if (pendingFile) return;
      showToast("Type a question or choose a suggested prompt.", "info");
      return;
    }

    input.value = "";
    navigateTo("workspace");
    await sendRagQuestion(text);
  }

  async function handleSuggestedPrompt(promptText) {
    const doc = getActiveDoc();
    if (promptText === "Generate a report" && doc) {
      navigateTo("workspace");
      await openFullReportModal(false);
      return;
    }
    if (promptText === "Summarize this document" && doc) {
      navigateTo("workspace");
      await switchSummaryMode("detailed");
      return;
    }
    $("#home-chat-input").value = promptText;
    await handleHomeSend();
  }

  /* ============================================================
     EVENT WIRING
     ============================================================ */
  function bindEvents() {
    // Sidebar navigation
    $$(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.page));
    });

    $$("[data-nav]").forEach((el) => {
      el.addEventListener("click", () => navigateTo(el.dataset.nav));
    });

    $("#sidebar-open-btn").addEventListener("click", openMobileSidebar);
    $("#sidebar-close-btn").addEventListener("click", closeMobileSidebar);
    $("#sidebar-backdrop").addEventListener("click", closeMobileSidebar);

    // Home feature cards
    $("#fc-upload").addEventListener("click", () => navigateTo("workspace"));
    $("#fc-ask").addEventListener("click", () => {
      navigateTo("workspace");
      $("#workspace-chat-input").focus();
    });
    $("#fc-insights").addEventListener("click", async () => {
      navigateTo("workspace");
      if (getActiveDoc()) {
        await openFullReportModal(false);
      }
    });
    $("#fc-cloud").addEventListener("click", () => navigateTo("about"));

    // Home suggested prompts & input
    $$(".suggested-pills .pill-prompt").forEach((btn) => {
      btn.addEventListener("click", () => handleSuggestedPrompt(btn.dataset.prompt));
    });

    $("#home-file-input").addEventListener("change", (e) => {
      const f = e.target.files[0];
      if (!f) return;
      state.homePendingFile = f;
      const badge = $("#home-attachment-badge");
      badge.textContent = `Attached: ${f.name} (${formatBytes(f.size)})`;
      badge.classList.remove("hidden");
      e.target.value = "";
    });

    $("#home-send-btn").addEventListener("click", handleHomeSend);
    $("#home-chat-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleHomeSend();
      }
    });

    // Workspace Dropzone & File Picker (native <input type="file"> overlay handles click & drop directly)
    const dropzone = $("#dropzone");
    const fileInput = $("#workspace-file-input");

    fileInput.addEventListener("change", (e) => {
      const f = e.target.files[0];
      if (f) handleFileSelection(f);
      e.target.value = "";
    });

    ["dragenter", "dragover"].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      dropzone.addEventListener(evt, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });
    dropzone.addEventListener("drop", (e) => {
      const f = e.dataTransfer?.files?.[0];
      if (f) handleFileSelection(f);
    });

    // Summary mode & Report modal
    $$("#summary-mode-chips .mini-chip").forEach((chip) => {
      chip.addEventListener("click", () => switchSummaryMode(chip.dataset.mode));
    });
    $("#rag-scope-select").addEventListener("change", renderWorkspaceDocContext);

    $("#view-full-report-btn").addEventListener("click", () => openFullReportModal(false));
    $("#close-report-modal").addEventListener("click", () => $("#report-modal").classList.add("hidden"));
    $("#report-modal").addEventListener("click", (e) => {
      if (e.target === $("#report-modal")) $("#report-modal").classList.add("hidden");
    });
    $("#regenerate-report-btn").addEventListener("click", () => openFullReportModal(true));
    $("#download-report-btn").addEventListener("click", () => {
      const data = state.reportData;
      if (!data) return;
      const content = data.full_report || data.detailed_summary || data.short_summary || "";
      triggerDownload(`${data.filename.replace(/\.pdf$/i, "")}_report.md`, content);
      showToast("Report downloaded.", "success");
    });
    $$(".report-tab").forEach((tabBtn) => {
      tabBtn.addEventListener("click", () => {
        state.activeReportTab = tabBtn.dataset.reportTab;
        $$(".report-tab").forEach((t) => t.classList.toggle("active", t === tabBtn));
        renderReportTab();
      });
    });

    // RAG Chatbot controls
    $("#workspace-send-btn").addEventListener("click", () => {
      const input = $("#workspace-chat-input");
      const val = input.value;
      input.value = "";
      sendRagQuestion(val);
    });
    $("#workspace-chat-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        const input = $("#workspace-chat-input");
        const val = input.value;
        input.value = "";
        sendRagQuestion(val);
      }
    });
    $("#new-chat-btn").addEventListener("click", () => {
      state.activeConversationId = null;
      state.messages = [];
      renderChatMessages();
      $("#workspace-chat-input").focus();
    });

    // Image Analysis controls (native <input type="file"> overlay + label)
    const imgBox = $("#image-preview-box");
    const imgInput = $("#image-file-input");

    imgInput.addEventListener("change", (e) => {
      const f = e.target.files[0];
      if (f) setAndAnalyzeImageFile(f);
      e.target.value = "";
    });
    ["dragenter", "dragover"].forEach((evt) => {
      imgBox.addEventListener(evt, (e) => {
        e.preventDefault();
        imgBox.style.borderColor = "#00CFFF";
      });
    });
    ["dragleave", "drop"].forEach((evt) => {
      imgBox.addEventListener(evt, (e) => {
        e.preventDefault();
        imgBox.style.borderColor = "";
      });
    });
    imgBox.addEventListener("drop", (e) => {
      const f = e.dataTransfer?.files?.[0];
      if (f) setAndAnalyzeImageFile(f);
    });

    $$(".img-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        setImagePrompt(chip.dataset.imgPrompt);
        if (state.selectedImageFile) {
          runImageAnalysis();
        }
      });
    });

    $("#analyze-image-btn").addEventListener("click", runImageAnalysis);
    $("#image-prompt-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runImageAnalysis();
      }
    });

    // History controls
    $("#history-search-input").addEventListener("input", renderHistoryList);
    $("#history-new-chat-btn").addEventListener("click", () => {
      state.activeConversationId = null;
      state.messages = [];
      navigateTo("workspace");
      renderChatMessages();
      $("#workspace-chat-input").focus();
    });

    // Settings controls
    $("#refresh-settings-btn").addEventListener("click", loadSettings);
    $$(".theme-choice").forEach((btn) => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.theme));
    });

    $("#clear-history-btn").addEventListener("click", async () => {
      try {
        const res = await apiJson("/api/history", { method: "DELETE" });
        state.activeConversationId = null;
        state.messages = [];
        state.conversations = [];
        renderChatMessages();
        showToast(res.detail, "success");
        await loadSettings();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    $("#clear-documents-btn").addEventListener("click", async () => {
      try {
        const res = await apiJson("/api/documents", { method: "DELETE" });
        state.documents = [];
        state.activeDocId = null;
        renderDocumentList();
        renderAnalysisCard();
        renderWorkspaceDocContext();
        showToast(res.detail, "success");
        await loadSettings();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  /* ============================================================
     INIT
     ============================================================ */
  async function init() {
    const savedTheme = localStorage.getItem("genai_assistant_theme") || "default";
    applyTheme(savedTheme);
    bindEvents();

    // Support URL hash for direct screen inspection (#home, #workspace, #history, #settings, #about)
    const syncHashRoute = () => {
      const hashPage = (window.location.hash || "").replace(/^#/, "");
      if (["home", "workspace", "history", "settings", "about"].includes(hashPage)) {
        navigateTo(hashPage);
      }
    };
    window.addEventListener("hashchange", syncHashRoute);
    syncHashRoute();

    await Promise.all([checkHealth(), loadDocuments()]);
    setInterval(checkHealth, 25000);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
