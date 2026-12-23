/* Saved-place controls and the browser-local profile. */
(() => {
    const store = window.OnerseneStore;
    const { shell, escapeHtml, replaceRoute } = window.OnerseneDiscovery;
    const profileTabs = {
        all: "Tümü",
        want: "Gitmek istediklerim",
        visited: "Gittiklerim",
        favorite: "Favorilerim"
    };

    const preferenceChoices = {
        budget: [["low", "Ekonomik"], ["mid", "Orta"], ["high", "Rahat"]],
        ambience: [["quiet", "Sessiz"], ["lively", "Canlı"], ["any", "Fark etmez"]],
        diet: [["vegan", "Vegan"], ["vegetarian", "Vejetaryen"], ["gluten_free", "Glütensiz"]]
    };

    function authLink(returnTo = location.pathname + location.search) {
        return "/auth?" + new URLSearchParams({ returnTo });
    }

    function topControl() {
        const user = store.currentUser();
        if (!user) return `<a class="saved-control account-top-link" href="${escapeHtml(authLink())}" data-nav>Giriş yap</a>`;
        const initial = Array.from(user.displayName)[0]?.toLocaleUpperCase("tr");
        return `<a class="saved-control account-top-link account-avatar" href="/profile" data-nav
            aria-label="Profil: ${escapeHtml(user.displayName)}">${initial ? escapeHtml(initial) : window.OnerseneIcons.icon("user", { size: 18 })}</a>`;
    }

    const reminderPath = "/api/me/campaign-reminders";
    let reminderVersion = 0;

    function reminderLabel(item) {
        if (item.ended) return "Kaydettiğin kampanya sona erdi";
        if (item.daysLeft === 0) return "Bugün son gün";
        if (item.daysLeft === 1) return "Yarın bitiyor";
        return item.daysLeft + " gün kaldı";
    }

    async function refreshReminders() {
        const version = ++reminderVersion;
        const user = store.currentUser();
        const box = document.querySelector("[data-reminder-banner]");
        if (!box) return;
        box.hidden = true;
        box.replaceChildren();
        syncTopbar();
        if (!user || user.role === "business") return;
        try {
            const {enabled, items} = await store.api("GET", reminderPath);
            if (!box.isConnected || version !== reminderVersion || user !== store.currentUser()) return;
            if (!enabled || !items.length) return;
            const link = document.createElement("a");
            link.href = "/profile?tab=saved";
            link.dataset.nav = "";
            link.textContent = items.map(i => i.business + " · " + i.title + " — " + reminderLabel(i)).join(" / ");
            const close = document.createElement("button");
            close.type = "button";
            close.className = "saved-control";
            close.textContent = "Kapat";
            close.onclick = async () => {
                close.disabled = true;
                try {
                    await store.api("PUT", reminderPath, {dismiss: items.map(i => i.id)});
                    box.hidden = true;
                    syncTopbar();
                } catch {
                    close.disabled = false;
                    close.textContent = "Tekrar dene";
                }
            };
            box.append(link, close);
            box.hidden = false;
            syncTopbar();
            const ended = items.filter(i => i.ended).map(i => i.id);
            if (ended.length) await store.api("PUT", reminderPath, {dismiss: ended});
        } catch {
            // A failed reminder request should never block navigation or authentication.
        }
    }

    async function bindReminderPreference(container) {
        const label = document.createElement("label");
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.disabled = true;
        const status = document.createElement("small");
        status.setAttribute("role", "status");
        label.append(checkbox, " Kampanya hatırlatmaları", status);
        container.before(label);
        try {
            checkbox.checked = (await store.api("GET", reminderPath)).enabled;
            checkbox.disabled = false;
        } catch {
            status.textContent = " Tercih yüklenemedi.";
        }
        checkbox.onchange = async () => {
            checkbox.disabled = true;
            try {
                await store.api("PUT", reminderPath, {enabled: checkbox.checked});
                status.textContent = " Kaydedildi.";
                refreshReminders();
            } catch {
                checkbox.checked = !checkbox.checked;
                status.textContent = " Kaydedilemedi.";
            } finally {
                checkbox.disabled = false;
            }
        };
    }

    const notifState = { items: [], unreadCount: 0, open: false, userId: null, loading: false, version: 0 };

    function notifIconName(kind) {
        return {
            verification: "check",
            review: "star",
            coupon: "percent",
            reminder: "hourglass",
            reply: "sparkles"
        }[kind] || "bell";
    }

    function formatNotifDate(iso) {
        if (!iso || iso.length < 10) return "";
        const [y, m, d] = iso.slice(0, 10).split("-");
        return `${d}.${m}.${y}`;
    }

    function notificationBell() {
        const user = store.currentUser();
        if (!user) return "";
        const count = notifState.unreadCount;
        const badge = count > 0
            ? `<span class="notif-badge" data-notif-badge>${count > 9 ? "9+" : count}</span>`
            : `<span class="notif-badge" data-notif-badge hidden>0</span>`;
        return `<div class="notif-bell-wrap" data-notif-wrap>
            <button type="button" class="icon-button notif-bell-btn" data-notif-toggle aria-label="Bildirimler${count ? ` (${count} okunmamış)` : ""}" aria-haspopup="dialog" aria-expanded="${notifState.open}">
                ${window.OnerseneIcons.icon("bell", { size: 19 })}
                ${badge}
            </button>
            <div class="notif-popover" data-notif-popover role="dialog" aria-label="Bildirimler" ${notifState.open ? "" : "hidden"}>
                ${renderNotifPopoverInner()}
            </div>
        </div>`;
    }

    function renderNotifPopoverInner() {
        const items = notifState.items;
        return `<div class="notif-popover-head">
                <strong>Bildirimler</strong>
                ${notifState.unreadCount > 0 ? `<button type="button" class="link-button notif-mark-all" data-notif-read-all>Tümünü okundu işaretle</button>` : ""}
            </div>
            ${items.length ? `<ul class="notif-list">${items.map(item => `
                <li class="notif-item${item.unread ? " is-unread" : ""}">
                    <a href="${escapeHtml(item.href || "/")}" data-nav data-notif-key="${escapeHtml(item.key)}" class="notif-item-link">
                        <span class="notif-item-icon is-${escapeHtml(item.kind)}">${window.OnerseneIcons.icon(notifIconName(item.kind), { size: 15 })}</span>
                        <span class="notif-item-body">
                            <span class="notif-item-title-row">
                                <strong>${escapeHtml(item.title)}</strong>
                                ${item.unread ? `<i class="notif-unread-dot" aria-label="Okunmadı"></i>` : ""}
                            </span>
                            <small class="notif-item-text">${escapeHtml(item.body)}</small>
                            <time class="notif-item-time">${escapeHtml(formatNotifDate(item.createdAt))}</time>
                        </span>
                    </a>
                </li>`).join("")}</ul>`
                : `<div class="notif-empty">
                    <span>${window.OnerseneIcons.icon("bell", { size: 20 })}</span>
                    <p>${notifState.loading ? "Bildirimler yükleniyor…" : "Henüz yeni bildirimin yok."}</p>
                </div>`}`;
    }

    function updateNotifDom() {
        const slot = document.querySelector("[data-notif-slot]");
        if (!slot) return;
        const user = store.currentUser();
        if (!user) {
            slot.innerHTML = "";
            return;
        }
        if (!slot.querySelector("[data-notif-wrap]")) {
            slot.innerHTML = notificationBell();
            return;
        }
        const btn = slot.querySelector("[data-notif-toggle]");
        const badge = slot.querySelector("[data-notif-badge]");
        const pop = slot.querySelector("[data-notif-popover]");
        const count = notifState.unreadCount;
        if (btn) {
            btn.setAttribute("aria-expanded", String(notifState.open));
            btn.setAttribute("aria-label", `Bildirimler${count ? ` (${count} okunmamış)` : ""}`);
        }
        if (badge) {
            badge.hidden = count <= 0;
            badge.textContent = count > 9 ? "9+" : String(count);
        }
        if (pop) {
            pop.hidden = !notifState.open;
            pop.innerHTML = renderNotifPopoverInner();
        }
    }

    async function refreshNotifications() {
        const user = store.currentUser();
        if (!user) {
            notifState.items = [];
            notifState.unreadCount = 0;
            notifState.open = false;
            notifState.userId = null;
            updateNotifDom();
            return;
        }
        const version = ++notifState.version;
        notifState.loading = true;
        notifState.userId = user.id;
        try {
            const payload = await store.api("GET", "/api/me/notifications");
            if (version !== notifState.version || store.currentUser()?.id !== user.id) return;
            notifState.items = Array.isArray(payload?.items) ? payload.items : [];
            notifState.unreadCount = Number(payload?.unreadCount || 0);
        } catch {
            // Keep existing state quietly if offline or unauthorized.
        } finally {
            if (version === notifState.version) {
                notifState.loading = false;
                updateNotifDom();
            }
        }
    }

    async function markNotificationsRead(keys = null) {
        if (!store.currentUser()) return;
        try {
            const payload = await store.api("POST", "/api/me/notifications/read", keys ? { keys } : {});
            notifState.items = Array.isArray(payload?.items) ? payload.items : notifState.items.map(i => ({ ...i, unread: false }));
            notifState.unreadCount = Number(payload?.unreadCount ?? 0);
            updateNotifDom();
        } catch {
            // Ignore transient network errors when marking read.
        }
    }

    function topNotices() {
        queueMicrotask(refreshReminders);
        queueMicrotask(refreshNotifications);
        const notice = store.currentNotice();
        const hint = store.showSignupHint();
        return `<aside class="account-top-notices" aria-label="Hesap bildirimleri" ${notice || hint ? "" : "hidden"}>
            <div class="account-banner account-banner-hint" data-reminder-banner aria-live="polite" hidden></div>
            <p class="account-banner" role="status" ${notice && !notice.error ? "" : "hidden"}>${notice && !notice.error ? escapeHtml(notice.text) : ""}</p>
            <p class="account-banner account-banner-error" role="alert" ${notice?.error ? "" : "hidden"}>${notice?.error ? escapeHtml(notice.text) : ""}</p>
            <div class="account-banner account-banner-hint" ${hint ? "" : "hidden"}>
                <span>Kaydettiklerini kaybetme, hesap oluştur.</span>
                <a href="${escapeHtml(authLink())}&amp;mode=register" data-nav>Hesap oluştur</a>
                <button type="button" class="saved-control" data-dismiss-signup aria-label="Hesap oluşturma önerisini kapat">${window.OnerseneIcons.icon("x", { size: 16 })}</button>
            </div>
        </aside>`;
    }

    function syncTopbar() {
        const control = document.querySelector("[data-account-top-control]");
        const user = store.currentUser();
        if ((user?.id || null) !== notifState.userId) {
            queueMicrotask(refreshNotifications);
        } else {
            updateNotifDom();
        }
        const link = control?.firstElementChild;
        if (link && (user ? link.getAttribute("aria-label") !== "Profil: " + user.displayName
            : link.classList.contains("account-avatar"))) {
            control.innerHTML = topControl();
        }

        const notices = document.querySelector(".account-top-notices");
        if (!notices) return;
        const notice = store.currentNotice();
        notices.hidden = !notice && !store.showSignupHint() && notices.querySelector("[data-reminder-banner]").hidden;
        for (const element of notices.querySelectorAll("[role]")) {
            const matches = notice && element.matches(notice.error ? '[role="alert"]' : '[role="status"]');
            element.hidden = !matches;
            if (element.textContent !== (matches ? notice.text : "")) {
                element.textContent = matches ? notice.text : "";
            }
        }
        notices.querySelector(".account-banner-hint:not([data-reminder-banner])").hidden = !store.showSignupHint();
    }

    store.subscribe(syncTopbar);
    document.addEventListener("click", event => {
        if (event.target.closest("[data-dismiss-signup]")) {
            store.dismissSignupHint();
            document.querySelector(".account-top-link")?.focus({ preventScroll: true });
            return;
        }
        if (event.target.closest("[data-notif-toggle]")) {
            notifState.open = !notifState.open;
            updateNotifDom();
            if (notifState.open) refreshNotifications();
            return;
        }
        if (event.target.closest("[data-notif-read-all]")) {
            markNotificationsRead(null);
            return;
        }
        const notifLink = event.target.closest("[data-notif-key]");
        if (notifLink) {
            const key = notifLink.dataset.notifKey;
            notifState.open = false;
            updateNotifDom();
            if (key) markNotificationsRead([key]);
            return;
        }
        if (notifState.open && !event.target.closest("[data-notif-wrap]")) {
            notifState.open = false;
            updateNotifDom();
        }
    });

    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && notifState.open) {
            notifState.open = false;
            updateNotifDom();
            document.querySelector("[data-notif-toggle]")?.focus({ preventScroll: true });
        }
    });

    function safeReturnTo() {
        const path = new URLSearchParams(location.search).get("returnTo");
        if (!path?.startsWith("/") || path.startsWith("//") || /[\\\x00-\x20]/.test(path)) return "/profile";
        const url = new URL(path, location.origin);
        return url.origin === location.origin && !url.pathname.startsWith("//") && url.pathname !== "/auth"
            ? url.pathname + url.search + url.hash : "/profile";
    }

    function preferenceSelect(name, label, value) {
        return `<label class="account-field">${label}
            <select name="${name}">
                <option value="">Seçilmedi</option>
                ${preferenceChoices[name].map(([option, title]) =>
                    `<option value="${option}" ${option === value ? "selected" : ""}>${title}</option>`
                ).join("")}
            </select>
        </label>`;
    }

    function preferenceForm(value, onboarding = false) {
        return `<form class="account-preferences" data-account-preferences>
            ${preferenceSelect("budget", "Bütçe tercihin nedir?", value.budget)}
            ${preferenceSelect("ambience", "Nasıl bir ortam tercih edersin?", value.ambience)}
            <fieldset class="account-diet">
                <legend>Beslenme tercihlerin neler?</legend>
                ${preferenceChoices.diet.map(([option, title]) =>
                    `<label><input type="checkbox" name="diet" value="${option}" ${value.diet.includes(option) ? "checked" : ""}> ${title}</label>`
                ).join("")}
            </fieldset>
            <div class="saved-actions">
                <button class="primary-button" type="submit" aria-label="Tercihleri kaydet">Tercihleri kaydet</button>
                ${onboarding ? '<button class="saved-control" type="button" data-account-skip aria-label="Şimdilik geç">Şimdilik geç</button>' : ""}
            </div>
            <p class="saved-message" data-preference-error role="alert"></p>
            <p class="saved-message" data-preference-status role="status"></p>
        </form>`;
    }

    function bindPreferenceForm(container, onSaved) {
        const form = container.querySelector("[data-account-preferences]");
        const error = form.querySelector("[data-preference-error]");
        const status = form.querySelector("[data-preference-status]");
        form.addEventListener("submit", async event => {
            event.preventDefault();
            const values = new FormData(form);
            const controls = Array.from(form.elements);
            for (const control of controls) control.disabled = true;
            error.textContent = status.textContent = "";
            try {
                await store.setPreferences({
                    budget: values.get("budget") || null,
                    ambience: values.get("ambience") || null,
                    diet: values.getAll("diet")
                });
                if (!form.isConnected) return;
                status.textContent = "Tercihlerin kaydedildi";
                onSaved?.();
            } catch (failure) {
                error.textContent = failure.message;
            } finally {
                for (const control of controls) control.disabled = false;
            }
        });
    }

    function authField(name, label, type, autocomplete, extra = "") {
        return `<div class="account-field">
            <label for="account-${name}">${label}</label>
            <input id="account-${name}" name="${name}" type="${type}" autocomplete="${autocomplete}"
                aria-describedby="account-error-${name}${name === "password" && extra ? " account-password-rules" : ""}" required ${extra}>
            <p class="saved-message" id="account-error-${name}" role="alert"></p>
        </div>`;
    }

    let googleScript = null;
    let configRequest = null;

    function loadGoogle(clientId, onCredential) {
        googleScript ||= new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = "https://accounts.google.com/gsi/client";
            script.async = true;
            script.onload = resolve;
            script.onerror = () => {
                googleScript = null;
                reject(new Error("Google yüklenemedi"));
            };
            document.head.appendChild(script);
        });
        return googleScript.then(() => {
            window.google.accounts.id.initialize({ client_id: clientId, callback: onCredential, ux_mode: "popup" });
        });
    }

    /* Shows "Continue with Google" when the server has a Google client id. */
    async function mountGoogle(container, signIn, showError) {
        configRequest ||= fetch("/api/config", { cache: "no-store" }).then(response => response.json()).catch(() => ({}));
        const clientId = (await configRequest).googleClientId;
        if (!clientId || !container.isConnected) return;
        try {
            const notice = document.createElement("p");
            notice.className = "os-google-status";
            notice.setAttribute("role", "status");
            const invalid = "Google giriş ayarı geçersiz. Web istemci kimliğini kontrol edin.";
            if (!/^\d+-[a-z0-9_-]+\.apps\.googleusercontent\.com$/i.test(clientId)) {
                container.replaceChildren(notice);
                notice.textContent = invalid;
                return;
            }
            let pending = false;
            let timer;
            function stopWatching() {
                pending = false;
                clearTimeout(timer);
                window.removeEventListener("focus", onReturn);
            }
            // Focus can also return when switching windows. Never claim cancellation.
            function onReturn() {
                clearTimeout(timer);
                timer = setTimeout(() => {
                    if (pending && container.isConnected) {
                        notice.textContent = "Google ile giriş tamamlanmadı. Pencereyi kapattıysan tekrar deneyebilirsin.";
                    }
                    stopWatching();
                }, 1200);
            }
            function onClick() {
                stopWatching();
                pending = true;
                notice.textContent = "Hesabını Google penceresinde seç. Girişi iptal ettiysen tekrar deneyebilirsin.";
                window.addEventListener("focus", onReturn);
            }
            await loadGoogle(clientId, response => {
                stopWatching();
                if (!container.isConnected) return;
                notice.textContent = "";
                if (!response?.credential) {
                    notice.textContent = "Google ile giriş tamamlanmadı. Lütfen tekrar dene.";
                    return;
                }
                signIn(response.credential).catch(error => {
                    if (container.isConnected) showError(error.message);
                });
            });
            if (!container.isConnected) return;
            const dark = document.documentElement.getAttribute("data-theme") === "dark";
            window.google.accounts.id.renderButton(container, {
                click_listener: onClick,
                theme: dark ? "filled_black" : "outline", size: "large", shape: "pill",
                text: "continue_with", locale: "tr", width: Math.min(container.clientWidth || 320, 400)
            });
            container.insertAdjacentHTML("afterend", '<p class="os-divider"><span>veya e-posta ile</span></p>');
            container.after(notice);
        } catch {
            container.innerHTML = '<p class="account-info">Google ile giriş şu an yüklenemedi. E-posta ile devam edebilirsin.</p>';
        }
    }

    function renderAuth() {
        shell(`<main class="content-page account-page account-auth-page"><div class="account-wrap account-auth account-auth-card" data-account-auth>
            <p class="discovery-status">Oturum kontrol ediliyor…</p>
        </div></main>`, "profile");

        const panel = document.querySelector("[data-account-auth]");
        const destination = safeReturnTo();
        let mode = new URLSearchParams(location.search).get("mode") === "register" ? "register" : "login";
        const initialRole = new URLSearchParams(location.search).get("role");
        let role = ["business", "admin"].includes(initialRole) ? initialRole : "user";

        // Business accounts land on their panel; regular users never do.
        function destinationFor(user) {
            if (role === "admin" && user?.role === "admin") return "/admin";
            const panel = destination.startsWith("/panel");
            if (user?.role === "business") return panel ? destination : "/panel";
            return panel ? "/profile" : destination;
        }

        function showForgotPassword() {
            panel.innerHTML = `<div class="account-auth-head">
                    <span class="discovery-eyebrow">Önersene Hesap</span>
                    <h1>Şifremi unuttum</h1>
                    <p class="account-info">Hesabına kayıtlı e-posta adresini gir; tek kullanımlık şifre sıfırlama bağlantısı gönderelim.</p>
                </div>
                <form class="account-auth-form" data-forgot-form>
                    ${authField("email", "E-posta", "email", "username", 'maxlength="254"')}
                    <p class="saved-message" data-forgot-error role="alert"></p>
                    <p class="account-status-ok" data-forgot-status role="status"></p>
                    <div class="saved-actions">
                        <button class="primary-button" type="submit">Sıfırlama bağlantısı gönder</button>
                        <button class="outline-button" type="button" data-back-login>Girişe dön</button>
                    </div>
                </form>`;
            const form = panel.querySelector("[data-forgot-form]");
            const errorBox = form.querySelector("[data-forgot-error]");
            const statusBox = form.querySelector("[data-forgot-status]");
            panel.querySelector("[data-back-login]").addEventListener("click", () => showForm(true));
            form.elements.email.focus({ preventScroll: true });
            form.addEventListener("input", () => {
                errorBox.textContent = "";
                form.querySelector("#account-error-email").textContent = "";
                form.elements.email.removeAttribute("aria-invalid");
            });
            form.addEventListener("submit", async event => {
                event.preventDefault();
                errorBox.textContent = statusBox.textContent = "";
                const controls = Array.from(form.elements);
                for (const control of controls) control.disabled = true;
                try {
                    const response = await fetch("/api/auth/forgot-password", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "X-Onersene-Request": "1" },
                        body: JSON.stringify({ email: form.elements.email.value })
                    });
                    const payload = await response.json().catch(() => ({}));
                    if (!form.isConnected) return;
                    if (!response.ok) {
                        if (payload.field === "email") {
                            form.elements.email.setAttribute("aria-invalid", "true");
                            form.querySelector("#account-error-email").textContent = payload.message || "Geçerli bir e-posta adresi gir";
                        } else {
                            errorBox.textContent = payload.message || "İstek tamamlanamadı";
                        }
                        return;
                    }
                    statusBox.textContent = payload.message || "Şifre sıfırlama bağlantısı gönderildi.";
                } catch {
                    if (form.isConnected) errorBox.textContent = "Sunucuya ulaşılamadı. Lütfen tekrar dene.";
                } finally {
                    for (const control of controls) control.disabled = false;
                }
            });
        }

        function showOnboarding() {
            panel.innerHTML = `<h1>Tercihlerini seç</h1>
                ${preferenceForm({ budget: null, ambience: null, diet: [] }, true)}`;
            bindPreferenceForm(panel, () => replaceRoute(destination));
            panel.querySelector("[data-account-skip]").addEventListener("click", () => replaceRoute(destination));
            panel.querySelector("select").focus({ preventScroll: true });
        }

        function showForm(focusTab = false) {
            const admin = role === "admin";
            if (admin) mode = "login";
            const registering = mode === "register";
            const business = role === "business";
            const title = registering ? "Hesap oluştur" : "Giriş yap";
            const heading = admin ? "Yönetici girişi" : business ? (registering ? "İşletme hesabı oluştur" : "İşletme girişi") : title;
            panel.innerHTML = `<div class="account-auth-head">
                    <span class="discovery-eyebrow">${admin ? "Yönetim" : business ? "İşletme Paneli" : "Önersene Hesap"}</span>
                    <h1>${heading}</h1>
                    <p class="account-info">${admin ? "Yönetici hesabınla giriş yaparak işletme başvurularını, kampanyaları ve kullanıcıları yönet." : business ? "İşletmeni haritaya ekle; kampanya ve menünü yönet." : "Mekânları kaydet, kampanyaları takip et, sana uygun öneriler al."}</p>
                </div>
                <div class="os-segmented account-auth-role" role="group" aria-label="Hesap türü">
                    <button type="button" data-auth-role="user" aria-pressed="${role === "user"}">Kullanıcı</button>
                    <button type="button" data-auth-role="business" aria-pressed="${business}">İşletme</button>
                    <button type="button" data-auth-role="admin" aria-pressed="${admin}">Yönetici</button>
                </div>
                <div class="os-google account-auth-google" data-google-button></div>
                ${admin ? "" : `<div class="saved-actions account-auth-modes" role="group" aria-label="Hesap işlemi">
                    <button class="saved-control" type="button" data-auth-mode="login" aria-label="Giriş yap" aria-pressed="${!registering}">Giriş yap</button>
                    <button class="saved-control" type="button" data-auth-mode="register" aria-label="Hesap oluştur" aria-pressed="${registering}">Hesap oluştur</button>
                </div>`}
                <form class="account-auth-form">
                    ${registering ? authField("displayName", "Görünen ad", "text", "name", 'maxlength="50"') : ""}
                    ${authField("email", "E-posta", "email", "username", 'maxlength="254"')}
                    ${authField("password", "Şifre", "password", registering ? "new-password" : "current-password",
                        registering ? 'minlength="8" maxlength="128"' : "")}
                    ${!registering ? '<div class="account-forgot-row"><button type="button" class="link-button" data-auth-forgot>Şifremi unuttum</button></div>' : ""}
                    ${registering ? '<p class="account-password-rules" id="account-password-rules" aria-live="polite"></p>' : ""}
                    ${registering ? '<p class="privacy-notice">Hesap oluşturarak <a href="/privacy" data-nav>Gizlilik bilgilendirmesini</a> okuduğunu kabul edersin.</p>' : ""}
                    <p class="saved-message" data-auth-error role="alert"></p>
                    <button class="primary-button" type="submit" aria-label="${title}">${title}</button>
                </form>`;

            for (const tab of panel.querySelectorAll("[data-auth-mode]")) {
                tab.addEventListener("click", () => {
                    if (mode === tab.dataset.authMode || tab.disabled) return;
                    mode = tab.dataset.authMode;
                    showForm(true);
                });
            }
            for (const tab of panel.querySelectorAll("[data-auth-role]")) {
                tab.addEventListener("click", () => {
                    if (role === tab.dataset.authRole) return;
                    role = tab.dataset.authRole;
                    showForm();
                    panel.querySelector(`[data-auth-role="${role}"]`).focus({ preventScroll: true });
                });
            }
            const forgotButton = panel.querySelector("[data-auth-forgot]");
            if (forgotButton) {
                forgotButton.addEventListener("click", () => showForgotPassword());
            }
            mountGoogle(panel.querySelector("[data-google-button]"), async credential => {
                await store.googleLogin(credential, role);
                if (admin && store.currentUser()?.role !== "admin") {
                    await store.logout();
                    throw new Error("Bu hesapta yönetici yetkisi yok.");
                }
                if (panel.isConnected) replaceRoute(destinationFor(store.currentUser()));
            }, message => {
                panel.querySelector("[data-auth-error]").textContent = message;
            });
            if (focusTab) panel.querySelector(admin ? '[data-auth-role="admin"]' : `[data-auth-mode="${mode}"]`).focus({ preventScroll: true });
            const form = panel.querySelector("form");
            const password = form.elements.password;
            if (registering) {
                const rules = panel.querySelector("#account-password-rules");
                const updateRules = () => {
                    const size = Array.from(password.value).length;
                    const checks = [
                        [size >= 8 && size <= 128, "8–128 karakter"],
                        [/\p{L}/u.test(password.value), "en az bir harf"],
                        [/\p{Nd}/u.test(password.value), "en az bir rakam"]
                    ];
                    rules.innerHTML = checks.map(([met, label]) => `<span class="account-rule${met ? " met" : ""}">${met ? window.OnerseneIcons.icon("check", { size: 14 }) : ""}${label}</span>`).join(" · ");
                };
                password.addEventListener("input", updateRules);
                updateRules();
            }

            form.addEventListener("input", event => {
                const field = event.target.name;
                event.target.removeAttribute("aria-invalid");
                form.querySelector("#account-error-" + field).textContent = "";
            });
            form.addEventListener("submit", async event => {
                event.preventDefault();
                const data = Object.fromEntries(new FormData(form));
                const buttons = panel.querySelectorAll("button");
                for (const button of buttons) button.disabled = true;
                form.querySelectorAll('[role="alert"]').forEach(alert => { alert.textContent = ""; });
                form.querySelectorAll("[aria-invalid]").forEach(field => field.removeAttribute("aria-invalid"));
                try {
                    if (registering) await store.register({ ...data, role });
                    else await store.login(admin ? { ...data, adminLogin: true } : data);
                    if (admin && store.currentUser()?.role !== "admin") {
                        await store.logout();
                        throw new Error("Bu hesapta yönetici yetkisi yok.");
                    }
                    if (!panel.isConnected) return;
                    if (registering && store.currentUser()?.role !== "business") showOnboarding();
                    else replaceRoute(destinationFor(store.currentUser()));
                } catch (error) {
                    const field = typeof error.field === "string" && form.elements.namedItem(error.field);
                    if (field) {
                        const alert = form.querySelector("#account-error-" + error.field);
                        alert.textContent = error.message;
                        field.setAttribute("aria-invalid", "true");
                        field.focus();
                    } else {
                        form.querySelector("[data-auth-error]").textContent = error.message;
                    }
                } finally {
                    for (const button of buttons) button.disabled = false;
                }
            });
        }

        store.ready().then(() => {
            if (!panel.isConnected) return;
            if (store.currentUser()) replaceRoute(destinationFor(store.currentUser()));
            else showForm();
        });
    }

    function mountDetail(panel, id) {
        panel.innerHTML = `
            <h2>Mekân kaydı</h2>
            <div class="saved-actions" role="group" aria-label="Kayıt durumu">
                ${Object.entries(store.statuses).map(([status, { label, icon }]) => `
                    <button type="button" class="saved-control" data-saved-status="${status}" aria-label="${label}" aria-pressed="false">
                        ${window.OnerseneIcons.icon(icon, { size: 16 })} ${label}
                    </button>`).join("")}
                <button type="button" class="saved-control" data-saved-remove aria-label="Kaydedilenlerden çıkar">Kaydedilenlerden çıkar</button>
            </div>
            <form class="saved-note" data-saved-note hidden>
                <label for="saved-note-input">Kişisel not</label>
                <textarea id="saved-note-input" rows="3" maxlength="${store.noteLimit}" aria-describedby="saved-note-count"></textarea>
                <div class="saved-note-footer">
                    <span id="saved-note-count"></span>
                    <button type="submit" class="saved-control" aria-label="Notu kaydet">Notu kaydet</button>
                </div>
            </form>
            <p class="saved-message" data-saved-error role="alert"></p>
            <p class="saved-message" data-saved-confirmation role="status"></p>`;

        const statusButtons = panel.querySelectorAll("[data-saved-status]");
        const remove = panel.querySelector("[data-saved-remove]");
        const form = panel.querySelector("[data-saved-note]");
        const textarea = form.querySelector("textarea");
        const submit = form.querySelector("button");
        const counter = form.querySelector("#saved-note-count");
        const errorMessage = panel.querySelector("[data-saved-error]");
        const confirmation = panel.querySelector("[data-saved-confirmation]");
        let previousNote;

        function updateCount() {
            counter.textContent = `${textarea.value.length}/${store.noteLimit} karakter`;
        }

        function sync() {
            const entry = store.getSaved(id);
            const available = store.isAvailable();
            for (const button of statusButtons) {
                button.disabled = !available;
                if (button.dataset.savedStatus === "want") {
                    const label = entry ? "Gitmek istiyorum" : "Kaydet";
                    button.lastChild.textContent = " " + label;
                    button.setAttribute("aria-label", label);
                }
                button.setAttribute("aria-pressed", String(button.dataset.savedStatus === entry?.status));
            }
            remove.disabled = !entry || !available;
            form.hidden = !entry;
            textarea.disabled = submit.disabled = !available;
            if (!entry || textarea.value === previousNote || previousNote === undefined) {
                textarea.value = entry?.note || "";
            }
            previousNote = entry?.note;
            updateCount();
            errorMessage.textContent = available ? "" : store.unavailableMessage;
        }

        textarea.addEventListener("input", () => {
            updateCount();
            confirmation.textContent = "";
        });

        panel.addEventListener("click", async event => {
            const button = event.target.closest("[data-saved-status], [data-saved-remove]");
            if (!button || button.disabled) return;
            if (!store.currentUser() && button.hasAttribute("data-saved-status")) {
                window.OnerseneDiscovery.navigate(authLink());
                return;
            }
            confirmation.textContent = "";
            try {
                const status = button.dataset.savedStatus ?? null;
                await store.setStatus(id, status);
                if (status === "visited" || status === "favorite") {
                    store.recordVisit(id, "manual").catch(error => { errorMessage.textContent = error.message; });
                }
                if (button === remove) statusButtons[0].focus({ preventScroll: true });
            } catch (error) {
                errorMessage.textContent = error.message;
            }
        });

        form.addEventListener("submit", async event => {
            event.preventDefault();
            confirmation.textContent = "";
            try {
                await store.setNote(id, textarea.value);
                confirmation.textContent = "Not kaydedildi";
            } catch (error) {
                errorMessage.textContent = error.message;
            }
        });

        sync();
        const unsubscribe = store.subscribe(sync);
        return unsubscribe;
    }

    function profileInitials(name) {
        if (!name) return "";
        const parts = String(name).trim().split(/\s+/).filter(Boolean);
        if (parts.length >= 2) {
            return (Array.from(parts[0])[0] + Array.from(parts[parts.length - 1])[0]).toLocaleUpperCase("tr");
        }
        return Array.from(parts[0]).slice(0, 2).join("").toLocaleUpperCase("tr");
    }

    function campaignDaysLeftText(endsOn) {
        if (!endsOn) return "Süresiz";
        const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Istanbul" }).format(new Date());
        const diff = Math.max(0, Math.round((Date.parse(endsOn) - Date.parse(today)) / 86400000));
        if (diff === 0) return "Bugün son gün";
        if (diff === 1) return "Yarın bitiyor";
        return `${diff} gün kaldı`;
    }

    function profileItem(entry, business, openStatuses, campaignByBusiness) {
        if (!business) return `
            <li class="account-item">
                <strong>Bu mekân artık listede yok</strong>
                ${entry.note ? `<p class="account-note">${escapeHtml(entry.note)}</p>` : ""}
                ${store.currentUser() ? "" : `<button type="button" class="saved-control" data-account-remove="${entry.businessId}"
                    aria-label="Listede olmayan mekânı kaldır" ${store.isAvailable() ? "" : "disabled"}>Kaldır</button>`}
            </li>`;

        const status = store.statuses[entry.status] || store.statuses.want;
        const photoUrl = window.OnerseneDiscovery.getBusinessPhoto(business);
        const district = window.OnerseneDiscovery.shortNeighborhood?.(business.address) || business.address;
        const openInfo = openStatuses?.get(String(business.id));
        const campaign = campaignByBusiness?.get(business.id);
        return `<li class="account-item profile-item">
            <a class="profile-item-thumb" href="/business-detail?id=${entry.businessId}" data-nav aria-hidden="true" tabindex="-1">
                <img src="${escapeHtml(photoUrl)}" alt="" loading="lazy" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
            </a>
            <div class="profile-item-main">
                <div class="profile-item-top">
                    <a class="profile-item-name" href="/business-detail?id=${entry.businessId}" data-nav>${escapeHtml(business.name)}</a>
                    <div class="profile-item-badges">
                        ${openInfo?.state === "open" ? `<span class="os-open-badge os-open-open os-open-compact"><span class="os-open-dot" aria-hidden="true"></span>Açık</span>` : ""}
                        ${campaign ? `<span class="os-campaign-chip">${escapeHtml(campaign.discountText || "Fırsat")}</span>` : ""}
                    </div>
                </div>
                <span class="profile-item-meta">
                    ${business.rating == null ? `<span>Yeni</span>` : `<span class="discovery-rating">${window.OnerseneIcons.icon("star", { size: 12 })} ${escapeHtml(business.rating)}</span>`}
                    <span>· ${escapeHtml(district)}</span>
                    <span class="profile-status">${window.OnerseneIcons.icon(status.icon, { size: 13 })}${escapeHtml(status.label)}</span>
                </span>
                ${entry.note ? `<p class="account-note">${escapeHtml(entry.note)}</p>` : ""}
            </div>
            <div class="profile-item-actions">
                <a class="saved-control" href="/business-detail?id=${entry.businessId}" data-nav>Detay</a>
                <button type="button" class="saved-control profile-item-remove" data-account-remove="${entry.businessId}" aria-label="${escapeHtml(business.name)} kaydını kaldır">Kaldır</button>
            </div>
        </li>`;
    }

    function renderPrivacy() {
        shell(`<main class="content-page privacy-page"><article class="privacy-wrap" aria-labelledby="privacy-title">
            <p class="privacy-note"><strong>Bu metin demo amaçlıdır ve hukuki inceleme gerektirir.</strong></p>
            <h1 id="privacy-title">Gizlilik bilgilendirmesi</h1>
            <h2>Hangi veriler tutulur?</h2>
            <p>Hesapsız kullanımda kayıtlı mekânlar, notlar, ziyaretler, değerlendirmeler, gizlenen mekânlar ve kapatılan kartlar tarayıcıda saklanır. Tema tercihi de bu tarayıcıda tutulur.</p>
            <p>Oturum açtığında adın, e-posta adresin, kayıtlı mekânların, tercihlerin, listelerin, üyeliklerin, oyların ve geçmişin uygulamayı çalıştıran makinedeki yerel SQLite veritabanında saklanır. Bu bilgiler oturum açmak, kayıtlarını cihazlar arasında kullanmak, liste paylaşmak ve geçmişini göstermek için kullanılır.</p>
            <h2>Konum, şifre ve çerez</h2>
            <p>Konum izni isteğe bağlıdır. Uygulama konumunu sunucuda saklamaz ve erişim günlüğüne yazmaz. Yol tarifi bağlantıları Google Haritalar’da açılır.</p>
            <p>Şifren rastgele salt ile özetlenir. Uygulama yalnızca oturum için <code>HttpOnly</code> ve <code>SameSite=Lax</code> bir çerez kullanır.</p>
            <h2>Verilerine erişim, düzeltme ve silme</h2>
            <p>Profil’den kayıtlarını, tercihlerini, görünen adını ve şifreni görebilir ve güncelleyebilirsin.</p>
            <p>Profil’deki <strong>Gizlilik ve veriler</strong> bölümünden verilerini JSON olarak indirebilir, hesabını silebilir veya bu tarayıcıdaki yerel verileri temizleyebilirsin. Hesabını sildiğinde başkalarının ortak listelerine eklediğin mekânlar, ekleyen adı kaldırılarak listede kalır.</p>
            <a class="saved-control" href="/profile" data-nav>Profil’e dön</a>
        </article></main>`, "privacy");
    }

    function mountPrivacy(panel) {
        let current;
        let active = true;
        let hasPassword = true;

        function confirmFieldHtml(user) {
            if (hasPassword) {
                return `<label>Şifren <input type="password" name="password" autocomplete="current-password"
                    required maxlength="128" autofocus></label>`;
            }
            return `<label>Onay için e-posta adresini yaz (<strong>${escapeHtml(user.email)}</strong>)
                <input type="email" name="confirmEmail" autocomplete="email" placeholder="${escapeHtml(user.email)}"
                    required maxlength="254" autofocus></label>`;
        }

        function onSecurityChange(event) {
            if (typeof event?.detail?.hasPassword !== "boolean") return;
            hasPassword = event.detail.hasPassword;
            const user = store.currentUser();
            const slot = panel.querySelector("[data-delete-confirm-slot]");
            if (user && slot) slot.innerHTML = confirmFieldHtml(user);
        }
        window.addEventListener("onersene:account-security", onSecurityChange);

        function sync() {
            const user = store.currentUser();
            if (user === current) return;
            current = user;
            panel.innerHTML = `<h2 tabindex="-1">Gizlilik ve veriler</h2>
                <p class="privacy-notice"><a href="/privacy" data-nav>Gizlilik bilgilendirmesi</a></p>
                <div class="privacy-actions">
                    ${user ? `<button class="saved-control" type="button" data-export-data>Verilerimi indir</button>
                        <button class="saved-control privacy-danger" type="button" data-delete-account>Hesabımı sil</button>` : ""}
                    <button class="saved-control" type="button" data-clear-browser>Bu tarayıcıdaki yerel verileri sil</button>
                </div>
                <p class="feedback-message" role="alert"></p><p class="feedback-message" role="status"></p>
                ${user ? `<dialog class="privacy-dialog" aria-labelledby="privacy-delete-title">
                    <form class="privacy-delete-form">
                        <h3 id="privacy-delete-title">Hesabımı sil</h3>
                        <p>Bu işlem geri alınamaz.</p>
                        <ul>
                            <li>Hesabın, tüm oturumların, kayıtların ve tercihlerin silinir.</li>
                            <li>Listelerin, üyeliklerin, oyların, ziyaretlerin ve değerlendirmelerin silinir.</li>
                            <li>Başkalarının ortak listelerine eklediğin mekânlar, adın kaldırılarak kalır.</li>
                        </ul>
                        <div data-delete-confirm-slot>${confirmFieldHtml(user)}</div>
                        <p class="feedback-message" role="alert"></p>
                        <div class="privacy-actions">
                            <button class="saved-control privacy-danger" type="submit">Hesabı kalıcı olarak sil</button>
                            <button class="saved-control" type="button" data-cancel-delete>Vazgeç</button>
                        </div>
                    </form>
                </dialog>` : ""}`;

            const clear = panel.querySelector("[data-clear-browser]");
            const error = panel.querySelector("[role=alert]");
            const status = panel.querySelector("[role=status]");
            clear.onclick = () => {
                if (!confirm("Bu tarayıcıdaki yerel kayıtlar ve geçmiş silinecek. Hesabındaki kayıtlar ve tema tercihin kalacak. Devam edilsin mi?")) return;
                error.textContent = status.textContent = "";
                try {
                    store.clearLocalData();
                    status.textContent = "Bu tarayıcıdaki yerel veriler silindi.";
                } catch (failure) { error.textContent = failure.message; }
            };
            if (!user) return;

            const download = panel.querySelector("[data-export-data]");
            download.onclick = async () => {
                download.disabled = true;
                error.textContent = status.textContent = "";
                try {
                    const data = await store.exportData();
                    if (!active || !download.isConnected) return;
                    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
                    const link = document.createElement("a");
                    link.href = url;
                    link.download = "onersene-verilerim.json";
                    document.body.append(link);
                    link.click();
                    link.remove();
                    setTimeout(() => URL.revokeObjectURL(url), 1000);
                    status.textContent = "Verilerin indirmeye hazırlandı.";
                } catch (failure) { error.textContent = failure.message; }
                finally { download.disabled = false; }
            };

            const dialog = panel.querySelector("dialog");
            const trigger = panel.querySelector("[data-delete-account]");
            const form = dialog.querySelector("form");
            const problem = form.querySelector("[role=alert]");
            const cancel = form.querySelector("[data-cancel-delete]");
            const submit = form.querySelector('[type="submit"]');
            let busy = false;
            trigger.onclick = () => dialog.showModal();
            cancel.onclick = () => dialog.close();
            dialog.addEventListener("cancel", event => {
                if (busy) event.preventDefault();
            });
            dialog.addEventListener("close", () => {
                form.reset();
                problem.textContent = "";
                trigger.focus({ preventScroll: true });
            });
            form.addEventListener("submit", async event => {
                event.preventDefault();
                if (busy) return;
                busy = true;
                problem.textContent = "";
                const confirmInput = form.elements.confirmEmail || form.elements.password;
                submit.disabled = cancel.disabled = true;
                if (confirmInput) confirmInput.disabled = true;
                try {
                    const payload = form.elements.confirmEmail
                        ? { confirmEmail: form.elements.confirmEmail.value }
                        : form.elements.password.value;
                    await store.deleteAccount(payload);
                    if (!active || store.currentUser()) return;
                    panel.querySelector("h2")?.focus({ preventScroll: true });
                    panel.querySelector("[role=status]").textContent = "Hesabın ve verilerin silindi";
                } catch (failure) {
                    problem.textContent = failure.message;
                    if (confirmInput) {
                        confirmInput.disabled = false;
                        confirmInput.focus();
                    }
                } finally {
                    busy = false;
                    submit.disabled = cancel.disabled = false;
                    if (confirmInput) confirmInput.disabled = false;
                }
            });
        }

        sync();
        const unsubscribe = store.subscribe(sync);
        return () => {
            active = false;
            window.removeEventListener("onersene:account-security", onSecurityChange);
            unsubscribe();
        };
    }

    // Profil bölümleri: solda menü, sağda tek bölüm. Seçili bölüm adres çubuğunda ?tab= olarak tutulur.
    const PROFILE_SECTIONS = [
        ["saved", "dashboard", "Genel Bakış", "Kayıtlı mekânların, yaklaşan kuponların ve sana özel keşif özetin."],
        ["history", "clock", "Geçmiş", "Ziyaretlerin, değerlendirmelerin ve gizlediğin mekânlar."],
        ["preferences", "sparkles", "Tercihler", "Öneriler için tercihlerin ve Önersene'nin seni nasıl tanıdığı."],
        ["account", "user", "Hesap ve gizlilik", "Hesap bilgilerin, verilerini indirme ve silme."]
    ];

    function profileSection() {
        const tab = new URLSearchParams(location.search).get("tab");
        return PROFILE_SECTIONS.some(([key]) => key === tab) ? tab : "saved";
    }

    function renderProfile() {
        const current = profileSection();
        const icon = window.OnerseneIcons.icon;
        const pane = (key, body) => {
            const [, , title, lead] = PROFILE_SECTIONS.find(([name]) => name === key);
            return `<section class="profile-pane" data-profile-pane="${key}" aria-labelledby="profile-title-${key}" ${key === current ? "" : "hidden"}>
                <header class="profile-pane-head"><h1 id="profile-title-${key}" data-pane-heading="${key}">${title}</h1><p>${lead}</p></header>
                ${body}
            </section>`;
        };
        shell(`<main class="content-page account-page profile-page">
            <div class="profile-layout">
                <aside class="profile-side">
                    <div class="profile-identity" data-profile-identity></div>
                    <nav class="profile-menu" aria-label="Profil bölümleri">
                        ${PROFILE_SECTIONS.map(([key, iconName, title]) => `<button type="button" class="profile-menu-item" data-profile-tab="${key}"
                            ${key === current ? 'aria-current="page"' : ""}>${icon(iconName, { size: 18 })}<span>${title}</span>${key === "saved" ? '<span class="profile-menu-count" data-profile-saved-count></span>' : ""}</button>`).join("")}
                    </nav>
                </aside>
                <div class="profile-content">
                    ${pane("saved", `
                        <section class="profile-kpi-grid" aria-label="Keşif özetin">
                            <div class="profile-kpi-card">
                                <span class="profile-kpi-icon">${icon("bookmark", { size: 18 })}</span>
                                <strong data-kpi-saved>0</strong>
                                <span>Kayıtlı Mekân</span>
                            </div>
                            <div class="profile-kpi-card">
                                <span class="profile-kpi-icon">${icon("percent", { size: 18 })}</span>
                                <strong data-kpi-coupons>—</strong>
                                <span data-kpi-coupons-label>Aktif Kupon</span>
                            </div>
                            <div class="profile-kpi-card">
                                <span class="profile-kpi-icon">${icon("pin", { size: 18 })}</span>
                                <strong data-kpi-visits>0</strong>
                                <span>Ziyaret</span>
                            </div>
                            <div class="profile-kpi-card">
                                <span class="profile-kpi-icon">${icon("coffee", { size: 18 })}</span>
                                <strong data-kpi-category>—</strong>
                                <span>Favori Kategori</span>
                            </div>
                        </section>
                        <div class="profile-dash-grid">
                            <section class="profile-card profile-saved-card">
                                <div class="profile-card-head">
                                    <h2>Kaydedilen Mekânlar</h2>
                                    <a class="profile-card-link" href="/categories" data-nav>Keşfet ${icon("arrow-right", { size: 14 })}</a>
                                </div>
                                <p class="account-info" data-profile-storage>Kayıtların yalnızca bu tarayıcıda saklanıyor.</p>
                                <div class="saved-actions" role="group" aria-label="Kayıt sekmeleri">
                                    ${Object.entries(profileTabs).map(([status, label]) => `
                                        <button type="button" class="saved-control" data-account-tab="${status}" aria-pressed="false" aria-label="${label}">
                                            ${label} <span data-account-count></span>
                                        </button>`).join("")}
                                </div>
                                <p class="saved-message" data-account-error role="alert"></p>
                                <div class="account-results" data-account-results aria-live="polite">
                                    <p class="discovery-status">İşletmeler yükleniyor…</p>
                                </div>
                            </section>
                            <div class="profile-dash-side">
                                <section class="profile-card">
                                    <div class="profile-card-head">
                                        <h2>Süresi Yaklaşan Kuponlar</h2>
                                        <a class="profile-card-link" href="/campaigns" data-nav>Tümü ${icon("arrow-right", { size: 14 })}</a>
                                    </div>
                                    <div class="profile-upcoming-list" data-profile-upcoming>
                                        <p class="os-muted">Kuponlar yükleniyor…</p>
                                    </div>
                                </section>
                                <section class="profile-card">
                                    <div class="profile-card-head">
                                        <h2>Sana Özel Hızlı Öneriler</h2>
                                    </div>
                                    <div class="profile-quick-rec-wrap" data-profile-quick-rec>
                                        <p class="os-muted">Öneriler hazırlanıyor…</p>
                                    </div>
                                </section>
                            </div>
                        </div>
                        <div class="profile-bottom-grid">
                            <section class="profile-card" data-coupon-history hidden></section>
                            <section class="profile-card" data-campaign-section hidden>
                                <h2>Geçerli kayıtlı kampanyalar</h2>
                                <div class="os-campaign-grid" data-profile-campaigns aria-live="polite"></div>
                            </section>
                        </div>`)}
                    ${pane("history", `<div class="profile-history" data-profile-history></div>`)}
                    ${pane("preferences", `<div data-profile-preferences-wrap></div>
                        <section class="profile-card insights-panel" data-insights-profile aria-label="Önersene seni nasıl tanıyor?"></section>`)}
                    ${pane("account", `<div data-profile-account></div>
                        <section class="profile-card privacy-panel" data-profile-privacy aria-label="Gizlilik ve veriler"></section>`)}
                </div>
            </div>
        </main>`, "profile");

        const page = document.querySelector(".account-page");
        const tabs = page.querySelectorAll("[data-account-tab]");
        const results = page.querySelector("[data-account-results]");
        const errorMessage = page.querySelector("[data-account-error]");
        const controller = new AbortController();
        const account = page.querySelector("[data-profile-account]");
        const preferencesWrap = page.querySelector("[data-profile-preferences-wrap]");
        const identity = page.querySelector("[data-profile-identity]");
        const storageInfo = page.querySelector("[data-profile-storage]");
        const upcomingBox = page.querySelector("[data-profile-upcoming]");
        const quickRecBox = page.querySelector("[data-profile-quick-rec]");
        const greetingHeading = page.querySelector('[data-pane-heading="saved"]');
        let selected = "all";
        let businesses;
        let allCampaigns = [];
        let campaignByBusiness = new Map();
        let openStatuses = new Map();
        let savedCampaignCount = null;
        let visitCount = null;
        let displayedUser;
        let profileSavedNotice = "";
        let accountHasPassword = true;

        function updateKpis() {
            const savedEntries = store.listSaved();
            const savedEl = page.querySelector("[data-kpi-saved]");
            const couponsEl = page.querySelector("[data-kpi-coupons]");
            const couponsLabelEl = page.querySelector("[data-kpi-coupons-label]");
            const visitsEl = page.querySelector("[data-kpi-visits]");
            const categoryEl = page.querySelector("[data-kpi-category]");
            if (savedEl) savedEl.textContent = String(savedEntries.length);
            if (couponsEl) {
                const count = store.currentUser() && savedCampaignCount !== null ? savedCampaignCount : allCampaigns.length;
                couponsEl.textContent = allCampaigns.length || savedCampaignCount !== null ? String(count) : "—";
            }
            if (couponsLabelEl) {
                couponsLabelEl.textContent = store.currentUser() ? "Kayıtlı Kupon" : "Aktif Kupon";
            }
            if (visitsEl) {
                visitsEl.textContent = String(visitCount !== null ? visitCount : store.listSaved("visited").length);
            }
            if (categoryEl) {
                let favCat = "Henüz yok";
                if (businesses && savedEntries.length) {
                    const counts = new Map();
                    for (const entry of savedEntries) {
                        const biz = businesses.get(entry.businessId);
                        if (!biz?.categoryName) continue;
                        counts.set(biz.categoryName, (counts.get(biz.categoryName) || 0) + 1);
                    }
                    let max = 0;
                    for (const [name, cnt] of counts) {
                        if (cnt > max) { max = cnt; favCat = name; }
                    }
                }
                categoryEl.textContent = favCat;
            }
        }

        function renderUpcomingAndQuickRec() {
            if (upcomingBox) {
                const sorted = [...allCampaigns]
                    .sort((a, b) => (a.endsOn || "9999").localeCompare(b.endsOn || "9999"))
                    .slice(0, 3);
                upcomingBox.innerHTML = sorted.length
                    ? `<ul class="profile-upcoming-items">${sorted.map(c => {
                        const urgent = c.endsOn && campaignDaysLeftText(c.endsOn) !== "Süresiz";
                        return `<li><a class="profile-upcoming-row" href="/business-detail?id=${c.businessId}" data-nav>
                            <span class="profile-upcoming-icon">${icon("percent", { size: 14 })}</span>
                            <span class="profile-upcoming-text">
                                <strong>${escapeHtml(c.title)}</strong>
                                <small>${c.discountText ? `${escapeHtml(c.discountText)} · ` : ""}${escapeHtml(c.business?.name || "")}</small>
                            </span>
                            <span class="profile-upcoming-pill${urgent ? " is-urgent" : ""}">${escapeHtml(campaignDaysLeftText(c.endsOn))}</span>
                        </a></li>`;
                    }).join("")}</ul>`
                    : `<p class="os-muted">Şu an yaklaşan bir kupon yok.</p>`;
            }
            if (quickRecBox && businesses) {
                const visitedIds = new Set(store.listSaved("visited").map(item => item.businessId));
                const candidates = [...businesses.values()]
                    .filter(b => !visitedIds.has(b.id) && b.rating != null)
                    .sort((a, b) => {
                        const aOpen = openStatuses.get(String(a.id))?.state === "open" ? 1 : 0;
                        const bOpen = openStatuses.get(String(b.id))?.state === "open" ? 1 : 0;
                        return bOpen - aOpen || (b.rating || 0) - (a.rating || 0);
                    })
                    .slice(0, 2);
                quickRecBox.innerHTML = candidates.length
                    ? candidates.map(b => {
                        const photoUrl = window.OnerseneDiscovery.getBusinessPhoto(b);
                        const isOpen = openStatuses.get(String(b.id))?.state === "open";
                        const hasWifi = (b.amenities || []).includes("wifi");
                        const note = [isOpen ? "Açık" : b.categoryName, hasWifi ? "Wi-Fi mevcut" : window.OnerseneDiscovery.shortNeighborhood?.(b.address)].filter(Boolean).join(" · ");
                        return `<div class="profile-quick-rec">
                            <img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(b.name)}" loading="lazy" onerror="this.remove()">
                            <div class="profile-quick-rec-body">
                                <strong>${escapeHtml(b.name)}</strong>
                                <small>${escapeHtml(note)}${b.rating != null ? ` · ★ ${escapeHtml(b.rating)}` : ""}</small>
                                <div class="profile-quick-rec-actions">
                                    <a class="outline-button os-small" href="/?focus=${b.id}" data-nav>Haritada gör</a>
                                    <a class="profile-card-link" href="/business-detail?id=${b.id}" data-nav>Detay</a>
                                </div>
                            </div>
                        </div>`;
                    }).join("")
                    : `<p class="os-muted">Yeni öneriler için <a href="/categories" data-nav>kategorilere göz at</a>.</p>`;
            }
        }

        function syncAccount(user) {
            if (displayedUser === user) return;
            displayedUser = user;
            if (greetingHeading) {
                greetingHeading.textContent = user ? `Hoş geldin, ${user.displayName}` : "Hoş geldin";
            }
            const campaigns = page.querySelector("[data-profile-campaigns]");
            window.Coupons.history(page.querySelector("[data-coupon-history]"), user);
            page.querySelector("[data-campaign-section]").hidden = !user;
            campaigns.textContent = user ? "Kampanyalar yükleniyor…" : "";
            savedCampaignCount = null;
            visitCount = null;
            if (user) {
                window.OnerseneBusiness.loadSavedCampaigns(campaigns, true);
                store.api("GET", "/api/me/saved-campaigns").then(items => {
                    if (!page.isConnected || displayedUser !== user) return;
                    savedCampaignCount = Array.isArray(items) ? items.length : 0;
                    updateKpis();
                }).catch(() => {});
                store.listVisits?.().then(items => {
                    if (!page.isConnected || displayedUser !== user) return;
                    visitCount = Array.isArray(items) ? items.length : 0;
                    updateKpis();
                }).catch(() => {});
            }
            storageInfo.textContent = user ? "Kayıtların hesabında saklanıyor." : "Kayıtların yalnızca bu tarayıcıda saklanıyor.";
            const initials = user ? profileInitials(user.displayName) : "";
            identity.innerHTML = user
                ? `<span class="profile-avatar" aria-hidden="true">${initials ? escapeHtml(initials) : window.OnerseneIcons.icon("user")}</span>
                    <span class="profile-identity-text"><strong>${escapeHtml(user.displayName)}</strong><span>${escapeHtml(user.email)}</span></span>`
                : `<span class="profile-avatar" aria-hidden="true">${window.OnerseneIcons.icon("user")}</span>
                    <span class="profile-identity-text"><strong>Misafir</strong><a href="${escapeHtml(authLink("/profile"))}" data-nav>Giriş yap</a></span>`;
            if (!user) {
                const signup = `<p class="account-info profile-card">Kaydettiklerini kaybetme, telefonunda da gör.
                    <a href="${escapeHtml(authLink("/profile"))}&amp;mode=register" data-nav>Hesap oluştur</a></p>`;
                account.innerHTML = signup;
                preferencesWrap.innerHTML = signup;
                return;
            }
            account.innerHTML = `<section class="profile-card account-profile-panel" aria-label="Hesap bilgileri">
                <h2>Hesap</h2>
                <dl class="profile-facts">
                    <div><dt>Ad</dt><dd>${escapeHtml(user.displayName)}</dd></div>
                    <div><dt>E-posta</dt><dd>${escapeHtml(user.email)}</dd></div>
                    <div><dt>Aktif oturum</dt><dd data-active-sessions>—</dd></div>
                </dl>
                <form class="account-auth-form account-inline-form" data-profile-name-form>
                    <div class="account-field">
                        <label for="profile-displayName">Görünen ad</label>
                        <input id="profile-displayName" name="displayName" type="text" autocomplete="name"
                            maxlength="50" required value="${escapeHtml(user.displayName)}">
                    </div>
                    <div class="saved-actions">
                        <button type="submit" class="primary-button">Adı kaydet</button>
                    </div>
                    <p class="saved-message" data-profile-name-error role="alert"></p>
                    <p class="account-status-ok" data-profile-name-status role="status">${escapeHtml(profileSavedNotice)}</p>
                </form>
                <div class="saved-actions">
                    <button type="button" class="saved-control" data-account-logout aria-label="Çıkış yap">Çıkış yap</button>
                    <button type="button" class="saved-control" data-account-logout-all aria-label="Tüm cihazlardan çıkış yap">Tüm cihazlardan çıkış yap</button>
                </div>
                <p class="saved-message" data-logout-error role="alert"></p>
            </section>
            <section class="profile-card account-profile-panel" aria-label="Şifre ve giriş güvenliği" data-password-panel></section>`;
            profileSavedNotice = "";
            preferencesWrap.innerHTML = `<section class="profile-card account-profile-panel" aria-label="Tercihler" id="account-preferences" tabindex="-1">
                <h2>Öneri tercihlerin</h2>
                <p class="account-info">Bu tercihler öneri asistanının sıralamasını etkiler.</p>
                <div data-profile-preferences></div>
            </section>`;

            const preferences = preferencesWrap.querySelector("[data-profile-preferences]");
            bindReminderPreference(preferences);
            const sessionsEl = account.querySelector("[data-active-sessions]");
            const passwordPanel = account.querySelector("[data-password-panel]");

            function renderPasswordPanel(statusNotice = "") {
                if (!passwordPanel || !passwordPanel.isConnected) return;
                const heading = accountHasPassword ? "Şifre değiştir" : "Şifre belirle";
                const lead = accountHasPassword
                    ? "Şifreni güncellediğinde diğer cihazlardaki açık oturumların otomatik kapatılır."
                    : "Google ile açılan hesabına şifre tanımlayarak e-posta ve şifreyle de giriş yapabilirsin.";
                passwordPanel.innerHTML = `<h2>${heading}</h2>
                    <p class="account-info">${lead}</p>
                    <form class="account-auth-form" data-profile-password-form>
                        ${accountHasPassword ? `<div class="account-field">
                            <label for="profile-currentPassword">Mevcut şifre</label>
                            <input id="profile-currentPassword" name="currentPassword" type="password"
                                autocomplete="current-password" maxlength="128" required>
                        </div>` : ""}
                        <div class="account-field">
                            <label for="profile-newPassword">Yeni şifre</label>
                            <input id="profile-newPassword" name="newPassword" type="password"
                                autocomplete="new-password" minlength="8" maxlength="128" required>
                        </div>
                        <p class="account-password-rules" data-profile-password-rules aria-live="polite"></p>
                        <div class="account-field">
                            <label for="profile-newPasswordConfirm">Yeni şifre (tekrar)</label>
                            <input id="profile-newPasswordConfirm" name="newPasswordConfirm" type="password"
                                autocomplete="new-password" minlength="8" maxlength="128" required>
                        </div>
                        <div class="saved-actions">
                            <button type="submit" class="primary-button">${heading}</button>
                        </div>
                        <p class="saved-message" data-profile-password-error role="alert"></p>
                        <p class="account-status-ok" data-profile-password-status role="status">${escapeHtml(statusNotice)}</p>
                    </form>`;

                const pwForm = passwordPanel.querySelector("[data-profile-password-form]");
                const newPw = pwForm.elements.newPassword;
                const confirmPw = pwForm.elements.newPasswordConfirm;
                const rules = pwForm.querySelector("[data-profile-password-rules]");
                const pwErr = pwForm.querySelector("[data-profile-password-error]");
                const pwOk = pwForm.querySelector("[data-profile-password-status]");
                const updateRules = () => {
                    const size = Array.from(newPw.value).length;
                    const checks = [
                        [size >= 8 && size <= 128, "8–128 karakter"],
                        [/\p{L}/u.test(newPw.value), "en az bir harf"],
                        [/\p{Nd}/u.test(newPw.value), "en az bir rakam"]
                    ];
                    rules.innerHTML = checks.map(([met, label]) => `<span class="account-rule${met ? " met" : ""}">${met ? window.OnerseneIcons.icon("check", { size: 14 }) : ""}${label}</span>`).join(" · ");
                };
                newPw.addEventListener("input", updateRules);
                updateRules();
                pwForm.addEventListener("input", () => { pwErr.textContent = ""; });
                pwForm.addEventListener("submit", async event => {
                    event.preventDefault();
                    pwErr.textContent = pwOk.textContent = "";
                    if (newPw.value !== confirmPw.value) {
                        pwErr.textContent = "Şifreler eşleşmiyor";
                        confirmPw.focus({ preventScroll: true });
                        return;
                    }
                    const controls = Array.from(pwForm.elements);
                    for (const c of controls) c.disabled = true;
                    try {
                        const body = accountHasPassword
                            ? { currentPassword: pwForm.elements.currentPassword.value, newPassword: newPw.value }
                            : { newPassword: newPw.value };
                        await store.updatePassword(body);
                        accountHasPassword = true;
                        window.dispatchEvent(new CustomEvent("onersene:account-security", { detail: { hasPassword: true } }));
                        if (sessionsEl && sessionsEl.isConnected) sessionsEl.textContent = "1 cihaz";
                        renderPasswordPanel("Şifren güncellendi.");
                    } catch (failure) {
                        if (pwForm.isConnected) pwErr.textContent = failure.message;
                    } finally {
                        for (const c of controls) c.disabled = false;
                    }
                });
            }

            renderPasswordPanel();

            const nameForm = account.querySelector("[data-profile-name-form]");
            const nameErr = nameForm.querySelector("[data-profile-name-error]");
            const nameOk = nameForm.querySelector("[data-profile-name-status]");
            nameForm.addEventListener("input", () => { nameErr.textContent = nameOk.textContent = ""; });
            nameForm.addEventListener("submit", async event => {
                event.preventDefault();
                nameErr.textContent = nameOk.textContent = "";
                const trimmed = nameForm.elements.displayName.value.trim();
                if (trimmed === user.displayName) {
                    nameOk.textContent = "Görünen adın güncel.";
                    return;
                }
                const controls = Array.from(nameForm.elements);
                for (const c of controls) c.disabled = true;
                try {
                    profileSavedNotice = "Görünen adın güncellendi.";
                    await store.updateProfile(trimmed);
                } catch (failure) {
                    profileSavedNotice = "";
                    if (nameForm.isConnected) nameErr.textContent = failure.message;
                } finally {
                    for (const c of controls) c.disabled = false;
                }
            });

            fetch("/api/auth/sessions", { credentials: "same-origin" })
                .then(res => res.ok ? res.json() : null)
                .then(data => {
                    if (!data) return;
                    if (sessionsEl && sessionsEl.isConnected) {
                        sessionsEl.textContent = `${data.activeSessions} cihaz`;
                    }
                    if (typeof data.hasPassword === "boolean") {
                        const changed = accountHasPassword !== data.hasPassword;
                        accountHasPassword = data.hasPassword;
                        window.dispatchEvent(new CustomEvent("onersene:account-security", { detail: { hasPassword: data.hasPassword } }));
                        if (changed) renderPasswordPanel();
                    }
                })
                .catch(() => {});

            const logout = account.querySelector("[data-account-logout]");
            logout.addEventListener("click", async () => {
                logout.disabled = true;
                const error = account.querySelector("[data-logout-error]");
                error.textContent = "";
                try {
                    await store.logout();
                    if (page.isConnected) identity.querySelector("a")?.focus({ preventScroll: true });
                } catch (failure) {
                    error.textContent = failure.message;
                    logout.disabled = false;
                }
            });

            const logoutAll = account.querySelector("[data-account-logout-all]");
            logoutAll.addEventListener("click", async () => {
                logoutAll.disabled = true;
                const error = account.querySelector("[data-logout-error]");
                error.textContent = "";
                try {
                    const res = await fetch("/api/auth/logout-all", {
                        method: "POST",
                        credentials: "same-origin",
                        headers: { "Content-Type": "application/json", "X-Onersene-Request": "1" },
                        body: "{}"
                    });
                    if (!res.ok) {
                        const payload = await res.json().catch(() => ({}));
                        throw new Error(payload.message || "Oturumlar kapatılamadı.");
                    }
                    await store.logout().catch(() => {});
                    if (page.isConnected) identity.querySelector("a")?.focus({ preventScroll: true });
                } catch (failure) {
                    error.textContent = failure.message;
                    logoutAll.disabled = false;
                }
            });

            async function loadPreferences() {
                preferences.innerHTML = "<p>Tercihler yükleniyor…</p>";
                try {
                    const value = await store.getPreferences();
                    if (!preferences.isConnected) return;
                    preferences.innerHTML = preferenceForm(value);
                    bindPreferenceForm(preferences);
                } catch (failure) {
                    if (!preferences.isConnected) return;
                    preferences.innerHTML = `<p role="alert">${escapeHtml(failure.message)}</p>
                        <button type="button" class="saved-control" aria-label="Tercihleri tekrar yükle">Tekrar dene</button>`;
                    preferences.querySelector("button").addEventListener("click", loadPreferences);
                }
            }
            loadPreferences();
        }

        function sync() {
            syncAccount(store.currentUser());
            for (const tab of tabs) {
                const status = tab.dataset.accountTab;
                const count = store.listSaved(status === "all" ? undefined : status).length;
                tab.setAttribute("aria-pressed", String(selected === status));
                tab.setAttribute("aria-label", `${profileTabs[status]}, ${count} kayıt`);
                tab.querySelector("[data-account-count]").textContent = `(${count})`;
            }
            errorMessage.textContent = store.isAvailable() ? "" : store.unavailableMessage;
            const savedCount = store.listSaved().length;
            page.querySelector("[data-profile-saved-count]").textContent = savedCount ? String(savedCount) : "";
            updateKpis();
            if (!businesses) return;

            const entries = store.listSaved(selected === "all" ? undefined : selected);
            results.innerHTML = entries.length
                ? `<ul class="account-items">${entries.map(entry => profileItem(entry, businesses.get(entry.businessId), openStatuses, campaignByBusiness)).join("")}</ul>`
                : `<div class="ui-empty-state profile-empty"><span class="ui-empty-icon">${icon("bookmark", { size: 20 })}</span><strong>Henüz bu sekmede bir yer yok</strong><p>Keşfet sayfasında yer imi düğmesiyle beğendiğin mekânları buraya ekle.</p><a class="outline-button" href="/categories" data-nav>Mekânları keşfet</a></div>`;
            renderUpcomingAndQuickRec();
        }

        async function load() {
            results.innerHTML = '<p class="discovery-status">İşletmeler yükleniyor…</p>';
            try {
                const [businessesRes, campaignsData, openStatusData] = await Promise.all([
                    fetch("/api/businesses", { cache: "no-store", signal: controller.signal }),
                    fetch("/api/campaigns", { cache: "no-store", signal: controller.signal }).then(r => r.ok ? r.json() : []).catch(() => []),
                    fetch("/api/businesses/open-status", { cache: "no-store", signal: controller.signal }).then(r => r.ok ? r.json() : {}).catch(() => ({}))
                ]);
                if (!businessesRes.ok) throw new Error("API yanıtı başarısız");
                const items = await businessesRes.json();
                if (!Array.isArray(items)) throw new Error("Geçersiz işletme yanıtı");
                if (controller.signal.aborted) return;
                businesses = new Map(items.map(business => [business.id, business]));
                allCampaigns = Array.isArray(campaignsData) ? campaignsData : [];
                campaignByBusiness = new Map();
                for (const c of allCampaigns) {
                    if (!campaignByBusiness.has(c.businessId)) campaignByBusiness.set(c.businessId, c);
                }
                openStatuses = new Map(Object.entries(openStatusData && typeof openStatusData === "object" ? openStatusData : {}));
                sync();
            } catch {
                if (controller.signal.aborted) return;
                results.innerHTML = `<div class="discovery-status discovery-error" role="alert"><strong>İşletmeler yüklenemedi.</strong><p>Bağlantıyı kontrol edip tekrar deneyin.</p><button type="button" class="saved-control" data-account-retry aria-label="Tekrar dene">Tekrar dene</button></div>`;
                if (upcomingBox) upcomingBox.innerHTML = `<p class="os-muted">Kuponlar yüklenemedi.</p>`;
                if (quickRecBox) quickRecBox.innerHTML = `<p class="os-muted">Öneriler yüklenemedi.</p>`;
            }
        }

        page.addEventListener("click", async event => {
            const section = event.target.closest("[data-profile-tab]");
            if (section) {
                const key = section.dataset.profileTab;
                for (const item of page.querySelectorAll("[data-profile-tab]")) {
                    if (item === section) item.setAttribute("aria-current", "page");
                    else item.removeAttribute("aria-current");
                }
                for (const paneElement of page.querySelectorAll("[data-profile-pane]")) paneElement.hidden = paneElement.dataset.profilePane !== key;
                history.replaceState(history.state, "", key === "saved" ? "/profile" : "/profile?tab=" + key);
                if (window.matchMedia("(max-width: 900px)").matches) {
                    page.querySelector(".profile-content").scrollIntoView({ block: "start", behavior: "smooth" });
                }
                return;
            }
            const tab = event.target.closest("[data-account-tab]");
            if (tab) {
                selected = tab.dataset.accountTab;
                sync();
                return;
            }
            if (event.target.closest("[data-account-retry]")) {
                load();
                return;
            }
            const remove = event.target.closest("[data-account-remove]");
            if (remove && !remove.disabled) {
                try {
                    await store.setStatus(Number(remove.dataset.accountRemove), null);
                    page.querySelector(`[data-account-tab="${selected}"]`).focus({ preventScroll: true });
                } catch (error) {
                    errorMessage.textContent = error.message;
                }
            }
        });

        sync();
        load();
        const unsubscribe = store.subscribe(sync);
        const leaveHistory = window.OnerseneFeedback.mountHistory(page.querySelector("[data-profile-history]"));
        const leaveInsights = window.OnerseneFeedback.mountInsights(page.querySelector("[data-insights-profile]"));
        const leavePrivacy = mountPrivacy(page.querySelector("[data-profile-privacy]"));
        return () => {
            unsubscribe();
            leaveHistory();
            leaveInsights();
            leavePrivacy();
            controller.abort();
        };
    }

    function renderResetPassword() {
        const token = new URLSearchParams(location.search).get("token") || "";
        shell(`<main class="content-page account-page"><div class="account-wrap account-auth" data-reset-password></div></main>`, "profile");
        const panel = document.querySelector("[data-reset-password]");
        if (!token) {
            panel.innerHTML = `<h1>Şifre sıfırlama</h1>
                <p class="saved-message" role="alert">Şifre sıfırlama bağlantısı eksik veya geçersiz.</p>
                <div class="saved-actions"><a class="primary-button" href="/auth" data-nav>Giriş ekranına dön</a></div>`;
            return;
        }
        panel.innerHTML = `<h1>Yeni şifre belirle</h1>
            <p class="account-info">Hesabın için yeni bir şifre belirle. İşlem tamamlandığında tüm açık oturumların kapatılır.</p>
            <form class="account-auth-form" data-reset-form>
                ${authField("password", "Yeni şifre", "password", "new-password", 'minlength="8" maxlength="128"')}
                <p class="account-password-rules" id="account-password-rules" aria-live="polite"></p>
                ${authField("passwordConfirm", "Yeni şifre (tekrar)", "password", "new-password", 'minlength="8" maxlength="128"')}
                <p class="saved-message" data-reset-error role="alert"></p>
                <p class="account-status-ok" data-reset-status role="status"></p>
                <button class="primary-button" type="submit">Şifreyi güncelle</button>
            </form>`;
        const form = panel.querySelector("[data-reset-form]");
        const password = form.elements.password;
        const confirm = form.elements.passwordConfirm;
        const rules = panel.querySelector("#account-password-rules");
        const errorBox = form.querySelector("[data-reset-error]");
        const statusBox = form.querySelector("[data-reset-status]");
        const updateRules = () => {
            const size = Array.from(password.value).length;
            const checks = [
                [size >= 8 && size <= 128, "8–128 karakter"],
                [/\p{L}/u.test(password.value), "en az bir harf"],
                [/\p{Nd}/u.test(password.value), "en az bir rakam"]
            ];
            rules.innerHTML = checks.map(([met, label]) => `<span class="account-rule${met ? " met" : ""}">${met ? window.OnerseneIcons.icon("check", { size: 14 }) : ""}${label}</span>`).join(" · ");
        };
        password.addEventListener("input", updateRules);
        updateRules();
        password.focus({ preventScroll: true });
        form.addEventListener("input", event => {
            const field = event.target.name;
            event.target.removeAttribute("aria-invalid");
            const fieldErr = form.querySelector("#account-error-" + field);
            if (fieldErr) fieldErr.textContent = "";
            errorBox.textContent = "";
        });
        form.addEventListener("submit", async event => {
            event.preventDefault();
            errorBox.textContent = statusBox.textContent = "";
            if (password.value !== confirm.value) {
                confirm.setAttribute("aria-invalid", "true");
                form.querySelector("#account-error-passwordConfirm").textContent = "Şifreler eşleşmiyor";
                confirm.focus({ preventScroll: true });
                return;
            }
            const controls = Array.from(form.elements);
            for (const control of controls) control.disabled = true;
            try {
                const response = await fetch("/api/auth/reset-password", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-Onersene-Request": "1" },
                    body: JSON.stringify({ token, password: password.value })
                });
                const payload = await response.json().catch(() => ({}));
                if (!form.isConnected) return;
                if (!response.ok) {
                    if (payload.field === "password") {
                        password.setAttribute("aria-invalid", "true");
                        form.querySelector("#account-error-password").textContent = payload.message || "Geçersiz şifre";
                    } else {
                        errorBox.textContent = payload.message || "Şifre sıfırlama başarısız oldu";
                    }
                    return;
                }
                panel.innerHTML = `<h1>Şifren güncellendi</h1>
                    <p class="account-status-ok" role="status">${escapeHtml(payload.message || "Şifren güncellendi. Yeni şifrenle giriş yapabilirsin.")}</p>
                    <div class="saved-actions"><a class="primary-button" href="/auth" data-nav>Giriş yap</a></div>`;
            } catch {
                if (form.isConnected) errorBox.textContent = "Sunucuya ulaşılamadı. Lütfen tekrar dene.";
            } finally {
                for (const control of controls) control.disabled = false;
            }
        });
    }

    window.OnerseneAccount = { authLink, mountDetail, renderProfile, renderAuth, renderResetPassword, renderPrivacy, topControl, topNotices, notificationBell, refreshNotifications, preferenceChoices };
})();
