const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? String(u) : "");
const LS_KEY = "recipe_book_todo_entity";

class RecipeBookPanel extends HTMLElement {
  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._ui = {};
      this._open = new Set();
      this._edit = new Set();
      this._tab = "recipes";
      this._plan = [];
      this._build();
      this._load();
    }
    this._subscribe();
  }
  connectedCallback() {
    this._connected = true;
    this._subscribe();
  }
  disconnectedCallback() {
    this._connected = false;
    clearTimeout(this._timer);
    if (this._unsub) {
      this._unsub();
      this._unsub = null;
    }
  }
  async _subscribe() {
    if (!this._hass || !this._connected || this._unsub || this._subscribing) return;
    this._subscribing = true;
    try {
      this._unsub = await this._hass.connection.subscribeEvents(() => this._scheduleReload(), "recipe_book_updated");
    } catch (e) {
      /* Live-Updates sind optional */
    }
    this._subscribing = false;
    if (!this._connected && this._unsub) this.disconnectedCallback();
  }
  _scheduleReload() {
    clearTimeout(this._timer);
    this._timer = setTimeout(() => {
      // Während der Bearbeitung nicht neu zeichnen, sonst gehen Eingaben verloren.
      if (this._edit.size) this._pending = true;
      else this._load();
    }, 250);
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
        .tabs{display:flex;gap:4px;border-bottom:1px solid var(--divider-color);margin-bottom:12px}
        .tabs button{background:none;color:var(--primary-text-color);border-radius:8px 8px 0 0;opacity:.7}
        .tabs button.active{opacity:1;border-bottom:3px solid var(--primary-color);font-weight:600}
        .slot b.day{width:100px;flex:none}
        a.btn{display:inline-block;padding:8px 14px;border-radius:8px;background:var(--primary-color);color:var(--text-primary-color,#fff);text-decoration:none}
        a.reel{text-decoration:none;font-size:1.2em}
        .lnk{cursor:pointer;color:var(--primary-color);text-decoration:underline;flex:1;min-width:120px}
        .edit label{display:block;margin:10px 0 4px;font-weight:600}
        .edit input,.edit textarea{width:100%}.edit textarea{min-height:110px}
        .edit input.num{width:120px}
      </style>
      <div class="rb">
        <h1>🍳 Kochbuch</h1>
        <div class="tabs">
          <button data-tab="recipes" class="active">Rezepte</button>
          <button data-tab="plan">Wochenplan</button>
        </div>
        <div class="msg" id="msg"></div>
        <div id="v-recipes">
        <div class="row">
          <input id="url" placeholder="Instagram-Reel-Link einfügen …">
          <input id="sv" class="num" type="number" min="1" max="100" placeholder="Portionen">
          <button id="add">Hinzufügen</button>
        </div>
        <details class="manual"><summary class="muted">Text manuell einfügen</summary>
          <div class="row"><input id="mtitle" placeholder="Titel (optional)"><input id="msv" class="num" type="number" min="1" max="100" placeholder="Portionen"></div>
          <div class="row"><input id="msrc" placeholder="Link zum Reel (optional)"></div>
          <textarea id="mtext" placeholder="Rezepttext / Caption"></textarea>
          <div class="row"><button id="madd">Rezept anlegen</button></div>
        </details>
        <div class="row"><input id="q" placeholder="Suchen …"></div>
        <div id="list"></div>
        </div>
        <div id="v-plan" hidden><div id="plan"></div></div>
      </div>`;
    const $ = (id) => this.querySelector("#" + id);
    const num = (id) => (Number($(id).value) > 0 ? { servings: Number($(id).value) } : {});
    $("add").onclick = async () => {
      const ok = await this._call("add_from_instagram", { url: $("url").value.trim(), ...num("sv"), language: this._hass.language }, () => {
        $("url").value = "";
        $("sv").value = "";
      });
      if (ok) await this._load(true);
    };
    $("madd").onclick = async () => {
      const ok = await this._call(
        "add_recipe",
        { caption: $("mtext").value, ...($("mtitle").value ? { title: $("mtitle").value } : {}), ...($("msrc").value.trim() ? { source_url: $("msrc").value.trim() } : {}), ...num("msv"), language: this._hass.language },
        () => {
          $("mtext").value = "";
          $("mtitle").value = "";
          $("msv").value = "";
          $("msrc").value = "";
        }
      );
      if (ok) await this._load(true);
    };
    this.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => this._setTab(b.dataset.tab)));
    $("plan").addEventListener("click", (e) => this._onPlanClick(e));
    $("q").oninput = () => this._renderList();

    const list = $("list");
    list.addEventListener("click", (e) => this._onClick(e));
    list.addEventListener("change", (e) => this._onChange(e));
    list.addEventListener("toggle", (e) => {
      const id = e.target.closest?.("[data-id]")?.dataset.id;
      if (id && e.target.tagName === "DETAILS") e.target.open ? this._open.add(id) : this._open.delete(id);
    }, true);
  }

  async _call(service, data, done, quiet = false, withResponse = false) {
    const msg = this.querySelector("#msg");
    msg.className = "msg";
    msg.textContent = "Wird verarbeitet …";
    try {
      const res = withResponse
        ? await this._hass.callService("recipe_book", service, data, undefined, true, true)
        : await this._hass.callService("recipe_book", service, data);
      msg.textContent = typeof quiet === "function" ? quiet(res?.response) : quiet === true ? "" : quiet || "✓ Gespeichert";
      done && done();
      return true;
    } catch (e) {
      msg.className = "msg err";
      msg.textContent = e.message || "Fehler";
      return false;
    }
  }

  _todoMsg(r) {
    if (!r || r.added === undefined) return "✓ Zutaten übertragen";
    const parts = [];
    if (r.added) parts.push(`${r.added} neu`);
    if (r.merged) parts.push(`${r.merged} auf der Liste ergänzt`);
    if (r.skipped) parts.push(`${r.skipped} schon vorhanden`);
    return "✓ " + (parts.join(", ") || "Nichts zu übertragen");
  }

  async _load(openNew = false) {
    const before = new Set((this._recipes || []).map((r) => r.id));
    const res = await this._hass.callWS({ type: "recipe_book/list" });
    this._recipes = res.recipes;
    this._plan = res.plan || [];
    this._pending = false;
    if (openNew) this._recipes.filter((r) => !before.has(r.id)).forEach((r) => this._open.add(r.id));
    const ids = new Set(this._recipes.map((r) => r.id));
    Object.keys(this._ui).forEach((k) => !ids.has(k) && delete this._ui[k]);
    this._renderList();
    this._renderPlan();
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
          <p class="muted">${r.author ? "@" + esc(r.author) + " · " : ""}${r.original ? ` · 🌐 übersetzt aus ${esc(r.source_language || "?")}` : ""}</p>
          ${safeUrl(r.source_url) ? `<p><a class="btn" href="${esc(safeUrl(r.source_url))}" target="_blank" rel="noopener noreferrer">▶ ${/instagram\.com/i.test(r.source_url) ? "Reel auf Instagram öffnen" : "Quelle öffnen"}</a></p>` : ""}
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
          <div class="row" style="margin-top:8px">${r.original ? `<button class="sec" data-act="orig">${st.showOrig ? "Übersetzung anzeigen" : "Original anzeigen"}</button>` : ""}<button class="sec" data-act="plan">Zum Wochenplan</button><button class="sec" data-act="translate">Übersetzen</button><button class="sec" data-act="edit">Bearbeiten</button><button class="del" data-act="del">Löschen</button></div>
        </details></div>`;
        }).join("")
      : `<p class="muted">Keine Rezepte gefunden.</p>`;
  }

  _setTab(tab) {
    this._tab = tab;
    this.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    this.querySelector("#v-recipes").hidden = tab !== "recipes";
    this.querySelector("#v-plan").hidden = tab !== "plan";
    this._flash("");
  }

  _renderPlan() {
    const DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
    const byId = Object.fromEntries((this._recipes || []).map((r) => [r.id, r]));
    const options = (this._recipes || []).map((r) => `<option value="${esc(r.id)}">${esc(r.title)}</option>`).join("");
    const rows = this._plan.map((p, i) => {
      const r = p && byId[p.recipe_id];
      const label = `<b class="day">${DAYS[i] || "Platz " + (i + 1)}</b>`;
      if (!r) {
        return `<div class="card slot" data-slot="${i + 1}"><div class="row">${label}
          ${options
            ? `<select class="psel"><option value="">Rezept wählen …</option>${options}</select><button data-act="padd">Hinzufügen</button>`
            : `<span class="muted">Noch keine Rezepte vorhanden.</span>`}</div></div>`;
      }
      return `<div class="card slot" data-slot="${i + 1}" data-id="${esc(r.id)}"><div class="row">${label}
          <a class="lnk" data-act="show">${esc(r.title)}</a>${safeUrl(r.source_url) ? `<a class="reel" href="${esc(safeUrl(r.source_url))}" target="_blank" rel="noopener noreferrer" title="Reel öffnen">▶</a>` : ""}
          <button class="step sec" data-act="pdec">−</button><span><b>${p.servings}</b> Portionen</span><button class="step sec" data-act="pinc">+</button>
          <button class="del" data-act="prem" title="Entfernen">✕</button></div></div>`;
    });
    const todoOpts = this._todoOptions();
    const filled = this._plan.filter(Boolean).length;
    this.querySelector("#plan").innerHTML = `
      <p class="muted">${filled} von ${this._plan.length} Plätzen belegt. Rezepte fügst du in der Übersicht mit „Zum Wochenplan“ hinzu oder wählst sie hier direkt aus.</p>
      ${rows.join("")}
      <div class="row" style="margin-top:12px">
        ${todoOpts
          ? `<select class="tsel">${todoOpts}</select><button data-act="ptodo" ${filled ? "" : "disabled"}>Zutaten auf To-do-Liste</button>`
          : `<span class="muted">Keine To-do-Liste gefunden.</span>`}
        <button class="del" data-act="pclear" ${filled ? "" : "disabled"}>Plan leeren</button>
      </div>`;
  }

  async _onPlanClick(e) {
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const act = btn.dataset.act;
    const slotEl = btn.closest("[data-slot]");
    const slot = slotEl && Number(slotEl.dataset.slot);
    const entry = slot && this._plan[slot - 1];
    const reload = async (ok) => ok && (await this._load());

    if (act === "padd") {
      const id = slotEl.querySelector(".psel").value;
      if (!id) return this._flash("Bitte ein Rezept auswählen.", true);
      await reload(await this._call("add_to_meal_plan", { recipe_id: id, slot }, null, "✓ Hinzugefügt"));
    } else if (act === "pinc" || act === "pdec") {
      const n = Math.min(100, Math.max(1, entry.servings + (act === "pinc" ? 1 : -1)));
      if (n !== entry.servings)
        await reload(await this._call("add_to_meal_plan", { recipe_id: entry.recipe_id, slot, servings: n }, null, true));
    } else if (act === "prem") {
      await reload(await this._call("remove_from_meal_plan", { slot }, null, true));
    } else if (act === "show") {
      this._open.add(entry.recipe_id);
      this._setTab("recipes");
      this.querySelector("#q").value = "";
      this._renderList();
      this.querySelector(`#list [data-id="${entry.recipe_id}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (act === "ptodo") {
      const entity = this.querySelector("#plan .tsel").value;
      localStorage.setItem(LS_KEY, entity);
      await this._call("meal_plan_to_todo", { entity_id: entity }, null, (r) => this._todoMsg(r), true);
    } else if (act === "pclear") {
      if (confirm("Wochenplan wirklich leeren?")) await reload(await this._call("clear_meal_plan", {}, null, true));
    }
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
            <label>Link zum Reel / zur Quelle</label><input class="e-src" placeholder="https://www.instagram.com/reel/…" value="${esc(r.source_url || "")}">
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
      await this._call("add_to_todo", { recipe_id: r.id, entity_id: entity, servings: st.servings, indexes }, null, (res) => this._todoMsg(res), true);
    } else if (act === "plan") {
      if (await this._call("add_to_meal_plan", { recipe_id: r.id, servings: st.servings }, null, "✓ Zum Wochenplan hinzugefügt")) await this._load();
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
      if (this._pending && !this._edit.size) await this._load();
      else this._renderList();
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
        source_url: v(".e-src").trim(),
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
