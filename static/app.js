(() => {
  const STORAGE_KEY = "ykazateli_mpei_state_v3";

  const state = {
    sheets: [],
    selectedIndex: -1,
    activeSide: "left",
    arrows: [],
    arrowsStyle: "modern",
    templates: [],
    previewAbort: null,
    previewTimer: null,
    previewSeq: 0,
    lastExportBlobs: {},
    tabId: "tab-" + Math.random().toString(36).slice(2, 10) + "-" + Date.now(),
    hasUnexportedData: false,
    allowCloseOnce: false,
    isShuttingDown: false,
  };

  function uid() {
    return "s-" + Math.random().toString(36).slice(2, 9);
  }

  const MULTI_DIR_BRANCH_DEFS = {
    fork_right_up: [
      { key: "up", label: "↑ Прямо / Вверх", placeholder: "Напр.: 8-9 класс\nА-303\nА-320" },
      { key: "right", label: "→ Направо", placeholder: "Напр.: 7 класс\nБ-205" },
    ],
    fork_left_up: [
      { key: "up", label: "↑ Прямо / Вверх", placeholder: "Напр.: 8-9 класс\nА-303\nА-320" },
      { key: "left", label: "← Налево", placeholder: "Напр.: 7 класс\nБ-205" },
    ],
    fork_left_right_up: [
      { key: "up", label: "↑ Прямо", placeholder: "Напр.: 8-9 класс\nА-303" },
      { key: "left", label: "← Налево", placeholder: "Напр.: 7 класс\nГ-400" },
      { key: "right", label: "→ Направо", placeholder: "Напр.: 10 класс\nБ-205" },
    ],
    left_right: [
      { key: "left", label: "← Налево", placeholder: "Напр.: 7 класс\nГ-400\nГ-406" },
      { key: "right", label: "→ Направо", placeholder: "Напр.: 8-9 класс\nА-303" },
    ],
    up_down: [
      { key: "up", label: "↑ Вверх", placeholder: "Напр.: 3 этаж\nА-303" },
      { key: "down", label: "↓ Вниз", placeholder: "Напр.: 1 этаж\nРегистрация" },
    ],
  };

  function normalizeDirLabels(dl) {
    if (!dl || typeof dl !== "object") return null;
    const obj = {
      up: typeof dl.up === "string" ? dl.up : "",
      down: typeof dl.down === "string" ? dl.down : "",
      left: typeof dl.left === "string" ? dl.left : "",
      right: typeof dl.right === "string" ? dl.right : "",
    };
    if (!obj.up && !obj.down && !obj.left && !obj.right) return null;
    return obj;
  }

  function hasLegacyDirectionalSecondary(p) {
    return Boolean(
      p &&
        MULTI_DIR_BRANCH_DEFS[p.arrow] &&
        !normalizeDirLabels(p.dir_labels) &&
        p.secondary &&
        p.secondary.arrow === "none" &&
        ((p.secondary.top_text || "").trim() ||
          (p.secondary.main_text || "").trim() ||
          (p.secondary.bottom_text || "").trim())
    );
  }

  function getEffectiveDirValues(p) {
    const empty = { up: "", down: "", left: "", right: "" };
    if (!p || !MULTI_DIR_BRANCH_DEFS[p.arrow]) return empty;
    const explicit = normalizeDirLabels(p.dir_labels);
    if (explicit) return explicit;
    if (hasLegacyDirectionalSecondary(p)) {
      const joinPart = (b) => {
        const head = [(b.top_text || "").trim(), (b.bottom_text || "").trim()].filter(Boolean).join(" · ");
        const main = (b.main_text || "").trim();
        return [head, main].filter(Boolean).join("\n");
      };
      const pTxt = joinPart(p);
      const sTxt = joinPart(p.secondary);
      if (p.arrow === "fork_right_up") return { ...empty, up: pTxt, right: sTxt };
      if (p.arrow === "fork_left_up") return { ...empty, up: pTxt, left: sTxt };
      if (p.arrow === "left_right") return { ...empty, left: pTxt, right: sTxt };
      if (p.arrow === "up_down") return { ...empty, up: pTxt, down: sTxt };
      if (p.arrow === "fork_left_right_up") return { ...empty, left: pTxt, right: sTxt };
    }
    return empty;
  }

  function isDirectionalModeActive(p) {
    const defs = p && MULTI_DIR_BRANCH_DEFS[p.arrow];
    if (!defs) return false;
    const vals = getEffectiveDirValues(p);
    return defs.some((d) => (vals[d.key] || "").trim().length > 0);
  }

  function makeDefaultPanel(overrides = {}) {
    return {
      top_text: "",
      main_text: "АУДИТОРИЯ",
      bottom_text: "",
      arrow: "right",
      arrow_placement: "auto",
      duplicate_arrow: false,
      uppercase: true,
      letter_spacing: 0.0,
      line_spacing: 0.14,
      text_scale_x: 1.0,
      text_scale_y: 1.0,
      dir_labels: null,
      secondary: null,
      ...overrides,
    };
  }

  function normalizePanel(p, fallback = {}) {
    const base = makeDefaultPanel(fallback);
    if (!p || typeof p !== "object") return base;
    return {
      ...base,
      ...p,
      top_text: typeof p.top_text === "string" ? p.top_text : base.top_text,
      main_text: typeof p.main_text === "string" ? p.main_text : base.main_text,
      bottom_text: typeof p.bottom_text === "string" ? p.bottom_text : base.bottom_text,
      arrow: p.arrow || base.arrow,
      arrow_placement: p.arrow_placement || "auto",
      duplicate_arrow: Boolean(p.duplicate_arrow),
      uppercase: p.uppercase !== false,
      letter_spacing: typeof p.letter_spacing === "number" ? p.letter_spacing : 0.0,
      line_spacing: typeof p.line_spacing === "number" ? p.line_spacing : 0.14,
      text_scale_x: typeof p.text_scale_x === "number" ? p.text_scale_x : 1.0,
      text_scale_y: typeof p.text_scale_y === "number" ? p.text_scale_y : 1.0,
      dir_labels: normalizeDirLabels(p.dir_labels),
      secondary: p.secondary && typeof p.secondary === "object"
        ? {
            top_text: typeof p.secondary.top_text === "string" ? p.secondary.top_text : "",
            main_text: typeof p.secondary.main_text === "string" ? p.secondary.main_text : "",
            bottom_text: typeof p.secondary.bottom_text === "string" ? p.secondary.bottom_text : "",
            arrow: p.secondary.arrow || "none",
            arrow_placement: p.secondary.arrow_placement || "auto",
            duplicate_arrow: Boolean(p.secondary.duplicate_arrow),
            letter_spacing: typeof p.secondary.letter_spacing === "number" ? p.secondary.letter_spacing : 0.0,
            line_spacing: typeof p.secondary.line_spacing === "number" ? p.secondary.line_spacing : 0.14,
            text_scale_x: typeof p.secondary.text_scale_x === "number" ? p.secondary.text_scale_x : 1.0,
            text_scale_y: typeof p.secondary.text_scale_y === "number" ? p.secondary.text_scale_y : 1.0,
            dir_labels: normalizeDirLabels(p.secondary.dir_labels),
          }
        : null,
    };
  }

  function normalizeSheet(sh) {
    const raw = sh && typeof sh === "object" ? sh : {};
    return {
      id: raw.id || uid(),
      name: typeof raw.name === "string" ? raw.name : "",
      format: raw.format === "A3" ? "A3" : "A4",
      layout: raw.layout === "split" ? "split" : "single",
      style: ["modern", "classic", "gradient"].includes(raw.style) ? raw.style : "modern",
      shared_header: typeof raw.shared_header === "string" ? raw.shared_header : "",
      shared_footer: typeof raw.shared_footer === "string" ? raw.shared_footer : "",
      left: normalizePanel(raw.left),
      right: normalizePanel(raw.right, { top_text: "8-9 КЛАСС", main_text: "АУД. 202", arrow: "right" }),
    };
  }

  function saveState() {
    try {
      sessionStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          sheets: state.sheets,
          selectedIndex: state.selectedIndex,
        })
      );
    } catch (_) {}
  }

  function loadState() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (!raw) return false;
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed.sheets) && parsed.sheets.length > 0) {
        state.sheets = parsed.sheets.map(normalizeSheet);
        state.selectedIndex = Math.min(
          Math.max(0, parsed.selectedIndex || 0),
          state.sheets.length - 1
        );
        return true;
      }
    } catch (_) {}
    state.sheets = [];
    state.selectedIndex = -1;
    return false;
  }

  function currentSheet() {
    if (!state.sheets.length || state.selectedIndex < 0) return null;
    return state.sheets[state.selectedIndex] || state.sheets[0];
  }

  function activePanel() {
    const sh = currentSheet();
    if (!sh) return null;
    if (sh.layout === "split" && state.activeSide === "right") {
      return sh.right;
    }
    return sh.left;
  }

  function sheetTitle(sheet) {
    if (sheet.name && sheet.name.trim()) return sheet.name.trim();
    const panelTitle = (p) => {
      if (p.dir_labels && MULTI_DIR_BRANCH_DEFS[p.arrow]) {
        const parts = MULTI_DIR_BRANCH_DEFS[p.arrow]
          .map((d) => (p.dir_labels[d.key] || "").trim().replace(/\n+/g, " "))
          .filter(Boolean);
        if (parts.length > 0) return parts.join(" / ");
      }
      const m = (p.main_text || "").trim().replace(/\n+/g, ", ");
      const t = (p.top_text || "").trim();
      const b = (p.bottom_text || "").trim();
      return [t, m, b].filter(Boolean).join(" · ") || "Пустой указатель";
    };
    if (sheet.layout === "split") {
      return `${panelTitle(sheet.left)} | ${panelTitle(sheet.right)}`;
    }
    return panelTitle(sheet.left);
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("hidden"), 2800);
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function fetchArrows(style = "modern") {
    state.arrowsStyle = style;
    const res = await fetch(`/api/arrows?style=${encodeURIComponent(style)}`);
    const data = await res.json();
    state.arrows = data.arrows || [];
    renderArrowPicker();
    renderSecondaryArrowSelect();
  }

  async function fetchTemplates() {
    const res = await fetch("/api/templates");
    const data = await res.json();
    state.templates = data.templates || [];
    const menu = document.getElementById("templatesMenu");
    menu.innerHTML = "";
    let lastGroup = null;
    for (const tpl of state.templates) {
      const grp = tpl.group || "";
      if (grp && grp !== lastGroup) {
        const gEl = document.createElement("div");
        gEl.className = "dropdown-group-title";
        gEl.textContent = grp;
        menu.appendChild(gEl);
        lastGroup = grp;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "dropdown-item";
      const thumbHtml = tpl.icon
        ? `<img class="tpl-thumb" src="${tpl.icon}" alt="" />`
        : "";
      btn.innerHTML = `${thumbHtml}<div class="tpl-meta"><strong>${escapeHtml(tpl.title)}</strong><span>${escapeHtml(
        tpl.description
      )} (${tpl.sheet.format})</span></div>`;
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const cloned = normalizeSheet(JSON.parse(JSON.stringify(tpl.sheet)));
        cloned.id = uid();
        state.sheets.push(cloned);
        state.selectedIndex = state.sheets.length - 1;
        state.activeSide = "left";
        menu.classList.add("hidden");
        onStateChanged({ scrollActive: true });
        showToast(`Добавлен шаблон «${tpl.title}»`);
      });
      menu.appendChild(btn);
    }
  }

  function renderSummary() {
    const total = state.sheets.length;
    const a3 = state.sheets.filter((s) => s.format === "A3").length;
    const a4 = state.sheets.filter((s) => s.format === "A4").length;

    document.getElementById(
      "summaryPill"
    ).innerHTML = `Листов: <strong>${total}</strong> · A3: <strong>${a3}</strong> · A4: <strong>${a4}</strong>`;

    const btnPdf = document.getElementById("btnExportPdf");
    const lblPdf = document.getElementById("btnExportPdfLabel");
    const btnDocx = document.getElementById("btnExport");
    const lblDocx = document.getElementById("btnExportLabel");
    const btnSaveCfg = document.getElementById("btnSaveConfig");
    if (btnPdf) btnPdf.disabled = total === 0;
    if (btnDocx) btnDocx.disabled = total === 0;
    if (btnSaveCfg) btnSaveCfg.disabled = total === 0;

    if (lblPdf) {
      if (a3 > 0 && a4 > 0) {
        lblPdf.textContent = "Скачать 2 PDF (А3 + А4)";
      } else if (a3 > 0) {
        lblPdf.textContent = `Скачать PDF (А3 · ${a3})`;
      } else if (a4 > 0) {
        lblPdf.textContent = `Скачать PDF (А4 · ${a4})`;
      } else {
        lblPdf.textContent = "Скачать PDF";
      }
    }
    if (lblDocx) {
      lblDocx.textContent = a3 > 0 && a4 > 0 ? "2 DOCX" : "DOCX";
    }
  }

  function renderSheetList(scrollActive = false) {
    const list = document.getElementById("sheetList");
    list.innerHTML = "";
    let activeCard = null;
    state.sheets.forEach((sheet, idx) => {
      const card = document.createElement("div");
      card.className = "sheet-card" + (idx === state.selectedIndex ? " active" : "");
      if (idx === state.selectedIndex) activeCard = card;

      const fmtClass = sheet.format === "A3" ? "badge-a3" : "badge-a4";
      const layoutLabel = sheet.layout === "split" ? "50/50" : "Целый";

      card.innerHTML = `
        <div class="sheet-card-top">
          <span class="sheet-num">Лист ${idx + 1}</span>
          <div class="sheet-badges">
            <span class="badge badge-layout">${layoutLabel}</span>
            <button type="button" class="badge ${fmtClass}" title="Нажмите, чтобы переключить А3 / А4">${sheet.format}</button>
          </div>
        </div>
        <div class="sheet-card-title">${escapeHtml(sheetTitle(sheet))}</div>
        <div class="sheet-card-actions">
          <button type="button" class="icon-btn" data-act="up" title="Выше">↑</button>
          <button type="button" class="icon-btn" data-act="down" title="Ниже">↓</button>
          <button type="button" class="icon-btn" data-act="dup" title="Дублировать лист">⧉</button>
          <button type="button" class="icon-btn danger" data-act="del" title="Удалить лист">✕</button>
        </div>
      `;

      card.addEventListener("click", (e) => {
        const target = e.target;
        if (target.classList.contains("badge-a3") || target.classList.contains("badge-a4")) {
          e.stopPropagation();
          sheet.format = sheet.format === "A3" ? "A4" : "A3";
          onStateChanged();
          return;
        }
        const act = target.getAttribute("data-act");
        if (act) {
          e.stopPropagation();
          handleCardAction(idx, act);
          return;
        }
        state.selectedIndex = idx;
        state.activeSide = "left";
        onStateChanged();
      });

      list.appendChild(card);
    });
    if (scrollActive && activeCard) {
      activeCard.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }

  function handleCardAction(idx, act) {
    if (act === "up" && idx > 0) {
      const [item] = state.sheets.splice(idx, 1);
      state.sheets.splice(idx - 1, 0, item);
      state.selectedIndex = idx - 1;
    } else if (act === "down" && idx < state.sheets.length - 1) {
      const [item] = state.sheets.splice(idx, 1);
      state.sheets.splice(idx + 1, 0, item);
      state.selectedIndex = idx + 1;
    } else if (act === "dup") {
      const copy = JSON.parse(JSON.stringify(state.sheets[idx]));
      copy.id = uid();
      state.sheets.splice(idx + 1, 0, copy);
      state.selectedIndex = idx + 1;
    } else if (act === "del") {
      state.sheets.splice(idx, 1);
      if (state.sheets.length === 0) {
        state.selectedIndex = -1;
      } else if (state.selectedIndex >= state.sheets.length) {
        state.selectedIndex = state.sheets.length - 1;
      }
    }
    onStateChanged();
  }

  function renderToolbarAndHotspots() {
    const sh = currentSheet();
    const hasSheet = Boolean(sh);
    document.getElementById("previewToolbar").classList.toggle("hidden", !hasSheet);
    document.getElementById("emptyPreview").classList.toggle("hidden", hasSheet);
    document.getElementById("paperFrame").classList.toggle("hidden", !hasSheet);
    if (!sh) return;

    document.getElementById("segA3").classList.toggle("active", sh.format === "A3");
    document.getElementById("segA4").classList.toggle("active", sh.format === "A4");
    document.getElementById("segSingle").classList.toggle("active", sh.layout === "single");
    document.getElementById("segSplit").classList.toggle("active", sh.layout === "split");
    document.getElementById("selectStyle").value = sh.style || "modern";

    const dims = sh.format === "A3" ? "420 × 297 мм" : "297 × 210 мм";
    const layoutText = sh.layout === "split" ? "Разделённый 50/50" : "Целый лист";
    document.getElementById("paperMeta").textContent = `${sh.format} · Альбомная · ${dims} · ${layoutText}`;

    const hotspots = document.getElementById("splitHotspots");
    hotspots.classList.toggle("hidden", sh.layout !== "split");
    hotspots.querySelector(".hotspot-left").classList.toggle("active", state.activeSide === "left");
    hotspots.querySelector(".hotspot-right").classList.toggle("active", state.activeSide === "right");
  }

  function renderArrowPicker() {
    const container = document.getElementById("arrowPicker");
    const panel = activePanel();
    if (!panel) return;
    const groups = new Map();
    for (const item of state.arrows) {
      if (!groups.has(item.group)) groups.set(item.group, []);
      groups.get(item.group).push(item);
    }

    container.innerHTML = "";
    for (const [groupName, items] of groups.entries()) {
      const grpEl = document.createElement("div");
      const title = document.createElement("div");
      title.className = "arrow-group-title";
      title.textContent = groupName;
      grpEl.appendChild(title);

      const grid = document.createElement("div");
      grid.className = "arrow-group-grid";

      for (const item of items) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "arrow-btn" + (panel.arrow === item.id ? " active" : "");
        if (item.id === "none") {
          btn.innerHTML = `<div class="no-arrow-mark">∅</div><span>${escapeHtml(item.label)}</span>`;
        } else {
          btn.innerHTML = `<img src="${item.icon}" alt="" /><span>${escapeHtml(item.label)}</span>`;
        }
        btn.addEventListener("click", () => {
          const cur = activePanel();
          if (!cur) return;
          cur.arrow = item.id;
          onPanelEdited();
          renderArrowPicker();
          renderDirectionalLabelsBox(cur);
        });
        grid.appendChild(btn);
      }

      grpEl.appendChild(grid);
      container.appendChild(grpEl);
    }

    const found = state.arrows.find((a) => a.id === panel.arrow);
    document.getElementById("selectedArrowLabel").textContent = found ? found.label : "";
  }

  function updateDirectionalStateHints(p) {
    const active = isDirectionalModeActive(p);
    const hasExplicit = Boolean(normalizeDirLabels(p.dir_labels));
    const hintEl = document.getElementById("placementDirHint");
    const clearBtn = document.getElementById("btnClearDirLabels");
    if (hintEl) hintEl.classList.toggle("hidden", !active);
    if (clearBtn) clearBtn.classList.toggle("hidden", !hasExplicit && !hasLegacyDirectionalSecondary(p));
  }

  function renderDirectionalLabelsBox(p) {
    const box = document.getElementById("dirLabelsBox");
    const grid = document.getElementById("dirLabelsGrid");
    if (!box || !grid) return;

    const defs = p && MULTI_DIR_BRANCH_DEFS[p.arrow];
    if (!defs) {
      box.classList.add("hidden");
      grid.innerHTML = "";
      updateDirectionalStateHints(p || {});
      return;
    }

    box.classList.remove("hidden");
    const vals = getEffectiveDirValues(p);
    grid.innerHTML = "";

    for (const def of defs) {
      const wrap = document.createElement("div");
      wrap.className = "dir-field";

      const lbl = document.createElement("label");
      lbl.textContent = def.label;
      wrap.appendChild(lbl);

      const ta = document.createElement("textarea");
      ta.rows = 2;
      ta.dataset.dirKey = def.key;
      ta.placeholder = def.placeholder;
      ta.value = vals[def.key] || "";
      ta.addEventListener("input", (e) => {
        const cur = activePanel();
        if (!cur) return;
        if (!cur.dir_labels) {
          const wasLegacy = hasLegacyDirectionalSecondary(cur);
          cur.dir_labels = getEffectiveDirValues(cur);
          if (wasLegacy) {
            cur.top_text = "";
            cur.main_text = "";
            cur.bottom_text = "";
            cur.secondary = null;
            document.getElementById("inputTopText").value = "";
            document.getElementById("inputMainText").value = "";
            document.getElementById("inputBottomText").value = "";
            syncFieldCheckboxes(cur);
            document.getElementById("checkSecondary").checked = false;
            document.getElementById("secondaryFields").classList.add("hidden");
          }
        }
        cur.dir_labels[def.key] = e.target.value;
        cur.dir_labels = normalizeDirLabels(cur.dir_labels);
        updateDirectionalStateHints(cur);
        onPanelEdited();
      });

      wrap.appendChild(ta);
      grid.appendChild(wrap);
    }

    updateDirectionalStateHints(p);
  }

  function renderSecondaryArrowSelect() {
    const sel = document.getElementById("selectSecArrow");
    const curVal = sel.value;
    sel.innerHTML = "";
    for (const item of state.arrows) {
      const opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = `${item.symbol}  ${item.label}`;
      sel.appendChild(opt);
    }
    if (curVal) sel.value = curVal;
  }

  function syncFieldCheckboxes(p) {
    const hasTop = Boolean((p.top_text || "").trim());
    const hasBottom = Boolean((p.bottom_text || "").trim());
    const onlyRoom = !hasTop && !hasBottom;

    document.getElementById("checkOnlyRoomArrow").checked = onlyRoom;
    document.getElementById("checkHasTop").checked = hasTop;
    document.getElementById("checkHasBottom").checked = hasBottom;
    document.getElementById("topTextWrap").classList.toggle("hidden", !hasTop);
    document.getElementById("bottomTextWrap").classList.toggle("hidden", !hasBottom);
  }

  let lastRenderedSheetId = null;

  function renderInspector() {
    const sh = currentSheet();
    const hasSheet = Boolean(sh);
    document.getElementById("inspectorEmpty").classList.toggle("hidden", hasSheet);
    document.getElementById("inspectorScroll").classList.toggle("hidden", !hasSheet);
    const splitCtrls = document.getElementById("splitControls");
    if (!sh) {
      lastRenderedSheetId = null;
      splitCtrls.classList.add("hidden");
      return;
    }

    const sameSheet = lastRenderedSheetId === sh.id;
    lastRenderedSheetId = sh.id;
    splitCtrls.classList.toggle("hidden", sh.layout !== "split");

    const hasShared = Boolean((sh.shared_header || "").trim()) || (sameSheet && document.getElementById("checkSharedHeader").checked);
    document.getElementById("checkSharedHeader").checked = hasShared;
    document.getElementById("sharedHeaderWrap").classList.toggle("hidden", !hasShared);
    document.getElementById("inputSharedHeader").value = sh.shared_header || "";

    const hasSharedFooter = Boolean((sh.shared_footer || "").trim()) || (sameSheet && document.getElementById("checkSharedFooter").checked);
    document.getElementById("checkSharedFooter").checked = hasSharedFooter;
    document.getElementById("sharedFooterWrap").classList.toggle("hidden", !hasSharedFooter);
    document.getElementById("inputSharedFooter").value = sh.shared_footer || "";

    document.getElementById("tabLeft").classList.toggle("active", state.activeSide === "left");
    document.getElementById("tabRight").classList.toggle("active", state.activeSide === "right");
    document.getElementById("btnCopySide").textContent =
      state.activeSide === "left" ? "Дубль → вправо" : "← Дубль влево";

    const p = activePanel();
    document.getElementById("inputTopText").value = p.top_text || "";
    document.getElementById("inputMainText").value = p.main_text || "";
    document.getElementById("inputBottomText").value = p.bottom_text || "";
    document.getElementById("checkUppercase").checked = p.uppercase !== false;
    document.getElementById("checkDuplicateArrow").checked = Boolean(p.duplicate_arrow);

    const lsPct = Math.max(0, Math.min(100, Math.round((p.letter_spacing || 0) * 100)));
    const lgVal = typeof p.line_spacing === "number" ? p.line_spacing : 0.14;
    const lgPct = Math.max(0, Math.min(100, Math.round(((lgVal - 0.14) / 0.66) * 100)));
    const sxPct = Math.max(80, Math.min(220, Math.round((typeof p.text_scale_x === "number" ? p.text_scale_x : 1.0) * 100)));
    const syPct = Math.max(80, Math.min(240, Math.round((typeof p.text_scale_y === "number" ? p.text_scale_y : 1.0) * 100)));
    document.getElementById("inputLetterSpacing").value = String(lsPct);
    document.getElementById("valLetterSpacing").textContent = `${lsPct}%`;
    document.getElementById("inputLineSpacing").value = String(lgPct);
    document.getElementById("valLineSpacing").textContent = `${lgPct}%`;
    document.getElementById("inputScaleX").value = String(sxPct);
    document.getElementById("valScaleX").textContent = `${sxPct}%`;
    document.getElementById("inputScaleY").value = String(syPct);
    document.getElementById("valScaleY").textContent = `${syPct}%`;
    document.getElementById("btnResetSpacing").classList.toggle(
      "hidden",
      lsPct === 0 && lgPct === 0 && sxPct === 100 && syPct === 100
    );

    syncFieldCheckboxes(p);

    const place = p.arrow_placement || "auto";
    document.querySelectorAll("#placementGrid .place-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-place") === place);
    });

    const hasSec = Boolean(p.secondary);
    document.getElementById("checkSecondary").checked = hasSec;
    document.getElementById("secondaryFields").classList.toggle("hidden", !hasSec);
    if (hasSec) {
      document.getElementById("inputSecTop").value = p.secondary.top_text || "";
      document.getElementById("inputSecMain").value = p.secondary.main_text || "";
      document.getElementById("inputSecBottom").value = p.secondary.bottom_text || "";
      document.getElementById("selectSecArrow").value = p.secondary.arrow || "none";
      document.getElementById("selectSecPlacement").value = p.secondary.arrow_placement || "auto";
    }

    renderArrowPicker();
    renderDirectionalLabelsBox(p);
  }

  function schedulePreview(delayMs = 90) {
    clearTimeout(state.previewTimer);
    if (delayMs <= 0) {
      updatePreview();
    } else {
      state.previewTimer = setTimeout(updatePreview, delayMs);
    }
  }

  async function updatePreview() {
    const sh = currentSheet();
    if (!sh) return;
    const seq = ++state.previewSeq;
    if (state.previewAbort) {
      state.previewAbort.abort();
    }
    const ctrl = new AbortController();
    state.previewAbort = ctrl;

    const wrapEl = document.querySelector(".paper-canvas-wrap");
    if (wrapEl) wrapEl.classList.add("loading");

    try {
      const res = await fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(sh),
        signal: ctrl.signal,
      });
      if (seq !== state.previewSeq) return;
      if (!res.ok) {
        const msg = await res.text().catch(() => "");
        console.error("Preview error:", res.status, msg);
        showToast("Ошибка отрисовки предпросмотра");
        return;
      }
      const blob = await res.blob();
      if (seq !== state.previewSeq) return;
      const imgEl = document.getElementById("previewImage");
      const oldUrl = imgEl.dataset.blobUrl;
      const newUrl = URL.createObjectURL(blob);
      imgEl.src = newUrl;
      imgEl.dataset.blobUrl = newUrl;
      if (oldUrl) URL.revokeObjectURL(oldUrl);
    } catch (err) {
      if (err.name !== "AbortError") {
        console.error(err);
        showToast("Не удалось обновить предпросмотр");
      }
    } finally {
      if (seq === state.previewSeq && wrapEl) {
        wrapEl.classList.remove("loading");
      }
    }
  }

  function onPanelEdited() {
    state.hasUnexportedData = state.sheets.length > 0;
    saveState();
    renderSheetList();
    renderSummary();
    schedulePreview(90);
  }

  function onStateChanged(opts = {}) {
    if (!opts.initial) {
      state.hasUnexportedData = state.sheets.length > 0;
    }
    saveState();
    renderSummary();
    renderSheetList(Boolean(opts.scrollActive));
    renderToolbarAndHotspots();
    renderInspector();
    const sh = currentSheet();
    if (sh && sh.style && sh.style !== state.arrowsStyle) {
      fetchArrows(sh.style);
    }
    schedulePreview(opts.scrollActive ? 0 : 15);
  }

  function triggerDownload(url, filename) {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  async function exportAllFiles(kind = "pdf", opts = {}) {
    const a3Count = state.sheets.filter((s) => s.format === "A3").length;
    const a4Count = state.sheets.filter((s) => s.format === "A4").length;
    const formats = [];
    if (a3Count > 0) formats.push("A3");
    if (a4Count > 0) formats.push("A4");
    if (formats.length === 0) return false;

    const isPdf = kind === "pdf";
    const endpoint = isPdf ? "/api/export/pdf" : "/api/export/docx";
    const ext = isPdf ? "pdf" : "docx";
    const btnPdf = document.getElementById("btnExportPdf");
    const btnDocx = document.getElementById("btnExport");
    const activeLbl = document.getElementById(isPdf ? "btnExportPdfLabel" : "btnExportLabel");
    const prevLabel = activeLbl ? activeLbl.textContent : "";

    if (btnPdf) btnPdf.disabled = true;
    if (btnDocx) btnDocx.disabled = true;
    if (activeLbl) activeLbl.textContent = "Генерация...";

    Object.values(state.lastExportBlobs).forEach((entry) => {
      if (entry && entry.url) URL.revokeObjectURL(entry.url);
    });
    state.lastExportBlobs = {};

    try {
      for (const fmt of formats) {
        const res = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sheets: state.sheets, format_filter: fmt }),
        });
        if (!res.ok) throw new Error(`Ошибка генерации ${ext.toUpperCase()} ${fmt}`);
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const filename = fmt === "A3" ? `указатели_А3.${ext}` : `указатели_А4.${ext}`;
        const count = fmt === "A3" ? a3Count : a4Count;
        state.lastExportBlobs[fmt] = { url, filename, count };
      }

      formats.forEach((fmt, i) => {
        const entry = state.lastExportBlobs[fmt];
        setTimeout(() => triggerDownload(entry.url, entry.filename), i * 350);
      });

      state.hasUnexportedData = false;
      if (!opts.silentModal) {
        openExportModal(formats, kind);
      }
      return true;
    } catch (err) {
      console.error(err);
      showToast(`Не удалось сгенерировать ${ext.toUpperCase()}`);
      return false;
    } finally {
      if (btnPdf) btnPdf.disabled = false;
      if (btnDocx) btnDocx.disabled = false;
      if (activeLbl) activeLbl.textContent = prevLabel;
      renderSummary();
    }
  }

  function exportAllPdf(opts = {}) {
    return exportAllFiles("pdf", opts);
  }

  function exportAllDocx(opts = {}) {
    return exportAllFiles("docx", opts);
  }

  function openExportModal(formats, kind = "pdf") {
    const modal = document.getElementById("exportModal");
    const titleEl = document.getElementById("exportModalTitle");
    const desc = document.getElementById("exportModalDesc");
    const list = document.getElementById("modalDownloads");
    const isPdf = kind === "pdf";

    if (titleEl) {
      titleEl.textContent = isPdf ? "Файлы PDF готовы" : "Файлы Word готовы";
    }

    if (formats.length === 2) {
      desc.textContent = isPdf
        ? "Сформированы 2 PDF-файла с точным масштабом страниц А3 и А4 (альбомная ориентация, без белых полос). Загрузка запущена автоматически:"
        : "Сформированы 2 файла Word с точным масштабом страниц А3 и А4 (альбомная ориентация). Загрузка запущена автоматически:";
    } else {
      const fmt = formats[0];
      desc.textContent = isPdf
        ? `PDF-файл формата ${fmt} (альбомная ориентация, без полос) сформирован и отправлен на скачивание.`
        : `Файл Word формата ${fmt} (альбомная ориентация) сформирован и отправлен на скачивание.`;
    }

    list.innerHTML = "";
    for (const fmt of formats) {
      const entry = state.lastExportBlobs[fmt];
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-secondary";
      b.textContent = `⬇ Скачать ${entry.filename} (${entry.count} стр.)`;
      b.addEventListener("click", () => triggerDownload(entry.url, entry.filename));
      list.appendChild(b);
    }

    modal.classList.remove("hidden");
  }

  function addNewBlankSheet() {
    state.sheets.push(
      normalizeSheet({
        id: uid(),
        format: currentSheet()?.format || "A4",
        layout: "single",
        style: currentSheet()?.style || "modern",
        left: makeDefaultPanel({ main_text: "АУДИТОРИЯ", arrow: "right" }),
      })
    );
    state.selectedIndex = state.sheets.length - 1;
    state.activeSide = "left";
    onStateChanged({ scrollActive: true });
  }

  function wireEvents() {
    document.getElementById("btnAddSheet").addEventListener("click", addNewBlankSheet);
    document.getElementById("btnEmptyAdd").addEventListener("click", addNewBlankSheet);

    document.getElementById("btnAllA3").addEventListener("click", () => {
      if (!state.sheets.length) return;
      state.sheets.forEach((s) => (s.format = "A3"));
      onStateChanged();
      showToast("Все листы переведены в A3");
    });

    document.getElementById("btnAllA4").addEventListener("click", () => {
      if (!state.sheets.length) return;
      state.sheets.forEach((s) => (s.format = "A4"));
      onStateChanged();
      showToast("Все листы переведены в A4");
    });

    document.getElementById("btnClearAll").addEventListener("click", () => {
      state.sheets = [];
      state.selectedIndex = -1;
      state.activeSide = "left";
      onStateChanged();
      showToast("Список листов очищен");
    });

    const btnTpl = document.getElementById("btnTemplates");
    const menuTpl = document.getElementById("templatesMenu");
    btnTpl.addEventListener("click", (e) => {
      e.stopPropagation();
      menuTpl.classList.toggle("hidden");
    });
    document.getElementById("btnEmptyTemplates").addEventListener("click", (e) => {
      e.stopPropagation();
      menuTpl.classList.remove("hidden");
    });
    document.addEventListener("click", () => menuTpl.classList.add("hidden"));

    // Toolbar
    document.getElementById("segA3").addEventListener("click", () => {
      if (!currentSheet()) return;
      currentSheet().format = "A3";
      onStateChanged();
    });
    document.getElementById("segA4").addEventListener("click", () => {
      if (!currentSheet()) return;
      currentSheet().format = "A4";
      onStateChanged();
    });
    document.getElementById("segSingle").addEventListener("click", () => {
      if (!currentSheet()) return;
      currentSheet().layout = "single";
      state.activeSide = "left";
      onStateChanged();
    });
    document.getElementById("segSplit").addEventListener("click", () => {
      if (!currentSheet()) return;
      currentSheet().layout = "split";
      onStateChanged();
    });
    document.getElementById("selectStyle").addEventListener("change", async (e) => {
      if (!currentSheet()) return;
      const style = e.target.value;
      currentSheet().style = style;
      await fetchArrows(style);
      onStateChanged();
    });

    // Split controls
    document.querySelectorAll(".side-tab, .hotspot").forEach((el) => {
      el.addEventListener("click", () => {
        state.activeSide = el.getAttribute("data-side") || "left";
        renderToolbarAndHotspots();
        renderInspector();
      });
    });

    document.getElementById("btnSwapSides").addEventListener("click", () => {
      const sh = currentSheet();
      if (!sh) return;
      const tmp = sh.left;
      sh.left = sh.right;
      sh.right = tmp;
      onStateChanged();
      showToast("Стороны поменяны местами");
    });

    document.getElementById("btnCopySide").addEventListener("click", () => {
      const sh = currentSheet();
      if (!sh) return;
      if (state.activeSide === "left") {
        sh.right = JSON.parse(JSON.stringify(sh.left));
        showToast("Левая часть скопирована в правую");
      } else {
        sh.left = JSON.parse(JSON.stringify(sh.right));
        showToast("Правая часть скопирована в левую");
      }
      onStateChanged();
    });

    document.getElementById("checkSharedHeader").addEventListener("change", (e) => {
      if (!currentSheet()) return;
      const wrap = document.getElementById("sharedHeaderWrap");
      wrap.classList.toggle("hidden", !e.target.checked);
      if (!e.target.checked) {
        currentSheet().shared_header = "";
        document.getElementById("inputSharedHeader").value = "";
        onPanelEdited();
      } else {
        document.getElementById("inputSharedHeader").focus();
      }
    });

    document.getElementById("inputSharedHeader").addEventListener("input", (e) => {
      if (!currentSheet()) return;
      currentSheet().shared_header = e.target.value;
      onPanelEdited();
    });

    document.getElementById("checkSharedFooter").addEventListener("change", (e) => {
      if (!currentSheet()) return;
      const wrap = document.getElementById("sharedFooterWrap");
      wrap.classList.toggle("hidden", !e.target.checked);
      if (!e.target.checked) {
        currentSheet().shared_footer = "";
        document.getElementById("inputSharedFooter").value = "";
        onPanelEdited();
      } else {
        document.getElementById("inputSharedFooter").focus();
      }
    });

    document.getElementById("inputSharedFooter").addEventListener("input", (e) => {
      if (!currentSheet()) return;
      currentSheet().shared_footer = e.target.value;
      onPanelEdited();
    });

    // Step 1 checkboxes & text fields
    document.getElementById("checkOnlyRoomArrow").addEventListener("change", (e) => {
      const p = activePanel();
      if (!p) return;
      if (e.target.checked) {
        p.top_text = "";
        p.bottom_text = "";
        document.getElementById("inputTopText").value = "";
        document.getElementById("inputBottomText").value = "";
        document.getElementById("checkHasTop").checked = false;
        document.getElementById("checkHasBottom").checked = false;
        document.getElementById("topTextWrap").classList.add("hidden");
        document.getElementById("bottomTextWrap").classList.add("hidden");
        onPanelEdited();
      } else {
        document.getElementById("checkHasTop").checked = true;
        document.getElementById("topTextWrap").classList.remove("hidden");
        document.getElementById("inputTopText").focus();
      }
    });

    document.getElementById("checkHasTop").addEventListener("change", (e) => {
      const p = activePanel();
      if (!p) return;
      document.getElementById("topTextWrap").classList.toggle("hidden", !e.target.checked);
      if (!e.target.checked) {
        p.top_text = "";
        document.getElementById("inputTopText").value = "";
        document.getElementById("checkOnlyRoomArrow").checked = !(p.bottom_text || "").trim();
        onPanelEdited();
      } else {
        document.getElementById("checkOnlyRoomArrow").checked = false;
        document.getElementById("inputTopText").focus();
      }
    });

    document.getElementById("checkHasBottom").addEventListener("change", (e) => {
      const p = activePanel();
      if (!p) return;
      document.getElementById("bottomTextWrap").classList.toggle("hidden", !e.target.checked);
      if (!e.target.checked) {
        p.bottom_text = "";
        document.getElementById("inputBottomText").value = "";
        document.getElementById("checkOnlyRoomArrow").checked = !(p.top_text || "").trim();
        onPanelEdited();
      } else {
        document.getElementById("checkOnlyRoomArrow").checked = false;
        document.getElementById("inputBottomText").focus();
      }
    });

    document.getElementById("inputTopText").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      p.top_text = e.target.value;
      document.getElementById("checkOnlyRoomArrow").checked =
        !(p.top_text || "").trim() && !(p.bottom_text || "").trim();
      onPanelEdited();
    });

    document.getElementById("inputMainText").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      p.main_text = e.target.value;
      onPanelEdited();
    });

    document.getElementById("inputBottomText").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      p.bottom_text = e.target.value;
      document.getElementById("checkOnlyRoomArrow").checked =
        !(p.top_text || "").trim() && !(p.bottom_text || "").trim();
      onPanelEdited();
    });

    function syncResetSpacingBtn() {
      const ls = Number(document.getElementById("inputLetterSpacing").value) || 0;
      const lg = Number(document.getElementById("inputLineSpacing").value) || 0;
      const sx = Number(document.getElementById("inputScaleX").value) || 100;
      const sy = Number(document.getElementById("inputScaleY").value) || 100;
      document.getElementById("btnResetSpacing").classList.toggle(
        "hidden",
        ls === 0 && lg === 0 && sx === 100 && sy === 100
      );
    }

    document.getElementById("inputLetterSpacing").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      const pct = Number(e.target.value) || 0;
      p.letter_spacing = Math.round(pct) / 100;
      if (p.secondary) p.secondary.letter_spacing = p.letter_spacing;
      document.getElementById("valLetterSpacing").textContent = `${pct}%`;
      syncResetSpacingBtn();
      onPanelEdited();
    });

    document.getElementById("inputLineSpacing").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      const pct = Number(e.target.value) || 0;
      p.line_spacing = 0.14 + (pct / 100) * 0.66;
      if (p.secondary) p.secondary.line_spacing = p.line_spacing;
      document.getElementById("valLineSpacing").textContent = `${pct}%`;
      syncResetSpacingBtn();
      onPanelEdited();
    });

    document.getElementById("inputScaleX").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      const pct = Number(e.target.value) || 100;
      p.text_scale_x = Math.round(pct) / 100;
      if (p.secondary) p.secondary.text_scale_x = p.text_scale_x;
      document.getElementById("valScaleX").textContent = `${pct}%`;
      syncResetSpacingBtn();
      onPanelEdited();
    });

    document.getElementById("inputScaleY").addEventListener("input", (e) => {
      const p = activePanel();
      if (!p) return;
      const pct = Number(e.target.value) || 100;
      p.text_scale_y = Math.round(pct) / 100;
      if (p.secondary) p.secondary.text_scale_y = p.text_scale_y;
      document.getElementById("valScaleY").textContent = `${pct}%`;
      syncResetSpacingBtn();
      onPanelEdited();
    });

    document.getElementById("btnStretchFullSheet").addEventListener("click", () => {
      const p = activePanel();
      if (!p) return;
      p.letter_spacing = 0.16;
      p.text_scale_x = 1.15;
      p.text_scale_y = 2.20;
      if (p.secondary) {
        p.secondary.letter_spacing = 0.16;
        p.secondary.text_scale_x = 1.15;
        p.secondary.text_scale_y = 2.20;
      }
      document.getElementById("inputLetterSpacing").value = "16";
      document.getElementById("valLetterSpacing").textContent = "16%";
      document.getElementById("inputScaleX").value = "115";
      document.getElementById("valScaleX").textContent = "115%";
      document.getElementById("inputScaleY").value = "220";
      document.getElementById("valScaleY").textContent = "220%";
      document.getElementById("btnResetSpacing").classList.remove("hidden");
      onPanelEdited();
      showToast("Текст расширен на весь лист (только для этого указателя)");
    });

    document.getElementById("btnResetSpacing").addEventListener("click", () => {
      const p = activePanel();
      if (!p) return;
      p.letter_spacing = 0.0;
      p.line_spacing = 0.14;
      p.text_scale_x = 1.0;
      p.text_scale_y = 1.0;
      if (p.secondary) {
        p.secondary.letter_spacing = 0.0;
        p.secondary.line_spacing = 0.14;
        p.secondary.text_scale_x = 1.0;
        p.secondary.text_scale_y = 1.0;
      }
      document.getElementById("inputLetterSpacing").value = "0";
      document.getElementById("valLetterSpacing").textContent = "0%";
      document.getElementById("inputLineSpacing").value = "0";
      document.getElementById("valLineSpacing").textContent = "0%";
      document.getElementById("inputScaleX").value = "100";
      document.getElementById("valScaleX").textContent = "100%";
      document.getElementById("inputScaleY").value = "100";
      document.getElementById("valScaleY").textContent = "100%";
      document.getElementById("btnResetSpacing").classList.add("hidden");
      onPanelEdited();
    });

    // Step 2: Duplicate arrow
    document.getElementById("checkDuplicateArrow").addEventListener("change", (e) => {
      const p = activePanel();
      if (!p) return;
      p.duplicate_arrow = e.target.checked;
      onPanelEdited();
    });

    const btnClearDir = document.getElementById("btnClearDirLabels");
    if (btnClearDir) {
      btnClearDir.addEventListener("click", () => {
        const p = activePanel();
        if (!p) return;
        p.dir_labels = null;
        if (hasLegacyDirectionalSecondary(p)) {
          p.secondary = null;
        }
        renderInspector();
        onPanelEdited();
      });
    }

    // Step 3: Placement buttons
    document.querySelectorAll("#placementGrid .place-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = activePanel();
        if (!p) return;
        const place = btn.getAttribute("data-place") || "auto";
        p.arrow_placement = place;
        document.querySelectorAll("#placementGrid .place-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        onPanelEdited();
      });
    });

    // Extra details
    document.getElementById("checkUppercase").addEventListener("change", (e) => {
      const p = activePanel();
      if (!p) return;
      p.uppercase = e.target.checked;
      onPanelEdited();
    });

    document.getElementById("checkSecondary").addEventListener("change", (e) => {
      const p = activePanel();
      if (!p) return;
      if (e.target.checked) {
        p.secondary = {
          top_text: "8-9 КЛАСС",
          main_text: "Г-404",
          bottom_text: "",
          arrow: "none",
          arrow_placement: "auto",
          duplicate_arrow: false,
          letter_spacing: p.letter_spacing || 0.0,
          line_spacing: typeof p.line_spacing === "number" ? p.line_spacing : 0.14,
          text_scale_x: typeof p.text_scale_x === "number" ? p.text_scale_x : 1.0,
          text_scale_y: typeof p.text_scale_y === "number" ? p.text_scale_y : 1.0,
        };
      } else {
        p.secondary = null;
      }
      renderInspector();
      onPanelEdited();
    });

    document.getElementById("inputSecTop").addEventListener("input", (e) => {
      const p = activePanel();
      if (p && p.secondary) {
        p.secondary.top_text = e.target.value;
        onPanelEdited();
      }
    });
    document.getElementById("inputSecMain").addEventListener("input", (e) => {
      const p = activePanel();
      if (p && p.secondary) {
        p.secondary.main_text = e.target.value;
        onPanelEdited();
      }
    });
    document.getElementById("inputSecBottom").addEventListener("input", (e) => {
      const p = activePanel();
      if (p && p.secondary) {
        p.secondary.bottom_text = e.target.value;
        onPanelEdited();
      }
    });
    document.getElementById("selectSecArrow").addEventListener("change", (e) => {
      const p = activePanel();
      if (p && p.secondary) {
        p.secondary.arrow = e.target.value;
        onPanelEdited();
      }
    });
    document.getElementById("selectSecPlacement").addEventListener("change", (e) => {
      const p = activePanel();
      if (p && p.secondary) {
        p.secondary.arrow_placement = e.target.value;
        onPanelEdited();
      }
    });

    // Export PDF / DOCX
    const btnPdf = document.getElementById("btnExportPdf");
    if (btnPdf) btnPdf.addEventListener("click", () => exportAllPdf());
    document.getElementById("btnExport").addEventListener("click", () => exportAllDocx());
    document.getElementById("btnCloseModal").addEventListener("click", () => {
      document.getElementById("exportModal").classList.add("hidden");
    });
    document.getElementById("btnModalOk").addEventListener("click", () => {
      document.getElementById("exportModal").classList.add("hidden");
    });

    // Save / Load Configuration (.json)
    document.getElementById("btnSaveConfig").addEventListener("click", exportConfigFile);
    const openFilePicker = () => {
      const inp = document.getElementById("configFileInput");
      inp.value = "";
      inp.click();
    };
    document.getElementById("btnLoadConfig").addEventListener("click", openFilePicker);
    document.getElementById("btnEmptyLoadConfig").addEventListener("click", openFilePicker);
    document.getElementById("configFileInput").addEventListener("change", (e) => {
      const file = e.target.files && e.target.files[0];
      if (file) readConfigFile(file);
    });

    document.getElementById("btnLoadCfgReplace").addEventListener("click", () => {
      applyPendingConfig("replace");
    });
    document.getElementById("btnLoadCfgAppend").addEventListener("click", () => {
      applyPendingConfig("append");
    });
    document.getElementById("btnLoadCfgCancel").addEventListener("click", closeLoadConfigModal);
    document.getElementById("btnLoadCfgCloseX").addEventListener("click", closeLoadConfigModal);

    // Drag & Drop .json config file anywhere onto window
    document.addEventListener("dragover", (e) => {
      if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files")) {
        e.preventDefault();
      }
    });
    document.addEventListener("drop", (e) => {
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file && file.name.toLowerCase().endsWith(".json")) {
        e.preventDefault();
        readConfigFile(file);
      }
    });

    // Exit / Pre-close download prompt
    document.getElementById("btnExitApp").addEventListener("click", () => {
      if (state.sheets.length > 0) {
        openExitModal();
      } else {
        shutdownAndClose();
      }
    });
    document.getElementById("btnExitDownloadAndQuit").addEventListener("click", async () => {
      closeExitModal();
      const ok = await exportAllPdf({ silentModal: true });
      if (ok) {
        setTimeout(() => shutdownAndClose(), 1200);
      }
    });
    document.getElementById("btnExitDownloadOnly").addEventListener("click", async () => {
      closeExitModal();
      await exportAllPdf();
    });
    const btnExitDocx = document.getElementById("btnExitDownloadDocx");
    if (btnExitDocx) {
      btnExitDocx.addEventListener("click", async () => {
        closeExitModal();
        await exportAllDocx();
      });
    }
    document.getElementById("btnExitSaveConfig").addEventListener("click", () => {
      closeExitModal();
      exportConfigFile();
    });
    document.getElementById("btnExitQuitOnly").addEventListener("click", () => {
      closeExitModal();
      shutdownAndClose();
    });
    document.getElementById("btnExitCancel").addEventListener("click", closeExitModal);
    document.getElementById("btnExitCloseX").addEventListener("click", closeExitModal);

    // Copy LAN URL
    document.getElementById("networkPill").addEventListener("click", async () => {
      const pill = document.getElementById("networkPill");
      const url = pill.dataset.url;
      if (!url) return;
      try {
        await navigator.clipboard.writeText(url);
        showToast(`Скопировано: ${url} (можно открыть на другом ПК)`);
      } catch (_) {
        showToast(`Адрес в локальной сети: ${url}`);
      }
    });
  }

  let pendingConfigImport = null;

  function formatConfigFilename() {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `указатели_конфиг_${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}_${pad(
      d.getHours()
    )}-${pad(d.getMinutes())}.json`;
  }

  function exportConfigFile() {
    if (!state.sheets.length) {
      showToast("Сначала добавьте хотя бы один лист");
      return;
    }
    const payload = {
      app: "ykazateli-mpei",
      version: 1,
      exported_at: new Date().toISOString(),
      selectedIndex: state.selectedIndex,
      sheets: state.sheets,
    };
    const jsonText = JSON.stringify(payload, null, 2);
    const blob = new Blob([jsonText], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const filename = formatConfigFilename();
    triggerDownload(url, filename);
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    state.hasUnexportedData = false;
    showToast(`Конфигурация сохранена (${state.sheets.length} лист.)`);
  }

  function readConfigFile(file) {
    const reader = new FileReader();
    reader.onload = () => {
      importConfigText(String(reader.result || ""), file.name);
    };
    reader.onerror = () => {
      showToast("Не удалось прочитать файл конфигурации");
    };
    reader.readAsText(file, "utf-8");
  }

  function importConfigText(rawText, filename = "конфиг.json") {
    try {
      const parsed = JSON.parse(rawText);
      let rawSheets = null;
      let selIdx = 0;

      if (Array.isArray(parsed)) {
        rawSheets = parsed;
      } else if (parsed && typeof parsed === "object" && Array.isArray(parsed.sheets)) {
        rawSheets = parsed.sheets;
        if (typeof parsed.selectedIndex === "number") selIdx = parsed.selectedIndex;
      } else if (parsed && typeof parsed === "object" && (parsed.left || parsed.format)) {
        rawSheets = [parsed];
      }

      if (!rawSheets || rawSheets.length === 0) {
        showToast("В файле не найдено ни одного листа указателей");
        return false;
      }

      const loaded = rawSheets.map((s) => normalizeSheet(s));
      if (state.sheets.length === 0) {
        applyLoadedSheets(loaded, selIdx, "replace", filename);
      } else {
        pendingConfigImport = { sheets: loaded, selectedIndex: selIdx, filename };
        document.getElementById("loadConfigDesc").textContent =
          `В файле «${filename}» найдено листов: ${loaded.length}. Заменить текущие листы или добавить в конец списка?`;
        document.getElementById("loadConfigModal").classList.remove("hidden");
      }
      return true;
    } catch (err) {
      console.error(err);
      showToast("Неверный формат файла конфигурации (.json)");
      return false;
    }
  }

  function applyPendingConfig(mode) {
    if (!pendingConfigImport) return;
    const { sheets, selectedIndex, filename } = pendingConfigImport;
    closeLoadConfigModal();
    applyLoadedSheets(sheets, selectedIndex, mode, filename);
  }

  function closeLoadConfigModal() {
    pendingConfigImport = null;
    document.getElementById("loadConfigModal").classList.add("hidden");
  }

  function applyLoadedSheets(loadedSheets, selIdx, mode, filename) {
    if (mode === "append") {
      const prevLen = state.sheets.length;
      const cloned = loadedSheets.map((s) => ({ ...s, id: uid() }));
      state.sheets = state.sheets.concat(cloned);
      state.selectedIndex = prevLen;
      state.activeSide = "left";
      onStateChanged({ scrollActive: true });
      showToast(`Добавлено листов: ${cloned.length} из «${filename}»`);
    } else {
      state.sheets = loadedSheets.map((s) => ({ ...s, id: s.id || uid() }));
      state.selectedIndex = Math.min(Math.max(0, selIdx || 0), state.sheets.length - 1);
      state.activeSide = "left";
      onStateChanged({ initial: true, scrollActive: true });
      state.hasUnexportedData = false;
      showToast(`Загружена конфигурация: ${state.sheets.length} лист.`);
    }
  }

  function openExitModal() {
    const modal = document.getElementById("exitModal");
    const desc = document.getElementById("exitModalDesc");
    const btnDlQuit = document.getElementById("btnExitDownloadAndQuit");
    const btnDlOnly = document.getElementById("btnExitDownloadOnly");
    const btnDlDocx = document.getElementById("btnExitDownloadDocx");
    const btnSaveCfg = document.getElementById("btnExitSaveConfig");
    const count = state.sheets.length;

    if (count > 0) {
      desc.textContent = state.hasUnexportedData
        ? `У вас подготовлено листов: ${count}. Скачать готовые файлы PDF или сохранить конфигурацию перед закрытием?`
        : `Подготовлено листов: ${count}. Вы можете ещё раз скачать файлы PDF/Word, сохранить конфигурацию или завершить работу.`;
      btnDlQuit.classList.remove("hidden");
      btnDlOnly.classList.remove("hidden");
      if (btnDlDocx) btnDlDocx.classList.remove("hidden");
      btnSaveCfg.classList.remove("hidden");
    } else {
      desc.textContent = "Листов нет. Завершить работу программы?";
      btnDlQuit.classList.add("hidden");
      btnDlOnly.classList.add("hidden");
      if (btnDlDocx) btnDlDocx.classList.add("hidden");
      btnSaveCfg.classList.add("hidden");
    }
    modal.classList.remove("hidden");
  }

  function closeExitModal() {
    document.getElementById("exitModal").classList.add("hidden");
  }

  function sendPing() {
    if (state.isShuttingDown) return;
    fetch("/api/client/ping", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tab_id: state.tabId }),
      keepalive: true,
    }).catch(() => {});
  }

  function sendByeBeacon() {
    const payload = JSON.stringify({ tab_id: state.tabId });
    if (navigator.sendBeacon) {
      const blob = new Blob([payload], { type: "application/json" });
      navigator.sendBeacon("/api/client/bye", blob);
    } else {
      fetch("/api/client/bye", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      }).catch(() => {});
    }
  }

  async function shutdownAndClose() {
    state.allowCloseOnce = true;
    state.isShuttingDown = true;
    try {
      await fetch("/api/shutdown", { method: "POST", keepalive: true });
    } catch (_) {}
    document.getElementById("shutdownScreen").classList.remove("hidden");
    try {
      window.close();
    } catch (_) {}
  }

  let exitPromptTimer = null;

  window.addEventListener("beforeunload", (e) => {
    if (state.allowCloseOnce || state.isShuttingDown) return;
    if (state.sheets.length > 0 && state.hasUnexportedData) {
      e.preventDefault();
      e.returnValue = "";
      clearTimeout(exitPromptTimer);
      exitPromptTimer = setTimeout(() => {
        if (!state.allowCloseOnce && !state.isShuttingDown) {
          openExitModal();
        }
      }, 150);
    }
  });

  window.addEventListener("pagehide", () => {
    clearTimeout(exitPromptTimer);
    if (!state.isShuttingDown) {
      sendByeBeacon();
    }
  });

  async function fetchNetworkInfo() {
    try {
      const res = await fetch("/api/network-info");
      if (!res.ok) return;
      const data = await res.json();
      const pill = document.getElementById("networkPill");
      const txt = document.getElementById("networkPillText");
      if (data.lan_enabled && data.urls && data.urls.length > 0) {
        const primary = data.urls[0];
        pill.dataset.url = primary;
        txt.textContent = `Сеть: ${primary.replace(/^https?:\/\//, "")}`;
        pill.title =
          `Откройте на другом компьютере в сети:\n${data.urls.join("\n")}\n\nНажмите, чтобы скопировать`;
        pill.classList.remove("hidden");
      } else {
        pill.classList.add("hidden");
      }
    } catch (_) {}
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && !state.isShuttingDown) {
      sendPing();
    }
  });
  window.addEventListener("focus", () => {
    if (!state.isShuttingDown) {
      sendPing();
    }
  });

  async function init() {
    const hadStored = loadState();
    state.hasUnexportedData = hadStored && state.sheets.length > 0;
    wireEvents();
    sendPing();
    setInterval(sendPing, 5000);
    await Promise.all([
      fetchArrows(currentSheet()?.style || "modern"),
      fetchTemplates(),
      fetchNetworkInfo(),
    ]);
    onStateChanged({ initial: true });
  }

  init();
})();
