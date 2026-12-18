/* Discovery UI: map, search, detail page and routing. Business screens live in business.js. */
(() => {
    const app = document.getElementById("app");
    const store = window.OnerseneStore;
    let discoveryItems = null;
    let showHidden = false;
    let hiddenKey = "";
    let leaveAccount = null;
    const state = { categories: [], businesses: [], campaigns: new Map(), selectedId: null, request: 0 };
    let navRole = null;
    const discoveryMap = window.DiscoveryMap?.create({
        containerId: "discovery-map",
        messageId: "discovery-map-message"
    }) || {
        render() {
            this.setMessage("Harita yüklenemedi. İşletmeleri soldaki listeden inceleyebilirsiniz.");
            return false;
        },
        selectBusiness() {},
        resetView() {},
        locateUser() {},
        setMessage(message) {
            const element = document.getElementById("discovery-map-message");
            if (!element) return;
            element.textContent = message || "";
            element.hidden = !message;
        },
        clear() {}
    };
    const symbols = {
        home: "⌂", categories: "▦", search: "⌕", pin: "⌖",
        cafe: "☕", restaurant: "🍽", market: "▣", pharmacy: "+", star: "★"
    };

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, char =>
            ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
    }

    function theme() {
        return document.documentElement.getAttribute("data-theme") || "light";
    }

    function brand() {
        return `<a class="brand" href="/" data-nav aria-label="Önersene ana sayfa">
            <span class="brand-logo-frame">
                <img class="brand-logo-light" src="/brand-logo-light.png" alt="">
                <img class="brand-logo-dark" src="/brand-logo-dark.png" alt="">
            </span>
        </a>`;
    }

    function topbar() {
        return `<header class="topbar">
            ${brand()}
            <div class="top-actions">
                <span class="discovery-demo-label">Örnek veriler</span>
                <span class="account-top-control" data-account-top-control>${window.OnerseneAccount.topControl()}</span>
                <button class="icon-button discovery-theme-button" type="button" data-theme-toggle aria-label="${theme() === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}" title="${theme() === "dark" ? "Açık tema" : "Koyu tema"}">${theme() === "dark" ? "☀" : "☾"}</button>
            </div>
        </header>${window.OnerseneAccount.topNotices()}`;
    }

    function isBusinessUser() {
        return store.currentUser()?.role === "business";
    }

    function nav(active) {
        navRole = store.currentUser()?.role || null;
        const links = isBusinessUser() ? [
            ["/panel", "▤", "Özet", "summary"],
            ["/panel/campaigns", "%", "Kampanyalar", "pcampaigns"],
            ["/panel/menu", "☰", "Menü", "pmenu"],
            ["/profile", "○", "Hesap", "profile"]
        ] : [
            ["/", symbols.home, "Ana sayfa", "home"],
            ["/categories", symbols.categories, "Kategoriler", "categories"],
            ["/campaigns", "%", "Kampanyalar", "campaigns"],
            ["/ai-chat", "✦", "Öneri", "ai"],
            ["/profile", "○", "Profil", "profile"]
        ];
        return `<nav class="bottom-nav floating" aria-label="Ana gezinme">${links.map(([url, symbol, label, key]) =>
            `<a class="nav-item ${active === key ? "active" : ""}" href="${url}" data-nav><span class="nav-icon" aria-hidden="true">${symbol}</span><span>${label}</span></a>`
        ).join("")}</nav>`;
    }

    function shell(content, active = "home") {
        app.innerHTML = `<div class="app-shell">${topbar()}${content}${nav(active)}</div>`;
    }

    function queryState() {
        const params = new URLSearchParams(location.search);
        return {
            categoryId: params.get("categoryId") || params.get("id") || "",
            q: params.get("q") || "",
            savedOnly: params.get("saved") === "1",
            campaignOnly: params.get("campaign") === "1",
            focus: Number(params.get("focus")) || null
        };
    }

    function discoveryUrl(categoryId, q) {
        const params = new URLSearchParams();
        if (categoryId) params.set("categoryId", categoryId);
        if (q.trim()) params.set("q", q.trim());
        if (queryState().savedOnly) params.set("saved", "1");
        if (queryState().campaignOnly) params.set("campaign", "1");
        return (location.pathname === "/categories" ? "/categories" : "/") + (params.size ? "?" + params : "");
    }

    function categoryIcon(category) {
        return ({
            restaurant: symbols.restaurant, coffee: symbols.cafe,
            cart: symbols.market, medical: symbols.pharmacy
        })[category.mapIcon] || symbols.pin;
    }

    function businessIcon(business) {
        const category = state.categories.find(item => item.id === business.categoryId);
        return category ? categoryIcon(category) : symbols.pin;
    }

    // Line icons for map pins; emoji glyphs render unevenly inside small markers.
    const PIN_ICONS = {
        coffee: '<path d="M4 9h12v4a6 6 0 0 1-6 6h0a6 6 0 0 1-6-6z"/><path d="M16 10h1.5a2.5 2.5 0 0 1 0 5H15"/><path d="M8 3.5v2.5M12 3.5v2.5"/>',
        restaurant: '<path d="M7 3v7a2 2 0 0 0 2 2v9M11 3v7a2 2 0 0 1-2 2M9 3v6"/><path d="M17 21V3c-2 1.5-3 4-3 7v3h3"/>',
        cart: '<path d="M3 4h2.2l2.3 10.5h10l2-7.5H6.2"/><circle cx="9" cy="19" r="1.4"/><circle cx="16.5" cy="19" r="1.4"/>',
        medical: '<path d="M12 5v14M5 12h14" stroke-width="3.2"/>'
    };

    function pinIcon(business) {
        const category = state.categories.find(item => item.id === business.categoryId);
        const paths = PIN_ICONS[category?.mapIcon] || '<circle cx="12" cy="11" r="3.5"/>';
        return `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
    }

    function categoryControls(current, isCategoryPage) {
        return `<div class="discovery-categories ${isCategoryPage ? "discovery-categories-grid" : ""}" aria-label="Kategoriler">
            <button type="button" class="discovery-category ${!current ? "active" : ""}" data-category="">Tümü</button>
            ${state.categories.map(category => `<button type="button" class="discovery-category ${String(category.id) === current ? "active" : ""}" data-category="${category.id}">
                <span aria-hidden="true">${categoryIcon(category)}</span>${escapeHtml(category.name)}
            </button>`).join("")}
        </div>`;
    }

    function saveButtonLabel(business, entry) {
        return entry ? business.name + " kaydedildi" : business.name + " işletmesini kaydet";
    }

    function renderSaveButton(business) {
        const entry = store.getSaved(business.id);
        return `<button type="button" class="saved-card-button" data-save-id="${business.id}"
            aria-label="${escapeHtml(saveButtonLabel(business, entry))}" aria-pressed="${Boolean(entry)}" ${store.isAvailable() ? "" : "disabled"}>
            <span aria-hidden="true">${store.statuses[entry?.status]?.icon || store.statuses.want.icon}</span>
        </button>`;
    }

    function businessCard(business) {
        const category = state.categories.find(item => item.id === business.categoryId);
        const hidden = store.isHidden(business.id);
        return `<article class="discovery-card${hidden ? " feedback-hidden-card" : ""}" data-business-id="${business.id}">
            <div class="saved-card-row">
                <button type="button" class="discovery-card-select" data-select-id="${business.id}" aria-label="${escapeHtml(business.name)} işletmesini haritada göster">
                    <span class="discovery-card-icon" aria-hidden="true">${category ? categoryIcon(category) : symbols.pin}</span>
                    <span class="discovery-card-main">
                        <strong>${escapeHtml(business.name)}</strong>
                        <span>${escapeHtml(business.categoryName)} · ${escapeHtml(business.address)}</span>
                    </span>
                    ${business.rating == null ? `<span class="discovery-rating">Yeni</span>` : `<span class="discovery-rating" aria-label="Puan ${escapeHtml(business.rating)}">${symbols.star} ${escapeHtml(business.rating)}</span>`}
                </button>
                ${renderSaveButton(business)}
            </div>
            <p>${escapeHtml(business.description)}</p>
            ${state.campaigns.has(business.id) ? `<span class="os-campaign-chip">% ${escapeHtml(state.campaigns.get(business.id).title)}</span>` : ""}
            <div class="feedback-card-tools">
                <a class="discovery-detail-link" href="/business-detail?id=${business.id}" data-nav>İşletme detayını gör →</a>
                ${hidden ? `<button type="button" class="saved-control" data-unhide-place="${business.id}">Gizlemeyi kaldır</button>` :
                    `<div class="feedback-place-menu">
                        <button type="button" class="saved-control" data-place-menu aria-label="${escapeHtml(business.name)} seçenekleri"
                            aria-haspopup="menu" aria-expanded="false" aria-controls="feedback-menu-${business.id}" ${store.isAvailable() ? "" : "disabled"}>⋯</button>
                        <div class="feedback-menu-options" id="feedback-menu-${business.id}" role="menu" aria-label="Mekân seçenekleri" hidden>
                            <button type="button" class="saved-control" role="menuitem" data-hide-place="${business.id}">Bu mekânı gizle</button>
                        </div>
                    </div>`}
            </div>
        </article>`;
    }

    function discoveryLayout(isCategoryPage, filters) {
        return `<main class="home-layout discovery-layout">
            <section class="left-panel discovery-panel" aria-label="Mekân listesi">
                <div class="discovery-panel-head">
                    <span class="discovery-eyebrow">İstanbul · Örnek veriler</span>
                    <h1>${isCategoryPage ? "Kategorileri keşfet" : "Mekânları keşfet"}</h1>
                    <p>${isCategoryPage ? "İlgini çeken kategoriyi seç ve işletmeleri incele." : "İstanbul'daki örnek mekânları ara, seç ve haritada gör."}</p>
                    <form id="discovery-search" role="search">
                        <label for="discovery-query">Mekân ara</label>
                        <div class="discovery-search-row">
                            <input id="discovery-query" name="q" type="search" value="${escapeHtml(filters.q)}" placeholder="İsim, kategori veya semt" autocomplete="off">
                            <button class="primary-button" type="submit" aria-label="Ara">${symbols.search}</button>
                        </div>
                    </form>
                    ${categoryControls(filters.categoryId, isCategoryPage)}
                    <button type="button" class="saved-control saved-filter" data-saved-filter
                        aria-label="Sadece kaydettiklerim" aria-pressed="${filters.savedOnly}">Sadece kaydettiklerim</button>
                    <button type="button" class="saved-control saved-filter" data-campaign-filter
                        aria-pressed="${filters.campaignOnly}">Kampanyası olanlar</button>
                    <p class="saved-message" data-save-alert role="alert">${store.isAvailable() ? "" : store.unavailableMessage}</p>
                    <p class="feedback-message" data-hide-error role="alert"></p>
                    <button type="button" class="discovery-clear" data-clear-filters ${filters.categoryId || filters.q || filters.savedOnly || filters.campaignOnly ? "" : "hidden"}>Filtreleri temizle</button>
                </div>
                <section class="feedback-card" data-feedback-prompt role="region" aria-label="Gittin mi?" hidden></section>
                <div class="discovery-results" id="discovery-results" aria-live="polite">
                    <p class="discovery-status">İşletmeler yükleniyor…</p>
                </div>
            </section>
            <section class="map-section discovery-map-section" aria-label="İşletme haritası">
                <div class="map-frame discovery-map-frame">
                    <div id="discovery-map"></div>
                    <p class="discovery-map-message" id="discovery-map-message" hidden></p>
                    <p class="os-map-legend"><span class="os-legend-dot" aria-hidden="true"></span>Kampanyası var</p>
                </div>
                <div class="discovery-map-actions">
                    <button type="button" class="outline-button" data-reset-map>İstanbul'a dön</button>
                    <button type="button" class="outline-button" data-locate>Konumumu göster</button>
                </div>
            </section>
        </main>`;
    }

    function setResults(items, error) {
        const container = document.getElementById("discovery-results");
        if (!container) return;
        if (error) {
            container.innerHTML = `<div class="discovery-status discovery-error" role="alert"><strong>İşletmeler yüklenemedi.</strong><p>Bağlantıyı kontrol edip tekrar deneyin.</p><button type="button" class="outline-button" data-retry>Tekrar dene</button></div>`;
        } else if (!items.length && queryState().savedOnly) {
            container.innerHTML = `<p class="discovery-result-count">0 işletme · Örnek veriler</p><div class="discovery-status"><p>Henüz kaydettiğin bir yer yok. Kartlardaki 🔖 düğmesiyle kaydedebilirsin.</p><button type="button" class="outline-button" data-clear-filters>Filtreleri temizle</button></div>`;
        } else if (!items.length) {
            container.innerHTML = `<div class="discovery-status"><strong>Sonuç bulunamadı.</strong><p>Başka bir kelime veya kategori deneyin.</p><button type="button" class="outline-button" data-clear-filters>Filtreleri temizle</button></div>`;
        } else {
            container.innerHTML = `<p class="discovery-result-count">${items.length} işletme · Örnek veriler</p>${items.map(businessCard).join("")}`;
        }
        if (!error && hiddenKey) {
            container.insertAdjacentHTML("beforeend", `<button type="button" class="saved-control feedback-hidden-toggle" data-toggle-hidden
                aria-pressed="${showHidden}">${hiddenKey.split(",").length} gizli mekân · ${showHidden ? "Gizle" : "Göster"}</button>`);
        }
    }

    function selectBusiness(id) {
        const business = state.businesses.find(item => item.id === id);
        if (!business) return;
        state.selectedId = id;
        document.querySelectorAll(".discovery-card").forEach(card =>
            card.classList.toggle("selected", Number(card.dataset.businessId) === id));
        document.querySelector(`.discovery-card[data-business-id="${id}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        discoveryMap.selectBusiness(business);
    }

    const mapHandlers = {
        getIcon: businessIcon,
        getIconHtml: pinIcon,
        getClass: business => state.campaigns.has(business.id) ? "has-campaign" : "",
        onSelect: selectBusiness
    };

    function filteredBusinesses() {
        const filters = queryState();
        return discoveryItems.filter(item =>
            (!filters.savedOnly || store.getSaved(item.id)) && (!filters.campaignOnly || state.campaigns.has(item.id)));
    }

    function visibleBusinesses(items) {
        return showHidden ? items : items.filter(item => !store.isHidden(item.id));
    }

    function refreshSavedCards(force = false) {
        const alert = document.querySelector("[data-save-alert]");
        if (!alert) return;
        alert.textContent = store.isAvailable() ? "" : store.unavailableMessage;
        if (!discoveryItems) return;
        const filtered = filteredBusinesses();
        const hidden = filtered.filter(item => store.isHidden(item.id)).map(item => item.id).join(",");
        if (!hidden) showHidden = false;
        const visible = visibleBusinesses(filtered);
        const changed = visible.length !== state.businesses.length ||
            visible.some((item, index) => item !== state.businesses[index]);
        if (changed || hidden !== hiddenKey || force === true) {
            const focusedId = document.activeElement?.dataset.saveId;
            const focusedToggle = document.activeElement?.hasAttribute("data-toggle-hidden");
            hiddenKey = hidden;
            state.businesses = visible;
            if (!visible.some(item => item.id === state.selectedId)) state.selectedId = null;
            setResults(visible);
            document.querySelector(`.discovery-card[data-business-id="${state.selectedId}"]`)?.classList.add("selected");
            if (changed) discoveryMap.setBusinesses?.(visible, mapHandlers);
            if (focusedId || focusedToggle) {
                const button = focusedToggle ? document.querySelector("[data-toggle-hidden]") :
                    document.querySelector(`[data-save-id="${focusedId}"]`);
                (button || document.querySelector("[data-saved-filter]"))?.focus({ preventScroll: true });
            }
        }
        const byId = new Map(state.businesses.map(item => [item.id, item]));
        document.querySelectorAll("[data-save-id]").forEach(button => {
            const id = Number(button.dataset.saveId);
            const business = byId.get(id);
            const entry = store.getSaved(id);
            button.disabled = !store.isAvailable();
            button.setAttribute("aria-label", saveButtonLabel(business, entry));
            button.setAttribute("aria-pressed", String(Boolean(entry)));
            button.firstElementChild.textContent = store.statuses[entry?.status]?.icon || store.statuses.want.icon;
        });
        document.querySelectorAll("[data-place-menu], [data-unhide-place]").forEach(button => {
            button.disabled = !store.isAvailable();
        });
    }

    function closePlaceMenu(focus = false) {
        const trigger = document.querySelector('[data-place-menu][aria-expanded="true"]');
        if (!trigger) return;
        trigger.setAttribute("aria-expanded", "false");
        document.getElementById(trigger.getAttribute("aria-controls")).hidden = true;
        if (focus) trigger.focus({ preventScroll: true });
    }

    async function toggleHidden(control) {
        const hiding = control.hasAttribute("data-hide-place");
        const id = Number(hiding ? control.dataset.hidePlace : control.dataset.unhidePlace);
        const error = document.querySelector("[data-hide-error]");
        error.textContent = "";
        closePlaceMenu();
        try {
            await (hiding ? store.hide(id) : store.unhide(id));
        } catch (failure) {
            error.textContent = failure.message;
        } finally {
            if (error.isConnected) {
                const row = document.querySelector(`[data-business-id="${id}"]`);
                const focus = row?.querySelector("[data-place-menu], [data-unhide-place]") ||
                    document.querySelector("[data-toggle-hidden], [data-saved-filter]");
                focus?.focus({ preventScroll: true });
            }
        }
    }

    store.subscribe(refreshSavedCards);

    async function toggleSavedCard(button) {
        if (!store.currentUser()) return navigate(window.OnerseneAccount.authLink());
        const id = Number(button.dataset.saveId);
        const entry = store.getSaved(id);
        if (entry && entry.status !== "want") {
            navigate("/business-detail?id=" + id, true);
            return;
        }
        const alert = document.querySelector("[data-save-alert]");
        try {
            await store.setStatus(id, entry ? null : "want");
        } catch (error) {
            alert.textContent = error.message;
        }
    }

    async function renderDiscovery(isCategoryPage) {
        const request = ++state.request;
        const filters = queryState();
        state.selectedId = null;
        discoveryItems = null;
        showHidden = false;
        hiddenKey = "";
        discoveryMap.clear();
        shell(discoveryLayout(isCategoryPage, filters), isCategoryPage ? "categories" : "home");
        leaveAccount = window.OnerseneFeedback.mountPrompt(document.querySelector("[data-feedback-prompt]"));
        try {
            const params = new URLSearchParams();
            if (filters.categoryId) params.set("categoryId", filters.categoryId);
            if (filters.q) params.set("q", filters.q);
            const [categoriesResponse, businessesResponse, campaigns] = await Promise.all([
                fetch("/api/categories", { cache: "no-store" }),
                fetch("/api/businesses" + (params.size ? "?" + params : ""), { cache: "no-store" }),
                fetch("/api/campaigns", { cache: "no-store" }).then(response => response.ok ? response.json() : []).catch(() => [])
            ]);
            if (!categoriesResponse.ok || !businessesResponse.ok) throw new Error("API yanıtı başarısız");
            const [categories, businesses] = await Promise.all([categoriesResponse.json(), businessesResponse.json()]);
            if (!Array.isArray(categories) || !Array.isArray(businesses)) throw new Error("Geçersiz API yanıtı");
            if (request !== state.request) return;
            state.categories = categories;
            state.campaigns = new Map();
            for (const campaign of Array.isArray(campaigns) ? campaigns : []) {
                if (!state.campaigns.has(campaign.businessId)) state.campaigns.set(campaign.businessId, campaign);
            }
            discoveryItems = businesses;
            const filtered = filteredBusinesses();
            hiddenKey = filtered.filter(item => store.isHidden(item.id)).map(item => item.id).join(",");
            state.businesses = visibleBusinesses(filtered);
            document.querySelector(".discovery-categories")?.replaceWith(
                document.createRange().createContextualFragment(categoryControls(filters.categoryId, isCategoryPage))
            );
            setResults(state.businesses);
            discoveryMap.render(state.businesses, mapHandlers);
            if (filters.focus && state.businesses.some(item => item.id === filters.focus)) {
                selectBusiness(filters.focus);
            }
        } catch (error) {
            if (request !== state.request) return;
            state.businesses = [];
            setResults([], error);
            discoveryMap.setMessage("İşletmeler yüklenemedi. Listeyi tekrar deneyin.");
        }
    }

    function detailContent(business, returnTo) {
        const category = state.categories.find(item => item.id === business.categoryId);
        return `<main class="content-page discovery-detail-page">
            <div class="content-wrap discovery-detail-wrap">
                <a href="${escapeHtml(returnTo)}" data-back class="outline-button">← Keşfe dön</a>
                <article class="panel discovery-detail-card">
                    <div class="discovery-detail-symbol" aria-hidden="true">${category ? categoryIcon(category) : symbols.pin}</div>
                    <div>
                        <span class="discovery-eyebrow">İstanbul · Örnek veriler</span>
                        <h1>${escapeHtml(business.name)}</h1>
                        <p class="discovery-detail-meta">${escapeHtml(business.categoryName)}${business.rating == null ? " · Yeni işletme" : ` · ${symbols.star} ${escapeHtml(business.rating)}`}</p>
                        <p>${escapeHtml(business.description)}</p>
                        <p><strong>Adres:</strong> ${escapeHtml(business.address)}</p>
                        <div class="os-detail-extras" data-business-extras></div>
                        <a class="primary-button" href="/?categoryId=${business.categoryId}" data-nav>Haritada keşfet</a>
                        <a class="saved-control saved-directions" data-visit-directions="${business.id}" href="https://www.google.com/maps/dir/?api=1&amp;destination=${escapeHtml(business.latitude)},${escapeHtml(business.longitude)}" target="_blank" rel="noopener noreferrer">Yol tarifi al</a>
                        <section class="saved-detail" data-saved-detail aria-label="Mekân kaydı"></section>
                        <section class="feedback-detail" data-feedback-detail aria-label="Mekânı değerlendir"></section>
                    </div>
                </article>
            </div>
        </main>`;
    }

    async function renderDetail() {
        const request = ++state.request;
        discoveryMap.clear();
        const returnTo = history.state?.returnTo || "/";
        const idText = new URLSearchParams(location.search).get("id");
        const id = Number(idText);
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><a href="${escapeHtml(returnTo)}" data-back class="outline-button">← Keşfe dön</a><p class="discovery-status">İşletme yükleniyor…</p></div></main>`);
        if (!idText || !Number.isSafeInteger(id) || id <= 0) {
            return showDetailError("Geçerli bir işletme seçilmedi.", returnTo);
        }
        try {
            const response = await fetch("/api/businesses/" + id, { cache: "no-store" });
            if (request !== state.request) return;
            if (response.status === 404) return showDetailError("Bu işletme bulunamadı.", returnTo);
            if (!response.ok) throw new Error("Sunucu hatası");
            const business = await response.json();
            if (!business || business.id !== id) throw new Error("Geçersiz işletme yanıtı");
            if (request !== state.request) return;
            shell(detailContent(business, returnTo));
            const leaveDetail = window.OnerseneAccount.mountDetail(document.querySelector("[data-saved-detail]"), business.id);
            const leaveFeedback = window.OnerseneFeedback.mountDetail(document.querySelector("[data-feedback-detail]"), business.id);
            const leaveExtras = window.OnerseneBusiness.mountExtras(document.querySelector("[data-business-extras]"), business.id);
            leaveAccount = () => { leaveDetail(); leaveFeedback(); leaveExtras(); };
        } catch (error) {
            if (request === state.request) showDetailError("İşletme yüklenemedi. Lütfen tekrar deneyin.", returnTo, true);
        }
    }

    function showDetailError(message, returnTo, retry = false) {
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><div class="panel discovery-status" role="alert"><h1>${escapeHtml(message)}</h1><p>Örnek işletmeleri keşfetmeye devam edebilirsiniz.</p><a href="${escapeHtml(returnTo)}" data-back class="outline-button">Keşfe dön</a>${retry ? '<button type="button" class="primary-button" data-retry>Tekrar dene</button>' : ""}</div></div></main>`);
    }

    function renderSoon() {
        ++state.request;
        discoveryMap.clear();
        const names = {
            "/auth": "Giriş ve kayıt", "/profile": "Profil", "/profile.html": "Profil",
            "/business-profile": "İşletme paneli", "/business-campaigns": "Kampanya yönetimi",
            "/menu": "Menü yönetimi", "/ai-chat": "Yeri sohbeti", "/campaigns": "Kampanyalar"
        };
        const name = names[location.pathname] || "Bu sayfa";
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><div class="panel discovery-status"><span class="discovery-eyebrow">Önersene · İlk aşama</span><h1>${escapeHtml(name)} yakında</h1><p>Bu özellik demo sürümünde henüz kullanılmıyor. Şimdilik örnek mekânları keşfedebilirsiniz.</p><a class="primary-button" href="/" data-nav>Keşfe dön</a></div></div></main>`);
    }

    const USER_ONLY = new Set(["/", "/categories", "/campaigns", "/ai-chat"]);

    function route() {
        leaveAccount?.();
        leaveAccount = null;
        document.title = "Önersene";
        // Business accounts manage their place; the visitor map and assistant are for users.
        if (isBusinessUser() && USER_ONLY.has(location.pathname)) {
            history.replaceState({}, "", "/panel");
        }
        const businessRoute = window.OnerseneBusiness.routes[location.pathname];
        if (businessRoute) {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = businessRoute();
            return;
        }
        if (location.pathname === "/lists" || location.pathname === "/shared") {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = location.pathname === "/lists"
                ? window.OnerseneLists.renderList() : window.OnerseneLists.renderShared();
            return;
        }
        if (location.pathname === "/privacy") {
            ++state.request;
            discoveryMap.clear();
            return window.OnerseneAccount.renderPrivacy();
        }
        if (location.pathname === "/auth") {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = window.OnerseneAccount.renderAuth();
            return;
        }
        if (location.pathname === "/profile" || location.pathname === "/profile.html") {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = window.OnerseneAccount.renderProfile();
            return;
        }
        if (location.pathname === "/business-detail") return renderDetail();
        if (location.pathname === "/") return renderDiscovery(false);
        if (location.pathname === "/categories") return renderDiscovery(true);
        return renderSoon();
    }

    function navigate(url, detail = false) {
        const destination = new URL(url, location.origin);
        if (destination.pathname + destination.search === location.pathname + location.search) return;
        const stateForHistory = detail ? { returnTo: location.pathname + location.search } : {};
        history.pushState(stateForHistory, "", destination.pathname + destination.search);
        route();
    }

    function replaceRoute(url) {
        history.replaceState({}, "", url);
        route();
    }

    window.OnerseneDiscovery = { shell, escapeHtml, navigate, categoryIcon, replaceRoute };

    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && document.querySelector('[data-place-menu][aria-expanded="true"]')) {
            event.preventDefault();
            closePlaceMenu(true);
        }
    });

    document.addEventListener("click", event => {
        const trigger = event.target.closest("[data-place-menu]");
        const action = event.target.closest("[data-hide-place], [data-unhide-place]");
        if (trigger) {
            const wasOpen = trigger.getAttribute("aria-expanded") === "true";
            closePlaceMenu();
            if (!wasOpen) {
                trigger.setAttribute("aria-expanded", "true");
                const menu = document.getElementById(trigger.getAttribute("aria-controls"));
                menu.hidden = false;
                menu.querySelector("button").focus({ preventScroll: true });
            }
            return;
        }
        if (action) {
            toggleHidden(action);
            return;
        }
        if (!event.target.closest(".feedback-place-menu")) closePlaceMenu();
        if (event.target.closest("[data-toggle-hidden]")) {
            showHidden = !showHidden;
            refreshSavedCards(true);
            return;
        }
        const link = event.target.closest("a[data-nav], a[data-back]");
        if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0) {
            event.preventDefault();
            if (link.hasAttribute("data-back") && history.state?.returnTo) history.back();
            else navigate(link.getAttribute("href"), link.href.includes("/business-detail"));
            return;
        }
        if (event.target.closest("[data-theme-toggle]")) {
            const next = theme() === "dark" ? "light" : "dark";
            try {
                localStorage.setItem("yerbul_theme", next);
            } catch {
                // A blocked storage write must not prevent an in-page theme change.
            }
            document.documentElement.setAttribute("data-theme", next);
            document.documentElement.setAttribute("data-theme-preference", next);
            document.documentElement.style.colorScheme = next;
            document.querySelector("[data-theme-toggle]")?.replaceWith(
                document.createRange().createContextualFragment(`<button class="icon-button discovery-theme-button" type="button" data-theme-toggle aria-label="${next === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}" title="${next === "dark" ? "Açık tema" : "Koyu tema"}">${next === "dark" ? "☀" : "☾"}</button>`)
            );
            return;
        }
        const categoryButton = event.target.closest("[data-category]");
        if (categoryButton) {
            navigate(discoveryUrl(categoryButton.dataset.category, document.getElementById("discovery-query")?.value || ""));
            return;
        }
        if (event.target.closest("[data-campaign-filter]")) {
            const filters = queryState();
            const url = new URL(discoveryUrl(filters.categoryId, document.getElementById("discovery-query")?.value || ""), location.origin);
            if (filters.campaignOnly) url.searchParams.delete("campaign");
            else url.searchParams.set("campaign", "1");
            navigate(url.pathname + url.search);
            document.querySelector("[data-campaign-filter]")?.focus({ preventScroll: true });
            return;
        }
        if (event.target.closest("[data-saved-filter]")) {
            const filters = queryState();
            const query = document.getElementById("discovery-query")?.value || "";
            const url = new URL(discoveryUrl(filters.categoryId, query), location.origin);
            if (filters.savedOnly) url.searchParams.delete("saved");
            else url.searchParams.set("saved", "1");
            navigate(url.pathname + url.search);
            document.querySelector("[data-saved-filter]")?.focus({ preventScroll: true });
            return;
        }
        if (event.target.closest("[data-clear-filters]")) {
            navigate(location.pathname);
            return;
        }
        const saveButton = event.target.closest("[data-save-id]");
        if (saveButton) {
            toggleSavedCard(saveButton);
            return;
        }
        const selectButton = event.target.closest("[data-select-id]");
        if (selectButton) {
            selectBusiness(Number(selectButton.dataset.selectId));
            return;
        }
        if (event.target.closest("[data-retry]")) {
            route();
            return;
        }
        if (event.target.closest("[data-reset-map]")) {
            discoveryMap.resetView();
            return;
        }
        if (event.target.closest("[data-locate]")) {
            discoveryMap.locateUser();
        }
    });

    document.addEventListener("submit", event => {
        if (event.target.id !== "discovery-search") return;
        event.preventDefault();
        navigate(discoveryUrl(queryState().categoryId, document.getElementById("discovery-query").value));
    });
    window.addEventListener("popstate", route);
    // Wait for the session so the first screen already knows the account type.
    document.addEventListener("DOMContentLoaded", () => store.ready().finally(route));
    store.subscribe(() => {
        const role = store.currentUser()?.role || null;
        // The sign-in screen moves on by itself after a login.
        if (document.querySelector(".bottom-nav") && role !== navRole && location.pathname !== "/auth") route();
    });
})();
