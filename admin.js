/* Administrator moderation panel (/admin) for Önersene (#48, #84). */
(() => {
    const store = window.OnerseneStore;
    const { escapeHtml } = window.OnerseneDiscovery;
    const icon = window.OnerseneIcons.icon;

    async function api(path, method = "GET", body = null) {
        const init = { method, credentials: "same-origin", headers: {} };
        if (method !== "GET") init.headers["X-Onersene-Request"] = "1";
        if (body !== null) {
            init.headers["Content-Type"] = "application/json";
            init.body = JSON.stringify(body);
        }
        const response = await fetch(path, init);
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.message || "İşlem başarısız oldu.");
        return payload;
    }

    function normalizeSearch(value) {
        return String(value || "").toLocaleLowerCase("tr-TR").trim();
    }

    const SEARCHABLE_TABS = new Set(["applications", "businesses", "campaigns", "users", "actions"]);
    const ADMIN_TABS = [
        ["summary", "dashboard", "Özet"],
        ["applications", "hourglass", "Başvurular"],
        ["businesses", "store", "İşletmeler"],
        ["campaigns", "percent", "Kampanyalar"],
        ["users", "user", "Kullanıcılar"],
        ["actions", "clock", "İşlem kaydı"],
        ["system", "dashboard", "Sistem & Yedek"]
    ];

    function formatBytes(bytes) {
        const value = Number(bytes) || 0;
        if (value < 1024) return `${value} B`;
        if (value < 1024 * 1024) return `${(value / 1024).toFixed(1).replace(".", ",")} KB`;
        return `${(value / (1024 * 1024)).toFixed(2).replace(".", ",")} MB`;
    }

    function csvCell(value) {
        let text = String(value ?? "");
        if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;
        return `"${text.replace(/"/g, '""')}"`;
    }

    function exportActionsCsv(items) {
        const header = ["Tarih", "Yönetici", "İşlem", "Hedef Türü", "Hedef ID", "Gerekçe"];
        const rows = (items || []).map(a => [
            (a.createdAt || "").slice(0, 19).replace("T", " "),
            a.adminEmail || "",
            a.action || "",
            a.targetType || "",
            a.targetId ?? "",
            a.reason || ""
        ]);
        const csv = "\uFEFF" + [header, ...rows].map(row => row.map(csvCell).join(",")).join("\r\n");
        const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "onersene-islem-kaydi.csv";
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    function roleLabel(role) {
        return { admin: "Yönetici", business: "İşletme", user: "Kullanıcı" }[role] || role;
    }

    function renderAdmin(host) {
        if (store.currentUser()?.role !== "admin" || !host) return;
        const user = store.currentUser();
        let activeTab = "summary";
        let cachedItems = [];
        let searchQuery = "";
        let actionTypeFilter = "all";

        host.innerHTML = `<main class="content-page os-page admin-page"><div class="os-wrap admin-wrap" data-admin-root>
            <header class="admin-header">
                <div>
                    <span class="discovery-eyebrow">Yönetim Merkezi</span>
                    <h1>Yönetici Paneli</h1>
                    <p class="os-muted">Başvuruları, işletmeleri, kampanyaları ve kullanıcı hesaplarını tek ekrandan yönet.</p>
                </div>
                <span class="admin-operator-badge">${icon("check", { size: 14 })}<span>${escapeHtml(user.email)}</span></span>
            </header>
            <div class="admin-toolbar">
                <div class="admin-tabs" role="tablist" aria-label="Yönetici sekmeleri">
                    ${ADMIN_TABS.map(([key, iconName, label]) => `<button type="button" class="admin-tab" data-admin-tab="${key}" aria-pressed="${key === "summary"}">${icon(iconName, { size: 15 })}<span>${label}</span></button>`).join("")}
                </div>
                <div class="admin-search-bar" data-admin-search-wrap hidden>
                    ${icon("search", { size: 16 })}
                    <input type="search" data-admin-search aria-label="Listede ara" placeholder="Ad, e-posta, adres veya gerekçe ara…">
                    <select class="admin-action-filter" data-admin-action-filter aria-label="Hedef türüne göre filtrele" hidden>
                        <option value="all">Tüm işlemler</option>
                        <option value="business">İşletme</option>
                        <option value="campaign">Kampanya</option>
                        <option value="user">Kullanıcı</option>
                        <option value="system">Sistem</option>
                    </select>
                </div>
            </div>
            <p class="saved-message" data-admin-error role="alert"></p>
            <section class="admin-view" data-admin-view><p class="os-muted">Yükleniyor…</p></section>
            <dialog class="admin-reason-dialog admin-preview-dialog" data-admin-preview-dialog aria-labelledby="admin-preview-title">
                <div class="admin-preview-body" data-admin-preview-body></div>
            </dialog>
            <dialog class="admin-reason-dialog" data-admin-reason-dialog aria-labelledby="admin-reason-title">
                <form method="dialog" class="admin-reason-form" data-admin-reason-form>
                    <h2 id="admin-reason-title" data-admin-reason-title>İşlem gerekçesi</h2>
                    <p class="os-muted" data-admin-reason-desc>Bu gerekçe denetim işlem kaydına eklenir.</p>
                    <label class="admin-reason-label" for="admin-reason-input">Gerekçe</label>
                    <input id="admin-reason-input" name="reason" type="text" required maxlength="240" placeholder="Kısa ve anlaşılır gerekçe yazın…">
                    <p class="saved-message" data-admin-reason-error role="alert"></p>
                    <div class="admin-reason-actions">
                        <button type="button" class="outline-button os-small" data-admin-reason-cancel>Vazgeç</button>
                        <button type="submit" class="primary-button os-small">Onayla</button>
                    </div>
                </form>
            </dialog>
        </div></main>`;

        const root = host.querySelector("[data-admin-root]");
        const view = root.querySelector("[data-admin-view]");
        const errorBox = root.querySelector("[data-admin-error]");
        const searchWrap = root.querySelector("[data-admin-search-wrap]");
        const searchInput = root.querySelector("[data-admin-search]");
        const actionFilter = root.querySelector("[data-admin-action-filter]");
        const previewDialog = root.querySelector("[data-admin-preview-dialog]");
        const previewBody = root.querySelector("[data-admin-preview-body]");
        const dialog = root.querySelector("[data-admin-reason-dialog]");
        const reasonForm = root.querySelector("[data-admin-reason-form]");
        const reasonTitle = root.querySelector("[data-admin-reason-title]");
        const reasonInput = reasonForm.elements.reason;
        const reasonError = root.querySelector("[data-admin-reason-error]");
        const reasonCancel = root.querySelector("[data-admin-reason-cancel]");

        let pendingReasonResolver = null;

        function askReason(title) {
            reasonTitle.textContent = title;
            reasonError.textContent = "";
            reasonForm.reset();
            return new Promise(resolve => {
                pendingReasonResolver = resolve;
                if (typeof dialog.showModal === "function") dialog.showModal();
                else dialog.setAttribute("open", "");
                reasonInput.focus();
            });
        }

        function closeReasonDialog(value) {
            if (typeof dialog.close === "function" && dialog.open) dialog.close();
            else dialog.removeAttribute("open");
            if (pendingReasonResolver) {
                const resolve = pendingReasonResolver;
                pendingReasonResolver = null;
                resolve(value);
            }
        }

        reasonCancel.addEventListener("click", () => closeReasonDialog(null));
        dialog.addEventListener("cancel", event => {
            event.preventDefault();
            closeReasonDialog(null);
        });
        reasonForm.addEventListener("submit", event => {
            event.preventDefault();
            const text = reasonInput.value.trim();
            if (!text) {
                reasonError.textContent = "Lütfen bir gerekçe yazın.";
                reasonInput.focus();
                return;
            }
            closeReasonDialog(text);
        });

        function filterItems(items) {
            const q = normalizeSearch(searchQuery);
            return items.filter(item => {
                if (activeTab === "actions" && actionTypeFilter !== "all" && item.targetType !== actionTypeFilter) {
                    return false;
                }
                if (!q) return true;
                const haystack = normalizeSearch([
                    item.name, item.title, item.displayName, item.email,
                    item.ownerEmail, item.businessName, item.address, item.role,
                    item.action, item.targetType, item.adminEmail, item.reason
                ].filter(Boolean).join(" "));
                return haystack.includes(q);
            });
        }

        function closePreviewDialog() {
            if (typeof previewDialog.close === "function" && previewDialog.open) previewDialog.close();
            else previewDialog.removeAttribute("open");
        }

        function openPreviewDialog(b) {
            const hasCoords = Number.isFinite(b.latitude) && Number.isFinite(b.longitude);
            const mapUrl = hasCoords
                ? `https://www.google.com/maps?q=${encodeURIComponent(`${b.latitude},${b.longitude}`)}`
                : "";
            previewBody.innerHTML = `
                <div class="admin-preview-head">
                    <div>
                        <span class="discovery-eyebrow">${escapeHtml(b.categoryName || "Başvuru")}</span>
                        <h2 id="admin-preview-title">${escapeHtml(b.name)}</h2>
                    </div>
                    <button type="button" class="outline-button os-small" data-admin-preview-close aria-label="Önizlemeyi kapat">Kapat</button>
                </div>
                <div class="admin-preview-media">
                    ${b.coverPhoto
                        ? `<img src="${escapeHtml(b.coverPhoto)}" alt="${escapeHtml(b.name)} kapak fotoğrafı">`
                        : `<div class="admin-preview-no-photo">Fotoğraf yüklenmemiş</div>`}
                </div>
                <dl class="admin-preview-meta">
                    <div><dt>İşletme sahibi</dt><dd>${escapeHtml(b.ownerName || "—")} · ${escapeHtml(b.ownerEmail)}</dd></div>
                    <div><dt>Telefon</dt><dd>${b.phone ? `<a href="tel:${escapeHtml(b.phone.replace(/\s/g, ""))}">${escapeHtml(b.phone)}</a>` : "Belirtilmemiş"}</dd></div>
                    <div><dt>Adres</dt><dd>${escapeHtml(b.address)}</dd></div>
                    ${b.openingHours ? `<div><dt>Çalışma saatleri</dt><dd>${escapeHtml(b.openingHours)}</dd></div>` : ""}
                    ${b.description ? `<div><dt>Açıklama</dt><dd>${escapeHtml(b.description)}</dd></div>` : ""}
                    ${hasCoords ? `<div><dt>Konum</dt><dd>${escapeHtml(b.latitude.toFixed(5))}, ${escapeHtml(b.longitude.toFixed(5))} · <a class="os-link" href="${escapeHtml(mapUrl)}" target="_blank" rel="noopener noreferrer">Haritada aç</a></dd></div>` : ""}
                </dl>
                ${b.duplicateWarning ? `<span class="admin-warning-chip">${icon("hourglass", { size: 13 })} Benzer yakın işletme: ${escapeHtml((b.duplicateMatches || []).join(", "))}</span>` : ""}
                <div class="admin-preview-actions">
                    <button type="button" class="primary-button os-small" data-admin-action="approve-business" data-id="${b.id}" data-close-preview="1">Onayla</button>
                    <button type="button" class="outline-button os-small os-danger" data-admin-action="reject-business" data-id="${b.id}" data-close-preview="1">Reddet</button>
                </div>`;
            if (typeof previewDialog.showModal === "function") previewDialog.showModal();
            else previewDialog.setAttribute("open", "");
        }

        function emptyState(iconName, title, text) {
            return `<div class="ui-empty-state admin-empty"><span class="ui-empty-icon">${icon(iconName, { size: 22 })}</span><strong>${escapeHtml(title)}</strong><p>${escapeHtml(text)}</p></div>`;
        }

        function renderCurrentList() {
            const items = filterItems(cachedItems);
            if (activeTab === "applications") {
                view.innerHTML = items.length ? `<div class="admin-panel-card"><ul class="admin-list">${items.map(b => `<li class="admin-list-item">
                    <div class="admin-app-row-info">
                        ${b.coverPhoto ? `<img class="os-campaign-thumb" src="${escapeHtml(b.coverPhoto)}" alt="${escapeHtml(b.name)}" loading="lazy">` : ""}
                        <div class="admin-item-main">
                            <div class="admin-item-title-row">
                                <strong>${escapeHtml(b.name)}</strong>
                                <span class="os-status os-status-planned">Onay bekliyor</span>
                            </div>
                            <small class="admin-item-meta">${escapeHtml(b.ownerEmail)} · ${escapeHtml(b.phone || "Telefon yok")} · ${escapeHtml(b.address)}</small>
                            ${b.statusNote ? `<p class="admin-item-note">${escapeHtml(b.statusNote)}</p>` : ""}
                            ${b.duplicateWarning ? `<span class="admin-warning-chip">${icon("hourglass", { size: 13 })} Benzer yakın işletme: ${escapeHtml((b.duplicateMatches || []).join(", "))}</span>` : ""}
                        </div>
                    </div>
                    <div class="admin-item-actions">
                        <button type="button" class="outline-button os-small" data-admin-preview="${b.id}">Önizle</button>
                        <button type="button" class="primary-button os-small" data-admin-action="approve-business" data-id="${b.id}">Onayla</button>
                        <button type="button" class="outline-button os-small os-danger" data-admin-action="reject-business" data-id="${b.id}">Reddet</button>
                    </div></li>`).join("")}</ul></div>`
                    : emptyState("hourglass", searchQuery ? "Sonuç bulunamadı" : "Onay bekleyen başvuru yok", searchQuery ? "Farklı bir arama kelimesi deneyin." : "Yeni işletme doğrulama başvuruları burada listelenir.");
            } else if (activeTab === "actions") {
                const toolbar = `<div class="admin-actions-toolbar">
                    <span class="os-muted">${items.length} işlem kaydı</span>
                    <button type="button" class="outline-button os-small" data-admin-export-csv ${items.length ? "" : "disabled"}>CSV İndir</button>
                </div>`;
                view.innerHTML = toolbar + (items.length ? `<div class="admin-panel-card"><ul class="admin-list">${items.map(a => `<li class="admin-list-item">
                    <div class="admin-item-main">
                        <div class="admin-item-title-row">
                            <strong>${escapeHtml(a.action)}</strong>
                            <span class="os-count-pill os-small">${escapeHtml(a.targetType)} #${a.targetId}</span>
                        </div>
                        <small class="admin-item-meta">${escapeHtml(a.adminEmail)}</small>
                        ${a.reason ? `<p class="admin-item-note">${escapeHtml(a.reason)}</p>` : ""}
                    </div>
                    <small class="admin-item-time">${escapeHtml(a.createdAt.slice(0, 19).replace("T", " "))}</small></li>`).join("")}</ul></div>`
                    : emptyState("clock", searchQuery || actionTypeFilter !== "all" ? "Filtreyle eşleşen kayıt yok" : "Henüz işlem kaydı yok", searchQuery || actionTypeFilter !== "all" ? "Arama terimini veya hedef türü filtresini değiştirin." : "Yönetici işlemleri burada kronolojik olarak tutulur."));
            } else if (activeTab === "businesses") {
                view.innerHTML = items.length ? `<div class="admin-panel-card"><ul class="admin-list">${items.map(b => `<li class="admin-list-item">
                    <div class="admin-item-main">
                        <div class="admin-item-title-row">
                            <strong>${escapeHtml(b.name)}</strong>
                            ${b.removedAt
                                ? `<span class="os-status os-status-off">Kaldırıldı</span>`
                                : b.status === "approved"
                                    ? `<span class="os-status os-status-approved">Yayında</span>`
                                    : `<span class="os-status os-status-planned">${escapeHtml(b.status || "Taslak")}</span>`}
                        </div>
                        <small class="admin-item-meta">${escapeHtml(b.ownerEmail)} · ${escapeHtml(b.address)}</small>
                        ${b.removedAt ? `<small class="admin-item-reason">Gerekçe: ${escapeHtml(b.removalReason)}</small>` : ""}
                    </div>
                    <div class="admin-item-actions">
                        ${b.removedAt
                            ? `<button type="button" class="outline-button os-small" data-admin-action="restore-business" data-id="${b.id}">Yayına geri al</button>`
                            : `<button type="button" class="outline-button os-small os-danger" data-admin-action="remove-business" data-id="${b.id}">Yayından kaldır</button>`}
                    </div></li>`).join("")}</ul></div>`
                    : emptyState("store", searchQuery ? "Sonuç bulunamadı" : "Kayıtlı işletme yok", searchQuery ? "Farklı bir arama kelimesi deneyin." : "Henüz kullanıcıların eklediği bir işletme bulunmuyor.");
            } else if (activeTab === "campaigns") {
                view.innerHTML = items.length ? `<div class="admin-panel-card"><ul class="admin-list">${items.map(c => `<li class="admin-list-item">
                    <div class="admin-item-main">
                        <div class="admin-item-title-row">
                            <strong>${escapeHtml(c.title)}</strong>
                            ${c.removedAt ? `<span class="os-status os-status-off">Kaldırıldı</span>` : `<span class="os-status os-status-live">Aktif</span>`}
                        </div>
                        <small class="admin-item-meta">${escapeHtml(c.businessName)} · ${escapeHtml(c.ownerEmail)}</small>
                        ${c.removedAt ? `<small class="admin-item-reason">Gerekçe: ${escapeHtml(c.removalReason)}</small>` : ""}
                    </div>
                    <div class="admin-item-actions">
                        ${c.removedAt
                            ? `<button type="button" class="outline-button os-small" data-admin-action="restore-campaign" data-id="${c.id}">Geri al</button>`
                            : `<button type="button" class="outline-button os-small os-danger" data-admin-action="remove-campaign" data-id="${c.id}">Kaldır</button>`}
                    </div></li>`).join("")}</ul></div>`
                    : emptyState("percent", searchQuery ? "Sonuç bulunamadı" : "Kayıtlı kampanya yok", searchQuery ? "Farklı bir arama kelimesi deneyin." : "Henüz işletmelerin oluşturduğu bir kampanya bulunmuyor.");
            } else if (activeTab === "users") {
                view.innerHTML = items.length ? `<div class="admin-panel-card"><ul class="admin-list">${items.map(u => `<li class="admin-list-item">
                    <div class="admin-item-main">
                        <div class="admin-item-title-row">
                            <strong>${escapeHtml(u.displayName)}</strong>
                            <span class="admin-role-pill admin-role-${escapeHtml(u.role)}">${escapeHtml(roleLabel(u.role))}</span>
                            ${u.suspendedAt ? '<span class="os-status os-status-off">Askıda</span>' : ""}
                        </div>
                        <small class="admin-item-meta">${escapeHtml(u.email)}</small>
                    </div>
                    <div class="admin-item-actions">
                        ${u.id === user.id ? `<span class="os-muted">Aktif oturumun</span>` : (u.suspendedAt
                            ? `<button type="button" class="outline-button os-small" data-admin-action="unsuspend-user" data-id="${u.id}">Askıyı kaldır</button>`
                            : `<button type="button" class="outline-button os-small os-danger" data-admin-action="suspend-user" data-id="${u.id}">Askıya al</button>`)}
                    </div></li>`).join("")}</ul></div>`
                    : emptyState("user", "Kullanıcı bulunamadı", "Farklı bir arama kelimesi deneyin.");
            }
        }

        async function loadTab() {
            errorBox.textContent = "";
            view.innerHTML = '<div class="admin-panel-card"><p class="os-muted">Yükleniyor…</p></div>';
            searchWrap.hidden = !SEARCHABLE_TABS.has(activeTab);
            actionFilter.hidden = activeTab !== "actions";
            for (const btn of root.querySelectorAll("[data-admin-tab]")) {
                btn.setAttribute("aria-pressed", String(btn.dataset.adminTab === activeTab));
            }
            try {
                if (activeTab === "summary") {
                    const s = await api("/api/admin/summary");
                    view.innerHTML = `<div class="admin-kpi-grid">
                        <div class="os-stat admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("user", { size: 18 })}</span>
                            <span class="admin-kpi-label">Toplam kullanıcı</span>
                            <strong>${s.totalUsers}</strong>
                            <small>Son 7 gün: +${s.recentUsers7d}</small>
                        </div>
                        <div class="os-stat admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("hourglass", { size: 18 })}</span>
                            <span class="admin-kpi-label">Onay bekleyen başvuru</span>
                            <strong>${s.pendingApplications || 0}</strong>
                            <small>Askıdaki hesap: ${s.suspendedUsers}</small>
                        </div>
                        <div class="os-stat admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("store", { size: 18 })}</span>
                            <span class="admin-kpi-label">Kayıtlı işletme</span>
                            <strong>${s.totalBusinesses}</strong>
                            <small>Kaldırılan: ${s.removedBusinesses}</small>
                        </div>
                        <div class="os-stat admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("percent", { size: 18 })}</span>
                            <span class="admin-kpi-label">Yayındaki kampanya</span>
                            <strong>${s.liveCampaigns}</strong>
                            <small>Aktif ve onaylı</small>
                        </div>
                    </div>
                    <section class="admin-panel-card admin-quick-section">
                        <h2>Hızlı yönetim</h2>
                        <div class="os-quick">
                            <button type="button" class="admin-quick-btn" data-admin-jump="applications"><span>${icon("hourglass")}</span>Başvuruları incele (${s.pendingApplications || 0})</button>
                            <button type="button" class="admin-quick-btn" data-admin-jump="businesses"><span>${icon("store")}</span>İşletmeleri yönet</button>
                            <button type="button" class="admin-quick-btn" data-admin-jump="users"><span>${icon("user")}</span>Kullanıcıları yönet</button>
                        </div>
                    </section>`;
                } else if (activeTab === "system") {
                    const sys = await api("/api/admin/system");
                    const latest = sys.latestBackup;
                    const latestTime = latest?.modifiedAt ? latest.modifiedAt.slice(0, 19).replace("T", " ") : "";
                    view.innerHTML = `<div class="admin-system-grid">
                        <div class="admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("dashboard", { size: 18 })}</span>
                            <span class="admin-kpi-label">Veritabanı boyutu</span>
                            <strong>${escapeHtml(formatBytes(sys.dbSizeBytes))}</strong>
                            <small>SQLite çevrimiçi</small>
                        </div>
                        <div class="admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("check", { size: 18 })}</span>
                            <span class="admin-kpi-label">Şema sürümü</span>
                            <strong>v${escapeHtml(String(sys.schemaVersion || 0))}</strong>
                            <small>Otomatik migrasyon</small>
                        </div>
                        <div class="admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("store", { size: 18 })}</span>
                            <span class="admin-kpi-label">Yüklenen dosyalar</span>
                            <strong>${escapeHtml(String(sys.uploadsCount || 0))}</strong>
                            <small>Toplam: ${escapeHtml(formatBytes(sys.uploadsSizeBytes))}</small>
                        </div>
                        <div class="admin-kpi-card">
                            <span class="admin-kpi-icon">${icon("clock", { size: 18 })}</span>
                            <span class="admin-kpi-label">Toplam yedek</span>
                            <strong>${escapeHtml(String(sys.backupCount || 0))}</strong>
                            <small>${latest ? "Doğrulandı" : "Henüz yedek yok"}</small>
                        </div>
                    </div>
                    <section class="admin-panel-card admin-backup-card">
                        <div class="admin-backup-meta">
                            <h2>Çevrimiçi veritabanı yedeği</h2>
                            <p class="os-muted">${latest
                                ? `Son yedek: <strong>${escapeHtml(latest.name)}</strong> · ${escapeHtml(formatBytes(latest.sizeBytes))} · ${escapeHtml(latestTime)} UTC`
                                : "Henüz alınmış bir yedek bulunmuyor. İlk tutarlı SQLite yedeğini hemen oluşturabilirsin."}</p>
                        </div>
                        <div class="admin-item-actions">
                            <button type="button" class="primary-button os-small" data-admin-backup>Anlık Yedek Al</button>
                        </div>
                        <p class="admin-backup-status" data-admin-backup-status role="status"></p>
                    </section>`;
                } else {
                    cachedItems = await api(`/api/admin/${activeTab}`);
                    renderCurrentList();
                }
            } catch (err) {
                errorBox.textContent = err.message;
            }
        }

        searchInput.addEventListener("input", () => {
            searchQuery = searchInput.value;
            if (SEARCHABLE_TABS.has(activeTab)) renderCurrentList();
        });

        actionFilter.addEventListener("change", () => {
            actionTypeFilter = actionFilter.value;
            if (activeTab === "actions") renderCurrentList();
        });

        previewDialog.addEventListener("click", event => {
            if (event.target === previewDialog || event.target.closest("[data-admin-preview-close]")) {
                closePreviewDialog();
            }
        });

        root.addEventListener("click", async event => {
            const tab = event.target.closest("[data-admin-tab], [data-admin-jump]");
            if (tab) {
                activeTab = tab.dataset.adminTab || tab.dataset.adminJump;
                searchQuery = "";
                searchInput.value = "";
                actionTypeFilter = "all";
                actionFilter.value = "all";
                return loadTab();
            }
            if (event.target.closest("[data-admin-export-csv]")) {
                const filtered = filterItems(cachedItems);
                if (filtered.length) exportActionsCsv(filtered);
                return;
            }
            const backupBtn = event.target.closest("[data-admin-backup]");
            if (backupBtn) {
                const statusEl = view.querySelector("[data-admin-backup-status]");
                backupBtn.disabled = true;
                if (statusEl) statusEl.textContent = "Yedek oluşturuluyor ve bütünlük kontrolü yapılıyor…";
                try {
                    const created = await api("/api/admin/backup", "POST", {});
                    await loadTab();
                    const freshStatus = view.querySelector("[data-admin-backup-status]");
                    if (freshStatus) {
                        freshStatus.textContent = `Yedek oluşturuldu: ${created.name} (${formatBytes(created.sizeBytes)})`;
                    }
                } catch (err) {
                    backupBtn.disabled = false;
                    if (statusEl) statusEl.textContent = "";
                    errorBox.textContent = err.message;
                }
                return;
            }
            const previewBtn = event.target.closest("[data-admin-preview]");
            if (previewBtn) {
                const app = cachedItems.find(item => String(item.id) === String(previewBtn.dataset.adminPreview));
                if (app) openPreviewDialog(app);
                return;
            }
            const btn = event.target.closest("[data-admin-action]");
            if (!btn) return;
            const action = btn.dataset.adminAction;
            const id = btn.dataset.id;
            if (btn.dataset.closePreview === "1") closePreviewDialog();
            const reasonTitles = {
                "remove-business": "İşletmeyi yayından kaldırma gerekçesi",
                "remove-campaign": "Kampanyayı kaldırma gerekçesi",
                "suspend-user": "Kullanıcıyı askıya alma gerekçesi",
                "reject-business": "Başvuruyu reddetme gerekçesi"
            };
            let reason = "";
            if (action in reasonTitles) {
                const entered = await askReason(reasonTitles[action]);
                if (!entered) return;
                reason = entered;
            }
            const endpoints = {
                "approve-business": `/api/admin/businesses/${id}/approve`,
                "reject-business": `/api/admin/businesses/${id}/reject`,
                "remove-business": `/api/admin/businesses/${id}/remove`,
                "restore-business": `/api/admin/businesses/${id}/restore`,
                "remove-campaign": `/api/admin/campaigns/${id}/remove`,
                "restore-campaign": `/api/admin/campaigns/${id}/restore`,
                "suspend-user": `/api/admin/users/${id}/suspend`,
                "unsuspend-user": `/api/admin/users/${id}/unsuspend`
            };
            try {
                await api(endpoints[action], "POST", action in reasonTitles ? { reason } : {});
                await loadTab();
            } catch (err) {
                errorBox.textContent = err.message;
            }
        });

        loadTab();
    }

    window.OnerseneAdmin = { renderAdmin };
})();
