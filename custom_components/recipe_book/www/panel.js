const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

class RecipeBookPanel extends HTMLElement {
  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._build();
      this._load();
    }
  }
  set narrow(_) {}
  set panel(_) {}
  set route(_) {}

  _build() {
    this.innerHTML = `
      <style>
        .rb{max-width:900px;margin:0 auto;padding:16px;color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,sans-serif)}
        .rb h1{margin:0 0 16px}
        .row{display:flex;gap:8px;margin-bottom:8px;flex-wrap:wrap}
        .rb input,.rb textarea{flex:1;min-width:200px;padding:10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit;font:inherit;box-sizing:border-box}
        .rb textarea{width:100%;min-height:120px}
        .rb button{padding:10px 16px;border:0;border-radius:8px;background:var(--primary-color);color:var(--text-primary-color,#fff);cursor:pointer;font:inherit}
        .rb button.del{background:var(--error-color,#c00)}
        .msg{margin:8px 0;min-height:1.2em}.err{color:var(--error-color,#c00)}
        .card{background:var(--card-background-color);border-radius:12px;padding:12px 16px;margin:10px 0;box-shadow:var(--ha-card-box-shadow,0 1px 4px #0003)}
        summary{cursor:pointer;font-weight:600;font-size:1.1em}
        .tag{display:inline-block;background:var(--secondary-background-color);border-radius:10px;padding:2px 8px;margin:2px;font-size:.8em}
        .muted{opacity:.7;font-size:.9em}
        details.manual{margin:8px 0}
      </style>
      <div class="rb">
        <h1>🍳 Kochbuch</h1>
        <div class="row">
          <input id="url" placeholder="Instagram-Reel-Link einfügen …">
          <button id="add">Hinzufügen</button>
        </div>
        <details class="manual"><summary class="muted">Text manuell einfügen</summary>
          <div class="row"><input id="mtitle" placeholder="Titel (optional)"></div>
          <textarea id="mtext" placeholder="Rezepttext / Caption"></textarea>
          <div class="row"><button id="madd">Rezept anlegen</button></div>
        </details>
        <div class="msg" id="msg"></div>
        <div class="row"><input id="q" placeholder="Suchen …"></div>
        <div id="list"></div>
      </div>`;
    const $ = (id) => this.querySelector("#" + id);
    $("add").onclick = () => this._call("add_from_instagram", { url: $("url").value.trim() }, () => ($("url").value = ""));
    $("madd").onclick = () =>
      this._call("add_recipe", { caption: $("mtext").value, ...($("mtitle").value ? { title: $("mtitle").value } : {}) }, () => {
        $("mtext").value = "";
        $("mtitle").value = "";
      });
    $("q").oninput = () => this._renderList();
  }

  async _call(service, data, done) {
    const msg = this.querySelector("#msg");
    msg.className = "msg";
    msg.textContent = "Wird verarbeitet …";
    try {
      await this._hass.callService("recipe_book", service, data);
      msg.textContent = "✓ Gespeichert";
      done && done();
      await this._load();
    } catch (e) {
      msg.className = "msg err";
      msg.textContent = e.message || "Fehler";
    }
  }

  async _load() {
    const res = await this._hass.callWS({ type: "recipe_book/list" });
    this._recipes = res.recipes;
    this._renderList();
  }

  _renderList() {
    const q = this.querySelector("#q").value.toLowerCase();
    const items = (this._recipes || []).filter((r) =>
      [r.title, r.caption, ...(r.tags || [])].join(" ").toLowerCase().includes(q)
    );
    const list = this.querySelector("#list");
    list.innerHTML = items.length
      ? items.map((r) => `
        <div class="card"><details>
          <summary>${esc(r.title)}</summary>
          <p class="muted">${r.author ? "@" + esc(r.author) + " · " : ""}${r.source_url ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener">Quelle</a>` : ""}</p>
          ${r.description ? `<p>${esc(r.description).replace(/\n/g, "<br>")}</p>` : ""}
          ${r.ingredients.length ? `<h3>Zutaten</h3><ul>${r.ingredients.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>` : ""}
          ${r.instructions.length ? `<h3>Zubereitung</h3><ol>${r.instructions.map((i) => `<li>${esc(i)}</li>`).join("")}</ol>` : ""}
          ${!r.ingredients.length && !r.instructions.length ? `<pre style="white-space:pre-wrap;font:inherit">${esc(r.caption)}</pre>` : ""}
          <div>${(r.tags || []).map((t) => `<span class="tag">#${esc(t)}</span>`).join("")}</div>
          <div class="row" style="margin-top:8px"><button class="del" data-id="${esc(r.id)}">Löschen</button></div>
        </details></div>`).join("")
      : `<p class="muted">Keine Rezepte gefunden.</p>`;
    list.querySelectorAll("button.del").forEach((b) => {
      b.onclick = () => confirm("Rezept wirklich löschen?") && this._call("delete_recipe", { recipe_id: b.dataset.id });
    });
  }
}
customElements.define("recipe-book-panel", RecipeBookPanel);
