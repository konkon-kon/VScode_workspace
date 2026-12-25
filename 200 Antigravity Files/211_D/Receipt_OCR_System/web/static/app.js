const state = {
  masters: { accounts: [], subaccounts: [], stores: [], warnings: [] },
  receipts: [],
  profiles: [],
  selectedReceiptId: null,
  zoom: 1,
  rotation: 0,
};

function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3800);
}

async function apiJson(url, options = {}) {
  const response = await fetch(url, options);
  const text = await response.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }
  if (!response.ok) {
    throw new Error(data.detail || `HTTP ${response.status}`);
  }
  return data;
}

function setupTabs() {
  const buttons = document.querySelectorAll(".tab");
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      buttons.forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".panel").forEach((panel) => {
        panel.classList.toggle("active", panel.id === `panel-${target}`);
      });
    });
  });
}

function renderWarnings(warnings) {
  const banner = document.getElementById("warningBanner");
  const list = document.getElementById("warningList");
  if (!banner || !list) return;
  list.innerHTML = "";
  if (!warnings || warnings.length === 0) {
    banner.classList.add("hidden");
    return;
  }
  warnings.forEach((w) => {
    const li = document.createElement("li");
    li.textContent = w.message;
    list.appendChild(li);
  });
  banner.classList.remove("hidden");
}

async function refreshStatus() {
  const status = await apiJson("/api/status");
  const setText = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(value);
  };
  setText("statInbox", status.inbox_count);
  setText("statPending", status.pending_count);
  setText("statApproved", status.approved_count);
  setText("statExported", status.exported_count);

  const pill = document.getElementById("lmStatusPill");
  if (pill) {
    if (status.lm_studio.connected) {
      pill.textContent = `LM Studio: ${status.lm_studio.model_id}`;
      pill.className = "pill pill-ok";
    } else {
      pill.textContent = "LM Studio: Offline";
      pill.className = "pill pill-warn";
      pill.title = status.lm_studio.error || "";
    }
  }
  renderWarnings(status.warnings);
}

async function loadInbox() {
  const body = document.getElementById("inboxTableBody");
  if (!body) return;
  const items = await apiJson("/api/inbox");
  body.innerHTML = "";
  if (items.length === 0) {
    body.innerHTML = '<tr><td colspan="2" class="muted">受信箱は空です。</td></tr>';
    return;
  }
  items.forEach((item) => {
    const tr = document.createElement("tr");
    const nameTd = document.createElement("td");
    nameTd.textContent = item.filename;
    const sizeTd = document.createElement("td");
    sizeTd.textContent = `${Math.round(item.size_bytes / 1024)} KB`;
    tr.append(nameTd, sizeTd);
    body.appendChild(tr);
  });
}

function populateSelectOptions() {
  const storeSelect = document.getElementById("revStore");
  if (storeSelect) {
    const current = storeSelect.value;
    storeSelect.innerHTML = '<option value="">(未選択)</option>';
    state.masters.stores.forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s.store_id;
      opt.textContent = s.store_id;
      storeSelect.appendChild(opt);
    });
    storeSelect.value = current;
  }

  ["revDebit", "revCredit"].forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const current = sel.value;
    sel.innerHTML = '<option value="">(未選択)</option>';
    state.masters.accounts.forEach((a) => {
      const opt = document.createElement("option");
      opt.value = a.code;
      opt.textContent = `${a.code} ${a.name}`;
      opt.dataset.name = a.name;
      sel.appendChild(opt);
    });
    sel.value = current;
  });
}

