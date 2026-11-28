/* First-stage discovery UI. The later-stage screens remain in app.js for future work. */
(() => {
    const app = document.getElementById("app");
    const ISTANBUL = [29.001, 41.045];
    const state = { categories: [], businesses: [], map: null, popup: null, markers: new Map(), selectedId: null, request: 0 };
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
                <button class="icon-button discovery-theme-button" type="button" data-theme-toggle aria-label="${theme() === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}" title="${theme() === "dark" ? "Açık tema" : "Koyu tema"}">${theme() === "dark" ? "☀" : "☾"}</button>
            </div>
        </header>`;
    }

    function nav(active) {
        const links = [
            ["/", symbols.home, "Ana sayfa", "home"],
            ["/categories", symbols.categories, "Kategoriler", "categories"],
            ["/campaigns", "◇", "Kampanyalar", "campaigns"],
            ["/profile", "○", "Profil", "profile"]
        ];
        return `<nav class="bottom-nav floating" aria-label="Ana gezinme">${links.map(([url, symbol, label, key]) =>
            `<a class="nav-item ${active === key ? "active" : ""}" href="${url}" data-nav><span class="nav-icon" aria-hidden="true">${symbol}</span><span>${label}</span></a>`
        ).join("")}</nav>`;
    }

    function shell(content, active = "home") {
        app.innerHTML = `<div class="app-shell">${topbar()}${content}${nav(active)}</div>`;
    }

    function clearMap() {
        state.popup?.remove();
        state.popup = null;
        if (state.map) {
            state.map.remove();
            state.map = null;
        }
        state.markers.clear();
    }

    function queryState() {
        const params = new URLSearchParams(location.search);
        return {
            categoryId: params.get("categoryId") || params.get("id") || "",
            q: params.get("q") || ""
        };
    }

    function discoveryUrl(categoryId, q) {
        const params = new URLSearchParams();
        if (categoryId) params.set("categoryId", categoryId);
        if (q.trim()) params.set("q", q.trim());
        return (location.pathname === "/categories" ? "/categories" : "/") + (params.size ? "?" + params : "");
    }

    function categoryIcon(category) {
        return ({
            restaurant: symbols.restaurant, coffee: symbols.cafe,
            cart: symbols.market, medical: symbols.pharmacy
        })[category.mapIcon] || symbols.pin;
    }

    function categoryControls(current, isCategoryPage) {
        return `<div class="discovery-categories ${isCategoryPage ? "discovery-categories-grid" : ""}" aria-label="Kategoriler">
            <button type="button" class="discovery-category ${!current ? "active" : ""}" data-category="">Tümü</button>
            ${state.categories.map(category => `<button type="button" class="discovery-category ${String(category.id) === current ? "active" : ""}" data-category="${category.id}">
                <span aria-hidden="true">${categoryIcon(category)}</span>${escapeHtml(category.name)}
            </button>`).join("")}
        </div>`;
    }

    function businessCard(business) {
        const category = state.categories.find(item => item.id === business.categoryId);
        return `<article class="discovery-card" data-business-id="${business.id}">
            <button type="button" class="discovery-card-select" data-select-id="${business.id}" aria-label="${escapeHtml(business.name)} işletmesini haritada göster">
                <span class="discovery-card-icon" aria-hidden="true">${category ? categoryIcon(category) : symbols.pin}</span>
                <span class="discovery-card-main">
                    <strong>${escapeHtml(business.name)}</strong>
                    <span>${escapeHtml(business.categoryName)} · ${escapeHtml(business.address)}</span>
                </span>
                <span class="discovery-rating" aria-label="Puan ${escapeHtml(business.rating)}">${symbols.star} ${escapeHtml(business.rating)}</span>
            </button>
            <p>${escapeHtml(business.description)}</p>
            <a class="discovery-detail-link" href="/business-detail?id=${business.id}" data-nav>İşletme detayını gör →</a>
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
                    <button type="button" class="discovery-clear" data-clear-filters ${filters.categoryId || filters.q ? "" : "hidden"}>Filtreleri temizle</button>
                </div>
                <div class="discovery-results" id="discovery-results" aria-live="polite">
                    <p class="discovery-status">İşletmeler yükleniyor…</p>
                </div>
            </section>
            <section class="map-section discovery-map-section" aria-label="İşletme haritası">
                <div class="map-frame discovery-map-frame">
                    <div id="discovery-map"></div>
                    <p class="discovery-map-message" id="discovery-map-message" hidden></p>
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
            container.innerHTML = `<p class="discovery-result-count">${items.length} işletme · Örnek veriler</p>${items.map(businessCard).join("")}`;
        }
    }

    function mapMessage(message) {
        const element = document.getElementById("discovery-map-message");
        if (!element) return;
        element.textContent = message;
        element.hidden = !message;
    }

    function initMap(items) {
        clearMap();
        if (!window.maplibregl) {
            mapMessage("Harita yüklenemedi. İşletmeleri soldaki listeden inceleyebilirsiniz.");
            return;
        }
        try {
            state.map = new maplibregl.Map({
                container: "discovery-map",
                style: "https://tiles.openfreemap.org/styles/positron",
                center: ISTANBUL,
                zoom: 12.5
            });
            state.map.on("error", () => {
                if (state.map && !state.map.isStyleLoaded()) {
                    mapMessage("Harita döşemeleri yüklenemedi. İşletme listesi kullanılabilir.");
                }
            });
            state.map.on("load", () => mapMessage(""));
            for (const business of items) {
                const category = state.categories.find(item => item.id === business.categoryId);
                const pin = document.createElement("button");
                pin.type = "button";
                pin.className = "discovery-pin";
                pin.title = business.name;
                pin.setAttribute("aria-label", business.name + " işletmesini seç");
                pin.textContent = category ? categoryIcon(category) : symbols.pin;
                pin.addEventListener("click", () => selectBusiness(business.id));
                const marker = new maplibregl.Marker({ element: pin, anchor: "bottom" })
                    .setLngLat([business.longitude, business.latitude]).addTo(state.map);
                state.markers.set(business.id, { marker, pin });
            }
        } catch (error) {
            clearMap();
            mapMessage("Harita açılamadı. İşletmeleri soldaki listeden inceleyebilirsiniz.");
        }
    }

    function selectBusiness(id) {
        const business = state.businesses.find(item => item.id === id);
        if (!business) return;
        state.selectedId = id;
        document.querySelectorAll(".discovery-card").forEach(card =>
            card.classList.toggle("selected", Number(card.dataset.businessId) === id));
        for (const [markerId, entry] of state.markers) {
            entry.pin.classList.toggle("selected", markerId === id);
        }
        document.querySelector(`.discovery-card[data-business-id="${id}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        if (state.map) {
            state.map.flyTo({ center: [business.longitude, business.latitude], zoom: 14, essential: true });
            state.popup?.remove();
            state.popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 28 })
                .setLngLat([business.longitude, business.latitude])
                .setText(business.name)
                .addTo(state.map);
        }
    }

    async function renderDiscovery(isCategoryPage) {
        const request = ++state.request;
        const filters = queryState();
        state.selectedId = null;
        clearMap();
        shell(discoveryLayout(isCategoryPage, filters), isCategoryPage ? "categories" : "home");
        try {
            const params = new URLSearchParams();
            if (filters.categoryId) params.set("categoryId", filters.categoryId);
            if (filters.q) params.set("q", filters.q);
            const [categoriesResponse, businessesResponse] = await Promise.all([
                fetch("/api/categories", { cache: "no-store" }),
                fetch("/api/businesses" + (params.size ? "?" + params : ""), { cache: "no-store" })
            ]);
            if (!categoriesResponse.ok || !businessesResponse.ok) throw new Error("API yanıtı başarısız");
            const [categories, businesses] = await Promise.all([categoriesResponse.json(), businessesResponse.json()]);
            if (!Array.isArray(categories) || !Array.isArray(businesses)) throw new Error("Geçersiz API yanıtı");
            if (request !== state.request) return;
            state.categories = categories;
            state.businesses = businesses;
            document.querySelector(".discovery-categories")?.replaceWith(
                document.createRange().createContextualFragment(categoryControls(filters.categoryId, isCategoryPage))
            );
            setResults(businesses);
            initMap(businesses);
        } catch (error) {
            if (request !== state.request) return;
            state.businesses = [];
            setResults([], error);
            mapMessage("İşletmeler yüklenemedi. Listeyi tekrar deneyin.");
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
                        <p class="discovery-detail-meta">${escapeHtml(business.categoryName)} · ${symbols.star} ${escapeHtml(business.rating)}</p>
                        <p>${escapeHtml(business.description)}</p>
                        <p><strong>Adres:</strong> ${escapeHtml(business.address)}</p>
                        <a class="primary-button" href="/?categoryId=${business.categoryId}" data-nav>Haritada keşfet</a>
                    </div>
                </article>
            </div>
        </main>`;
    }

    async function renderDetail() {
        const request = ++state.request;
        clearMap();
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
            shell(detailContent(business, returnTo));
        } catch (error) {
            if (request === state.request) showDetailError("İşletme yüklenemedi. Lütfen tekrar deneyin.", returnTo, true);
        }
    }

    function showDetailError(message, returnTo, retry = false) {
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><div class="panel discovery-status" role="alert"><h1>${escapeHtml(message)}</h1><p>Örnek işletmeleri keşfetmeye devam edebilirsiniz.</p><a href="${escapeHtml(returnTo)}" data-back class="outline-button">Keşfe dön</a>${retry ? '<button type="button" class="primary-button" data-retry>Tekrar dene</button>' : ""}</div></div></main>`);
    }

    function renderSoon() {
        ++state.request;
        clearMap();
        const names = {
            "/auth": "Giriş ve kayıt", "/profile": "Profil", "/profile.html": "Profil",
            "/business-profile": "İşletme paneli", "/business-campaigns": "Kampanya yönetimi",
            "/menu": "Menü yönetimi", "/ai-chat": "Yeri sohbeti", "/campaigns": "Kampanyalar"
        };
        const name = names[location.pathname] || "Bu sayfa";
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><div class="panel discovery-status"><span class="discovery-eyebrow">Önersene · İlk aşama</span><h1>${escapeHtml(name)} yakında</h1><p>Bu özellik demo sürümünde henüz kullanılmıyor. Şimdilik örnek mekânları keşfedebilirsiniz.</p><a class="primary-button" href="/" data-nav>Keşfe dön</a></div></div></main>`);
    }

    function route() {
        document.title = "Önersene";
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

    document.addEventListener("click", event => {
        const link = event.target.closest("a[data-nav], a[data-back]");
        if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0) {
            event.preventDefault();
            if (link.hasAttribute("data-back") && history.state?.returnTo) history.back();
            else navigate(link.getAttribute("href"), link.href.includes("/business-detail"));
            return;
        }
        if (event.target.closest("[data-theme-toggle]")) {
            const next = theme() === "dark" ? "light" : "dark";
            localStorage.setItem("yerbul_theme", next);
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
        if (event.target.closest("[data-clear-filters]")) {
            navigate(discoveryUrl("", ""));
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
            state.map?.flyTo({ center: ISTANBUL, zoom: 12.5, essential: true });
            mapMessage("");
            return;
        }
        if (event.target.closest("[data-locate]")) {
            if (!navigator.geolocation) {
                mapMessage("Konum kullanılamıyor. İstanbul örnek görünümü açık.");
                return;
            }
            navigator.geolocation.getCurrentPosition(
                position => {
                    state.map?.flyTo({ center: [position.coords.longitude, position.coords.latitude], zoom: 12.5, essential: true });
                    mapMessage("Örnek işletmeler İstanbul'dadır. İstanbul'a dön düğmesiyle tekrar görebilirsiniz.");
                },
                () => {
                    state.map?.flyTo({ center: ISTANBUL, zoom: 12.5, essential: true });
                    mapMessage("Konum izni verilmedi. İstanbul örnek görünümü açık.");
                },
                { timeout: 8000 }
            );
        }
    });

    document.addEventListener("submit", event => {
        if (event.target.id !== "discovery-search") return;
        event.preventDefault();
        navigate(discoveryUrl(queryState().categoryId, document.getElementById("discovery-query").value));
    });
    window.addEventListener("popstate", route);
    document.addEventListener("DOMContentLoaded", route);
})();
