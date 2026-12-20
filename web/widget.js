(function () {
  if (window.__ISI_CHAT_WIDGET_LOADED__) return;
  window.__ISI_CHAT_WIDGET_LOADED__ = true;

  const currentScript = document.currentScript;
  const API_BASE = (currentScript && currentScript.getAttribute("data-api")) || "";
  const STORAGE_KEY = "isi_chat_session_id";

  let sessionId = localStorage.getItem(STORAGE_KEY) || null;
  let isOpen = false;
  let isSending = false;

  // Inject isolated styles
  const style = document.createElement("style");
  style.textContent = `
    #isi-chat-btn {
      position: fixed;
      bottom: 22px;
      left: 22px;
      z-index: 99999;
      width: 58px;
      height: 58px;
      border-radius: 50%;
      border: none;
      background: #0f3d2e;
      color: #fff;
      font-size: 24px;
      cursor: pointer;
      box-shadow: 0 8px 24px rgba(15, 61, 46, 0.35);
      display: flex;
      align-items: center;
      justify-content: center;
      transition: transform 0.15s ease;
    }
    #isi-chat-btn:hover { transform: scale(1.06); }

    #isi-chat-box {
      position: fixed;
      bottom: 92px;
      left: 22px;
      z-index: 99999;
      width: 370px;
      max-width: calc(100vw - 32px);
      height: 530px;
      max-height: calc(100vh - 120px);
      background: #ffffff;
      border-radius: 16px;
      box-shadow: 0 12px 40px rgba(15, 23, 42, 0.22);
      display: none;
      flex-direction: column;
      overflow: hidden;
      font-family: "Segoe UI", Tahoma, Arial, sans-serif;
      direction: rtl;
    }
    #isi-chat-box.open { display: flex; }

    #isi-chat-header {
      background: #0f3d2e;
      color: #fff;
      padding: 14px 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    #isi-chat-header .title {
      font-size: 14px;
      font-weight: 700;
    }
    #isi-chat-header .sub {
      font-size: 11px;
      opacity: 0.85;
      margin-top: 2px;
    }
    #isi-chat-header button {
      background: rgba(255, 255, 255, 0.15);
      color: #fff;
      border: none;
      border-radius: 8px;
      padding: 5px 9px;
      cursor: pointer;
      font-size: 12px;
      margin-right: 6px;
    }
    #isi-chat-header button:hover { background: rgba(255, 255, 255, 0.28); }

    #isi-chat-messages {
      flex: 1;
      padding: 14px;
      overflow-y: auto;
      background: #f8fafc;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .isi-msg {
      max-width: 85%;
      padding: 10px 13px;
      border-radius: 14px;
      font-size: 14px;
      line-height: 1.6;
      white-space: pre-wrap;
      word-wrap: break-word;
    }
    .isi-msg.user {
      align-self: flex-start;
      background: #0f3d2e;
      color: #fff;
      border-bottom-right-radius: 4px;
    }
    .isi-msg.bot {
      align-self: flex-end;
      background: #ffffff;
      color: #1e293b;
      border: 1px solid #e2e8f0;
      border-bottom-left-radius: 4px;
      white-space: normal;
    }
    .isi-msg.bot p {
      margin: 0 0 8px;
    }
    .isi-msg.bot p:last-child {
      margin-bottom: 0;
    }
    .isi-msg.bot ul,
    .isi-msg.bot ol {
      margin: 4px 0 8px;
      padding-inline-start: 20px;
    }
    .isi-msg.bot li {
      margin-bottom: 4px;
    }
    .isi-msg.bot a {
      color: #0f3d2e;
      text-decoration: underline;
      word-break: break-all;
    }
    .isi-msg.bot code {
      background: #f1f5f9;
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 13px;
    }
    .isi-msg.status {
      color: #64748b;
      font-style: italic;
    }
    .isi-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 4px;
    }
    .isi-chip {
      background: #ecfdf5;
      color: #065f46;
      border: 1px solid #a7f3d0;
      border-radius: 999px;
      padding: 5px 10px;
      font-size: 12px;
      cursor: pointer;
    }
    .isi-chip:hover { background: #d1fae5; }

    #isi-chat-form {
      display: flex;
      gap: 8px;
      padding: 10px;
      border-top: 1px solid #e2e8f0;
      background: #fff;
    }
    #isi-chat-input {
      flex: 1;
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      padding: 9px 12px;
      font-size: 14px;
      outline: none;
      font-family: inherit;
    }
    #isi-chat-input:focus { border-color: #0f3d2e; }
    #isi-chat-send {
      background: #0f3d2e;
      color: #fff;
      border: none;
      border-radius: 10px;
      padding: 0 16px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }
    #isi-chat-send:disabled { opacity: 0.5; cursor: not-allowed; }
  `;
  document.head.appendChild(style);

  // Build DOM
  const btn = document.createElement("button");
  btn.id = "isi-chat-btn";
  btn.title = "مساعد معهد نظم المعلومات (ISI)";
  btn.textContent = "💬";

  const box = document.createElement("div");
  box.id = "isi-chat-box";
  box.innerHTML = `
    <div id="isi-chat-header">
      <div>
        <div class="title">مساعد معهد نظم المعلومات (ISI)</div>
        <div class="sub">استعلام عن الدورات والأسعار والحجز</div>
      </div>
      <div>
        <button id="isi-chat-reset" type="button" title="محادثة جديدة">جديد</button>
        <button id="isi-chat-close" type="button" title="إغلاق">✕</button>
      </div>
    </div>
    <div id="isi-chat-messages"></div>
    <form id="isi-chat-form">
      <input id="isi-chat-input" type="text" dir="auto" placeholder="اكتب سؤالك بالعربي أو الإنجليزي..." autocomplete="off" />
      <button id="isi-chat-send" type="submit">إرسال</button>
    </form>
  `;

  document.body.appendChild(btn);
  document.body.appendChild(box);

  const messagesEl = box.querySelector("#isi-chat-messages");
  const formEl = box.querySelector("#isi-chat-form");
  const inputEl = box.querySelector("#isi-chat-input");
  const sendEl = box.querySelector("#isi-chat-send");
  const closeEl = box.querySelector("#isi-chat-close");
  const resetEl = box.querySelector("#isi-chat-reset");

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatInline(text) {
    let html = escapeHtml(text);
    // Markdown links: [label](https://...)
    html = html.replace(
      /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
    );
    // Bare URLs (not already inside an href="...")
    html = html.replace(
      /(^|[^"'>])(https?:\/\/[^\s<)]+)/g,
      '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>'
    );
    // Inline code
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    // Bold (**text**)
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return html;
  }

  function renderMarkdown(md) {
    const lines = md.replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let listType = null; // "ul" | "ol" | null

    function closeList() {
      if (listType) {
        out.push(`</${listType}>`);
        listType = null;
      }
    }

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        closeList();
        continue;
      }

      const ulMatch = line.match(/^[-*•]\s+(.*)$/);
      if (ulMatch) {
        if (listType !== "ul") {
          closeList();
          out.push("<ul>");
          listType = "ul";
        }
        out.push(`<li>${formatInline(ulMatch[1])}</li>`);
        continue;
      }

      const olMatch = line.match(/^\d+[.)]\s+(.*)$/);
      if (olMatch) {
        if (listType !== "ol") {
          closeList();
          out.push("<ol>");
          listType = "ol";
        }
        out.push(`<li>${formatInline(olMatch[1])}</li>`);
        continue;
      }

      closeList();
      const headingMatch = line.match(/^#{1,4}\s+(.*)$/);
      if (headingMatch) {
        out.push(`<p><strong>${formatInline(headingMatch[1])}</strong></p>`);
      } else {
        out.push(`<p>${formatInline(line)}</p>`);
      }
    }

    closeList();
    return out.join("");
  }

  function addMessage(text, role) {
    const div = document.createElement("div");
    div.className = "isi-msg " + role;
    div.setAttribute("dir", "auto");
    if (role === "bot") {
      div.innerHTML = renderMarkdown(text);
    } else {
      div.textContent = text;
    }
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return div;
  }

  function showWelcome() {
    messagesEl.innerHTML = "";
    addMessage(
      "أهلاً بك في معهد نظم المعلومات للقوات المسلحة (ISI)! إزاي أقدر أساعدك النهاردة في اختيار أو حجز دورتك؟",
      "bot"
    );
    const chips = document.createElement("div");
    chips.className = "isi-chips";
    [
      "إيه المجالات المتاحة؟",
      "بكام كورس CCNA؟",
      "إزاي أحجز وإيه الأوراق المطلوبة؟",
      "عندكم كورسات للأطفال؟",
    ].forEach((q) => {
      const c = document.createElement("button");
      c.type = "button";
      c.className = "isi-chip";
      c.textContent = q;
      c.onclick = () => sendMessage(q);
      chips.appendChild(c);
    });
    messagesEl.appendChild(chips);
  }

  async function sendMessage(text) {
    const clean = text.trim();
    if (!clean || isSending) return;

    isSending = true;
    sendEl.disabled = true;
    inputEl.value = "";

    addMessage(clean, "user");
    const botEl = addMessage("جاري الاتصال...", "bot");
    botEl.classList.add("status");

    let receivedAnyToken = false;
    let rawReply = "";

    try {
      const res = await fetch(`${API_BASE}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: clean, session_id: sessionId }),
      });

      if (!res.ok || !res.body) {
        throw new Error("Server error");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.trim()) continue;
          const evt = JSON.parse(line);

          if (evt.type === "clear") {
            receivedAnyToken = false;
            rawReply = "";
            botEl.classList.add("status");
            botEl.textContent = "";
          } else if (evt.type === "status" && !receivedAnyToken) {
            botEl.classList.add("status");
            botEl.textContent = evt.text;
          } else if (evt.type === "token") {
            if (!receivedAnyToken) {
              receivedAnyToken = true;
              botEl.classList.remove("status");
            }
            rawReply += evt.text;
            botEl.innerHTML = renderMarkdown(rawReply);
          } else if (evt.type === "done" && evt.session_id) {
            sessionId = evt.session_id;
            localStorage.setItem(STORAGE_KEY, sessionId);
          } else if (evt.type === "error") {
            throw new Error(evt.text || "Stream error");
          }
          messagesEl.scrollTop = messagesEl.scrollHeight;
        }
      }
    } catch (err) {
      botEl.classList.remove("status");
      botEl.textContent =
        "عذراً، تعذر الاتصال بالخادم حالياً. يرجى التأكد من تشغيل الخادم المحلي والمحاولة مرة أخرى.";
    } finally {
      isSending = false;
      sendEl.disabled = false;
      inputEl.focus();
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }
  }

  btn.onclick = () => {
    isOpen = !isOpen;
    box.classList.toggle("open", isOpen);
    if (isOpen && messagesEl.children.length === 0) {
      showWelcome();
    }
    if (isOpen) inputEl.focus();
  };

  closeEl.onclick = () => {
    isOpen = false;
    box.classList.remove("open");
  };

  resetEl.onclick = async () => {
    if (sessionId) {
      try {
        await fetch(`${API_BASE}/reset`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId }),
        });
      } catch (_) {}
    }
    sessionId = null;
    localStorage.removeItem(STORAGE_KEY);
    showWelcome();
  };

  formEl.onsubmit = (e) => {
    e.preventDefault();
    sendMessage(inputEl.value);
  };
})();