function renderMastersTables(filterText = "") {
  const info = document.getElementById("masterFilesInfo");
  if (info) {
    info.textContent =
      `COA: ${state.masters.coa_file} (${state.masters.accounts.length} 科目 / ` +
      `${state.masters.subaccounts.length} 補助) · Store: ${state.masters.store_alias_file} ` +
      `(${state.masters.stores.length} 店舗)`;
  }

  const q = filterText.trim().toLowerCase();
  const storesBody = document.getElementById("storesTableBody");
  if (storesBody) {
    storesBody.innerHTML = "";
    state.masters.stores
      .filter((s) => {
        if (!q) return true;
        return [s.store_id, s.invoice_number, s.phone_number, ...s.aliases]
          .join(" ")
          .toLowerCase()
          .includes(q);
      })
      .forEach((s) => {
        const tr = document.createElement("tr");
        const idTd = document.createElement("td");
        idTd.textContent = s.store_id;
        const metaTd = document.createElement("td");
        metaTd.textContent = [s.invoice_number, s.phone_number].filter(Boolean).join(" / ");
        const aliasTd = document.createElement("td");
        aliasTd.textContent = s.aliases.join(" | ");
        tr.append(idTd, metaTd, aliasTd);
        storesBody.appendChild(tr);
      });
  }

  const accountsBody = document.getElementById("accountsTableBody");
  if (accountsBody) {
    accountsBody.innerHTML = "";
    state.masters.accounts
      .filter((a) => !q || `${a.code} ${a.name} ${a.category}`.toLowerCase().includes(q))
      .forEach((a) => {
        const tr = document.createElement("tr");
        const codeTd = document.createElement("td");
        codeTd.textContent = a.code;
        const nameTd = document.createElement("td");
        nameTd.textContent = a.name;
        const catTd = document.createElement("td");
        catTd.textContent = a.category;
        tr.append(codeTd, nameTd, catTd);
        accountsBody.appendChild(tr);
      });
    state.masters.subaccounts
      .filter((sub) => !q || `${sub.parent_account_code} ${sub.code} ${sub.name}`.toLowerCase().includes(q))
      .forEach((sub) => {
        const tr = document.createElement("tr");
        const codeTd = document.createElement("td");
        codeTd.textContent = `${sub.parent_account_code}-${sub.code}`;
        const nameTd = document.createElement("td");
        nameTd.textContent = sub.name;
        const catTd = document.createElement("td");
        catTd.textContent = `補助 (${sub.parent_account_name})`;
        tr.append(codeTd, nameTd, catTd);
        accountsBody.appendChild(tr);
      });
  }
}

async function loadMasters() {
  state.masters = await apiJson("/api/masters");
  populateSelectOptions();
  const search = document.getElementById("masterSearch");
  renderMastersTables(search ? search.value : "");
  renderWarnings(state.masters.warnings);
}

function updateImageTransform() {
  const img = document.getElementById("reviewImage");
  if (!img) return;
  img.style.transform = `scale(${state.zoom}) rotate(${state.rotation}deg)`;
}

function selectReceipt(receiptId) {
  const item = state.receipts.find((r) => r.receipt_id === receiptId);
  if (!item) return;
  state.selectedReceiptId = receiptId;
  state.zoom = 1;
  state.rotation = 0;

  document.querySelectorAll(".receipt-item").forEach((el) => {
    el.classList.toggle("active", Number(el.dataset.id) === receiptId);
  });

  document.getElementById("revReceiptId").value = String(item.receipt_id);
  document.getElementById("revDate").value = item.receipt_date_iso || "";
  document.getElementById("revStore").value = item.matched_store_id || "";
  document.getElementById("revTotal").value = String(item.total_amount ?? 0);
  document.getElementById("revTax").value = String(item.tax_total ?? 0);
  document.getElementById("revBook").value = item.book_label || "";
  document.getElementById("revInvoice").value = item.invoice_number || "";
  document.getElementById("revDebit").value = item.debit_account_code || "";
  document.getElementById("revCredit").value = item.credit_account_code || "";
  document.getElementById("revMemo").value = item.memo || "";
  document.getElementById("revTranscript").value = item.raw_transcript || "";

  const img = document.getElementById("reviewImage");
  const empty = document.getElementById("reviewImageEmpty");
  img.src = `/api/receipts/${receiptId}/image?t=${Date.now()}`;
  img.classList.remove("hidden");
  empty.classList.add("hidden");
  updateImageTransform();
}

function renderArchiveTable() {
  const body = document.getElementById("archiveTableBody");
  if (!body) return;
  body.innerHTML = "";
  const items = state.receipts.filter((r) => r.status !== "pending_review");
  if (items.length === 0) {
    body.innerHTML = '<tr><td colspan="7" class="muted">承認済みレシートはまだありません。</td></tr>';
    return;
  }
  items.forEach((item) => {
    const tr = document.createElement("tr");
    [
      item.receipt_id,
      item.receipt_date_iso,
      item.matched_store_id || item.store_name_raw,
      `¥${Number(item.total_amount).toLocaleString()}`,
      item.archived_jpg_name,
      item.archived_pdf_name,
      item.status,
    ].forEach((val) => {
      const td = document.createElement("td");
      td.textContent = String(val ?? "");
      tr.appendChild(td);
    });
    body.appendChild(tr);
  });
}

