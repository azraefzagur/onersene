/* Administrator moderation panel (/admin) for Önersene (#48, #84). */
(() => {
    const store = window.OnerseneStore;
    const { shell, escapeHtml } = window.OnerseneDiscovery;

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

    const SEARCHABLE_TABS = new Set(["applications", "businesses", "campaigns", "users"]);

    function renderAdmin() {
        const user = store.currentUser();
        if (!user || user.role !== "admin") {
            shell(`<main class="content-page os-page"><div class="os-wrap"><div class="panel discovery-status" role="alert">
                <h1>Yetkisiz erişim</h1>
                <p>Yönetici paneline yalnızca yönetici hesapları erişebilir.</p>
                <a class="primary-button" href="/" data-nav>Ana sayfaya dön</a>
            </div></div></main>`, "profile");
            return;
        }

        let activeTab = "summary";
        let cachedItems = [];
        let searchQuery = "";

        shell(`<main class="content-page os-page"><div class="os-wrap" data-admin-root>
            <header class="os-page-head">
                <span class="discovery-eyebrow">Yönetim</span>
                <h1>Yönetici Paneli</h1>
            </header>
            <div class="saved-actions" role="tablist" aria-label="Yönetici sekmeleri">
                <button type="button" class="saved-control" data-admin-tab="summary" aria-pressed="true">Özet</button>
                <button type="button" class="saved-control" data-admin-tab="applications" aria-pressed="false">Başvurular</button>
                <button type="button" class="saved-control" data-admin-tab="businesses" aria-pressed="false">İşletmeler</button>
                <button type="button" class="saved-control" data-admin-tab="campaigns" aria-pressed="false">Kampanyalar</button>
                <button type="button" class="saved-control" data-admin-tab="users" aria-pressed="false">Kullanıcılar</button>
                <button type="button" class="saved-control" data-admin-tab="actions" aria-pressed="false">İşlem kaydı</button>
            </div>
            <div class="os-row" data-admin-search-wrap hidden style="margin: 12px 0;">
                <input type="search" class="saved-input" data-admin-search aria-label="Listede ara" placeholder="Ad, e-posta veya adres ara…" style="max-width: 360px; width: 100%;">
            </div>
            <p class="saved-message" data-admin-error role="alert"></p>
            <section class="panel os-section" data-admin-view><p class="os-muted">Yükleniyor…</p></section>
            <dialog class="account-delete-dialog" data-admin-reason-dialog aria-labelledby="admin-reason-title">
                <form method="dialog" data-admin-reason-form>
                    <h2 id="admin-reason-title" data-admin-reason-title>İşlem gerekçesi</h2>
                    <p class="os-muted" data-admin-reason-desc>Bu işlem işlem kaydına eklenir.</p>
                    <label class="saved-label" for="admin-reason-input">Gerekçe</label>
                    <input id="admin-reason-input" name="reason" type="text" class="saved-input" required maxlength="240" placeholder="Kısa ve anlaşılır gerekçe yazın…" style="width: 100%; margin: 8px 0 12px;">
                    <p class="saved-message" data-admin-reason-error role="alert"></p>
                    <div class="os-row" style="justify-content: flex-end; gap: 8px; margin-top: 12px;">
                        <button type="button" class="outline-button os-small" data-admin-reason-cancel>Vazgeç</button>
                        <button type="submit" class="primary-button os-small">Onayla</button>
                    </div>
                </form>
            </dialog>
        </div></main>`, "profile");

        const root = document.querySelector("[data-admin-root]");
        const view = root.querySelector("[data-admin-view]");
        const errorBox = root.querySelector("[data-admin-error]");
        const searchWrap = root.querySelector("[data-admin-search-wrap]");
        const searchInput = root.querySelector("[data-admin-search]");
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
            if (!q) return items;
            return items.filter(item => {
                const haystack = normalizeSearch([
                    item.name, item.title, item.displayName, item.email,
                    item.ownerEmail, item.businessName, item.address, item.role
                ].filter(Boolean).join(" "));
                return haystack.includes(q);
            });
        }

        function renderCurrentList() {
            const items = filterItems(cachedItems);
            if (activeTab === "applications") {
                view.innerHTML = items.length ? `<ul class="os-manage-list">${items.map(b => `<li>
                    <div><strong>${escapeHtml(b.name)}</strong> <small>${escapeHtml(b.ownerEmail)} · ${escapeHtml(b.phone || "Telefon yok")} · ${escapeHtml(b.address)}</small>
                    ${b.statusNote ? `<small>Açıklama: ${escapeHtml(b.statusNote)}</small>` : ""}
                    ${b.duplicateWarning ? `<small class="os-status os-status-planned">Benzer yakın işletme uyarısı: ${escapeHtml((b.duplicateMatches || []).join(", "))}</small>` : ""}</div>
                    <div class="os-row">
                        <button type="button" class="primary-button os-small" data-admin-action="approve-business" data-id="${b.id}">Onayla</button>
                        <button type="button" class="outline-button os-small os-danger" data-admin-action="reject-business" data-id="${b.id}">Reddet</button>
                    </div></li>`).join("")}</ul>`
                    : `<p class="os-muted">${searchQuery ? "Aramayla eşleşen başvuru bulunamadı." : "Onay bekleyen başvuru yok."}</p>`;
            } else if (activeTab === "businesses") {
                view.innerHTML = items.length ? `<ul class="os-manage-list">${items.map(b => `<li>
                    <div><strong>${escapeHtml(b.name)}</strong> <small>${escapeHtml(b.ownerEmail)} · ${escapeHtml(b.address)}</small>
                    ${b.removedAt ? `<small class="os-muted">Kaldırıldı: ${escapeHtml(b.removalReason)}</small>` : ""}</div>
                    <div class="os-row">
                        ${b.removedAt
                            ? `<button type="button" class="outline-button os-small" data-admin-action="restore-business" data-id="${b.id}">Yayına geri al</button>`
                            : `<button type="button" class="outline-button os-small os-danger" data-admin-action="remove-business" data-id="${b.id}">Yayından kaldır</button>`}
                    </div></li>`).join("")}</ul>`
                    : `<p class="os-muted">${searchQuery ? "Aramayla eşleşen işletme bulunamadı." : "Kayıtlı işletme yok."}</p>`;
            } else if (activeTab === "campaigns") {
                view.innerHTML = items.length ? `<ul class="os-manage-list">${items.map(c => `<li>
                    <div><strong>${escapeHtml(c.title)}</strong> <small>${escapeHtml(c.businessName)} (${escapeHtml(c.ownerEmail)})</small>
                    ${c.removedAt ? `<small class="os-muted">Kaldırıldı: ${escapeHtml(c.removalReason)}</small>` : ""}</div>
                    <div class="os-row">
                        ${c.removedAt
                            ? `<button type="button" class="outline-button os-small" data-admin-action="restore-campaign" data-id="${c.id}">Geri al</button>`
                            : `<button type="button" class="outline-button os-small os-danger" data-admin-action="remove-campaign" data-id="${c.id}">Kaldır</button>`}
                    </div></li>`).join("")}</ul>`
                    : `<p class="os-muted">${searchQuery ? "Aramayla eşleşen kampanya bulunamadı." : "Kayıtlı kampanya yok."}</p>`;
            } else if (activeTab === "users") {
                view.innerHTML = items.length ? `<ul class="os-manage-list">${items.map(u => `<li>
                    <div><strong>${escapeHtml(u.displayName)}</strong> <small>${escapeHtml(u.email)} · ${escapeHtml(u.role)}</small>
                    ${u.suspendedAt ? '<span class="os-status os-status-off">Askıda</span>' : ""}</div>
                    <div class="os-row">
                        ${u.id === user.id ? "" : (u.suspendedAt
                            ? `<button type="button" class="outline-button os-small" data-admin-action="unsuspend-user" data-id="${u.id}">Askıyı kaldır</button>`
                            : `<button type="button" class="outline-button os-small os-danger" data-admin-action="suspend-user" data-id="${u.id}">Askıya al</button>`)}
                    </div></li>`).join("")}</ul>`
                    : '<p class="os-muted">Aramayla eşleşen kullanıcı bulunamadı.</p>';
            }
        }

        async function loadTab() {
            errorBox.textContent = "";
            view.innerHTML = '<p class="os-muted">Yükleniyor…</p>';
            searchWrap.hidden = !SEARCHABLE_TABS.has(activeTab);
            for (const btn of root.querySelectorAll("[data-admin-tab]")) {
                btn.setAttribute("aria-pressed", String(btn.dataset.adminTab === activeTab));
            }
            try {
                if (activeTab === "summary") {
                    const s = await api("/api/admin/summary");
                    view.innerHTML = `<div class="os-stats">
                        <div class="os-stat"><span class="os-stat-label">Toplam kullanıcı</span><strong class="os-stat-value">${s.totalUsers}</strong><span class="os-stat-note">Son 7 gün: +${s.recentUsers7d}</span></div>
                        <div class="os-stat"><span class="os-stat-label">Askıdaki hesap</span><strong class="os-stat-value">${s.suspendedUsers}</strong></div>
                        <div class="os-stat"><span class="os-stat-label">İşletmeler</span><strong class="os-stat-value">${s.totalBusinesses}</strong><span class="os-stat-note">Onay bekleyen: ${s.pendingApplications || 0} · Kaldırılan: ${s.removedBusinesses}</span></div>
                        <div class="os-stat"><span class="os-stat-label">Yayındaki kampanya</span><strong class="os-stat-value">${s.liveCampaigns}</strong></div>
                    </div>`;
                } else if (activeTab === "actions") {
                    const items = await api("/api/admin/actions");
                    view.innerHTML = items.length ? `<ul class="os-manage-list">${items.map(a => `<li>
                        <div><strong>${escapeHtml(a.action)}</strong> <small>${escapeHtml(a.targetType)} #${a.targetId} · ${escapeHtml(a.adminEmail)}</small>
                        ${a.reason ? `<small>${escapeHtml(a.reason)}</small>` : ""}</div>
                        <small class="os-muted">${escapeHtml(a.createdAt.slice(0, 19).replace("T", " "))}</small></li>`).join("")}</ul>` : '<p class="os-muted">Henüz işlem kaydı yok.</p>';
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

        root.addEventListener("click", async event => {
            const tab = event.target.closest("[data-admin-tab]");
            if (tab) {
                activeTab = tab.dataset.adminTab;
                searchQuery = "";
                searchInput.value = "";
                return loadTab();
            }
            const btn = event.target.closest("[data-admin-action]");
            if (!btn) return;
            const action = btn.dataset.adminAction;
            const id = btn.dataset.id;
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
