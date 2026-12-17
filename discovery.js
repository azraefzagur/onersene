/* Önersene frontend: discovery map, campaigns, AI recommendations, accounts and business panel. */
(() => {
    const app = document.getElementById("app");
    const ISTANBUL = [29.001, 41.045];
    const MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";
    const state = {
        config: { googleClientId: null, aiEnabled: false },
        user: null,
        categories: [],
        amenities: [],
        businesses: [],
        map: null,
        popup: null,
        markers: new Map(),
        userMarker: null,
        location: readLocation(),
        request: 0,
        authRole: "user",
        authMode: "login",
        chat: [],
        googleReady: null
    };
    const symbols = { home: "⌂", categories: "▦", search: "⌕", pin: "⌖", cafe: "☕", restaurant: "🍽", market: "▣", pharmacy: "+", star: "★" };

    // ---------- helpers ----------
    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, char =>
            ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
    }

    async function api(path, { method = "GET", body } = {}) {
        const options = { method, cache: "no-store", credentials: "same-origin", headers: {} };
        if (body !== undefined) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(body);
        }
        let response;
        try {
            response = await fetch(path, options);
        } catch (error) {
            throw Object.assign(new Error("Sunucuya ulaşılamadı. Bağlantınızı kontrol edin."), { status: 0 });
        }
        let data = null;
        try { data = await response.json(); } catch (error) { /* empty body */ }
        if (!response.ok) {
            throw Object.assign(new Error(data?.message || "İşlem başarısız oldu."), { status: response.status, field: data?.field });
        }
        return data;
    }

    function readLocation() {
        try {
            const saved = JSON.parse(sessionStorage.getItem("onersene_location") || "null");
            return saved && Number.isFinite(saved.latitude) && Number.isFinite(saved.longitude) ? saved : null;
        } catch (error) { return null; }
    }

    function saveLocation(latitude, longitude) {
        state.location = { latitude, longitude };
        try { sessionStorage.setItem("onersene_location", JSON.stringify(state.location)); } catch (error) { /* private mode */ }
    }

    function requestLocation() {
        return new Promise((resolve, reject) => {
            if (!navigator.geolocation) return reject(new Error("Tarayıcınız konum paylaşımını desteklemiyor."));
            navigator.geolocation.getCurrentPosition(
                position => {
                    saveLocation(position.coords.latitude, position.coords.longitude);
                    resolve(state.location);
                },
                () => reject(new Error("Konum izni verilmedi.")),
                { timeout: 8000, maximumAge: 300000 }
            );
        });
    }

    function formatDistance(km) {
        if (km == null) return "";
        return km < 1 ? `${Math.round(km * 100) * 10} m` : `${km.toFixed(1).replace(".", ",")} km`;
    }

    function formatDate(iso) {
        if (!iso) return "";
        const [y, m, d] = iso.split("-");
        return `${d}.${m}.${y}`;
    }

    function formatPrice(value) {
        return Number(value).toLocaleString("tr-TR", { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + " ₺";
    }

    function theme() {
        return document.documentElement.getAttribute("data-theme") || "light";
    }

    function isBusiness() {
        return state.user?.role === "business";
    }

    function toast(message, kind = "info") {
        document.querySelector(".os-toast")?.remove();
        const element = document.createElement("div");
        element.className = `os-toast os-toast-${kind}`;
        element.setAttribute("role", kind === "error" ? "alert" : "status");
        element.textContent = message;
        document.body.appendChild(element);
        setTimeout(() => element.remove(), 3500);
    }

    function showFormError(form, error) {
        const box = form.querySelector(".os-form-error");
        form.querySelectorAll("[aria-invalid]").forEach(input => input.removeAttribute("aria-invalid"));
        if (error?.field) form.querySelector(`[name="${error.field}"]`)?.setAttribute("aria-invalid", "true");
        if (box) {
            box.textContent = error ? error.message : "";
            box.hidden = !error;
        }
    }

    function formData(form) {
        const data = {};
        for (const element of form.elements) {
            if (!element.name || element.disabled) continue;
            if (element.type === "checkbox" && "list" in element.dataset) {
                (data[element.name] ||= []);
                if (element.checked) data[element.name].push(element.value);
            } else if (element.type === "checkbox") {
                data[element.name] = element.checked;
            } else {
                data[element.name] = element.value;
            }
        }
        return data;
    }

    async function withBusy(form, task) {
        const button = form.querySelector("[type=submit]");
        if (button) button.disabled = true;
        showFormError(form, null);
        try {
            await task();
        } catch (error) {
            showFormError(form, error);
            if (error.status === 401) refreshUser();
        } finally {
            if (button) button.disabled = false;
        }
    }

    // ---------- layout ----------
    function brand() {
        return `<a class="brand" href="${homePath()}" data-nav aria-label="Önersene ana sayfa">
            <span class="brand-logo-frame">
                <img class="brand-logo-light" src="/brand-logo-light.png" alt="">
                <img class="brand-logo-dark" src="/brand-logo-dark.png" alt="">
            </span>
        </a>`;
    }

    function themeButton(current = theme()) {
        return `<button class="icon-button discovery-theme-button" type="button" data-theme-toggle aria-label="${current === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}" title="${current === "dark" ? "Açık tema" : "Koyu tema"}">${current === "dark" ? "☀" : "☾"}</button>`;
    }

    function topbar() {
        const account = state.user
            ? `<a class="os-account-chip" href="${isBusiness() ? "/panel" : "/profile"}" data-nav title="${escapeHtml(state.user.email)}">
                    <span aria-hidden="true">${isBusiness() ? "▤" : "○"}</span>${escapeHtml(state.user.name)}</a>`
            : `<a class="primary-button os-login-button" href="/auth" data-nav>Giriş yap</a>`;
        return `<header class="topbar">${brand()}<div class="top-actions">${account}${themeButton()}</div></header>`;
    }

    function homePath() {
        return isBusiness() ? "/panel" : "/";
    }

    function nav(active) {
        // Business accounts get their own menu: no discovery map, campaigns feed or recommendations.
        const links = isBusiness() ? [
            ["/panel", "▤", "Özet", "summary"],
            ["/panel/campaigns", "%", "Kampanyalar", "pcampaigns"],
            ["/panel/menu", "☰", "Menü", "pmenu"],
            ["/profile", "○", "Hesap", "account"]
        ] : [
            ["/", symbols.home, "Keşfet", "home"],
            ["/campaigns", "%", "Kampanyalar", "campaigns"],
            ["/ai-chat", "✦", "Öneri al", "ai"],
            ["/profile", "○", "Profil", "profile"]
        ];
        return `<nav class="bottom-nav floating" aria-label="Ana gezinme">${links.map(([url, symbol, label, key]) =>
            `<a class="nav-item ${active === key ? "active" : ""}" href="${url}" data-nav ${active === key ? 'aria-current="page"' : ""}><span class="nav-icon" aria-hidden="true">${symbol}</span><span>${label}</span></a>`
        ).join("")}</nav>`;
    }

    function shell(content, active = "home") {
        app.innerHTML = `<div class="app-shell">${topbar()}${content}${nav(active)}</div>`;
    }

    function page(content, active, extraClass = "") {
        shell(`<main class="content-page os-page ${extraClass}"><div class="content-wrap os-wrap">${content}</div></main>`, active);
    }

    function loading(active, text = "Yükleniyor…") {
        page(`<p class="discovery-status">${escapeHtml(text)}</p>`, active);
    }

    function errorPage(active, message, retry = true) {
        page(`<div class="panel discovery-status" role="alert"><h1>${escapeHtml(message)}</h1>
            <a href="${homePath()}" data-nav class="outline-button">${isBusiness() ? "Panele dön" : "Keşfe dön"}</a>
            ${retry ? '<button type="button" class="primary-button" data-retry>Tekrar dene</button>' : ""}</div>`, active);
    }

    function clearMap() {
        state.popup?.remove();
        state.popup = null;
        if (state.map) {
            state.map.remove();
            state.map = null;
        }
        state.markers.clear();
        state.userMarker = null;
    }

    async function loadReferenceData() {
        if (state.categories.length && state.amenities.length) return;
        const [categories, amenities] = await Promise.all([api("/api/categories"), api("/api/amenities")]);
        state.categories = categories;
        state.amenities = amenities;
    }

    function categoryIcon(categoryId) {
        const category = state.categories.find(item => item.id === categoryId);
        return ({ restaurant: symbols.restaurant, coffee: symbols.cafe, cart: symbols.market, medical: symbols.pharmacy })[category?.mapIcon] || symbols.pin;
    }

    // Upright line icons for map markers (emoji render inconsistently inside small pins).
    const PIN_ICONS = {
        coffee: '<path d="M4 9h12v4a6 6 0 0 1-6 6h0a6 6 0 0 1-6-6z"/><path d="M16 10h1.5a2.5 2.5 0 0 1 0 5H15"/><path d="M8 3.5v2.5M12 3.5v2.5"/>',
        restaurant: '<path d="M7 3v7a2 2 0 0 0 2 2v9M11 3v7a2 2 0 0 1-2 2M9 3v6"/><path d="M17 21V3c-2 1.5-3 4-3 7v3h3"/>',
        cart: '<path d="M3 4h2.2l2.3 10.5h10l2-7.5H6.2"/><circle cx="9" cy="19" r="1.4"/><circle cx="16.5" cy="19" r="1.4"/>',
        medical: '<path d="M12 5v14M5 12h14" stroke-width="3.2"/>'
    };

    function pinIcon(categoryId) {
        const category = state.categories.find(item => item.id === categoryId);
        const paths = PIN_ICONS[category?.mapIcon] || '<circle cx="12" cy="11" r="3.5"/>';
        return `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
    }

    function chips(labels, extra = "") {
        return labels?.length ? `<ul class="os-chips ${extra}">${labels.map(label => `<li>${escapeHtml(label)}</li>`).join("")}</ul>` : "";
    }

    // ---------- discovery ----------
    function queryState() {
        const params = new URLSearchParams(location.search);
        return {
            categoryId: params.get("categoryId") || params.get("id") || "",
            q: params.get("q") || "",
            withCampaign: params.get("withCampaign") === "1",
            focus: Number(params.get("focus")) || null
        };
    }

    function discoveryUrl(filters) {
        const params = new URLSearchParams();
        if (filters.categoryId) params.set("categoryId", filters.categoryId);
        if (filters.q?.trim()) params.set("q", filters.q.trim());
        if (filters.withCampaign) params.set("withCampaign", "1");
        return (location.pathname === "/categories" ? "/categories" : "/") + (params.size ? "?" + params : "");
    }

    function categoryControls(current, isCategoryPage) {
        return `<div class="discovery-categories ${isCategoryPage ? "discovery-categories-grid" : ""}" aria-label="Kategoriler">
            <button type="button" class="discovery-category ${!current ? "active" : ""}" data-category="">Tümü</button>
            ${state.categories.map(category => `<button type="button" class="discovery-category ${String(category.id) === current ? "active" : ""}" data-category="${category.id}">
                <span aria-hidden="true">${categoryIcon(category.id)}</span>${escapeHtml(category.name)}
            </button>`).join("")}
        </div>`;
    }

    function businessCard(business) {
        return `<article class="discovery-card" data-business-id="${business.id}">
            <button type="button" class="discovery-card-select" data-select-id="${business.id}" aria-label="${escapeHtml(business.name)} işletmesini haritada göster">
                <span class="discovery-card-icon" aria-hidden="true">${categoryIcon(business.categoryId)}</span>
                <span class="discovery-card-main">
                    <strong>${escapeHtml(business.name)}</strong>
                    <span>${escapeHtml(business.categoryName)} · ${escapeHtml(business.address)}</span>
                </span>
                ${business.rating ? `<span class="discovery-rating" aria-label="Puan ${escapeHtml(business.rating)}">${symbols.star} ${escapeHtml(business.rating)}</span>` : ""}
            </button>
            ${business.activeCampaignCount ? `<span class="os-campaign-chip">% ${business.activeCampaignCount} aktif kampanya</span>` : ""}
            <p>${escapeHtml(business.description)}</p>
            <a class="discovery-detail-link" href="/business-detail?id=${business.id}" data-nav data-detail>İşletme detayını gör →</a>
        </article>`;
    }

    function discoveryLayout(isCategoryPage, filters) {
        return `<main class="home-layout discovery-layout">
            <section class="left-panel discovery-panel" aria-label="Mekân listesi">
                <div class="discovery-panel-head">
                    <span class="discovery-eyebrow">İstanbul</span>
                    <h1>${isCategoryPage ? "Kategorileri keşfet" : "Mekânları keşfet"}</h1>
                    <p>Yakınındaki işletmeleri ve kampanyalarını haritada gör. Ne arayacağını bilmiyorsan <a href="/ai-chat" data-nav>öneri iste</a>.</p>
                    <form id="discovery-search" role="search">
                        <label for="discovery-query">Mekân ara</label>
                        <div class="discovery-search-row">
                            <input id="discovery-query" name="q" type="search" value="${escapeHtml(filters.q)}" placeholder="İsim, kategori veya semt" autocomplete="off">
                            <button class="primary-button" type="submit" aria-label="Ara">${symbols.search}</button>
                        </div>
                    </form>
                    ${categoryControls(filters.categoryId, isCategoryPage)}
                    <label class="os-toggle"><input type="checkbox" data-campaign-filter ${filters.withCampaign ? "checked" : ""}> Yalnızca kampanyası olanlar</label>
                    <button type="button" class="discovery-clear" data-clear-filters ${filters.categoryId || filters.q || filters.withCampaign ? "" : "hidden"}>Filtreleri temizle</button>
                </div>
                <div class="discovery-results" id="discovery-results" aria-live="polite">
                    <p class="discovery-status">İşletmeler yükleniyor…</p>
                </div>
            </section>
            <section class="map-section discovery-map-section" aria-label="İşletme haritası">
                <div class="map-frame discovery-map-frame">
                    <div id="discovery-map"></div>
                    <p class="discovery-map-message" id="discovery-map-message" hidden></p>
                    <p class="os-map-legend"><span class="os-legend-dot"></span>Kampanyası var</p>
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
        } else if (!items.length) {
            container.innerHTML = `<div class="discovery-status"><strong>Sonuç bulunamadı.</strong><p>Başka bir kelime veya kategori deneyin.</p><button type="button" class="outline-button" data-clear-filters>Filtreleri temizle</button></div>`;
        } else {
            container.innerHTML = `<p class="discovery-result-count">${items.length} işletme</p>${items.map(businessCard).join("")}`;
        }
    }

    function mapMessage(message) {
        const element = document.getElementById("discovery-map-message");
        if (!element) return;
        element.textContent = message;
        element.hidden = !message;
    }

    function createMap(container, center = ISTANBUL, zoom = 12.5) {
        const map = new maplibregl.Map({ container, style: MAP_STYLE, center, zoom });
        map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
        return map;
    }

    function showUserMarker() {
        if (!state.map || !state.location) return;
        state.userMarker?.remove();
        const dot = document.createElement("div");
        dot.className = "os-user-dot";
        dot.title = "Konumunuz";
        state.userMarker = new maplibregl.Marker({ element: dot }).setLngLat([state.location.longitude, state.location.latitude]).addTo(state.map);
    }

    function initMap(items) {
        clearMap();
        if (!window.maplibregl) {
            mapMessage("Harita yüklenemedi. İşletmeleri soldaki listeden inceleyebilirsiniz.");
            return;
        }
        try {
            state.map = createMap("discovery-map");
            state.map.on("error", () => {
                if (state.map && !state.map.isStyleLoaded()) mapMessage("Harita döşemeleri yüklenemedi. İşletme listesi kullanılabilir.");
            });
            state.map.on("load", () => mapMessage(""));
            for (const business of items) {
                const wrapper = document.createElement("div");
                wrapper.className = "os-marker";
                const pin = document.createElement("button");
                pin.type = "button";
                pin.className = "discovery-pin" + (business.activeCampaignCount ? " has-campaign" : "");
                pin.title = business.name + (business.activeCampaignCount ? " · kampanya var" : "");
                pin.setAttribute("aria-label", business.name + " işletmesini seç" + (business.activeCampaignCount ? ", kampanyası var" : ""));
                pin.innerHTML = pinIcon(business.categoryId);
                pin.addEventListener("click", () => selectBusiness(business.id));
                wrapper.appendChild(pin);
                const marker = new maplibregl.Marker({ element: wrapper, anchor: "bottom" })
                    .setLngLat([business.longitude, business.latitude]).addTo(state.map);
                state.markers.set(business.id, { marker, pin });
            }
            showUserMarker();
        } catch (error) {
            clearMap();
            mapMessage("Harita açılamadı. İşletmeleri soldaki listeden inceleyebilirsiniz.");
        }
    }

    function selectBusiness(id) {
        const business = state.businesses.find(item => item.id === id);
        if (!business) return;
        document.querySelectorAll(".discovery-card").forEach(card => card.classList.toggle("selected", Number(card.dataset.businessId) === id));
        for (const [markerId, entry] of state.markers) entry.pin.classList.toggle("selected", markerId === id);
        document.querySelector(`.discovery-card[data-business-id="${id}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        if (state.map) {
            state.map.flyTo({ center: [business.longitude, business.latitude], zoom: 14.5, essential: true });
            state.popup?.remove();
            const content = document.createElement("div");
            content.className = "os-popup";
            const title = document.createElement("strong");
            title.textContent = business.name;
            content.appendChild(title);
            if (business.activeCampaignCount) {
                const note = document.createElement("span");
                note.textContent = "Kampanya var";
                content.appendChild(note);
            }
            state.popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 30 })
                .setLngLat([business.longitude, business.latitude]).setDOMContent(content).addTo(state.map);
        }
    }

    async function renderDiscovery(isCategoryPage) {
        const request = ++state.request;
        const filters = queryState();
        clearMap();
        shell(discoveryLayout(isCategoryPage, filters), "home");
        try {
            const params = new URLSearchParams();
            if (filters.categoryId) params.set("categoryId", filters.categoryId);
            if (filters.q) params.set("q", filters.q);
            if (filters.withCampaign) params.set("withCampaign", "1");
            const [, businesses] = await Promise.all([loadReferenceData(), api("/api/businesses" + (params.size ? "?" + params : ""))]);
            if (request !== state.request) return;
            state.businesses = businesses;
            document.querySelector(".discovery-categories")?.replaceWith(
                document.createRange().createContextualFragment(categoryControls(filters.categoryId, isCategoryPage)));
            setResults(businesses);
            initMap(businesses);
            if (filters.focus) state.map ? state.map.once("load", () => selectBusiness(filters.focus)) : selectBusiness(filters.focus);
        } catch (error) {
            if (request !== state.request) return;
            state.businesses = [];
            setResults([], error);
            mapMessage("İşletmeler yüklenemedi. Listeyi tekrar deneyin.");
        }
    }

    // ---------- business detail ----------
    function menuHtml(menu) {
        if (!menu.length) return "";
        const sections = {};
        for (const item of menu) (sections[item.section] ||= []).push(item);
        return `<section class="panel os-section"><h2>Menü</h2>${Object.entries(sections).map(([section, items]) => `
            <h3 class="os-menu-section">${escapeHtml(section)}</h3>
            <ul class="os-menu-list">${items.map(item => `<li><span><strong>${escapeHtml(item.name)}</strong>${item.description ? `<small>${escapeHtml(item.description)}</small>` : ""}</span><span class="os-price">${formatPrice(item.price)}</span></li>`).join("")}</ul>`).join("")}
        </section>`;
    }

    function campaignCard(campaign, business) {
        return `<article class="os-campaign-card">
            ${campaign.discountText ? `<span class="os-discount">${escapeHtml(campaign.discountText)}</span>` : ""}
            <div>
                <h3>${escapeHtml(campaign.title)}</h3>
                ${business ? `<a href="/business-detail?id=${business.id}" data-nav data-detail class="os-campaign-business">${escapeHtml(business.name)} · ${escapeHtml(business.categoryName)}</a>` : ""}
                ${campaign.description ? `<p>${escapeHtml(campaign.description)}</p>` : ""}
                <small>${campaign.endsOn ? `${formatDate(campaign.endsOn)} tarihine kadar` : "Süresiz"}</small>
            </div>
        </article>`;
    }

    async function renderDetail() {
        const request = ++state.request;
        clearMap();
        const returnTo = history.state?.returnTo || "/";
        const idText = new URLSearchParams(location.search).get("id");
        const id = Number(idText);
        loading("home", "İşletme yükleniyor…");
        if (!idText || !Number.isSafeInteger(id) || id <= 0) return errorPage("home", "Geçerli bir işletme seçilmedi.", false);
        try {
            const [, business] = await Promise.all([loadReferenceData(), api("/api/businesses/" + id)]);
            if (request !== state.request) return;
            page(`<a href="${escapeHtml(returnTo)}" data-back class="outline-button">← Geri</a>
                <article class="panel discovery-detail-card">
                    <div class="discovery-detail-symbol" aria-hidden="true">${categoryIcon(business.categoryId)}</div>
                    <div>
                        <span class="discovery-eyebrow">${escapeHtml(business.categoryName)}</span>
                        <h1>${escapeHtml(business.name)}</h1>
                        ${business.rating ? `<p class="discovery-detail-meta">${symbols.star} ${escapeHtml(business.rating)}</p>` : ""}
                        ${business.description ? `<p>${escapeHtml(business.description)}</p>` : ""}
                        <p><strong>Adres:</strong> ${escapeHtml(business.address)}</p>
                        ${business.openingHours ? `<p><strong>Çalışma saatleri:</strong> ${escapeHtml(business.openingHours)}</p>` : ""}
                        ${business.phone ? `<p><strong>Telefon:</strong> <a href="tel:${escapeHtml(business.phone.replace(/\s/g, ""))}">${escapeHtml(business.phone)}</a></p>` : ""}
                        ${chips(business.amenityLabels)}
                        ${isBusiness() ? "" : `<a class="primary-button" href="/?focus=${business.id}" data-nav>Haritada göster</a>`}
                    </div>
                </article>
                ${business.campaigns.length ? `<section class="panel os-section"><h2>Kampanyalar</h2><div class="os-campaign-grid">${business.campaigns.map(c => campaignCard(c)).join("")}</div></section>` : ""}
                ${menuHtml(business.menu)}`, "home", "discovery-detail-page");
        } catch (error) {
            if (request !== state.request) return;
            errorPage("home", error.status === 404 ? "Bu işletme bulunamadı." : "İşletme yüklenemedi.", error.status !== 404);
        }
    }

    // ---------- campaigns ----------
    async function renderCampaigns() {
        const request = ++state.request;
        clearMap();
        loading("campaigns", "Kampanyalar yükleniyor…");
        try {
            const campaigns = await api("/api/campaigns");
            if (request !== state.request) return;
            page(`<header class="os-page-head"><span class="discovery-eyebrow">Şu an geçerli</span><h1>Kampanyalar</h1>
                <p>İşletmelerin yayındaki kampanyaları. Haritada <span class="os-legend-dot os-inline-dot"></span> turuncu işaretle de görünür.</p>
                <a class="outline-button" href="/?withCampaign=1" data-nav>Kampanyalı işletmeleri haritada gör</a></header>
                ${campaigns.length ? `<div class="os-campaign-grid">${campaigns.map(c => campaignCard(c, c.business)).join("")}</div>`
                    : `<p class="discovery-status">Şu anda aktif kampanya yok.</p>`}`, "campaigns");
        } catch (error) {
            if (request === state.request) errorPage("campaigns", "Kampanyalar yüklenemedi.");
        }
    }

    // ---------- AI chat ----------
    const SUGGESTIONS = [
        "Yakınımda kampanyalı bir market",
        "Laptopla çalışabileceğim sessiz bir kafe",
        "Deniz manzaralı, açık alanı olan restoran",
        "Gece açık eczane"
    ];

    function recommendationCard(item, index) {
        const business = item.business;
        return `<article class="os-rec-card">
            <span class="os-rec-rank" aria-hidden="true">${index + 1}</span>
            <div>
                <h3>${escapeHtml(business.name)}</h3>
                <p class="os-rec-meta">${escapeHtml(business.categoryName)} · ${formatDistance(item.distanceKm)}${business.rating ? ` · ${symbols.star} ${escapeHtml(business.rating)}` : ""}</p>
                ${item.campaigns.map(c => `<span class="os-campaign-chip">% ${escapeHtml(c.title)}</span>`).join("")}
                <p>${escapeHtml(item.reason)}</p>
                ${chips(item.matchedAmenities, "os-chips-small")}
                <div class="os-rec-actions">
                    <a href="/business-detail?id=${business.id}" data-nav data-detail class="outline-button">Detay</a>
                    <a href="/?focus=${business.id}" data-nav class="outline-button">Haritada gör</a>
                </div>
            </div>
        </article>`;
    }

    function chatEntry(entry) {
        if (entry.role === "user") return `<div class="os-msg os-msg-user"><p>${escapeHtml(entry.text)}</p></div>`;
        if (entry.role === "pending") return `<div class="os-msg os-msg-bot"><p class="os-typing">Yakındaki işletmelere bakıyorum…</p></div>`;
        if (entry.role === "error") return `<div class="os-msg os-msg-bot os-msg-error" role="alert"><p>${escapeHtml(entry.text)}</p></div>`;
        const result = entry.result;
        return `<div class="os-msg os-msg-bot">
            <p>${escapeHtml(result.intro)}</p>
            ${result.recommendations.length ? `<div class="os-rec-list">${result.recommendations.map(recommendationCard).join("")}</div>` : ""}
            <small class="os-source">${result.source === "ai" ? "Claude ile seçildi" : "Yakınlık, kampanya ve fiziki şartlara göre sıralandı"}${result.locationUsed ? "" : " · Konum paylaşılmadı, İstanbul merkezi kullanıldı"}</small>
        </div>`;
    }

    function renderChatLog() {
        const log = document.getElementById("os-chat-log");
        if (!log) return;
        log.innerHTML = state.chat.length ? state.chat.map(chatEntry).join("") : `<div class="os-chat-empty">
            <p>Ne arıyorsun? Kategori ve ihtiyacını yaz; yakınlığa, kampanyalara ve fiziki şartlara bakıp 3 öneri vereyim.</p>
            <div class="os-suggestions">${SUGGESTIONS.map(text => `<button type="button" class="outline-button" data-suggest="${escapeHtml(text)}">${escapeHtml(text)}</button>`).join("")}</div>
        </div>`;
        log.scrollTop = log.scrollHeight;
    }

    function locationStatus() {
        return state.location
            ? `<span>⌖ Konumun kullanılıyor</span>`
            : `<span>Konum paylaşılmadı; İstanbul merkezi kullanılır.</span> <button type="button" class="outline-button os-small" data-share-location>Konumumu paylaş</button>`;
    }

    function renderChat() {
        ++state.request;
        clearMap();
        page(`<section class="panel os-chat">
                <header class="os-chat-head">
                    <div><span class="discovery-eyebrow">Öneri asistanı</span><h1>Sana ne önereyim?</h1></div>
                    <p class="os-location-status" id="os-location-status">${locationStatus()}</p>
                </header>
                <div class="os-chat-log" id="os-chat-log" aria-live="polite"></div>
                <form class="os-chat-form" data-form="chat">
                    <label class="os-visually-hidden" for="os-chat-input">Mesajın</label>
                    <input id="os-chat-input" name="message" maxlength="500" autocomplete="off" placeholder="Örn. Yakında kampanyalı bir kafe" required>
                    <button class="primary-button" type="submit">Gönder</button>
                </form>
            </section>`, "ai", "os-chat-page");
        renderChatLog();
    }

    async function sendChat(message) {
        message = message.trim();
        if (!message || state.chat.some(entry => entry.role === "pending")) return;
        state.chat.push({ role: "user", text: message }, { role: "pending" });
        renderChatLog();
        let entry;
        try {
            const body = { message, ...(state.location || {}) };
            entry = { role: "bot", result: await api("/api/ai/recommend", { method: "POST", body }) };
        } catch (error) {
            entry = { role: "error", text: error.message };
        }
        state.chat = state.chat.filter(item => item.role !== "pending");
        state.chat.push(entry);
        renderChatLog();
    }

    // ---------- auth ----------
    function authNext() {
        const next = new URLSearchParams(location.search).get("next");
        return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
    }

    function afterLogin(user) {
        state.user = user;
        navigate(authNext() || (user.role === "business" ? "/panel" : "/"), false, true);
    }

    function renderAuth() {
        ++state.request;
        clearMap();
        if (state.user) return afterLogin(state.user);
        const register = state.authMode === "register";
        const business = state.authRole === "business";
        page(`<section class="panel os-auth-card">
                <div class="os-segmented" role="tablist" aria-label="Hesap türü">
                    <button type="button" role="tab" aria-selected="${!business}" data-auth-role="user">Kullanıcı</button>
                    <button type="button" role="tab" aria-selected="${business}" data-auth-role="business">İşletme</button>
                </div>
                <h1>${business ? (register ? "İşletme hesabı oluştur" : "İşletme girişi") : (register ? "Hesap oluştur" : "Giriş yap")}</h1>
                <p class="os-muted">${business ? "İşletmeni haritaya ekle; kampanya ve menünü yönet." : "Kampanyaları takip et, sana uygun mekân önerileri al."}</p>
                <div id="os-google-button" class="os-google"></div>
                ${state.config.googleClientId ? `<p class="os-divider"><span>veya e-posta ile</span></p>` : ""}
                <form data-form="${register ? "register" : "login"}" class="os-form" novalidate>
                    ${register ? `<label>Ad soyad${business ? " / yetkili" : ""}<input name="name" autocomplete="name" required maxlength="80"></label>` : ""}
                    <label>E-posta<input name="email" type="email" autocomplete="email" required></label>
                    <label>Şifre<input name="password" type="password" autocomplete="${register ? "new-password" : "current-password"}" required minlength="${register ? 8 : 1}"></label>
                    ${register ? `<small class="os-muted">En az 8 karakter.</small>` : ""}
                    <p class="os-form-error" role="alert" hidden></p>
                    <button class="primary-button" type="submit">${register ? "Hesap oluştur" : "Giriş yap"}</button>
                </form>
                <p class="os-switch">${register ? "Hesabın var mı?" : "Hesabın yok mu?"} <button type="button" class="os-link" data-auth-mode="${register ? "login" : "register"}">${register ? "Giriş yap" : "Kayıt ol"}</button></p>
            </section>`, "profile", "os-auth-page");
        mountGoogleButton();
    }

    function loadGoogle() {
        if (!state.config.googleClientId) return Promise.reject(new Error("Google kapalı"));
        if (!state.googleReady) {
            state.googleReady = new Promise((resolve, reject) => {
                const script = document.createElement("script");
                script.src = "https://accounts.google.com/gsi/client";
                script.async = true;
                script.onload = () => {
                    google.accounts.id.initialize({ client_id: state.config.googleClientId, callback: onGoogleCredential, ux_mode: "popup" });
                    resolve();
                };
                script.onerror = () => { state.googleReady = null; reject(new Error("Google yüklenemedi")); };
                document.head.appendChild(script);
            });
        }
        return state.googleReady;
    }

    async function mountGoogleButton() {
        const container = document.getElementById("os-google-button");
        if (!container || !state.config.googleClientId) return;
        try {
            await loadGoogle();
            if (!document.body.contains(container)) return;
            google.accounts.id.renderButton(container, {
                theme: theme() === "dark" ? "filled_black" : "outline", size: "large", shape: "pill",
                text: "continue_with", locale: "tr", width: Math.min(container.clientWidth || 320, 400)
            });
        } catch (error) {
            container.innerHTML = `<p class="os-muted">Google ile giriş şu an yüklenemedi. E-posta ile devam edebilirsiniz.</p>`;
        }
    }

    async function onGoogleCredential(response) {
        try {
            const data = await api("/api/auth/google", { method: "POST", body: { credential: response.credential, role: state.authRole } });
            toast("Giriş yapıldı.", "success");
            afterLogin(data.user);
        } catch (error) {
            toast(error.message, "error");
        }
    }

    async function refreshUser() {
        try {
            state.user = (await api("/api/auth/me")).user;
        } catch (error) {
            state.user = null;
        }
    }

    async function logout() {
        try { await api("/api/auth/logout", { method: "POST", body: {} }); } catch (error) { /* already signed out */ }
        state.user = null;
        if (window.google?.accounts?.id) google.accounts.id.disableAutoSelect();
        toast("Çıkış yapıldı.");
        navigate("/", false, true);
    }

    function requireLogin(role) {
        if (!state.user) {
            navigate("/auth?next=" + encodeURIComponent(location.pathname + location.search), false, true);
            return false;
        }
        if (role && state.user.role !== role) {
            page(`<div class="panel discovery-status"><h1>Bu sayfa işletme hesapları içindir</h1>
                <p>İşletmeni eklemek için çıkış yapıp işletme hesabıyla giriş yapabilir ya da yeni bir işletme hesabı açabilirsin.</p>
                <a class="primary-button" href="/" data-nav>Keşfe dön</a></div>`, "profile");
            return false;
        }
        return true;
    }

    // ---------- profile ----------
    function renderProfile() {
        ++state.request;
        clearMap();
        if (!requireLogin()) return;
        const user = state.user;
        page(`<header class="os-page-head"><span class="discovery-eyebrow">${user.role === "business" ? "İşletme hesabı" : "Kullanıcı hesabı"}</span><h1>Profil</h1></header>
            <section class="panel os-section">
                <h2>Hesap bilgileri</h2>
                <form data-form="profile" class="os-form">
                    <label>Ad soyad<input name="name" value="${escapeHtml(user.name)}" required maxlength="80"></label>
                    <label>E-posta<input value="${escapeHtml(user.email)}" disabled></label>
                    <p class="os-muted">Giriş yöntemleri: ${[user.hasPassword && "E-posta ve şifre", user.hasGoogle && "Google"].filter(Boolean).join(", ")}</p>
                    <p class="os-form-error" role="alert" hidden></p>
                    <button class="primary-button" type="submit">Kaydet</button>
                </form>
            </section>
            <section class="panel os-section">
                <h2>${user.hasPassword ? "Şifre değiştir" : "Şifre belirle"}</h2>
                <form data-form="password" class="os-form">
                    ${user.hasPassword ? `<label>Mevcut şifre<input name="currentPassword" type="password" autocomplete="current-password" required></label>` : `<p class="os-muted">Google ile giriş yapıyorsun. İstersen e-posta ile de girebilmek için bir şifre belirle.</p>`}
                    <label>Yeni şifre<input name="newPassword" type="password" autocomplete="new-password" minlength="8" required></label>
                    <p class="os-form-error" role="alert" hidden></p>
                    <button class="primary-button" type="submit">${user.hasPassword ? "Şifreyi değiştir" : "Şifre belirle"}</button>
                </form>
            </section>
            <div class="os-row">
                ${user.role === "business" ? `<a class="outline-button" href="/panel" data-nav>İşletme paneline git</a>` : ""}
                <button type="button" class="outline-button os-danger" data-logout>Çıkış yap</button>
            </div>`, user.role === "business" ? "account" : "profile");
    }

    // ---------- business panel ----------
    async function loadMyBusiness() {
        const [, data] = await Promise.all([loadReferenceData(), api("/api/my/business")]);
        return data.business;
    }

    function businessForm(business) {
        const b = business || { name: "", categoryId: "", description: "", address: "", phone: "", openingHours: "", amenities: [], latitude: "", longitude: "" };
        return `<form data-form="business" class="os-form os-business-form" data-mode="${business ? "update" : "create"}">
            <div class="os-grid-2">
                <label>İşletme adı<input name="name" value="${escapeHtml(b.name)}" required maxlength="80"></label>
                <label>Kategori<select name="categoryId" required>
                    <option value="">Seçin</option>
                    ${state.categories.map(c => `<option value="${c.id}" ${c.id === b.categoryId ? "selected" : ""}>${escapeHtml(c.name)}</option>`).join("")}
                </select></label>
            </div>
            <label>Açıklama<textarea name="description" maxlength="500" rows="3">${escapeHtml(b.description)}</textarea></label>
            <label>Adres<input name="address" value="${escapeHtml(b.address)}" required maxlength="200" placeholder="Mahalle, ilçe, İstanbul"></label>
            <div class="os-grid-2">
                <label>Telefon<input name="phone" value="${escapeHtml(b.phone)}" maxlength="30" inputmode="tel"></label>
                <label>Çalışma saatleri<input name="openingHours" value="${escapeHtml(b.openingHours)}" maxlength="100" placeholder="Örn. 08.00–22.00"></label>
            </div>
            <fieldset class="os-fieldset">
                <legend>Fiziki şartlar</legend>
                <p class="os-muted">Öneri asistanı kullanıcı isteklerini bu özelliklerle eşleştirir.</p>
                <div class="os-checks">${state.amenities.map(a => `<label class="os-check"><input type="checkbox" name="amenities" data-list value="${a.key}" ${b.amenities.includes(a.key) ? "checked" : ""}> ${escapeHtml(a.label)}</label>`).join("")}</div>
            </fieldset>
            <fieldset class="os-fieldset">
                <legend>Haritadaki konum</legend>
                <p class="os-muted">Haritaya tıklayarak işaretçiyi işletmenin yerine koy.</p>
                <div class="os-picker-map" id="os-picker-map"></div>
                <div class="os-grid-2 os-coords">
                    <label>Enlem<input name="latitude" value="${escapeHtml(b.latitude)}" inputmode="decimal" required></label>
                    <label>Boylam<input name="longitude" value="${escapeHtml(b.longitude)}" inputmode="decimal" required></label>
                </div>
                <button type="button" class="outline-button os-small" data-picker-locate>Konumumu kullan</button>
            </fieldset>
            <p class="os-form-error" role="alert" hidden></p>
            <button class="primary-button" type="submit">${business ? "Değişiklikleri kaydet" : "İşletmeyi oluştur"}</button>
        </form>`;
    }

    function initPicker(form) {
        clearMap();
        if (!window.maplibregl) return;
        const lat = form.elements.latitude, lng = form.elements.longitude;
        const start = Number(lat.value) && Number(lng.value) ? [Number(lng.value), Number(lat.value)] : ISTANBUL;
        try {
            state.map = createMap("os-picker-map", start, Number(lat.value) ? 15 : 11.5);
        } catch (error) {
            return;
        }
        let marker = null;
        const place = (lngLat, fly) => {
            lat.value = lngLat[1].toFixed(6);
            lng.value = lngLat[0].toFixed(6);
            if (!marker) {
                const pin = document.createElement("div");
                pin.className = "discovery-pin selected";
                marker = new maplibregl.Marker({ element: pin, anchor: "bottom", draggable: true }).setLngLat(lngLat).addTo(state.map);
                marker.on("dragend", () => { const p = marker.getLngLat(); place([p.lng, p.lat]); });
            } else {
                marker.setLngLat(lngLat);
            }
            if (fly) state.map.flyTo({ center: lngLat, zoom: 15 });
        };
        if (start !== ISTANBUL) place(start);
        state.map.on("click", event => place([event.lngLat.lng, event.lngLat.lat]));
        form.addEventListener("change", event => {
            if ((event.target === lat || event.target === lng) && Number(lat.value) && Number(lng.value)) place([Number(lng.value), Number(lat.value)], true);
        });
        form.querySelector("[data-picker-locate]").addEventListener("click", async () => {
            try {
                const here = await requestLocation();
                place([here.longitude, here.latitude], true);
            } catch (error) {
                toast(error.message, "error");
            }
        });
    }

    function deltaText(stat) {
        const diff = stat.last7 - stat.previous7;
        if (!stat.last7 && !stat.previous7) return "Henüz veri yok";
        if (diff === 0) return "Önceki 7 günle aynı";
        return `${diff > 0 ? "↑" : "↓"} ${Math.abs(diff)} · önceki 7 güne göre`;
    }

    function statTile(label, value, note, help) {
        return `<div class="os-stat" title="${escapeHtml(help || "")}">
            <span class="os-stat-label">${escapeHtml(label)}</span>
            <strong class="os-stat-value">${escapeHtml(value)}</strong>
            <span class="os-stat-note">${escapeHtml(note)}</span>
        </div>`;
    }

    function liveCampaignRow(c) {
        const soon = c.daysLeft !== null && c.daysLeft <= 7;
        const left = c.daysLeft === null ? "Süresiz" : c.daysLeft === 0 ? "Bugün bitiyor" : `${c.daysLeft} gün kaldı`;
        return `<li>
            <div><strong>${escapeHtml(c.title)}</strong> ${c.discountText ? `<span class="os-discount os-small">${escapeHtml(c.discountText)}</span>` : ""}
                <small>${c.endsOn ? formatDate(c.endsOn) + " tarihine kadar" : "Bitiş tarihi yok"}</small></div>
            <span class="os-status ${soon ? "os-status-planned" : "os-status-live"}">${soon ? "⏳ " : ""}${left}</span>
        </li>`;
    }

    function dashboardHtml(d) {
        const b = d.business;
        const done = d.checklist.filter(item => item.done).length;
        const percent = Math.round(done / d.checklist.length * 100);
        const missing = d.checklist.filter(item => !item.done);
        return `<header class="os-page-head os-dash-head">
                <div><span class="discovery-eyebrow">${escapeHtml(b.categoryName)} · İşletme paneli</span>
                    <h1>${escapeHtml(b.name)}</h1>
                    <p class="os-muted">${escapeHtml(b.address)}</p></div>
                <div class="os-row">
                    <a class="outline-button" href="/business-detail?id=${b.id}" data-nav data-detail>Ziyaretçi görünümü</a>
                    <a class="outline-button" href="/panel/edit" data-nav>Bilgileri düzenle</a>
                </div>
            </header>
            <section class="os-stats" aria-label="Son 7 gün">
                ${statTile("Profil görüntülenme", d.views.last7, deltaText(d.views), "Son 7 günde işletme detay sayfanı açan ziyaretçi sayısı (kendi görüntülemelerin sayılmaz)")}
                ${statTile("Öneri asistanında", d.recommended.last7, deltaText(d.recommended), "Son 7 günde öneri asistanının seni kaç kez önerdiği")}
                ${statTile("Yayındaki kampanya", d.liveCampaigns.length, d.plannedCampaigns.length ? `${d.plannedCampaigns.length} planlı` : `${d.campaignCount} toplam`)}
                ${statTile("Menüdeki ürün", d.menuCount, d.menuCount ? "Detay sayfanda görünüyor" : "Menü boş")}
            </section>
            <p class="os-muted os-stats-caption">Görüntülenme ve öneri sayıları son 7 günü kapsar.</p>
            <div class="os-dash-grid">
                <section class="panel os-section">
                    <div class="os-section-head"><h2>Yayındaki kampanyalar</h2><a href="/panel/campaigns" data-nav class="os-link">Tümü</a></div>
                    ${d.liveCampaigns.length ? `<ul class="os-manage-list os-compact-list">${d.liveCampaigns.map(liveCampaignRow).join("")}</ul>`
                        : `<p class="os-muted">Yayında kampanyan yok. Kampanyalı işletmeler kullanıcıların haritasında turuncu görünür ve öneri asistanında öne çıkar.</p>
                           <a class="primary-button os-cta" href="/panel/campaigns" data-nav>Kampanya oluştur</a>`}
                </section>
                <section class="panel os-section">
                    <div class="os-section-head"><h2>Profil doluluğu</h2><span class="os-meter-figure">%${percent}</span></div>
                    <div class="os-meter" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-label="Profil doluluğu"><span style="width:${percent}%"></span></div>
                    ${missing.length ? `<p class="os-muted">Eksiksiz profiller öneri asistanında daha iyi eşleşir.</p>
                        <ul class="os-todo">${missing.map(item => `<li><a href="${item.href}" data-nav>${escapeHtml(item.label)} →</a></li>`).join("")}</ul>`
                        : `<p class="os-muted">Profilin eksiksiz. ✓</p>`}
                </section>
            </div>
            <section class="panel os-section">
                <h2>Hızlı işlemler</h2>
                <div class="os-quick">
                    <a href="/panel/campaigns" data-nav><span aria-hidden="true">%</span>Yeni kampanya</a>
                    <a href="/panel/menu" data-nav><span aria-hidden="true">☰</span>Menüye ürün ekle</a>
                    <a href="/panel/edit" data-nav><span aria-hidden="true">✎</span>Bilgileri düzenle</a>
                </div>
            </section>`;
    }

    async function renderPanel() {
        const request = ++state.request;
        clearMap();
        if (!requireLogin("business")) return;
        loading("summary");
        try {
            const [, data] = await Promise.all([loadReferenceData(), api("/api/my/dashboard")]);
            if (request !== state.request) return;
            if (!data.business) {
                page(`<header class="os-page-head"><span class="discovery-eyebrow">İşletme paneli</span><h1>İşletmeni ekle</h1>
                        <p class="os-muted">Bilgilerini kaydettiğinde işletmen kullanıcıların haritasında görünür; ardından kampanya ve menü ekleyebilirsin.</p></header>
                    <section class="panel os-section">${businessForm(null)}</section>`, "summary");
                return initPicker(document.querySelector("[data-form=business]"));
            }
            page(dashboardHtml(data), "summary", "os-dashboard");
        } catch (error) {
            if (request === state.request) errorPage("summary", error.message);
        }
    }

    async function renderPanelEdit() {
        const request = ++state.request;
        clearMap();
        if (!requireLogin("business")) return;
        loading("summary");
        try {
            const business = await loadMyBusiness();
            if (request !== state.request) return;
            if (!business) return navigate("/panel", false, true);
            page(`<a href="/panel" data-nav class="outline-button">← Özete dön</a>
                <header class="os-page-head"><span class="discovery-eyebrow">İşletme paneli</span><h1>Bilgileri düzenle</h1></header>
                <section class="panel os-section">${businessForm(business)}</section>`, "summary");
            initPicker(document.querySelector("[data-form=business]"));
        } catch (error) {
            if (request === state.request) errorPage("summary", error.message);
        }
    }

    function noBusinessYet() {
        page(`<div class="panel discovery-status"><h1>Önce işletme bilgilerini kaydet</h1><p>Kampanya ve menü eklemek için işletmenin oluşturulmuş olması gerekiyor.</p>
            <a class="primary-button" href="/panel" data-nav>İşletme bilgilerine git</a></div>`, "summary");
    }

    function campaignForm(campaign) {
        const c = campaign || { title: "", discountText: "", description: "", startsOn: new Date().toISOString().slice(0, 10), endsOn: "", isActive: true };
        return `<form data-form="campaign" class="os-form" ${campaign ? `data-id="${campaign.id}"` : ""}>
            <h2>${campaign ? "Kampanyayı düzenle" : "Yeni kampanya"}</h2>
            <div class="os-grid-2">
                <label>Başlık<input name="title" value="${escapeHtml(c.title)}" required maxlength="80" placeholder="Örn. Filtre kahvede %20 indirim"></label>
                <label>İndirim etiketi<input name="discountText" value="${escapeHtml(c.discountText)}" maxlength="30" placeholder="%20, 1+1, 250 TL"></label>
            </div>
            <label>Açıklama<textarea name="description" maxlength="500" rows="2" placeholder="Koşullar, saatler…">${escapeHtml(c.description)}</textarea></label>
            <div class="os-grid-2">
                <label>Başlangıç<input type="date" name="startsOn" value="${escapeHtml(c.startsOn)}" required></label>
                <label>Bitiş (isteğe bağlı)<input type="date" name="endsOn" value="${escapeHtml(c.endsOn || "")}"></label>
            </div>
            <label class="os-check"><input type="checkbox" name="isActive" ${c.isActive ? "checked" : ""}> Yayında</label>
            <p class="os-form-error" role="alert" hidden></p>
            <div class="os-row">
                <button class="primary-button" type="submit">${campaign ? "Kaydet" : "Kampanyayı yayınla"}</button>
                ${campaign ? `<button type="button" class="outline-button" data-cancel-edit>Vazgeç</button>` : ""}
            </div>
        </form>`;
    }

    function campaignStatus(c) {
        const today = new Date().toISOString().slice(0, 10);
        if (!c.isActive) return ["Durduruldu", "off"];
        if (c.startsOn > today) return ["Planlandı", "planned"];
        if (c.endsOn && c.endsOn < today) return ["Süresi doldu", "off"];
        return ["Yayında", "live"];
    }

    async function renderPanelCampaigns(editId = null) {
        const request = ++state.request;
        clearMap();
        if (!requireLogin("business")) return;
        if (editId === null) loading("pcampaigns");
        try {
            const [business, campaigns] = await Promise.all([loadMyBusiness(), api("/api/my/campaigns").catch(error => {
                if (error.status === 404) return null;
                throw error;
            })]);
            if (request !== state.request) return;
            if (!business || !campaigns) return noBusinessYet();
            const editing = campaigns.find(c => c.id === editId);
            page(`<header class="os-page-head"><span class="discovery-eyebrow">İşletme paneli</span><h1>${escapeHtml(business.name)}</h1></header>
                <section class="panel os-section">${campaignForm(editing)}</section>
                <section class="panel os-section"><h2>Kampanyaların</h2>
                    ${campaigns.length ? `<ul class="os-manage-list">${campaigns.map(c => {
                        const [label, kind] = campaignStatus(c);
                        return `<li>
                            <div><strong>${escapeHtml(c.title)}</strong> ${c.discountText ? `<span class="os-discount os-small">${escapeHtml(c.discountText)}</span>` : ""}
                                <small>${formatDate(c.startsOn)} – ${c.endsOn ? formatDate(c.endsOn) : "süresiz"}</small></div>
                            <span class="os-status os-status-${kind}">${label}</span>
                            <div class="os-row">
                                <button type="button" class="outline-button os-small" data-edit-campaign="${c.id}">Düzenle</button>
                                <button type="button" class="outline-button os-small" data-toggle-campaign="${c.id}">${c.isActive ? "Durdur" : "Yayına al"}</button>
                                <button type="button" class="outline-button os-small os-danger" data-delete-campaign="${c.id}">Sil</button>
                            </div></li>`;
                    }).join("")}</ul>` : `<p class="os-muted">Henüz kampanya yok. Yayındaki kampanyalar kullanıcıların haritasında turuncu işaretle görünür ve öneri asistanında öne çıkar.</p>`}
                </section>`, "pcampaigns");
            state.panelCampaigns = campaigns;
        } catch (error) {
            if (request === state.request) errorPage("pcampaigns", error.message);
        }
    }

    function menuForm(item, sections) {
        const m = item || { section: "", name: "", description: "", price: "" };
        return `<form data-form="menu" class="os-form" ${item ? `data-id="${item.id}"` : ""}>
            <h2>${item ? "Ürünü düzenle" : "Menüye ürün ekle"}</h2>
            <div class="os-grid-2">
                <label>Bölüm<input name="section" value="${escapeHtml(m.section)}" list="os-sections" required maxlength="50" placeholder="Örn. Kahveler"></label>
                <label>Ürün adı<input name="name" value="${escapeHtml(m.name)}" required maxlength="80"></label>
            </div>
            <datalist id="os-sections">${sections.map(s => `<option value="${escapeHtml(s)}">`).join("")}</datalist>
            <div class="os-grid-2">
                <label>Açıklama<input name="description" value="${escapeHtml(m.description)}" maxlength="200"></label>
                <label>Fiyat (₺)<input name="price" type="number" min="0" step="0.01" value="${escapeHtml(m.price)}" required></label>
            </div>
            <p class="os-form-error" role="alert" hidden></p>
            <div class="os-row">
                <button class="primary-button" type="submit">${item ? "Kaydet" : "Ekle"}</button>
                ${item ? `<button type="button" class="outline-button" data-cancel-edit>Vazgeç</button>` : ""}
            </div>
        </form>`;
    }

    async function renderPanelMenu(editId = null) {
        const request = ++state.request;
        clearMap();
        if (!requireLogin("business")) return;
        if (editId === null) loading("pmenu");
        try {
            const [business, menu] = await Promise.all([loadMyBusiness(), api("/api/my/menu").catch(error => {
                if (error.status === 404) return null;
                throw error;
            })]);
            if (request !== state.request) return;
            if (!business || !menu) return noBusinessYet();
            const sections = [...new Set(menu.map(item => item.section))];
            const grouped = sections.map(section => [section, menu.filter(item => item.section === section)]);
            page(`<header class="os-page-head"><span class="discovery-eyebrow">İşletme paneli</span><h1>${escapeHtml(business.name)}</h1></header>
                <section class="panel os-section">${menuForm(menu.find(item => item.id === editId), sections)}</section>
                <section class="panel os-section"><h2>Menü</h2>
                    ${grouped.length ? grouped.map(([section, items]) => `<h3 class="os-menu-section">${escapeHtml(section)}</h3>
                        <ul class="os-manage-list">${items.map(item => `<li>
                            <div><strong>${escapeHtml(item.name)}</strong>${item.description ? `<small>${escapeHtml(item.description)}</small>` : ""}</div>
                            <span class="os-price">${formatPrice(item.price)}</span>
                            <div class="os-row">
                                <button type="button" class="outline-button os-small" data-edit-menu="${item.id}">Düzenle</button>
                                <button type="button" class="outline-button os-small os-danger" data-delete-menu="${item.id}">Sil</button>
                            </div></li>`).join("")}</ul>`).join("")
                    : `<p class="os-muted">Menün boş. Eklediğin ürünler işletme detay sayfasında görünür.</p>`}
                </section>`, "pmenu");
        } catch (error) {
            if (request === state.request) errorPage("pmenu", error.message);
        }
    }

    // ---------- form handlers ----------
    const formHandlers = {
        async login(form) {
            const data = await api("/api/auth/login", { method: "POST", body: formData(form) });
            afterLogin(data.user);
        },
        async register(form) {
            const data = await api("/api/auth/register", { method: "POST", body: { ...formData(form), role: state.authRole } });
            toast("Hesabın oluşturuldu.", "success");
            afterLogin(data.user);
        },
        async profile(form) {
            state.user = (await api("/api/auth/profile", { method: "PUT", body: formData(form) })).user;
            toast("Profil kaydedildi.", "success");
            renderProfile();
        },
        async password(form) {
            state.user = (await api("/api/auth/password", { method: "PUT", body: formData(form) })).user;
            toast("Şifre kaydedildi. Diğer cihazlardaki oturumlar kapatıldı.", "success");
            renderProfile();
        },
        async business(form) {
            const create = form.dataset.mode === "create";
            await api("/api/my/business", { method: create ? "POST" : "PUT", body: formData(form) });
            await refreshUser();
            toast(create ? "İşletmen oluşturuldu ve haritada görünüyor." : "Bilgiler kaydedildi.", "success");
            navigate("/panel", false, true);
        },
        async campaign(form) {
            const id = form.dataset.id;
            await api("/api/my/campaigns" + (id ? "/" + id : ""), { method: id ? "PUT" : "POST", body: formData(form) });
            toast(id ? "Kampanya güncellendi." : "Kampanya yayınlandı.", "success");
            renderPanelCampaigns();
        },
        async menu(form) {
            const id = form.dataset.id;
            await api("/api/my/menu" + (id ? "/" + id : ""), { method: id ? "PUT" : "POST", body: formData(form) });
            toast(id ? "Ürün güncellendi." : "Ürün eklendi.", "success");
            renderPanelMenu();
        },
        async chat(form) {
            const input = form.elements.message;
            const text = input.value;
            input.value = "";
            await sendChat(text);
            input.focus();
        }
    };

    // ---------- routing ----------
    function route() {
        document.title = "Önersene";
        const path = location.pathname;
        if (isBusiness() && ["/", "/categories", "/campaigns", "/ai-chat"].includes(path)) return navigate("/panel", false, true);
        if (path === "/business-detail") return renderDetail();
        if (path === "/") return renderDiscovery(false);
        if (path === "/categories") return renderDiscovery(true);
        if (path === "/campaigns") return renderCampaigns();
        if (path === "/ai-chat") return renderChat();
        if (path === "/auth") return renderAuth();
        if (path === "/profile") return renderProfile();
        if (path === "/panel") return renderPanel();
        if (path === "/panel/campaigns") return renderPanelCampaigns();
        if (path === "/panel/menu") return renderPanelMenu();
        if (path === "/panel/edit") return renderPanelEdit();
        errorPage("home", "Sayfa bulunamadı.", false);
    }

    function navigate(url, detail = false, replace = false) {
        const destination = new URL(url, location.origin);
        const target = destination.pathname + destination.search;
        if (!replace && target === location.pathname + location.search) return;
        const stateForHistory = detail ? { returnTo: location.pathname + location.search } : {};
        history[replace ? "replaceState" : "pushState"](stateForHistory, "", target);
        window.scrollTo(0, 0);
        route();
    }

    function setTheme(next) {
        localStorage.setItem("yerbul_theme", next);
        document.documentElement.setAttribute("data-theme", next);
        document.documentElement.setAttribute("data-theme-preference", next);
        document.documentElement.style.colorScheme = next;
        document.querySelector("[data-theme-toggle]")?.replaceWith(document.createRange().createContextualFragment(themeButton(next)));
        if (location.pathname === "/auth") mountGoogleButton();
    }

    async function confirmAndRun(message, task) {
        if (!confirm(message)) return;
        try {
            await task();
        } catch (error) {
            toast(error.message, "error");
        }
    }

    document.addEventListener("click", event => {
        const link = event.target.closest("a[data-nav], a[data-back]");
        if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0) {
            event.preventDefault();
            if (link.hasAttribute("data-back") && history.state?.returnTo) history.back();
            else navigate(link.getAttribute("href"), link.hasAttribute("data-detail"));
            return;
        }
        const target = event.target.closest("button, input[type=checkbox]");
        if (!target) return;
        const data = target.dataset;

        if ("themeToggle" in data) return setTheme(theme() === "dark" ? "light" : "dark");
        if ("category" in data) return navigate(discoveryUrl({ ...queryState(), categoryId: data.category, q: document.getElementById("discovery-query")?.value || "" }));
        if ("campaignFilter" in data) return navigate(discoveryUrl({ ...queryState(), withCampaign: target.checked }));
        if ("clearFilters" in data) return navigate(discoveryUrl({}));
        if ("selectId" in data) return selectBusiness(Number(data.selectId));
        if ("retry" in data) return route();
        if ("resetMap" in data) {
            state.map?.flyTo({ center: ISTANBUL, zoom: 12.5, essential: true });
            return mapMessage("");
        }
        if ("locate" in data) {
            requestLocation().then(here => {
                showUserMarker();
                state.map?.flyTo({ center: [here.longitude, here.latitude], zoom: 14, essential: true });
                mapMessage("");
            }).catch(error => {
                state.map?.flyTo({ center: ISTANBUL, zoom: 12.5, essential: true });
                mapMessage(error.message + " İstanbul görünümü açık.");
            });
            return;
        }
        if ("shareLocation" in data) {
            requestLocation().then(() => {
                document.getElementById("os-location-status").innerHTML = locationStatus();
            }).catch(error => toast(error.message, "error"));
            return;
        }
        if ("suggest" in data) return sendChat(data.suggest);
        if ("authRole" in data) { state.authRole = data.authRole; return renderAuth(); }
        if ("authMode" in data) { state.authMode = data.authMode; return renderAuth(); }
        if ("logout" in data) return logout();
        if ("cancelEdit" in data) return location.pathname === "/panel/menu" ? renderPanelMenu() : renderPanelCampaigns();
        if ("editCampaign" in data) return renderPanelCampaigns(Number(data.editCampaign)).then(() => window.scrollTo({ top: 0, behavior: "smooth" }));
        if ("editMenu" in data) return renderPanelMenu(Number(data.editMenu)).then(() => window.scrollTo({ top: 0, behavior: "smooth" }));
        if ("toggleCampaign" in data) {
            const campaign = state.panelCampaigns?.find(c => c.id === Number(data.toggleCampaign));
            if (!campaign) return;
            api(`/api/my/campaigns/${campaign.id}`, { method: "PUT", body: { ...campaign, isActive: !campaign.isActive } })
                .then(() => { toast(campaign.isActive ? "Kampanya durduruldu." : "Kampanya yayında.", "success"); renderPanelCampaigns(); })
                .catch(error => toast(error.message, "error"));
            return;
        }
        if ("deleteCampaign" in data) {
            return confirmAndRun("Bu kampanya silinsin mi?", async () => {
                await api(`/api/my/campaigns/${data.deleteCampaign}`, { method: "DELETE" });
                toast("Kampanya silindi.");
                renderPanelCampaigns();
            });
        }
        if ("deleteMenu" in data) {
            return confirmAndRun("Bu ürün menüden silinsin mi?", async () => {
                await api(`/api/my/menu/${data.deleteMenu}`, { method: "DELETE" });
                toast("Ürün silindi.");
                renderPanelMenu();
            });
        }
    });

    document.addEventListener("submit", event => {
        const form = event.target;
        if (form.id === "discovery-search") {
            event.preventDefault();
            navigate(discoveryUrl({ ...queryState(), q: document.getElementById("discovery-query").value }));
            return;
        }
        const handler = formHandlers[form.dataset.form];
        if (!handler) return;
        event.preventDefault();
        withBusy(form, () => handler(form));
    });

    window.addEventListener("popstate", route);
    document.addEventListener("DOMContentLoaded", async () => {
        const [config] = await Promise.all([api("/api/config").catch(() => null), refreshUser()]);
        if (config) state.config = config;
        route();
    });
})();