async function loadReceipts() {
  state.receipts = await apiJson("/api/receipts");
  const list = document.getElementById("receiptList");
  if (list) {
    list.innerHTML = "";
    if (state.receipts.length === 0) {
      list.innerHTML = '<p class="muted">レシートがありません。</p>';
    } else {
      state.receipts.forEach((item) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "receipt-item";
        btn.dataset.id = String(item.receipt_id);
        const title = document.createElement("strong");
        title.textContent = `${item.receipt_date_iso || "日付不明"} ¥${Number(item.total_amount).toLocaleString()}`;
        const sub = document.createElement("small");
        sub.textContent = `${item.matched_store_id || item.store_name_raw || item.source_filename} (${item.status})`;
        btn.append(title, sub);
        btn.addEventListener("click", () => selectReceipt(item.receipt_id));
        list.appendChild(btn);
      });
      if (state.selectedReceiptId && state.receipts.some((r) => r.receipt_id === state.selectedReceiptId)) {
        selectReceipt(state.selectedReceiptId);
      } else {
        selectReceipt(state.receipts[0].receipt_id);
      }
    }
  }
  renderArchiveTable();
}

async function loadProfiles() {
  const select = document.getElementById("exportProfileSelect");
  const grid = document.getElementById("profilesGrid");
  if (!select && !grid) return;
  state.profiles = await apiJson("/api/export/profiles");
  if (select) {
    select.innerHTML = "";
    state.profiles.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.profile_id;
      opt.textContent = `${p.display_name} (${p.encoding})`;
      select.appendChild(opt);
    });
  }
  if (grid) {
    grid.innerHTML = "";
    state.profiles.forEach((p) => {
      const card = document.createElement("div");
      card.className = "card";
      const h3 = document.createElement("h3");
      h3.textContent = p.display_name;
      const meta = document.createElement("p");
      meta.className = "muted";
      const rates = (p.tax_rates || []).map((r) => `${r.rate_percent}%:${r.label}`).join(", ");
      meta.textContent = `ID: ${p.profile_id} · Encoding: ${p.encoding} · ${p.columns.length} 列 · Date: ${p.date_format} · Rates: ${rates}`;
      const cols = document.createElement("div");
      cols.className = "profile-cols";
      cols.textContent = p.columns.join(" / ");
      card.append(h3, meta, cols);
      grid.appendChild(card);
    });
  }
}

