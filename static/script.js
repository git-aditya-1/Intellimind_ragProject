// ══════════════════════════════════════════ WELCOME → APP TRANSITION
window.addEventListener("load", () => {
  const welcomeScreen = document.getElementById("welcome-screen");
  const mainApp       = document.getElementById("main-app");

  setTimeout(() => {
    welcomeScreen.classList.add("fade-out");
    setTimeout(() => {
      welcomeScreen.style.display = "none";
      mainApp.classList.remove("hidden");
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          mainApp.classList.add("visible");
          loadYears();   // load year buttons after app appears
        });
      });
    }, 800);
  }, 4000);
});

// ══════════════════════════════════════════ STATE
let activeYear = "all";

// ══════════════════════════════════════════ ELEMENTS
const chatWindow   = document.getElementById("chat-window");
const input        = document.getElementById("question-input");
const sendBtn      = document.getElementById("send-btn");
const historyBtn   = document.getElementById("history-btn");
const clearBtn     = document.getElementById("clear-btn");
const historyPanel = document.getElementById("history-panel");
const historyList  = document.getElementById("history-list");
const modal        = document.getElementById("modal");
const modalClose   = document.getElementById("modal-close");
const modalContent = document.getElementById("modal-content");
const yearList     = document.getElementById("year-list");

// ══════════════════════════════════════════ LOAD YEAR BUTTONS
async function loadYears() {
  try {
    const resp  = await fetch("/api/years");
    const years = await resp.json();
    yearList.innerHTML = "";

    if (!years.length) {
      yearList.innerHTML = "<p class='year-loading'>No CIL reports ingested yet.</p>";
      return;
    }

    // Show newest first
    [...years].reverse().forEach(year => {
      const btn = document.createElement("button");
      btn.className    = "year-btn";
      btn.dataset.year = year;
      btn.textContent  = `FY ${year}`;
      btn.addEventListener("click", () => selectYear(btn, year));
      yearList.appendChild(btn);
    });
  } catch (e) {
    yearList.innerHTML = "<p class='year-loading'>Could not load years.</p>";
  }
}

// ══════════════════════════════════════════ YEAR SELECTION
function selectYear(clickedBtn, year) {
  document.querySelectorAll(".year-btn").forEach(b => b.classList.remove("active"));
  clickedBtn.classList.add("active");
  activeYear = year;
}

// Attach to static year buttons
document.querySelectorAll(".year-btn").forEach(btn => {
  btn.addEventListener("click", () => selectYear(btn, btn.dataset.year));
});

