class MailHubPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._accounts = [];
    this._messages = [];
    this._selectedAccount = "";
    this._preset = "";
    this._search = "";
    this._selectedMessage = null;
    this._busy = false;
    this._initialized = false;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._initialized) {
      this._initialized = true;
      this.render();
      this.refresh();
    }
  }

  async _callWs(payload) {
    if (!this._hass || !this._hass.callWS) return null;
    return this._hass.callWS(payload);
  }

  async refresh() {
    this._busy = true;
    this.render();
    try {
      const acc = await this._callWs({ type: "mail_hub/accounts" });
      this._accounts = (acc && acc.accounts) || [];
      const payload = {
        type: "mail_hub/unread",
        search: this._search,
        preset: this._preset,
        limit: 100,
      };
      if (this._selectedAccount) payload.account_id = this._selectedAccount;
      const res = await this._callWs(payload);
      this._messages = (res && res.messages) || [];
    } catch (_err) {
      this._messages = [];
    } finally {
      this._busy = false;
      this.render();
    }
  }

  async openMessage(accountId, uid) {
    const detail = await this._callWs({
      type: "mail_hub/message",
      account_id: accountId,
      uid,
    });
    this._selectedMessage = detail;
    this.render();
  }

  async markRead(accountId, uid, isRead = true) {
    await this._callWs({
      type: "mail_hub/mark_read",
      account_id: accountId,
      uid,
      is_read: isRead,
    });
    if (this._selectedMessage && this._selectedMessage.uid === uid && isRead) {
      this._selectedMessage = null;
    }
    await this.refresh();
  }

  async deleteMessage(accountId, uid) {
    await this._callWs({
      type: "mail_hub/delete",
      account_id: accountId,
      uid,
    });
    if (this._selectedMessage && this._selectedMessage.uid === uid) {
      this._selectedMessage = null;
    }
    await this.refresh();
  }

  async syncNow() {
    this._busy = true;
    this.render();
    await this._callWs({
      type: "mail_hub/sync",
      ...(this._selectedAccount ? { account_id: this._selectedAccount } : {}),
    });
    await this.refresh();
  }

  _escape(str) {
    return String(str || "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  render() {
    const totalUnread = this._accounts.reduce((s, a) => s + (a.unread_count || 0), 0);
    const pills = [
      `<button class="pill ${!this._selectedAccount ? "active" : ""}" data-acc="">All (${totalUnread})</button>`,
      ...this._accounts.map(
        (a) =>
          `<button class="pill ${this._selectedAccount === a.account_id ? "active" : ""}" data-acc="${this._escape(a.account_id)}">${this._escape(a.label)} <span class="badge">${a.unread_count || 0}</span>${a.keepalive_enabled ? ` <span class="ka" title="Active days this month">⚡${a.active_days_this_month || 0}</span>` : ""}</button>`
      ),
    ].join("");

    const presets = ["", "invoices", "orders", "receipts", "subscriptions"]
      .map((p) => {
        const label = p ? p[0].toUpperCase() + p.slice(1) : "All";
        return `<button class="chip ${this._preset === p ? "active" : ""}" data-preset="${p}">${label}</button>`;
      })
      .join("");

    const listHtml = this._messages.length
      ? this._messages
          .map(
            (m) => `
          <div class="msg ${this._selectedMessage && this._selectedMessage.uid === m.uid ? "selected" : ""}" data-acc="${this._escape(m.account_id)}" data-uid="${this._escape(m.uid)}">
            <div class="msg-top">
              <span class="sender">${this._escape(m.sender)}</span>
              <span class="acct-tag">${this._escape(m.account_label)}</span>
            </div>
            <div class="subj">${this._escape(m.subject)}</div>
            <div class="snippet">${this._escape(m.snippet)}</div>
            <div class="meta">
              <span>${this._escape(m.date)}</span>
              ${(m.category_hints || []).map((h) => `<span class="hint">${this._escape(h)}</span>`).join("")}
              ${m.amount_hint ? `<span class="hint amt">${this._escape(m.amount_hint)}</span>` : ""}
            </div>
          </div>`
          )
          .join("")
      : `<div class="empty">${this._busy ? "Syncing mailboxes…" : "Inbox Zero — no unread messages."}</div>`;

    const sel = this._selectedMessage;
    const readerHtml = sel
      ? `
        <div class="reader-head">
          <h2>${this._escape(sel.subject)}</h2>
          <div class="reader-meta">From: <strong>${this._escape(sel.sender)}</strong> · ${this._escape(sel.date)}</div>
          <div class="actions">
            <button id="btn-read" class="btn primary">Mark Read</button>
            <button id="btn-del" class="btn danger">Delete</button>
            <button id="btn-close" class="btn">Close</button>
          </div>
        </div>
        ${
          sel.body_html_sanitized
            ? `<iframe sandbox="" srcdoc="${this._escape(sel.body_html_sanitized)}"></iframe>`
            : `<pre class="plain">${this._escape(sel.body_text || sel.snippet)}</pre>`
        }`
      : `<div class="empty">Select an unread message to read it safely.</div>`;

    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; height: 100vh; font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif); color: var(--primary-text-color, #e2e8f0); background: var(--primary-background-color, #0f172a); }
        .wrap { display: flex; flex-direction: column; height: 100%; }
        header { padding: 12px 16px; border-bottom: 1px solid var(--divider-color, #334155); display: flex; flex-wrap: wrap; gap: 10px; align-items: center; background: var(--card-background-color, #1e293b); }
        h1 { margin: 0; font-size: 1.15rem; font-weight: 600; margin-right: auto; }
        input[type="search"] { padding: 7px 12px; border-radius: 8px; border: 1px solid var(--divider-color, #475569); background: transparent; color: inherit; min-width: 200px; }
        .btn { padding: 7px 12px; border-radius: 8px; border: 1px solid var(--divider-color, #475569); background: var(--card-background-color, #1e293b); color: inherit; cursor: pointer; font-weight: 500; }
        .btn.primary { background: var(--primary-color, #1c449b); border-color: transparent; color: #fff; }
        .btn.danger { background: #dc2626; border-color: transparent; color: #fff; }
        .bar { padding: 8px 16px; display: flex; gap: 6px; overflow-x: auto; border-bottom: 1px solid var(--divider-color, #334155); }
        .pill, .chip { padding: 5px 11px; border-radius: 999px; border: 1px solid var(--divider-color, #475569); background: transparent; color: inherit; cursor: pointer; white-space: nowrap; font-size: 0.85rem; }
        .pill.active, .chip.active { background: var(--primary-color, #1c449b); border-color: transparent; color: #fff; }
        .badge { background: rgba(255,255,255,0.2); padding: 1px 6px; border-radius: 999px; font-size: 0.78rem; }
        .ka { font-size: 0.75rem; opacity: 0.9; }
        .grid { flex: 1; display: grid; grid-template-columns: minmax(300px, 420px) 1fr; min-height: 0; }
        .list { overflow-y: auto; border-right: 1px solid var(--divider-color, #334155); }
        .msg { padding: 12px 14px; border-bottom: 1px solid var(--divider-color, #1e293b); cursor: pointer; }
        .msg:hover, .msg.selected { background: rgba(59, 130, 246, 0.14); }
        .msg-top { display: flex; justify-content: space-between; gap: 8px; font-size: 0.8rem; opacity: 0.85; }
        .subj { font-weight: 600; margin: 4px 0; }
        .snippet { font-size: 0.85rem; opacity: 0.78; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; font-size: 0.74rem; opacity: 0.75; }
        .hint { background: rgba(34, 197, 94, 0.18); color: #22c55e; padding: 1px 6px; border-radius: 4px; }
        .hint.amt { background: rgba(245, 158, 11, 0.2); color: #f59e0b; }
        .reader { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
        .reader-head { padding: 14px 18px; border-bottom: 1px solid var(--divider-color, #334155); }
        .reader-head h2 { margin: 0 0 6px 0; font-size: 1.1rem; }
        .reader-meta { font-size: 0.85rem; opacity: 0.8; margin-bottom: 10px; }
        .actions { display: flex; gap: 8px; }
        iframe { flex: 1; border: none; width: 100%; background: #fff; }
        .plain { flex: 1; overflow-y: auto; padding: 16px 18px; white-space: pre-wrap; margin: 0; font-family: inherit; line-height: 1.5; }
        .empty { padding: 36px 20px; text-align: center; opacity: 0.65; }
        @media (max-width: 820px) { .grid { grid-template-columns: 1fr; } .list { border-right: none; max-height: 45vh; border-bottom: 1px solid var(--divider-color, #334155); } }
      </style>
      <div class="wrap">
        <header>
          <h1>Mail Hub (${totalUnread} unread)</h1>
          <input id="q" type="search" placeholder="Search unread…" value="${this._escape(this._search)}" />
          <button id="btn-sync" class="btn primary">${this._busy ? "Syncing…" : "Sync"}</button>
        </header>
        <div class="bar">${pills}</div>
        <div class="bar">${presets}</div>
        <div class="grid">
          <div class="list">${listHtml}</div>
          <div class="reader">${readerHtml}</div>
        </div>
      </div>`;

    this.shadowRoot.getElementById("btn-sync")?.addEventListener("click", () => this.syncNow());
    const qInput = this.shadowRoot.getElementById("q");
    qInput?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        this._search = qInput.value;
        this.refresh();
      }
    });
    this.shadowRoot.querySelectorAll(".pill").forEach((el) =>
      el.addEventListener("click", () => {
        this._selectedAccount = el.dataset.acc || "";
        this.refresh();
      })
    );
    this.shadowRoot.querySelectorAll(".chip").forEach((el) =>
      el.addEventListener("click", () => {
        this._preset = el.dataset.preset || "";
        this.refresh();
      })
    );
    this.shadowRoot.querySelectorAll(".msg").forEach((el) =>
      el.addEventListener("click", () => this.openMessage(el.dataset.acc, el.dataset.uid))
    );
    this.shadowRoot.getElementById("btn-read")?.addEventListener("click", () => {
      if (sel) this.markRead(sel.account_id, sel.uid, true);
    });
    this.shadowRoot.getElementById("btn-del")?.addEventListener("click", () => {
      if (sel) this.deleteMessage(sel.account_id, sel.uid);
    });
    this.shadowRoot.getElementById("btn-close")?.addEventListener("click", () => {
      this._selectedMessage = null;
      this.render();
    });
  }
}

if (!customElements.get("mail-hub-panel")) {
  customElements.define("mail-hub-panel", MailHubPanel);
}