function bindEvents() {
  document.getElementById("refreshStatusBtn")?.addEventListener("click", async () => {
    await Promise.all([refreshStatus(), loadInbox(), loadReceipts()]);
    showToast("状態を更新しました。");
  });

  document.getElementById("uploadInboxBtn")?.addEventListener("click", async () => {
    const input = document.getElementById("inboxFileInput");
    if (!input || !input.files.length) return showToast("ファイルを選択してください。", true);
    let uploaded = 0;
    for (const file of input.files) {
      const fd = new FormData();
      fd.append("file", file);
      try {
        await apiJson("/api/inbox/upload", { method: "POST", body: fd });
        uploaded += 1;
      } catch (err) {
        showToast(`${file.name}: ${err.message}`, true);
      }
    }
    input.value = "";
    await Promise.all([loadInbox(), refreshStatus()]);
    if (uploaded > 0) showToast(`${uploaded} 件アップロードしました。`);
  });

  document.getElementById("runOcrBtn")?.addEventListener("click", async () => {
    try {
      const res = await apiJson("/api/inbox/run-ocr", { method: "POST" });
      const summary = `処理: ${res.processed}件 / 重複スキップ: ${res.skipped_duplicates}件 / エラー: ${res.errors.length}件`;
      document.getElementById("ocrRunSummary").textContent = summary;
      await Promise.all([refreshStatus(), loadInbox(), loadReceipts()]);
      showToast(summary, res.errors.length > 0);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("reloadReceiptsBtn")?.addEventListener("click", loadReceipts);
  document.getElementById("zoomInBtn")?.addEventListener("click", () => {
    state.zoom = Math.min(3, state.zoom + 0.25);
    updateImageTransform();
  });
  document.getElementById("zoomOutBtn")?.addEventListener("click", () => {
    state.zoom = Math.max(0.5, state.zoom - 0.25);
    updateImageTransform();
  });
  document.getElementById("rotateBtn")?.addEventListener("click", () => {
    state.rotation = (state.rotation + 90) % 360;
    updateImageTransform();
  });

  document.getElementById("addSelectedAliasBtn")?.addEventListener("click", async () => {
    const storeId = document.getElementById("revStore").value;
    const area = document.getElementById("revTranscript");
    const selected = area.value.substring(area.selectionStart, area.selectionEnd).trim();
    if (!storeId) return showToast("先に店舗を選択してください。", true);
    if (!selected) return showToast("テキストを選択してください。", true);
    try {
      const res = await apiJson(`/api/masters/stores/${encodeURIComponent(storeId)}/aliases`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_alias: selected }),
      });
      await loadMasters();
      showToast(`エイリアス追加: ${res.added_alias}`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("reviewForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const receiptId = Number(document.getElementById("revReceiptId").value);
    if (!receiptId) return showToast("レシートを選択してください。", true);
    const debitSel = document.getElementById("revDebit");
    const creditSel = document.getElementById("revCredit");
    const payload = {
      receipt_date_iso: document.getElementById("revDate").value.trim(),
      matched_store_id: document.getElementById("revStore").value,
      total_amount: Number(document.getElementById("revTotal").value || 0),
      tax_total: Number(document.getElementById("revTax").value || 0),
      book_label: document.getElementById("revBook").value.trim(),
      invoice_number: document.getElementById("revInvoice").value.trim(),
      debit_account_code: debitSel.value,
      debit_account_name: debitSel.selectedOptions[0]?.dataset.name || "",
      credit_account_code: creditSel.value,
      credit_account_name: creditSel.selectedOptions[0]?.dataset.name || "",
      memo: document.getElementById("revMemo").value.trim(),
    };
    try {
      const saved = await apiJson(`/api/receipts/${receiptId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      await Promise.all([loadReceipts(), loadInbox(), refreshStatus()]);
      showToast(`保存完了: ${saved.archived_jpg_name}`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("reloadMastersBtn")?.addEventListener("click", async () => {
    try {
      await apiJson("/api/masters/reload", { method: "POST" });
      await loadMasters();
      showToast("マスターファイルを再読み込みしました。");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("masterSearch")?.addEventListener("input", (event) => {
    renderMastersTables(event.target.value);
  });

  document.getElementById("exportCsvBtn")?.addEventListener("click", async () => {
    const profileId = document.getElementById("exportProfileSelect").value;
    const markExported = document.getElementById("markExportedCheckbox").checked;
    try {
      const response = await fetch("/api/export/csv", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile_id: profileId, mark_exported: markExported }),
      });
      if (!response.ok) {
        const txt = await response.text();
        throw new Error(txt);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `receipts_${profileId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      if (markExported) await Promise.all([loadReceipts(), refreshStatus()]);
      showToast("CSVをダウンロードしました。");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("runDocOcrBtn")?.addEventListener("click", async () => {
    const input = document.getElementById("docFileInput");
    if (!input || !input.files.length) return showToast("書類画像を選択してください。", true);
    const fd = new FormData();
    fd.append("file", input.files[0]);
    try {
      const res = await apiJson("/api/document-ocr", { method: "POST", body: fd });
      document.getElementById("docRawOutput").value = res.raw_ocr_text;
      document.getElementById("docTranscriptOutput").value = res.transcript;
      showToast("ドキュメントOCR完了");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("copyRawOcrBtn")?.addEventListener("click", () => {
    navigator.clipboard.writeText(document.getElementById("docRawOutput").value);
    showToast("Raw OCR Textをコピーしました。");
  });
  document.getElementById("copyTranscriptBtn")?.addEventListener("click", () => {
    navigator.clipboard.writeText(document.getElementById("docTranscriptOutput").value);
    showToast("Transcriptをコピーしました。");
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  setupTabs();
  bindEvents();
  try {
    await Promise.all([loadMasters(), loadInbox(), loadReceipts(), loadProfiles(), refreshStatus()]);
  } catch (err) {
    showToast(`初期化エラー: ${err.message}`, true);
  }
});