// ══════════════════════════════════════════ CLEAN TEXT
function cleanText(text) {
  return text
    .replace(/#{1,6}\s*/g, "")
    .replace(/\*{1,3}([^*]+)\*{1,3}/g, "$1")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/^\s*\*\s+/gm, "")
    .replace(/`{1,3}([^`]*)`{1,3}/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/_([^_]+)_/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\n{3,}/g, "\n\n")
    // SECL wrong expansions
    .replace(/Sterlite Copper Limited/gi,               "South Eastern Coalfields Limited")
    .replace(/Steel Authority of India Limited/gi,      "South Eastern Coalfields Limited")
    .replace(/State Electricity Corporation Limited/gi, "South Eastern Coalfields Limited")
    .replace(/South Eastern Coal Limited/gi,            "South Eastern Coalfields Limited")
    // MCL wrong expansions
    .replace(/Mahanagar Coalfields Limited/gi,   "Mahanadi Coalfields Limited")
    .replace(/Mahanagar Coal Limited/gi,         "Mahanadi Coalfields Limited")
    .replace(/Maharashtra Coalfields Limited/gi, "Mahanadi Coalfields Limited")
    // ECL wrong expansions
    .replace(/Eastern Coal Limited/gi,    "Eastern Coalfields Limited")
    .replace(/Electrochemical Limited/gi, "Eastern Coalfields Limited")
    // NCL wrong expansions
    .replace(/National Chemical Laboratory/gi, "Northern Coalfields Limited")
    .replace(/National Coalfields Limited/gi,  "Northern Coalfields Limited")
    // WCL wrong expansions
    .replace(/Western Coal Limited/gi,    "Western Coalfields Limited")
    .replace(/West Coalfields Limited/gi, "Western Coalfields Limited")
    // CCL wrong expansions
    .replace(/Central Coal Limited/gi,   "Central Coalfields Limited")
    // BCCL wrong expansions
    .replace(/Bharat Coal Coke Limited/gi, "Bharat Coking Coal Limited")
    .trim();
}

// ══════════════════════════════════════════ EXTRACT PDF% FROM STREAM
/**
 * The server appends __PDF_PCT__85__15__END_PCT__ at end of stream.
 * We extract it and remove it from the displayed text.
 */
function extractPdfPct(rawText) {
  const pattern = /__PDF_PCT__(\d+)__(\d+)__END_PCT__/;
  const match   = rawText.match(pattern);
  if (match) {
    const pdfPct      = parseInt(match[1], 10);
    const modelPct    = parseInt(match[2], 10);
    const cleanAnswer = rawText.replace(pattern, "").trim();
    return { pdfPct, modelPct, cleanAnswer };
  }
  return { pdfPct: null, modelPct: null, cleanAnswer: rawText.trim() };
}

// ══════════════════════════════════════════ BUILD SOURCE FOOTER
function buildSourceFooter(sources, pdfPct, modelPct) {
  const div = document.createElement("div");
  div.className = "source-footer";

  const pdfLabels = [...new Set(sources.map(s => s.label || s.code))]
    .map(l => `<span class="tag">${l}</span>`)
    .join(" ");

  const barHtml = (pdfPct !== null) ? `
    <div class="source-bar-wrap">
      <div class="source-bar">
        <div class="source-bar-pdf"   style="width:${pdfPct}%"></div>
        <div class="source-bar-model" style="width:${modelPct}%"></div>
      </div>
      <div class="source-bar-labels">
        <span class="bar-label-pdf">PDF ${pdfPct}%</span>
        <span class="bar-label-model">Model ${modelPct}%</span>
      </div>
    </div>` : "";

  div.innerHTML = `
    <div class="source-pdfs">Sources: ${pdfLabels}</div>
    ${barHtml}`;

  return div;
}

// ══════════════════════════════════════════ HISTORY SIDEBAR
historyBtn.addEventListener("click", () => {
  historyPanel.classList.toggle("open");
  if (historyPanel.classList.contains("open")) loadHistory();
});

// ══════════════════════════════════════════ CLEAR ALL
clearBtn.addEventListener("click", async () => {
  if (!confirm("Clear all saved chat history?")) return;
  await fetch("/api/history/clear", { method: "POST" });
  chatWindow.innerHTML = `
    <div class="chat-welcome">
      <h2>Welcome! Ask me anything about Coal India.</h2>
      <p>Examples:</p>
      <ul>
        <li>"What is MCL's total coal production?"</li>
        <li>"Compare FY 2017-18 and FY 2022-23 annual reports"</li>
        <li>"How can BCCL overcome its losses?"</li>
        <li>"Which subsidiary is most profitable?"</li>
        <li>"What was CIL's total revenue in 2021-22?"</li>
      </ul>
    </div>`;
  historyList.innerHTML = "";
});

// ══════════════════════════════════════════ LOAD HISTORY
async function loadHistory() {
  const resp = await fetch("/api/history");
  const data = await resp.json();
  historyList.innerHTML = "";

  if (!data.length) {
    historyList.innerHTML = "<p style='color:var(--muted);font-size:13px;'>No history yet.</p>";
    return;
  }

  [...data].reverse().forEach(item => {
    const div = document.createElement("div");
    div.className = "history-item";
    const tags = [...new Set((item.sources || []).map(s => s.label || s.code))]
      .map(c => `<span class="tag">${c}</span>`).join("");
    div.innerHTML = `
      <div class="h-time">${item.timestamp}</div>
      <div class="h-q">${item.question}</div>
      <div class="h-tags">${tags}</div>`;
    div.addEventListener("click", () => showModal(item));
    historyList.appendChild(div);
  });
}

// ══════════════════════════════════════════ MODAL
function showModal(item) {
  const tags = [...new Set((item.sources || []).map(s => s.label || s.code))]
    .map(c => `<span class="tag">${c}</span>`).join(" ");

  const pdfPct   = item.pdf_pct   ?? null;
  const modelPct = item.model_pct ?? null;

  const barHtml = (pdfPct !== null) ? `
    <div class="m-bar">
      <div class="source-bar">
        <div class="source-bar-pdf"   style="width:${pdfPct}%"></div>
        <div class="source-bar-model" style="width:${modelPct}%"></div>
      </div>
      <div class="source-bar-labels">
        <span class="bar-label-pdf">PDF ${pdfPct}%</span>
        <span class="bar-label-model">Model ${modelPct}%</span>
      </div>
    </div>` : "";

  modalContent.innerHTML = `
    <div class="m-time">${item.timestamp} &nbsp; ${tags}</div>
    <div class="m-q">Q: ${item.question}</div>
    <div class="m-a">${cleanText(item.answer || "")}</div>
    ${barHtml}`;

  modal.classList.remove("hidden");
}

modalClose.addEventListener("click", () => modal.classList.add("hidden"));
modal.addEventListener("click", e => {
  if (e.target === modal) modal.classList.add("hidden");
});

// ══════════════════════════════════════════ CHAT HELPERS
function removeWelcome() {
  const w = chatWindow.querySelector(".chat-welcome");
  if (w) w.remove();
}

function addMessage(role, text) {
  removeWelcome();
  const div = document.createElement("div");
  div.className   = `msg ${role}`;
  div.textContent = role === "bot" ? cleanText(text) : text;
  chatWindow.appendChild(div);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return div;
}

// ══════════════════════════════════════════ SEND QUESTION
async function sendQuestion() {
  const question = input.value.trim();
  if (!question) return;

  addMessage("user", question);
  input.value      = "";
  sendBtn.disabled = true;
  removeWelcome();

  const botDiv = document.createElement("div");
  botDiv.className   = "msg bot";
  botDiv.textContent = "Thinking...";
  chatWindow.appendChild(botDiv);
  chatWindow.scrollTop = chatWindow.scrollHeight;

  try {
    const resp = await fetch("/api/chat_stream", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ question, year_filter: activeYear }),
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      botDiv.remove();
      addMessage("error", err.error || "Something went wrong.");
      return;
    }

    let sources = [];
    try { sources = JSON.parse(resp.headers.get("X-Sources") || "[]"); } catch (_) {}

    const reader   = resp.body.getReader();
    const decoder  = new TextDecoder();
    let rawText    = "";
    botDiv.textContent = "";

    // Stream live — hide the __PDF_PCT__ token while streaming
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      rawText += decoder.decode(value, { stream: true });
      const { cleanAnswer } = extractPdfPct(rawText);
      botDiv.textContent    = cleanText(cleanAnswer);
      chatWindow.scrollTop  = chatWindow.scrollHeight;
    }

    // Final parse — get PDF% and clean answer
    const { pdfPct, modelPct, cleanAnswer } = extractPdfPct(rawText);
    botDiv.textContent = cleanText(cleanAnswer);

    // Append source footer with PDF names + percentage bar
    const footer = buildSourceFooter(sources, pdfPct, modelPct);
    botDiv.appendChild(footer);
    chatWindow.scrollTop = chatWindow.scrollHeight;

    if (historyPanel.classList.contains("open")) loadHistory();

  } catch (err) {
    botDiv.remove();
    addMessage("error", "Could not reach the server. Is app.py running?");
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
}

// ══════════════════════════════════════════ EVENT LISTENERS
sendBtn.addEventListener("click", sendQuestion);
input.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendQuestion();
  }
});