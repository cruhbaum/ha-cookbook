const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const LS_KEY = "recipe_book_todo_entity";

class RecipeBookPanel extends HTMLElement {
  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._ui = {};
      this._open = new Set();
      this._edit = new Set();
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
        .row{display:flex;gap:8px;margin-bottom:8px;flex-wrap:wrap;align-items:center}
        .rb input,.rb textarea,.rb select{flex:1;min-width:120px;padding:10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit;font:inherit;box-sizing:border-box}
        .rb input.num{flex:0 0 120px;min-width:0}
        .rb textarea{width:100%;min-height:120px}
        .rb button{padding:10px 16px;border:0;border-radius:8px;background:var(--primary-color);color:var(--text-primary-color,#fff);cursor:pointer;font:inherit}
        .rb button.del{background:var(--error-color,#c00)}
        .rb button.sec{background:var(--secondary-background-color);color:var(--primary-text-color)}
        .rb button.step{padding:6px 14px;font-size:1.1em}
        .msg{margin:8px 0;min-height:1.2em}.err{color:var(--error-color,#c00)}
        .card{background:var(--card-background-color);border-radius:12px;padding:12px 16px;margin:10px 0;box-shadow:var(--ha-card-box-shadow,0 1px 4px #0003)}
        summary{cursor:pointer;font-weight:600;font-size:1.1em}
        .tag{display:inline-block;background:var(--secondary-background-color);border-radius:10px;padding:2px 8px;margin:2px;font-size:.8em}
        .muted{opacity:.7;font-size:.9em}
        .ings{list-style:none;padding:0;margin:8px 0}
        .ings li{padding:3px 0}.ings label{cursor:pointer}
        .servings{display:flex;gap:10px;align-items:center;margin:10px 0;flex-wrap:wrap}
        details.manual{margin:8px 0}
        .edit label{display:block;margin:10px 0 4px;font-weight:600}
        .edit input,.edit textarea{width:100%}.edit textarea{min-height:110px}
        .edit input.num{width:120px}
      </style>
      <div class="rb">
        <h1>🍳 Kochbuch</h1>
        <div class="row">
          <input id="url" placeholder="Instagram-Reel-Link einfügen …">
          <input id="sv" class="num" type="number" min="1" max="100" placeholder="Portionen">
          <button id="add">Hinzufügen</button>
        </div>
        <details class="manual"><summary class="muted">Text manuell einfügen</summary>
          <div class="row"><input id="mtitle" placeholder="Titel (optional)"><input id="msv" class="num" type="number" min="1" max="100" placeholder="Portionen"></div>
          <textarea id="mtext" placeholder="Rezepttext / Caption"></textarea>
          <div class="row"><button id="madd">Rezept anlegen</button></div>
        </details>
        <div class="msg" id="msg"></div>
        <div class="row"><input id="q" placeholder="Suchen …"></div>
        <div id="list"></div>
      </div>`;
    const $ = (id) => this.querySelector("#" + id);
    const num = (id) => (Number($(id).value) > 0 ? { servings: Number($(id).value) } : {});
    $("add").onclick = () =>
      this._call("add_from_instagram", { url: $("url").value.trim(), ...num("sv"), language: this._hass.language }, () => {
        $("url").value = "";
        $("sv").value = "";
      });
    $("madd").onclick = () =>
      this._call(
        "add_recipe",
        { caption: $("mtext").value, ...($("mtitle").value ? { title: $("mtitle").value } : {}), ...num("msv"), language: this._hass.language },
        () => {
          $("mtext").value = "";
          $("mtitle").value = "";
          $("msv").value = "";
        }
      );
    $("q").oninput = () => this._renderList();

    const list = $("list");
    list.addEventListener("click", (e) => this._onClick(e));
    list.addEventListener("change", (e) => this._onChange(e));
    list.addEventListener("toggle", (e) => {
      const id = e.target.closest?.("[data-id]")?.dataset.id;
      if (id && e.target.tagName === "DETAILS") e.target.open ? this._open.add(id) : this._open.delete(id);
    }, true);
  }

  async _call(service, data, done, quiet = false) {
    const msg = this.querySelector("#msg");
    msg.className = "msg";
    msg.textContent = "Wird verarbeitet …";
    try {
      await this._hass.callService("recipe_book", service, data);
      msg.textContent = quiet === true ? "" : quiet || "✓ Gespeichert";
      done && done();
      return true;
    } catch (e) {
      msg.className = "msg err";
      msg.textContent = e.message || "Fehler";
      return false;
    }
  }

  async _load() {
    const res = await this._hass.callWS({ type: "recipe_book/list" });
    this._recipes = res.recipes;
    const ids = new Set(this._recipes.map((r) => r.id));
    Object.keys(this._ui).forEach((k) => !ids.has(k) && delete this._ui[k]);
    this._renderList();
  }

  _state(r) {
    return (this._ui[r.id] ??= { servings: r.servings, ings: r.ingredients, off: new Set() });
  }

  _todoOptions() {
    const lists = Object.keys(this._hass.states).filter((k) => k.startsWith("todo."));
    const saved = localStorage.getItem(LS_KEY);
    const sel = lists.includes(saved) ? saved : lists.includes("todo.shopping_list") ? "todo.shopping_list" : lists[0];
    return lists
      .map((k) => `<option value="${esc(k)}" ${k === sel ? "selected" : ""}>${esc(this._hass.states[k].attributes.friendly_name || k)}</option>`)
      .join("");
  }

  _ingsHtml(r) {
    const st = this._state(r);
    return st.ings
      .map((i, n) => `<li><label><input type="checkbox" data-i="${n}" ${st.off.has(n) ? "" : "checked"}> ${esc(i)}</label></li>`)
      .join("");
  }

  _renderList() {
    const q = this.querySelector("#q").value.toLowerCase();
    const items = (this._recipes || []).filter((r) =>
      [r.title, r.caption, ...(r.tags || [])].join(" ").toLowerCase().includes(q)
    );
    const todoOpts = this._todoOptions();
    const list = this.querySelector("#list");
    list.innerHTML = items.length
      ? items.map((r) => {
          if (this._edit.has(r.id)) return this._editHtml(r);
          const st = this._state(r);
          const hasIng = r.ingredients.length > 0;
          return `
        <div class="card" data-id="${esc(r.id)}"><details ${this._open.has(r.id) ? "open" : ""}>
          <summary>${esc(r.title)}</summary>
          <p class="muted">${r.author ? "@" + esc(r.author) + " · " : ""}${r.source_url ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener">Quelle</a>` : ""}${r.original ? ` · 🌐 übersetzt aus ${esc(r.source_language || "?")}` : ""}</p>
          ${r.translation_error ? `<p class="err">⚠ Übersetzung fehlgeschlagen: ${esc(r.translation_error)}</p>` : ""}
          <div class="servings">
            <button class="step sec" data-act="dec">−</button>
            <span><b class="svn">${st.servings}</b> Portionen</span>
            <button class="step sec" data-act="inc">+</button>
            <span class="muted">Rezept ist für ${r.servings}</span>
            <button class="sec" data-act="base">Ändern</button>
          </div>
          ${st.showOrig && r.original ? this._origHtml(r) : `
          ${r.description ? `<p>${esc(r.description).replace(/\n/g, "<br>")}</p>` : ""}
          ${hasIng ? `<h3>Zutaten</h3><ul class="ings">${this._ingsHtml(r)}</ul>
            ${todoOpts
              ? `<div class="row"><select class="tsel">${todoOpts}</select><button data-act="todo">Auswahl auf To-do-Liste</button></div>`
              : `<p class="muted">Keine To-do-Liste gefunden. Lege z. B. die Einkaufsliste in Home Assistant an.</p>`}` : ""}
          ${r.instructions.length ? `<h3>Zubereitung</h3><ol>${r.instructions.map((i) => `<li>${esc(i)}</li>`).join("")}</ol>` : ""}
          ${!hasIng && !r.instructions.length ? `<pre style="white-space:pre-wrap;font:inherit">${esc(r.caption)}</pre>` : ""}
          `}
          <div>${(r.tags || []).map((t) => `<span class="tag">#${esc(t)}</span>`).join("")}</div>
          <div class="row" style="margin-top:8px">${r.original ? `<button class="sec" data-act="orig">${st.showOrig ? "Übersetzung anzeigen" : "Original anzeigen"}</button>` : ""}<button class="sec" data-act="translate">Übersetzen</button><button class="sec" data-act="edit">Bearbeiten</button><button class="del" data-act="del">Löschen</button></div>
        </details></div>`;
        }).join("")
      : `<p class="muted">Keine Rezepte gefunden.</p>`;
  }

  _origHtml(r) {
    const o = r.original;
    const li = (a) => a.map((i) => `<li>${esc(i)}</li>`).join("");
    return `<p class="muted">Originaltext${r.source_language ? " (" + esc(r.source_language) + ")" : ""}</p>
      <h3>${esc(o.title)}</h3>
      ${o.description ? `<p>${esc(o.description).replace(/\n/g, "<br>")}</p>` : ""}
      ${o.ingredients.length ? `<h3>Zutaten</h3><ul>${li(o.ingredients)}</ul>` : ""}
      ${o.instructions.length ? `<h3>Zubereitung</h3><ol>${li(o.instructions)}</ol>` : ""}`;
  }

  _editHtml(r) {
    const lines = (a) => esc((a || []).join("\n"));
    return `
        <div class="card" data-id="${esc(r.id)}"><details open>
          <summary>${esc(r.title)} <span class="muted">(Bearbeiten)</span></summary>
          <div class="edit">
            <label>Titel</label><input class="e-title" value="${esc(r.title)}">
            <label>Portionen (für die die Mengen unten gelten)</label>
            <input class="e-serv num" type="number" min="1" max="100" value="${r.servings}">
            <label>Beschreibung</label><textarea class="e-desc">${esc(r.description)}</textarea>
            <label>Zutaten (eine pro Zeile)</label><textarea class="e-ing">${lines(r.ingredients)}</textarea>
            <label>Zubereitung (ein Schritt pro Zeile)</label><textarea class="e-ins">${lines(r.instructions)}</textarea>
            <label>Tags (mit Komma getrennt)</label><input class="e-tags" value="${esc((r.tags || []).join(", "))}">
            <div class="row" style="margin-top:12px">
              <button data-act="save">Speichern</button>
              <button class="sec" data-act="cancel">Abbrechen</button>
            </div>
          </div>
        </details></div>`;
  }

  _recipeOf(el) {
    const card = el.closest("[data-id]");
    return card && { card, r: this._recipes.find((x) => x.id === card.dataset.id) };
  }

  async _onClick(e) {
    const btn = e.target.closest("button[data-act]");
    if (!btn) return;
    const { card, r } = this._recipeOf(btn) || {};
    if (!r) return;
    const st = this._state(r);
    const act = btn.dataset.act;

    if (act === "inc" || act === "dec") {
      const n = Math.min(100, Math.max(1, st.servings + (act === "inc" ? 1 : -1)));
      if (n === st.servings) return;
      st.servings = n;
      card.querySelector(".svn").textContent = n;
      try {
        st.ings = n === r.servings ? r.ingredients : (await this._hass.callWS({ type: "recipe_book/scale", recipe_id: r.id, servings: n })).ingredients;
      } catch (err) {
        return;
      }
      const ul = card.querySelector(".ings");
      if (ul) ul.innerHTML = this._ingsHtml(r);
    } else if (act === "base") {
      const v = Number(prompt("Für wie viele Portionen ist das Rezept? (Die Mengen werden dabei nicht verändert.)", r.servings));
      if (v >= 1 && v <= 100 && (await this._call("update_recipe", { recipe_id: r.id, servings: Math.round(v) }, null, true))) {
        delete this._ui[r.id];
        await this._load();
      }
    } else if (act === "todo") {
      const entity = card.querySelector(".tsel").value;
      localStorage.setItem(LS_KEY, entity);
      const indexes = st.ings.map((_, i) => i).filter((i) => !st.off.has(i));
      if (!indexes.length) return this._flash("Keine Zutaten ausgewählt.", true);
      await this._call("add_to_todo", { recipe_id: r.id, entity_id: entity, servings: st.servings, indexes }, null, `✓ ${indexes.length} Zutaten übertragen`);
    } else if (act === "orig") {
      st.showOrig = !st.showOrig;
      this._renderList();
    } else if (act === "translate") {
      const ok = await this._call("translate_recipe", { recipe_id: r.id, language: this._hass.language }, null, "✓ Übersetzt");
      if (ok) delete this._ui[r.id];
      await this._load();
    } else if (act === "edit") {
      this._edit.add(r.id);
      this._open.add(r.id);
      this._renderList();
    } else if (act === "cancel") {
      this._edit.delete(r.id);
      this._renderList();
    } else if (act === "save") {
      const v = (c) => card.querySelector(c).value;
      const lines = (c) => v(c).split("\n").map((l) => l.trim()).filter(Boolean);
      const servings = Math.round(Number(v(".e-serv")));
      if (!v(".e-title").trim()) return this._flash("Der Titel darf nicht leer sein.", true);
      if (!(servings >= 1 && servings <= 100)) return this._flash("Portionen müssen zwischen 1 und 100 liegen.", true);
      const data = {
        recipe_id: r.id,
        title: v(".e-title").trim(),
        servings,
        description: v(".e-desc"),
        ingredients: lines(".e-ing"),
        instructions: lines(".e-ins"),
        tags: v(".e-tags").split(",").map((t) => t.trim()).filter(Boolean),
      };
      if (await this._call("update_recipe", data, null, "✓ Rezept gespeichert")) {
        this._edit.delete(r.id);
        delete this._ui[r.id];
        await this._load();
      }
    } else if (act === "del") {
      if (confirm("Rezept wirklich löschen?") && (await this._call("delete_recipe", { recipe_id: r.id }, null))) await this._load();
    }
  }

  _onChange(e) {
    const cb = e.target.closest("input[type=checkbox][data-i]");
    if (!cb) return;
    const { r } = this._recipeOf(cb) || {};
    if (!r) return;
    const st = this._state(r);
    const i = Number(cb.dataset.i);
    cb.checked ? st.off.delete(i) : st.off.add(i);
  }

  _flash(text, isErr) {
    const msg = this.querySelector("#msg");
    msg.className = "msg" + (isErr ? " err" : "");
    msg.textContent = text;
  }
}
customElements.define("recipe-book-panel", RecipeBookPanel);
