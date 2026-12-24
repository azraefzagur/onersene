/* Discovery UI: map, search, detail page and routing. Business screens live in business.js. */
(() => {
    const app = document.getElementById("app");
    const store = window.OnerseneStore;
    let discoveryItems = null;
    let showHidden = false;
    let hiddenKey = "";
    let leaveAccount = null;
    const state = { categories: [], amenities: [], businesses: [], campaigns: new Map(), openStatuses: new Map(), recommended: new Map(), onDutyPharmacies: [], selectedId: null, compareIds: [], mapFilter: "", request: 0 };
    const ANKARA_REF = { latitude: 39.924, longitude: 32.8458 };
    const CATEGORY_PHOTOS = {
        1: [
            "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1414235077428-338989a2e8c0?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1552566626-52f8b828add9?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1529042410759-befb1204b468?auto=format&fit=crop&w=800&q=80"
        ],
        2: [
            "https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1554118811-1e0d58224f24?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1445116572660-236099ec97a0?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1511920170033-f8396924c348?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1442512595331-e89e73853f31?auto=format&fit=crop&w=800&q=80"
        ],
        7: [
            "https://images.unsplash.com/photo-1604719312566-8912e9227c6a?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1578916171728-46686eac8d58?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1534723452862-4c874018d66d?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1583258292688-d0213dc5a3a8?auto=format&fit=crop&w=800&q=80"
        ],
        8: [
            "https://images.unsplash.com/photo-1587854692152-cbe660dbde88?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1586015555751-63bb77f4322a?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1631549916768-4119b2e5f926?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1576602976047-174e57a47881?auto=format&fit=crop&w=800&q=80"
        ],
        9: [
            "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1555507036-ab1f4038808a?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1517433670267-08bbd4be890f?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1558961363-fa8fdf82db35?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1586444248902-2f64eddc13df?auto=format&fit=crop&w=800&q=80"
        ],
        10: [
            "https://images.unsplash.com/photo-1455390582262-044cdead277a?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1513542789411-b6a5d4f31634?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1456735190827-d1262f71b8a3?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1583485088034-697b5bc54ccd?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1519682337058-a94d519337bc?auto=format&fit=crop&w=800&q=80"
        ],
        11: [
            "https://images.unsplash.com/photo-1534438327276-14e5300c3a48?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1517836357463-d25dfeac3438?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1540497077202-7c8a3999166f?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1571902943202-507ec2618e8f?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1518611012118-696072aa579a?auto=format&fit=crop&w=800&q=80"
        ]
    };

    const SUBTYPE_PHOTOS = [
        [/burger/i, "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=800&q=80"],
        [/pilates|reformer/i, "https://images.unsplash.com/photo-1518611012118-696072aa579a?auto=format&fit=crop&w=800&q=80"],
        [/chocolab|çikolata|tatlı|pasta/i, "https://images.unsplash.com/photo-1551024601-bec78aea704b?auto=format&fit=crop&w=800&q=80"],
        [/kebap|pide|döner|aspava/i, "https://images.unsplash.com/photo-1529042410759-befb1204b468?auto=format&fit=crop&w=800&q=80"],
        [/simit|ekmek|fırın/i, "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=800&q=80"]
    ];

    const BRAND_COVERS = [
        { keys: ["şok", "sok market"], title: "ŞOK", bg1: "#FFD600", bg2: "#F5B800", accent: "#E30613", fg: "#1A1A1A", pillBg: "#E30613", pillFg: "#FFFFFF" },
        { keys: ["bim ", "bim·", "bim-", "bim–"], exact: "bim", title: "BİM", bg1: "#003B8E", bg2: "#002259", accent: "#E30613", fg: "#FFFFFF", pillBg: "#E30613", pillFg: "#FFFFFF" },
        { keys: ["a101"], title: "A101", bg1: "#00B5E2", bg2: "#008BB8", accent: "#FFFFFF", fg: "#FFFFFF", pillBg: "#005F80", pillFg: "#FFFFFF" },
        { keys: ["migros jet"], title: "MİGROS JET", bg1: "#FF6B00", bg2: "#E05200", accent: "#FFF4E6", fg: "#FFFFFF", pillBg: "#1F2937", pillFg: "#FFFFFF" },
        { keys: ["migros"], title: "MİGROS", bg1: "#FF6B00", bg2: "#E05200", accent: "#FFF4E6", fg: "#FFFFFF", pillBg: "#1F2937", pillFg: "#FFFFFF" },
        { keys: ["carrefour"], title: "CarrefourSA", bg1: "#004E9E", bg2: "#00316B", accent: "#E30613", fg: "#FFFFFF", pillBg: "#E30613", pillFg: "#FFFFFF" },
        { keys: ["çağdaş"], title: "ÇAĞDAŞ", bg1: "#C8102E", bg2: "#8F0A20", accent: "#FACC15", fg: "#FFFFFF", pillBg: "#FACC15", pillFg: "#1A1A1A" },
        { keys: ["starbucks"], title: "STARBUCKS", bg1: "#00704A", bg2: "#004930", accent: "#D4E9E2", fg: "#FFFFFF", pillBg: "#1E3932", pillFg: "#D4E9E2" },
        { keys: ["kahve dünyası"], title: "KAHVE DÜNYASI", bg1: "#4E2A1E", bg2: "#2C160F", accent: "#D4AF37", fg: "#FFF8F0", pillBg: "#D4AF37", pillFg: "#1F130D" },
        { keys: ["arabica"], title: "ARABICA", bg1: "#2B1D19", bg2: "#160E0C", accent: "#D97706", fg: "#FAF5F0", pillBg: "#D97706", pillFg: "#FFFFFF" },
        { keys: ["coffee de madrid"], title: "COFFEE DE MADRID", bg1: "#1E293B", bg2: "#0F172A", accent: "#F59E0B", fg: "#F8FAFC", pillBg: "#F59E0B", pillFg: "#0F172A" },
        { keys: ["kocatepe"], title: "KOCATEPE 1919", bg1: "#4A2511", bg2: "#2B1408", accent: "#EAB308", fg: "#FEFCE8", pillBg: "#EAB308", pillFg: "#2B1408" },
        { keys: ["divan"], title: "DİVAN", bg1: "#1B2A4A", bg2: "#0F1A30", accent: "#D4AF37", fg: "#F8FAFC", pillBg: "#D4AF37", pillFg: "#0F1A30" },
        { keys: ["maydanoz", "maydonoz"], title: "MAYDONOZ DÖNER", bg1: "#15803D", bg2: "#14532D", accent: "#FACC15", fg: "#FFFFFF", pillBg: "#FACC15", pillFg: "#14532D" },
        { keys: ["kebo"], title: "KEBO", bg1: "#B91C1C", bg2: "#7F1D1D", accent: "#FBBF24", fg: "#FFFFFF", pillBg: "#FBBF24", pillFg: "#450A0A" },
        { keys: ["aspava"], title: "ASPAVA", bg1: "#991B1B", bg2: "#5C0E0E", accent: "#F59E0B", fg: "#FFFBEB", pillBg: "#F59E0B", pillFg: "#450A0A" }
    ];

    function matchBrandCover(name) {
        const lower = String(name || "").toLocaleLowerCase("tr-TR").trim();
        if (!lower) return null;
        for (const brand of BRAND_COVERS) {
            if (brand.exact && lower === brand.exact) return brand;
            if (brand.keys.some(key => lower.includes(key))) return brand;
        }
        return null;
    }

    const brandCoverCache = new Map();

    function svgEscape(text) {
        return String(text || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function buildBrandCover(brand, business) {
        const rawName = String(business?.name || brand.title);
        const parts = rawName.split(/[·–-]/).map(s => s.trim()).filter(Boolean);
        const branch = parts.length > 1 ? parts[parts.length - 1] : shortNeighborhood(business?.address || "");
        const cat = business?.categoryName || "";
        const cacheKey = `${brand.title}|${branch}|${cat}`;
        if (brandCoverCache.has(cacheKey)) return brandCoverCache.get(cacheKey);
        const fontSize = brand.title.length > 13 ? 46 : brand.title.length > 9 ? 58 : 76;
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
            <defs>
                <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stop-color="${brand.bg1}"/>
                    <stop offset="100%" stop-color="${brand.bg2}"/>
                </linearGradient>
            </defs>
            <rect width="800" height="450" fill="url(#g)"/>
            <circle cx="690" cy="70" r="170" fill="${brand.accent}" fill-opacity="0.14"/>
            <circle cx="95" cy="395" r="140" fill="${brand.accent}" fill-opacity="0.12"/>
            <rect x="0" y="434" width="800" height="16" fill="${brand.accent}"/>
            <text x="400" y="222" text-anchor="middle" font-family="Plus Jakarta Sans, Inter, system-ui, sans-serif" font-weight="800" font-size="${fontSize}" letter-spacing="2" fill="${brand.fg}">${svgEscape(brand.title)}</text>
            ${branch ? `<text x="400" y="276" text-anchor="middle" font-family="Inter, system-ui, sans-serif" font-weight="600" font-size="24" fill="${brand.fg}" fill-opacity="0.86">${svgEscape(branch.slice(0, 36))}</text>` : ""}
            ${cat ? `<rect x="330" y="314" width="140" height="34" rx="17" fill="${brand.pillBg}" fill-opacity="0.92"/><text x="400" y="337" text-anchor="middle" font-family="Inter, system-ui, sans-serif" font-weight="700" font-size="15" fill="${brand.pillFg}">${svgEscape(cat)}</text>` : ""}
        </svg>`;
        const uri = "data:image/svg+xml;charset=UTF-8," + encodeURIComponent(svg.replace(/\s+/g, " ").trim());
        brandCoverCache.set(cacheKey, uri);
        return uri;
    }

    function getBusinessPhoto(business) {
        if (business?.coverPhoto) return business.coverPhoto;
        const name = String(business?.name || "");
        const brand = matchBrandCover(name);
        if (brand) return buildBrandCover(brand, business);
        for (const [pattern, url] of SUBTYPE_PHOTOS) {
            if (pattern.test(name)) return url;
        }
        const pool = CATEGORY_PHOTOS[business?.categoryId] || CATEGORY_PHOTOS[2];
        // Spread consecutive IDs and names across distinct photos
        let hash = Math.abs(Number(business?.id) || 0) * 2654435761;
        for (let i = 0; i < name.length; i++) {
            hash = ((hash * 31) + name.charCodeAt(i)) >>> 0;
        }
        return pool[hash % pool.length];
    }

    function getCampaignPhoto(campaign, business) {
        if (campaign?.imageUrl) return campaign.imageUrl;
        return getBusinessPhoto(business);
    }

    function shortNeighborhood(address) {
        if (!address) return "";
        return String(address).split(",")[0].trim();
    }

    function formatDistance(km) {
        if (km == null || !Number.isFinite(km)) return "";
        return km < 1 ? `${Math.max(50, Math.round(km * 100) * 10)} m` : `${km.toFixed(1).replace(".", ",")} km`;
    }

    function businessDistanceText(business) {
        if (!Number.isFinite(business?.latitude) || !Number.isFinite(business?.longitude)) return "";
        const ref = window.OnerseneBusiness?.currentLocation?.() || ANKARA_REF;
        const km = distanceKm(ref, business);
        return km <= 50 ? formatDistance(km) : "";
    }
    let navRole = null;
    const discoveryMap = window.DiscoveryMap?.create({
        containerId: "discovery-map",
        messageId: "discovery-map-message"
    }) || {
        render() {
            this.setMessage("Harita yüklenemedi. İşletmeleri soldaki listeden inceleyebilirsiniz.");
            return false;
        },
        setBusinesses() {},
        selectBusiness() { return false; },
        updatePopup() { return false; },
        hasPopup() { return false; },
        setTheme() {},
        fitTo() {},
        showUser() {},
        centerOn() {},
        setMessage(message) {
            const element = document.getElementById("discovery-map-message");
            if (!element) return;
            element.textContent = message || "";
            element.hidden = !message;
        },
        clear() {}
    };
    const icon = window.OnerseneIcons.icon;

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

    function topbar(active) {
        return `<header class="topbar">
            ${brand()}
            <nav class="top-nav" aria-label="Ana gezinme">${navLinks(active)}</nav>
            <div class="top-actions">
                ${active === "home" && location.pathname === "/" && store.currentUser()?.role === "admin"
                    ? `<button type="button" class="home-admin-toggle" aria-expanded="false" aria-controls="home-admin" data-home-admin>${icon("dashboard", { size: 17 })}<span>Yönetici Paneli</span></button>` : ""}
                <span class="account-notif-slot" data-notif-slot>${window.OnerseneAccount.notificationBell ? window.OnerseneAccount.notificationBell() : ""}</span>
                <span class="account-top-control" data-account-top-control>${window.OnerseneAccount.topControl()}</span>
                <button class="icon-button discovery-theme-button" type="button" data-theme-toggle aria-label="${theme() === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}" title="${theme() === "dark" ? "Açık tema" : "Koyu tema"}">${icon(theme() === "dark" ? "sun" : "moon")}</button>
            </div>
        </header>${window.OnerseneAccount.topNotices()}`;
    }

    function isBusinessUser() {
        return store.currentUser()?.role === "business";
    }

    // Masaüstünde aynı bağlantılar üst çubukta (top-nav), dar ekranlarda alttaki yüzen çubukta gösterilir.
    function navLinks(active, compact = false) {
        if (active === "pharmacies") active = "categories";
        navRole = store.currentUser()?.role || null;
        const links = isBusinessUser() ? [
            ["/panel", "dashboard", "Özet", "summary"],
            ["/panel/campaigns", "percent", compact ? "Kampanya" : "Kampanyalar", "pcampaigns"],
            ["/panel/menu", "book", "Menü", "pmenu"],
            ["/profile", "user", "Hesap", "profile"]
        ] : [
            ["/", "compass", "Ana sayfa", "home"],
            ["/categories", "grid", "Kategoriler", "categories"],
            ["/campaigns", "percent", compact ? "Kampanya" : "Kampanyalar", "campaigns"],
            ["/profile", "user", "Profil", "profile"]
        ];
        return links.map(([url, name, label, key]) =>
            `<a class="nav-item ${active === key ? "active" : ""}" href="${url}" data-nav${active === key ? ' aria-current="page"' : ""}><span class="nav-icon">${icon(name)}</span><span>${label}</span></a>`
        ).join("");
    }

    function nav(active) {
        return `<nav class="bottom-nav floating" aria-label="Ana gezinme">${navLinks(active, true)}</nav>`;
    }

    function shell(content, active = "home") {
        app.innerHTML = `<div class="app-shell">${topbar(active)}${content}${nav(active)}</div>`;
    }

    const RATING_OPTIONS = [["", "Tümü"], ["4", "4,0 ve üzeri"], ["4.5", "4,5 ve üzeri"]];
    const SORT_OPTIONS = [["", "Önerilen"], ["distance", "En yakına göre"], ["rating", "Puana göre"], ["name", "Ada göre"]];

    function queryState() {
        const params = new URLSearchParams(location.search);
        const rating = params.get("rating") || "";
        const sort = params.get("sort") || "";
        return {
            categoryId: params.get("categoryId") || params.get("id") || params.get("category") || "",
            q: params.get("q") || "",
            savedOnly: params.get("saved") === "1",
            campaignOnly: params.get("campaign") === "1",
            openOnly: params.get("open") === "1",
            amenities: (params.get("amenity") || "").split(",").filter(Boolean),
            minRating: RATING_OPTIONS.some(([value]) => value && value === rating) ? rating : "",
            includeNew: params.get("includeNew") !== "0",
            sort: SORT_OPTIONS.some(([value]) => value && value === sort) ? sort : "",
            focus: Number(params.get("focus")) || null
        };
    }

    function hasActiveFilters(filters) {
        return Boolean(filters.categoryId || filters.q || filters.savedOnly || filters.campaignOnly ||
            filters.openOnly || filters.amenities.length || filters.minRating || !filters.includeNew || filters.sort);
    }

    // Kategoriler sayfasının adresi: geçerli filtreler + verilen değişiklikler. Arama kutusundaki yazı da korunur.
    function discoveryUrl(changes = {}) {
        const current = queryState();
        const typed = document.getElementById("discovery-query")?.value;
        const filters = { ...current, q: typed ?? current.q, ...changes };
        const params = new URLSearchParams();
        if (filters.categoryId) params.set("categoryId", filters.categoryId);
        if (filters.q.trim()) params.set("q", filters.q.trim());
        if (filters.savedOnly) params.set("saved", "1");
        if (filters.campaignOnly) params.set("campaign", "1");
        if (filters.openOnly) params.set("open", "1");
        if (filters.amenities.length) params.set("amenity", filters.amenities.join(","));
        if (filters.minRating) {
            params.set("rating", filters.minRating);
            if (!filters.includeNew) params.set("includeNew", "0");
        }
        if (filters.sort) params.set("sort", filters.sort);
        return "/categories" + (params.size ? "?" + params : "");
    }

    // Kategorinin harita simgesi adı (coffee, restaurant, cart, medical) simge setinde aynı adla bulunur.
    function categoryIconName(category) {
        return ["coffee", "restaurant", "cart", "medical"].includes(category?.mapIcon) ? category.mapIcon : "store";
    }

    function categoryIcon(category, options) {
        return icon(categoryIconName(category), options);
    }

    function pinIcon(business) {
        const category = state.categories.find(item => item.id === business.categoryId);
        return icon(categoryIconName(category), { size: 18 });
    }

    function categoryControls(current, isCategoryPage) {
        return `<div class="discovery-categories ${isCategoryPage ? "discovery-categories-grid" : ""}" aria-label="Kategoriler">
            <button type="button" class="discovery-category ${!current ? "active" : ""}" data-category="">Tümü</button>
            ${state.categories.map(category => category.id === 8
                ? `<a class="discovery-category" href="/pharmacies" data-nav>${categoryIcon(category)}Nöbetçi Eczane</a>`
                : `<button type="button" class="discovery-category ${String(category.id) === current ? "active" : ""}" data-category="${category.id}">
                ${categoryIcon(category)}${escapeHtml(category.name)}
            </button>`).join("")}
        </div>`;
    }

    function saveButtonLabel(business, entry) {
        return entry ? business.name + " kaydedildi" : business.name + " işletmesini kaydet";
    }

    function statusIcon(entry) {
        return icon((store.statuses[entry?.status] || store.statuses.want).icon);
    }

    function renderSaveButton(business) {
        const entry = store.getSaved(business.id);
        return `<button type="button" class="saved-card-button" data-save-id="${business.id}"
            aria-label="${escapeHtml(saveButtonLabel(business, entry))}" aria-pressed="${Boolean(entry)}" ${store.isAvailable() ? "" : "disabled"}>
            ${statusIcon(entry)}
        </button>`;
    }

    function openStatusBadge(businessId, compact = false) {
        const status = state.openStatuses?.get(String(businessId));
        if (!status || status.state === "unknown") return "";
        const text = compact && status.state === "open" ? "Açık"
            : compact && status.state === "closed" ? "Kapalı"
            : status.label;
        return `<span class="os-open-badge os-open-${escapeHtml(status.state)}${compact ? " os-open-compact" : ""}"><span class="os-open-dot" aria-hidden="true"></span><span>${escapeHtml(text)}</span></span>`;
    }

    function verifiedBadge(business, compact = false) {
        if (business?.localSample) return "";
        if (!business || !business.verified) return "";
        return `<span class="os-verified-badge${compact ? " os-verified-compact" : ""}" title="Doğrulanmış işletme">${icon("check", { size: compact ? 12 : 14 })}<span>${compact ? "Doğrulanmış" : "Doğrulanmış işletme"}</span></span>`;
    }

    function businessCard(business) {
        const category = state.categories.find(item => item.id === business.categoryId);
        const hidden = store.isHidden(business.id);
        const photoUrl = getBusinessPhoto(business);
        const district = shortNeighborhood(business.address);
        const dist = businessDistanceText(business);
        const metaLine = [business.categoryName, district, dist].filter(Boolean).join(" · ");
        return `<article class="discovery-card${hidden ? " feedback-hidden-card" : ""}" data-business-id="${business.id}">
            <div class="discovery-card-media">
                <a class="discovery-card-media-link" href="/business-detail?id=${business.id}" data-nav aria-label="${escapeHtml(business.name)} işletme detayı">
                    <span class="discovery-card-fallback" aria-hidden="true">${categoryIcon(category, { size: 28 })}</span>
                    <img class="discovery-card-cover" src="${escapeHtml(photoUrl)}" alt="${escapeHtml(business.name)}" loading="lazy" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
                </a>
                <div class="discovery-card-media-top">
                    <div class="discovery-card-status-slot">${openStatusBadge(business.id, true)}</div>
                    ${renderSaveButton(business)}
                </div>
            </div>
            <div class="discovery-card-body">
                <div class="discovery-card-title-row">
                    <a class="discovery-card-select" href="/business-detail?id=${business.id}" data-nav>
                        <strong>${escapeHtml(business.name)}</strong>
                    </a>
                    ${business.rating == null
                        ? `<span class="discovery-rating discovery-rating-new">Yeni</span>`
                        : `<span class="discovery-rating" aria-label="Puan ${escapeHtml(business.rating)}">${icon("star", { size: 13 })} ${escapeHtml(business.rating)}</span>`}
                </div>
                <span class="discovery-card-meta">${escapeHtml(metaLine)}${verifiedBadge(business, true)}</span>
                <p>${escapeHtml(business.description)}</p>
                ${business.ratingSource === "Google Maps" ? `<small class="os-muted">Google Maps · ${business.reviewCount} değerlendirme · 23.12.2026</small>` : ""}
                ${state.campaigns.has(business.id) ? `<span class="os-campaign-chip">${escapeHtml(state.campaigns.get(business.id).title)}</span>` : ""}
                <div class="feedback-card-tools">
                    <a class="discovery-detail-link" href="/business-detail?id=${business.id}" data-nav>Detayı gör ${icon("arrow-right", { size: 15 })}</a>
                    <div class="discovery-card-actions-right">
                        <button type="button" class="saved-control discovery-compare-toggle" data-compare-toggle="${business.id}" aria-pressed="${state.compareIds.includes(business.id)}">
                            ${state.compareIds.includes(business.id) ? icon("check", { size: 13 }) : ""}${state.compareIds.includes(business.id) ? "Seçildi" : "Karşılaştır"}
                        </button>
                        ${hidden ? `<button type="button" class="saved-control" data-unhide-place="${business.id}">Gizlemeyi kaldır</button>` :
                            `<div class="feedback-place-menu">
                                <button type="button" class="saved-control" data-place-menu aria-label="${escapeHtml(business.name)} seçenekleri"
                                    aria-haspopup="menu" aria-expanded="false" aria-controls="feedback-menu-${business.id}" ${store.isAvailable() ? "" : "disabled"}>${icon("more")}</button>
                                <div class="feedback-menu-options" id="feedback-menu-${business.id}" role="menu" aria-label="Mekân seçenekleri" hidden>
                                    <button type="button" class="saved-control" role="menuitem" data-hide-place="${business.id}">Bu mekânı gizle</button>
                                </div>
                            </div>`}
                    </div>
                </div>
            </div>
        </article>`;
    }

    function amenityControls(selected) {
        if (!state.amenities.length) return `<p class="os-muted">Bu kategoride kayıtlı olanak yok.</p>`;
        return state.amenities.map(item => `<button type="button" class="discovery-category discovery-amenity" data-amenity="${escapeHtml(item.key)}"
            aria-pressed="${selected.includes(item.key)}">${escapeHtml(item.label)}</button>`).join("");
    }

    function selectControl(name, label, options, value) {
        return `<label class="discovery-select">${label}
            <select data-filter-${name}>${options.map(([optionValue, text]) =>
                `<option value="${optionValue}" ${optionValue === value ? "selected" : ""}>${text}</option>`).join("")}</select>
        </label>`;
    }

    function moreFilters(filters) {
        const count = filters.amenities.length + (filters.minRating ? 1 : 0);
        const wide = window.matchMedia("(min-width: 901px)").matches;
        return `<details class="discovery-more-filters" ${count || wide ? "open" : ""}>
            <summary>${icon("plus", { size: 16 })}Daha fazla filtre${count ? ` <span class="discovery-filter-count">${count}</span>` : ""}</summary>
            <div class="discovery-more-body">
                <fieldset class="discovery-fieldset">
                    <legend>Olanaklar</legend>
                    <div class="discovery-categories discovery-amenities" data-amenity-controls>${amenityControls(filters.amenities)}</div>
                </fieldset>
                <div class="discovery-selects">
                    ${selectControl("rating", "En düşük puan", RATING_OPTIONS, filters.minRating)}
                </div>
                ${filters.minRating ? `<label class="os-check discovery-include-new">
                    <input type="checkbox" data-include-new ${filters.includeNew ? "checked" : ""}>
                    Yeni işletmeleri de göster (henüz puanlanmamış)
                </label>` : ""}
            </div>
        </details>`;
    }

    // Ana sayfa: solda öneri asistanı, sağda tüm işletmelerin haritası.
    function homeLayout() {
        return `<main class="home-layout discovery-layout home-chat-layout">
            <section class="left-panel discovery-panel home-chat-panel" data-home-chat></section>
            ${mapSection()}
        </main>`;
    }

    let filterEmptyNotice = false;

    function isBusinessOpen(businessId, getOpenStatus) {
        const status = getOpenStatus
            ? getOpenStatus(businessId)
            : state.openStatuses?.get(String(businessId)) || null;
        return status?.isOpen === true;
    }

    function filterMapBusinesses(source, filterKey, options = {}) {
        const base = Array.isArray(source) ? source : [];
        if (!filterKey) return base;
        const hasCampaign = options.hasCampaign || (id => state.campaigns.has(id));
        const getOpenStatus = options.getOpenStatus || (id => state.openStatuses?.get(String(id)) || null);
        if (filterKey === "campaign") return base.filter(item => hasCampaign(item.id));
        if (filterKey === "open") return base.filter(item => isBusinessOpen(item.id, getOpenStatus));
        return base.filter(item => String(item.categoryId) === String(filterKey));
    }

    function buildMapFilterItems(categories = state.categories, businesses = state.businesses) {
        const hasLoaded = Array.isArray(discoveryItems) || (Array.isArray(businesses) && businesses.length > 0);
        const list = Array.isArray(businesses) ? businesses : [];
        const openCount = list.filter(item => isBusinessOpen(item.id)).length;
        const campaignCount = list.filter(item => state.campaigns.has(item.id)).length;
        const pills = [
            { key: "", label: "Tümü", iconHtml: "", count: hasLoaded ? list.length : null },
            { key: "open", label: "Şu an açık", iconHtml: icon("clock", { size: 13 }), count: hasLoaded ? openCount : null },
            { key: "campaign", label: "Kampanyalı", iconHtml: icon("percent", { size: 13 }), count: hasLoaded ? campaignCount : null }
        ];
        for (const category of (categories || [])) {
            const catCount = list.filter(item => item.categoryId === category.id).length;
            pills.push({
                key: String(category.id),
                label: category.name,
                iconHtml: categoryIcon(category, { size: 13 }),
                count: hasLoaded ? catCount : null
            });
        }
        return pills;
    }

    function mapFilterPillsHtml() {
        return buildMapFilterItems().filter(item => item.key !== "8").map(({ key, label, iconHtml, count }) => {
            const active = state.mapFilter === key;
            const countBadge = count == null ? "" : `<span class="map-filter-count">${count}</span>`;
            return `<button type="button" class="map-filter-pill${active ? " active" : ""}" data-map-filter="${escapeHtml(key)}" aria-pressed="${active}">${iconHtml}<span>${escapeHtml(label)}</span>${countBadge}</button>`;
        }).join("");
    }

    function renderMapFilters() {
        const bar = document.querySelector("[data-map-filters]");
        if (!bar) return;
        bar.innerHTML = mapFilterPillsHtml();
    }

    function mapSection() {
        return `<section class="map-section discovery-map-section" aria-label="İşletme haritası">
                <div class="map-frame discovery-map-frame">
                    <div id="discovery-map"></div>
                    <div class="map-floating-filters" data-map-filters role="group" aria-label="Harita hızlı kategori filtreleri">
                        ${mapFilterPillsHtml()}
                    </div>
                    <p class="discovery-map-message" id="discovery-map-message" hidden></p>
                    <div class="map-preview-card" id="discovery-map-preview" hidden></div>
                    <div class="map-bottom-bar">
                        <p class="os-map-legend"><span class="os-legend-dot" aria-hidden="true"></span>Kampanyalı
                            <span class="os-legend-closed"><span class="os-legend-dot os-legend-dot-closed" aria-hidden="true"></span>Kapalı</span>
                            <span class="os-legend-rec" data-legend-rec hidden><span class="os-legend-dot os-legend-dot-rec" aria-hidden="true"></span>Önerilen</span></p>
                        <button type="button" class="map-locate-btn" data-locate>${icon("locate", { size: 15 })}<span>Konumuma dön</span></button>
                    </div>
                </div>
            </section>`;
    }

    function mapFilteredBusinesses() {
        return filterMapBusinesses(state.businesses, state.mapFilter);
    }

    function syncMapFilterPills() {
        document.querySelectorAll("[data-map-filter]").forEach(btn => {
            const active = btn.dataset.mapFilter === state.mapFilter;
            btn.classList.toggle("active", active);
            btn.setAttribute("aria-pressed", String(active));
        });
    }

    function applyMapFilter(filterKey) {
        const nextKey = filterKey !== "" && state.mapFilter === filterKey ? "" : filterKey;
        state.mapFilter = nextKey;
        state.onDutyPharmacies = [];
        if (state.recommended.size && nextKey !== "") {
            state.recommended = new Map();
            const legend = document.querySelector("[data-legend-rec]");
            if (legend) legend.hidden = true;
        }
        syncMapFilterPills();
        const items = mapFilteredBusinesses();
        if (state.selectedId && !items.some(item => item.id === state.selectedId)) {
            state.selectedId = null;
            renderMapPreview(null);
        }
        discoveryMap.setBusinesses?.(items, mapHandlers);
        if (!items.length && (state.businesses || []).length) {
            filterEmptyNotice = true;
            discoveryMap.setMessage("Seçilen harita filtresine uyan işletme bulunamadı.");
        } else if (filterEmptyNotice) {
            filterEmptyNotice = false;
            discoveryMap.setMessage("");
        }
        if (items.length && nextKey !== "") discoveryMap.fitTo?.(items);
    }

    function renderMapPopupHtml(business) {
        if (!business) return "";
        const category = state.categories.find(item => item.id === business.categoryId);
        const photoUrl = getBusinessPhoto(business);
        const district = shortNeighborhood(business.address);
        const dist = businessDistanceText(business);
        const campaign = state.campaigns.get(business.id);
        const status = openStatusBadge(business.id, true);
        const metaLine = [business.categoryName, district, dist].filter(Boolean).map(escapeHtml).join(" · ");
        const hasCoords = Number.isFinite(business.latitude) && Number.isFinite(business.longitude);
        const directionsUrl = hasCoords
            ? `https://www.google.com/maps/dir/?api=1&amp;destination=${(business.localSample || business.approximate)?encodeURIComponent(business.name+" "+business.address+" Ankara"):escapeHtml(business.latitude)+","+escapeHtml(business.longitude)}`
            : "";
        return `<div class="map-popup-card" data-popup-business-id="${business.id}">
            <div class="map-popup-top">
                <a class="map-popup-media" href="/business-detail?id=${business.id}" data-nav aria-label="${escapeHtml(business.name)} işletme detayı">
                    <span class="discovery-card-fallback" aria-hidden="true">${categoryIcon(category, { size: 20 })}</span>
                    <img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(business.name)}" loading="lazy" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
                </a>
                <div class="map-popup-head">
                    <div class="map-popup-title-row">
                        <a class="map-popup-title" href="/business-detail?id=${business.id}" data-nav><strong>${escapeHtml(business.name)}</strong></a>
                        ${business.rating == null
                            ? `<span class="discovery-rating discovery-rating-new">Yeni</span>`
                            : `<span class="discovery-rating" aria-label="Puan ${escapeHtml(business.rating)}">${icon("star", { size: 12 })} ${escapeHtml(business.rating)}</span>`}
                    </div>
                    <span class="map-popup-meta">${metaLine}${verifiedBadge(business, true)}</span>
                </div>
            </div>
            ${(status || campaign) ? `<div class="map-popup-badges">
                ${status}
                ${campaign ? `<span class="os-campaign-chip">${escapeHtml(campaign.discountText || campaign.title)}</span>` : ""}
            </div>` : ""}
            <div class="map-popup-actions">
                ${renderSaveButton(business)}
                ${directionsUrl ? `<a class="outline-button map-popup-directions" data-visit-directions="${business.id}" href="${directionsUrl}" target="_blank" rel="noopener noreferrer">${icon("locate", { size: 14 })}<span>Yol tarifi</span></a>` : ""}
                <a class="primary-button map-popup-detail" href="/business-detail?id=${business.id}" data-nav><span>Detaya git</span>${icon("arrow-right", { size: 14 })}</a>
            </div>
        </div>`;
    }

    function renderMapPreview(business) {
        const card = document.getElementById("discovery-map-preview");
        if (!card) return;
        if (!business) {
            card.hidden = true;
            card.innerHTML = "";
            return;
        }
        const category = state.categories.find(item => item.id === business.categoryId);
        const photoUrl = getBusinessPhoto(business);
        const district = shortNeighborhood(business.address);
        const campaign = state.campaigns.get(business.id);
        const status = openStatusBadge(business.id, false);
        card.innerHTML = `
            <button type="button" class="map-preview-close" data-map-preview-close aria-label="Önizlemeyi kapat">${icon("x", { size: 14 })}</button>
            <div class="map-preview-media">
                <span class="discovery-card-fallback" aria-hidden="true">${categoryIcon(category, { size: 22 })}</span>
                <img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(business.name)}" loading="lazy" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
            </div>
            <div class="map-preview-body">
                <strong>${escapeHtml(business.name)}</strong>
                <span class="map-preview-meta">${business.rating == null ? "Yeni" : `<span class="discovery-rating">${icon("star", { size: 12 })} ${escapeHtml(business.rating)}</span>`} · ${escapeHtml(business.categoryName)}${district ? ` · ${escapeHtml(district)}` : ""}</span>
                <div class="map-preview-badges">
                    ${status}
                    ${campaign ? `<span class="os-campaign-chip">${escapeHtml(campaign.discountText || campaign.title)}</span>` : ""}
                </div>
            </div>
            <div class="map-preview-actions">
                ${renderSaveButton(business)}
                <a class="primary-button map-preview-detail" href="/business-detail?id=${business.id}" data-nav>Detay</a>
            </div>`;
        card.hidden = false;
    }

    // Kategoriler: haritasız katalog. Solda filtreler, sağda işletme kartları; kart detay sayfasını açar.
    function discoveryLayout(isCategoryPage, filters) {
        return `<main class="content-page catalog-page">
            <div class="catalog-wrap">
                <header class="catalog-head">
                    <div>
                        <span class="discovery-eyebrow">Ankara · Çankaya</span>
                        <h1>Mekânları keşfet</h1><p class="yerel-note">Örnek hesaplarda menüler, kampanyalar ve saatler örnektir. Harita konumları yaklaşık, görseller temsilidir.</p>
                        <p>Kafe ve restoranları menü, kampanya veya semte göre keşfet.</p>
                    </div>
                    <div class="catalog-head-controls">
                        <form id="discovery-search" class="catalog-search" role="search">
                            <label class="os-visually-hidden" for="discovery-query">Mekân ara</label>
                            <div class="discovery-search-row">
                                <input id="discovery-query" name="q" type="search" value="${escapeHtml(filters.q)}" placeholder="İsim, kategori veya semt ara" autocomplete="off" aria-keyshortcuts="/">
                                <button class="primary-button" type="submit" aria-label="Ara">${icon("search")}</button>
                            </div>
                        </form>
                        <div class="catalog-sort-control">
                            ${selectControl("sort", "Sırala", SORT_OPTIONS, filters.sort)}
                        </div>
                    </div>
                </header>
                <div class="catalog-body">
                    <aside class="catalog-filters" aria-label="Filtreler">
                        <section class="catalog-filter-group">
                            <h2>Kategori</h2>
                            ${categoryControls(filters.categoryId, isCategoryPage)}
                        </section>
                        <section class="catalog-filter-group">
                            <h2>Göster</h2>
                            <div class="discovery-toggles">
                                <button type="button" class="saved-control saved-filter" data-saved-filter
                                    aria-label="Sadece kaydettiklerim" aria-pressed="${filters.savedOnly}">${icon("bookmark", { size: 16 })}Kaydettiklerim</button>
                                <button type="button" class="saved-control saved-filter" data-campaign-filter
                                    aria-pressed="${filters.campaignOnly}">${icon("percent", { size: 16 })}Kampanyası olanlar</button>
                                <button type="button" class="saved-control saved-filter" data-open-filter
                                    aria-pressed="${filters.openOnly}">${icon("clock", { size: 16 })}Şu an açık</button>
                            </div>
                            <p class="os-muted os-open-hidden-note" data-open-hidden-note hidden></p>
                        </section>
                        ${moreFilters(filters)}
                        <button type="button" class="discovery-clear" data-clear-filters ${hasActiveFilters(filters) ? "" : "hidden"}>Filtreleri temizle</button>
                        <p class="saved-message" data-save-alert role="alert">${store.isAvailable() ? "" : store.unavailableMessage}</p>
                        <p class="feedback-message" data-hide-error role="alert"></p>
                    </aside>
                    <section class="catalog-results" aria-label="İşletmeler">
                        <section class="feedback-card" data-feedback-prompt role="region" aria-label="Gittin mi?" hidden></section>
                        <div class="discovery-results catalog-grid" id="discovery-results" aria-live="polite" aria-busy="true">
                            <span class="sr-only">İşletmeler yükleniyor…</span>
                            <div class="ui-skeleton-card" aria-hidden="true"><div class="ui-skeleton ui-skeleton-media"></div><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div></div>
                            <div class="ui-skeleton-card" aria-hidden="true"><div class="ui-skeleton ui-skeleton-media"></div><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div></div>
                            <div class="ui-skeleton-card" aria-hidden="true"><div class="ui-skeleton ui-skeleton-media"></div><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div></div>
                        </div>
                    </section>
                </div>
            </div>
            <aside class="compare-tray" data-compare-bar aria-live="polite" hidden></aside>
        </main>`;
    }

    function updateCompareUI() {
        for (const btn of document.querySelectorAll("[data-compare-toggle]")) {
            const id = Number(btn.dataset.compareToggle);
            const active = state.compareIds.includes(id);
            btn.setAttribute("aria-pressed", String(active));
            btn.innerHTML = `${active ? icon("check", { size: 13 }) : ""}${active ? "Seçildi" : "Karşılaştır"}`;
        }
        const bar = document.querySelector("[data-compare-bar]");
        if (!bar) return;
        const selected = state.compareIds
            .map(id => state.businesses.find(b => b.id === id))
            .filter(Boolean);
        if (!selected.length) {
            bar.hidden = true;
            bar.innerHTML = "";
            return;
        }
        bar.hidden = false;
        const ready = selected.length === 2;
        bar.innerHTML = `
            <div class="compare-tray-inner">
                <div class="compare-tray-slots">
                    ${selected.map(b => `<span class="compare-slot-chip">
                        <strong>${escapeHtml(b.name)}</strong>
                        <button type="button" class="compare-slot-remove" data-compare-remove="${b.id}" aria-label="${escapeHtml(b.name)} seçimini kaldır">${icon("x", { size: 13 })}</button>
                    </span>`).join("")}
                    ${!ready ? `<span class="compare-slot-empty">+ 1 mekân daha seç</span>` : ""}
                </div>
                <div class="compare-tray-actions">
                    <button type="button" class="outline-button os-small" data-compare-clear>Temizle</button>
                    <button type="button" class="primary-button os-small" data-compare-open ${ready ? "" : "disabled"}>Yan Yana Karşılaştır</button>
                </div>
            </div>`;
    }

    function toggleComparePlace(id) {
        if (!Number.isFinite(id)) return;
        const idx = state.compareIds.indexOf(id);
        if (idx >= 0) {
            state.compareIds.splice(idx, 1);
        } else if (state.compareIds.length >= 2) {
            state.compareIds = [state.compareIds[1], id];
        } else {
            state.compareIds.push(id);
        }
        updateCompareUI();
    }

    async function openCompareModal() {
        if (state.compareIds.length !== 2) return;
        document.querySelector("[data-compare-dialog]")?.remove();
        const dialog = document.createElement("dialog");
        dialog.className = "compare-dialog";
        dialog.dataset.compareDialog = "true";
        dialog.setAttribute("aria-labelledby", "compare-dialog-title");
        dialog.innerHTML = `
            <div class="compare-dialog-head">
                <div>
                    <span class="discovery-eyebrow">Karar Yardımcısı</span>
                    <h2 id="compare-dialog-title">Mekân Karşılaştırma</h2>
                </div>
                <button type="button" class="outline-button os-small" data-compare-close>Kapat</button>
            </div>
            <div class="compare-dialog-body" data-compare-body>
                <p class="os-muted">Karşılaştırma tablosu hazırlanıyor…</p>
            </div>`;
        document.body.appendChild(dialog);
        dialog.addEventListener("close", () => dialog.remove());
        dialog.addEventListener("click", event => {
            if (event.target === dialog || event.target.closest("[data-compare-close]")) {
                dialog.close();
            }
            if (event.target.closest("a[data-nav]")) {
                dialog.close();
            }
        });
        if (typeof dialog.showModal === "function") dialog.showModal();
        else dialog.setAttribute("open", "");

        try {
            const res = await fetch(`/api/businesses/compare?ids=${state.compareIds.join(",")}`, { cache: "no-store" });
            const payload = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(payload.message || "Karşılaştırma yüklenemedi.");
            const [a, b] = payload.items || [];
            if (!a || !b) throw new Error("Karşılaştırma verisi eksik.");
            const matrix = Array.isArray(payload.amenityMatrix) ? payload.amenityMatrix : [];
            const body = dialog.querySelector("[data-compare-body]");
            if (!body) return;

            const userLoc = window.OnerseneBusiness?.currentLocation?.() || null;
            const distA = userLoc && Number.isFinite(a.latitude) ? distanceKm(userLoc, a) : null;
            const distB = userLoc && Number.isFinite(b.latitude) ? distanceKm(userLoc, b) : null;
            const bestRating = (a.rating != null && b.rating != null && a.rating !== b.rating)
                ? (a.rating > b.rating ? a.id : b.id) : null;
            const bestDist = (distA != null && distB != null && Math.abs(distA - distB) > 0.05)
                ? (distA < distB ? a.id : b.id) : null;

            const renderHeaderCell = item => {
                const photo = getBusinessPhoto(item);
                return `<div class="compare-place-head">
                    <img src="${escapeHtml(photo)}" alt="${escapeHtml(item.name)}" loading="lazy" onerror="this.remove()">
                    <div>
                        <span class="discovery-eyebrow">${escapeHtml(item.categoryName)}</span>
                        <h3><a href="/business-detail?id=${item.id}" data-nav>${escapeHtml(item.name)}</a></h3>
                        ${verifiedBadge(item, true)}
                    </div>
                </div>`;
            };

            const renderRating = item => item.rating == null
                ? `<span class="os-muted">Yeni işletme</span>`
                : `<span class="compare-metric${bestRating === item.id ? " is-winner" : ""}">${icon("star", { size: 14 })} <strong>${escapeHtml(item.rating)}</strong>${item.reviewCount ? ` <small>(${item.reviewCount})</small>` : ""}</span>`;

            const renderDist = (item, dKm) => dKm == null
                ? `<span class="os-muted">${escapeHtml(shortNeighborhood(item.address) || item.address)}</span>`
                : `<span class="compare-metric${bestDist === item.id ? " is-winner" : ""}"><strong>${escapeHtml(formatDistance(dKm))}</strong> <small>· ${escapeHtml(shortNeighborhood(item.address))}</small></span>`;

            const renderOpen = item => {
                const st = item.openStatus || { state: "unknown", label: "Saat bilgisi yok" };
                return `<div class="compare-hours-cell">
                    <span class="os-open-badge os-open-${escapeHtml(st.state)}">${escapeHtml(st.label)}</span>
                    <small>${escapeHtml(item.openingHoursSummary)}</small>
                </div>`;
            };

            const renderCampaigns = item => item.campaigns?.length
                ? `<div class="compare-campaigns-cell">${item.campaigns.map(c => `<span class="os-campaign-chip">${icon("percent", { size: 12 })}${escapeHtml(c.discountText ? `${c.discountText} · ${c.title}` : c.title)}</span>`).join("")}</div>`
                : `<span class="os-muted">Aktif kampanya yok</span>`;

            body.innerHTML = `<div class="compare-table-wrap">
                <table class="compare-table">
                    <thead>
                        <tr>
                            <th scope="col" class="compare-row-label">Özellik</th>
                            <th scope="col">${renderHeaderCell(a)}</th>
                            <th scope="col">${renderHeaderCell(b)}</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <th scope="row">Puan</th>
                            <td>${renderRating(a)}</td>
                            <td>${renderRating(b)}</td>
                        </tr>
                        <tr>
                            <th scope="row">Mesafe / Konum</th>
                            <td>${renderDist(a, distA)}</td>
                            <td>${renderDist(b, distB)}</td>
                        </tr>
                        <tr>
                            <th scope="row">Fiyat seviyesi</th>
                            <td><strong>${escapeHtml(a.priceLabel)}</strong></td>
                            <td><strong>${escapeHtml(b.priceLabel)}</strong></td>
                        </tr>
                        <tr>
                            <th scope="row">Çalışma saatleri</th>
                            <td>${renderOpen(a)}</td>
                            <td>${renderOpen(b)}</td>
                        </tr>
                        <tr>
                            <th scope="row">Aktif kampanyalar</th>
                            <td>${renderCampaigns(a)}</td>
                            <td>${renderCampaigns(b)}</td>
                        </tr>
                        <tr>
                            <th scope="row">Olanaklar</th>
                            <td>${matrix.length
                                ? `<ul class="compare-amenity-list">${matrix.map(m => `<li class="${a.amenities.includes(m.key) ? "has-it" : "no-it"}">${a.amenities.includes(m.key) ? icon("check", { size: 13 }) : "—"} <span>${escapeHtml(m.label)}</span></li>`).join("")}</ul>`
                                : `<span class="os-muted">Belirtilmemiş</span>`}</td>
                            <td>${matrix.length
                                ? `<ul class="compare-amenity-list">${matrix.map(m => `<li class="${b.amenities.includes(m.key) ? "has-it" : "no-it"}">${b.amenities.includes(m.key) ? icon("check", { size: 13 }) : "—"} <span>${escapeHtml(m.label)}</span></li>`).join("")}</ul>`
                                : `<span class="os-muted">Belirtilmemiş</span>`}</td>
                        </tr>
                    </tbody>
                </table>
            </div>`;
        } catch (err) {
            const body = dialog.querySelector("[data-compare-body]");
            if (body) body.innerHTML = `<p class="saved-message" role="alert">${escapeHtml(err.message)}</p>`;
        }
    }

    function setResults(items, error) {
        const container = document.getElementById("discovery-results");
        if (!container) return;
        container.removeAttribute("aria-busy");
        if (error) {
            container.innerHTML = `<div class="ui-empty-state discovery-error" role="alert"><span class="ui-empty-icon">${icon("x", { size: 22 })}</span><strong>İşletmeler yüklenemedi</strong><p>Bağlantıyı kontrol edip tekrar deneyin.</p><button type="button" class="outline-button" data-retry>Tekrar dene</button></div>`;
        } else if (!items.length && queryState().savedOnly) {
            container.innerHTML = `<p class="discovery-result-count">0 işletme</p><div class="ui-empty-state"><span class="ui-empty-icon">${icon("bookmark", { size: 22 })}</span><strong>Henüz kaydettiğin bir yer yok</strong><p>Kartlardaki kaydet düğmesiyle beğendiğin mekânları listene ekleyebilirsin.</p><button type="button" class="outline-button" data-clear-filters>Filtreleri temizle</button></div>`;
        } else if (!items.length) {
            container.innerHTML = `<div class="ui-empty-state"><span class="ui-empty-icon">${icon("search", { size: 22 })}</span><strong>Sonuç bulunamadı</strong><p>Seçtiğin filtrelere uyan işletme yok. Başka bir kelime veya kategori deneyebilirsin.</p><button type="button" class="outline-button" data-clear-filters>Filtreleri temizle</button></div>`;
        } else {
            const filters = queryState();
            let cardsHtml;
            if (filters.sort === "distance") {
            const ref = window.OnerseneBusiness?.currentLocation?.() || ANKARA_REF;
            items.sort((a, b) => {
                const da = (Number.isFinite(a.latitude) && Number.isFinite(a.longitude)) ? distanceKm(ref, a) : Infinity;
                const db = (Number.isFinite(b.latitude) && Number.isFinite(b.longitude)) ? distanceKm(ref, b) : Infinity;
                return da - db || a.name.localeCompare(b.name, "tr");
            });
        }
        if (filters.sort === "rating") {
                const rated = items.filter(item => item.rating != null);
                const unrated = items.filter(item => item.rating == null);
                cardsHtml = rated.map(businessCard).join("") + (unrated.length
                    ? `<h2 class="discovery-group-heading">Yeni işletmeler (henüz puanlanmamış)</h2>${unrated.map(businessCard).join("")}`
                    : "");
            } else {
                cardsHtml = items.map(businessCard).join("");
            }
            container.innerHTML = `<p class="discovery-result-count">${items.length} işletme</p>${cardsHtml}`;
        }
        if (!error && hiddenKey) {
            container.insertAdjacentHTML("beforeend", `<button type="button" class="saved-control feedback-hidden-toggle" data-toggle-hidden
                aria-pressed="${showHidden}">${hiddenKey.split(",").length} gizli mekân · ${showHidden ? "Gizle" : "Göster"}</button>`);
        }
        updateCompareUI();
    }

    function clearSelectedBusiness() {
        state.selectedId = null;
        document.querySelectorAll(".discovery-card.selected").forEach(card => card.classList.remove("selected"));
        discoveryMap.selectBusiness(null);
        renderMapPreview(null);
    }

    function selectBusiness(id) {
        const business = state.businesses.find(item => item.id === id);
        if (!business) return;
        state.selectedId = id;
        document.querySelectorAll(".discovery-card").forEach(card =>
            card.classList.toggle("selected", Number(card.dataset.businessId) === id));
        document.querySelector(`.discovery-card[data-business-id="${id}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        const openedPopup = Boolean(discoveryMap.selectBusiness(business));
        renderMapPreview(openedPopup ? null : business);
    }

    const mapHandlers = {
        getIconHtml: business => state.recommended.has(business.id)
            ? `<span class="discovery-pin-rank">${state.recommended.get(business.id)}</span>` : pinIcon(business),
        getClass: business => [
            state.campaigns.has(business.id) ? "has-campaign" : "",
            state.openStatuses?.get(String(business.id))?.isOpen === false ? "is-closed" : "",
            state.recommended.has(business.id) ? "is-recommended" : state.recommended.size ? "is-dimmed" : ""
        ].filter(Boolean).join(" "),
        getPopupHtml: renderMapPopupHtml,
        onSelect: id => {
            if (state.selectedId === id && (discoveryMap.hasPopup?.() || !document.getElementById("discovery-map-preview")?.hidden)) {
                clearSelectedBusiness();
                return;
            }
            selectBusiness(id);
        },
        onDismiss: () => {
            state.selectedId = null;
            renderMapPreview(null);
        }
    };

    // Puanı olmayan yeni işletmeler için tek kural: puan filtresinde varsayılan olarak
    // gösterilirler ("Yeni işletmeleri de göster" kapatılmadıkça); puana göre sıralamada
    // puanlı işletmelerden sonra ayrı "Yeni" grubunda yer alırlar.
    function filterAndSortBusinesses(source, filters, options = {}) {
        const isSaved = options.isSaved || (id => Boolean(store.getSaved(id)));
        const hasCampaign = options.hasCampaign || (id => state.campaigns.has(id));
        const getOpenStatus = options.getOpenStatus || (id => state.openStatuses?.get(String(id)) || null);
        const minRating = Number(filters.minRating) || 0;
        const includeNew = filters.includeNew !== false;
        const items = source.filter(item =>
            (!filters.savedOnly || isSaved(item.id)) && (!filters.campaignOnly || hasCampaign(item.id)) &&
            (!filters.openOnly || isBusinessOpen(item.id, getOpenStatus)) &&
            (filters.amenities || []).every(key => (item.amenities || []).includes(key)) &&
            (!minRating || (item.rating == null ? includeNew : item.rating >= minRating)));
        if (filters.sort === "distance") {
            const ref = options.location || window.OnerseneBusiness?.currentLocation?.() || ANKARA_REF;
            items.sort((a, b) => {
                const da = (Number.isFinite(a.latitude) && Number.isFinite(a.longitude)) ? distanceKm(ref, a) : Infinity;
                const db = (Number.isFinite(b.latitude) && Number.isFinite(b.longitude)) ? distanceKm(ref, b) : Infinity;
                return da - db || a.name.localeCompare(b.name, "tr");
            });
        }
        if (filters.sort === "rating") {
            items.sort((a, b) => {
                if (a.rating == null && b.rating == null) return a.name.localeCompare(b.name, "tr");
                if (a.rating == null) return 1;
                if (b.rating == null) return -1;
                return b.rating - a.rating || a.name.localeCompare(b.name, "tr");
            });
        }
        if (filters.sort === "name") items.sort((a, b) => a.name.localeCompare(b.name, "tr"));
        return items;
    }

    function filteredBusinesses() {
        return filterAndSortBusinesses(discoveryItems, queryState());
    }

    function visibleBusinesses(items) {
        return showHidden ? items : items.filter(item => !store.isHidden(item.id));
    }

    function refreshSavedCards(force = false) {
        const alert = document.querySelector("[data-save-alert]");
        if (!alert) {
            if (discoveryItems && document.getElementById("discovery-map")) {
                state.businesses = visibleBusinesses(discoveryItems);
                renderMapFilters();
                if (force === true) {
                    discoveryMap.setBusinesses?.(mapFilteredBusinesses(), mapHandlers);
                } else if (state.selectedId) {
                    const selected = state.businesses.find(item => item.id === state.selectedId);
                    if (selected) discoveryMap.updatePopup?.(selected);
                }
                const byId = new Map((discoveryItems || []).map(item => [item.id, item]));
                document.querySelectorAll("#discovery-map [data-save-id], #discovery-map-preview [data-save-id]").forEach(button => {
                    const id = Number(button.dataset.saveId);
                    const business = byId.get(id);
                    if (!business) return;
                    const entry = store.getSaved(id);
                    button.disabled = !store.isAvailable();
                    button.setAttribute("aria-label", saveButtonLabel(business, entry));
                    button.setAttribute("aria-pressed", String(Boolean(entry)));
                    button.innerHTML = statusIcon(entry);
                });
            }
            return;
        }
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
            button.innerHTML = statusIcon(entry);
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

    // Only public catalog data, in memory. Coalesce rapid filter changes.
    let catalogSnapshot, catalogPending;
    async function getSnapshot() {
        if (catalogSnapshot && Date.now() - catalogSnapshot.at < 30000) return catalogSnapshot.data;
        if (catalogPending) return catalogPending;
        catalogPending = (async () => {
            for (let attempt = 0; attempt < 2; attempt++) {
                const controller = new AbortController();
                const timer = setTimeout(() => controller.abort(), 3500);
                try {
                    const response = await fetch("/api/discovery-snapshot", {signal: controller.signal, cache: "no-store"});
                    if (!response.ok) throw new Error("Katalog yüklenemedi");
                    const data = await response.json();
                    if (!Array.isArray(data.businesses) || !Array.isArray(data.categories)) throw new Error("Eksik katalog");
                    catalogSnapshot = {at: Date.now(), data};
                    return data;
                } catch (error) {
                    if (attempt) throw error;
                } finally { clearTimeout(timer); }
            }
        })();
        try { return await catalogPending; } finally { catalogPending = null; }
    }

    async function loadCatalog(filters = {}) {
        const data = await getSnapshot();
        const category = filters.categoryId;
        const choices = data.businesses.filter(b => !category || String(b.categoryId) === category);
        const keys = new Set(choices.flatMap(b => b.amenities || []));
        const fold = text => text.toLowerCase().replace(/ı/g, "i").normalize("NFKD").replace(/\p{M}/gu, "");
        const term = fold((filters.q || "").trim());
        return {
            ...data,
            businesses: choices.filter(b => !term || fold([b.name, b.categoryName, b.address].join(" ")).includes(term)),
            amenities: category ? data.amenities.filter(a => keys.has(a.key)) : data.amenities
        };
    }

    function applyCatalog(data) {
        state.categories = data.categories;
        state.amenities = data.amenities;
        state.campaigns = new Map();
        for (const campaign of data.campaigns) {
            if (!state.campaigns.has(campaign.businessId)) state.campaigns.set(campaign.businessId, campaign);
        }
        state.openStatuses = new Map(Object.entries(data.openStatuses || {}));
    }

    function updateUnknownHoursNote() {
        const note = document.querySelector("[data-open-hidden-note]");
        if (!note || !discoveryItems) return;
        const filters = queryState();
        if (!filters.openOnly) {
            note.hidden = true;
            note.textContent = "";
            return;
        }
        const baseline = visibleBusinesses(filterAndSortBusinesses(discoveryItems, { ...filters, openOnly: false }));
        const unknownCount = baseline.filter(item =>
            (state.openStatuses?.get(String(item.id))?.state || "unknown") === "unknown"
        ).length;
        note.hidden = unknownCount === 0;
        note.textContent = unknownCount ? `Saat bilgisi olmayan ${unknownCount} işletme gizlendi.` : "";
    }

    async function refreshOpenStatuses() {
        if (!discoveryItems) return;
        try {
            const response = await fetch("/api/businesses/open-status", { cache: "no-store" });
            if (!response.ok) return;
            const data = await response.json();
            if (data && typeof data === "object") {
                state.openStatuses = new Map(Object.entries(data));
                updateUnknownHoursNote();
                refreshSavedCards(true);
            }
        } catch {
            // Keep last known statuses on transient network error.
        }
    }

    if (typeof setInterval === "function") setInterval(refreshOpenStatuses, 60000);
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) refreshOpenStatuses();
    });

    // Asistanın önerdiği işletmeler haritada sıra numarasıyla öne çıkar, diğerleri soluklaşır.
    function showRecommendations(recommendations) {
        state.onDutyPharmacies = [];
        state.recommended = new Map(recommendations.map((item, index) => [item.business.id, index + 1]));
        if (state.recommended.size && state.mapFilter) {
            state.mapFilter = "";
            syncMapFilterPills();
        }
        const legend = document.querySelector("[data-legend-rec]");
        if (legend) legend.hidden = !state.recommended.size;
        if (!discoveryItems) return; // Harita yüklenince renderHome vurguyu uygular.
        discoveryMap.setBusinesses?.(mapFilteredBusinesses(), mapHandlers);
        fitRecommended();
    }

    function pharmacyPopupHtml(item) {
        const distText = item.distanceKm != null ? formatDistance(item.distanceKm) : "";
        const digits = String(item.phone || "").replace(/\D/g, "");
        const phoneLabel = window.OnersenePharmacies?.formatPhone
            ? window.OnersenePharmacies.formatPhone(item.phone)
            : (item.phone || "");
        return `<div class="discovery-popup-card pharmacy-popup-card">
            <div class="discovery-popup-head">
                <span class="pharmacy-popup-badge">${icon("medical", { size: 12 })} Nöbetçi · ${escapeHtml(item.district || "Ankara")}</span>
                ${distText ? `<span class="discovery-popup-distance">${escapeHtml(distText)}</span>` : ""}
            </div>
            <h3 class="discovery-popup-title">${escapeHtml(item.name)}</h3>
            <p class="discovery-popup-address">${escapeHtml(item.address || "")}</p>
            ${item.note ? `<p class="pharmacy-popup-note">${escapeHtml(item.note)}</p>` : ""}
            <div class="discovery-popup-actions">
                ${digits ? `<a class="outline-button os-small" href="tel:${escapeHtml(digits)}">${icon("phone", { size: 14 })}${escapeHtml(phoneLabel || "Ara")}</a>` : ""}
                <a class="primary-button os-small" href="${escapeHtml(item.mapsUrl || "#")}" target="_blank" rel="noopener noreferrer">${icon("locate", { size: 14 })}Yol tarifi</a>
            </div>
        </div>`;
    }

    const pharmacyMapHandlers = {
        disableClustering: true,
        getClass: item => `pharmacy-map-pin${item._rank === 1 ? " is-closest" : ""}`,
        getIconHtml: item => `<span class="pharmacy-pin-dot">${icon("medical", { size: 13 })}</span><span class="pharmacy-pin-label">${escapeHtml(item.name)}</span>`,
        getPopupHtml: pharmacyPopupHtml,
        onSelect: id => focusOnDutyPharmacy(id),
        onDismiss: () => {
            state.selectedId = null;
        }
    };

    function renderOnDutyPharmaciesOnMap() {
        const items = state.onDutyPharmacies;
        if (!items.length) return;
        discoveryMap.setBusinesses?.(items, pharmacyMapHandlers);
        const fitPoints = [...items];
        const userLoc = window.OnerseneBusiness?.currentLocation?.();
        if (userLoc && Number.isFinite(userLoc.latitude) && Number.isFinite(userLoc.longitude)) {
            discoveryMap.showUser?.(userLoc, false);
            fitPoints.push(userLoc);
        }
        discoveryMap.fitTo?.(fitPoints);
    }

    function showOnDutyPharmacies(items) {
        const mappable = (Array.isArray(items) ? items : [])
            .filter(item => Number.isFinite(item?.latitude) && Number.isFinite(item?.longitude))
            .map((item, idx) => ({ ...item, _rank: idx + 1 }));
        state.onDutyPharmacies = mappable;
        state.selectedId = null;
        renderMapPreview(null);
        if (!mappable.length) {
            if (discoveryItems) {
                discoveryMap.setBusinesses?.(mapFilteredBusinesses(), mapHandlers);
            }
            return;
        }
        state.recommended = new Map();
        const legend = document.querySelector("[data-legend-rec]");
        if (legend) legend.hidden = true;
        if (!discoveryItems) return; // Harita yüklenince renderHome nöbetçi eczaneleri çizer.
        renderOnDutyPharmaciesOnMap();
    }

    function focusOnDutyPharmacy(id) {
        const target = state.onDutyPharmacies.find(item => item.id === id);
        if (!target) return;
        state.selectedId = id;
        discoveryMap.selectBusiness?.(target);
        if (window.matchMedia("(max-width: 900px)").matches) {
            document.querySelector(".discovery-map-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }

    function fitRecommended() {
        const picked = state.businesses.filter(item => state.recommended.has(item.id));
        if (picked.length) discoveryMap.fitTo?.(picked);
    }

    function focusRecommendation(id) {
        selectBusiness(id);
        if (window.matchMedia("(max-width: 900px)").matches) {
            document.querySelector(".discovery-map-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }

    // Konum alınınca (harita ya da sohbetteki "Konumumu paylaş") haritada mavi nokta gösterilir.
    window.addEventListener("onersene:location", event => discoveryMap.showUser?.(event.detail));

    function distanceKm(a, b) {
        const rad = Math.PI / 180;
        const dLat = (b.latitude - a.latitude) * rad;
        const dLng = (b.longitude - a.longitude) * rad;
        const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.latitude * rad) * Math.cos(b.latitude * rad) * Math.sin(dLng / 2) ** 2;
        return 12742 * Math.asin(Math.sqrt(h));
    }

    // Tarayıcıdan konumu ister; fly ise haritayı konuma kaydırır. İzin yoksa Ankara örnek görünümü kalır.
    function locateOnMap(fly) {
        const request = state.request;
        window.OnerseneBusiness.requestLocation().then(here => {
            if (request !== state.request) return;
            discoveryMap.showUser?.(here);
            const nearest = Math.min(...state.businesses.map(item => distanceKm(here, item)));
            discoveryMap.setMessage(nearest > 50 ? "Örnek işletmeler Ankara'da, Ankara Bilim Üniversitesi çevresinde; görmek için haritayı kaydır." : "");
            if (fly) discoveryMap.centerOn?.(here);
        }).catch(() => {
            if (request !== state.request) return;
            discoveryMap.setMessage("Konum izni verilmedi. Ankara örnek görünümü açık.");
        });
    }

    function toggleAdmin(button) {
        const host = document.getElementById("home-admin");
        if (!host || store.currentUser()?.role !== "admin") return;
        const opening = host.hidden;
        if (opening) window.OnerseneAdmin.renderAdmin(host);
        else host.replaceChildren();
        host.hidden = !opening;
        button.setAttribute("aria-expanded", String(opening));
        button.querySelector("span").textContent = opening ? "Haritaya dön" : "Yönetici Paneli";
        if (!opening) window.dispatchEvent(new Event("resize"));
    }

    async function renderHome(openAdmin = false) {
        const request = ++state.request;
        state.selectedId = null;
        state.mapFilter = "";
        filterEmptyNotice = false;
        state.recommended = new Map();
        state.onDutyPharmacies = [];
        discoveryItems = null;
        discoveryMap.clear();
        const admin = store.currentUser()?.role === "admin";
        shell((admin ? '<div id="home-admin" hidden></div>' : "") + homeLayout(), "home");
        if (admin && openAdmin) toggleAdmin(document.querySelector("[data-home-admin]"));
        leaveAccount = window.OnerseneBusiness.mountChat(document.querySelector("[data-home-chat]"),
            { onResults: showRecommendations, onFocus: focusRecommendation, onPharmacies: showOnDutyPharmacies, onFocusPharmacy: focusOnDutyPharmacy });
        try {
            const data = await loadCatalog();
            if (request !== state.request) return;
            applyCatalog(data);
            discoveryItems = data.businesses;
            state.businesses = visibleBusinesses(data.businesses);
            renderMapFilters();
            const known = window.OnerseneBusiness.currentLocation();
            discoveryMap.render(mapFilteredBusinesses(), mapHandlers,
                known ? { center: [known.longitude, known.latitude], zoom: 13 } : null);
            discoveryMap.showUser?.(known);
            if (state.onDutyPharmacies.length) {
                renderOnDutyPharmaciesOnMap();
            } else {
                fitRecommended();
            }
            const focus = queryState().focus;
            const focused = focus && state.businesses.some(item => item.id === focus);
            if (focused) selectBusiness(focus);
            // Konum her açılışta tazelenir; ?focus=, öneri ya da nöbetçi eczane varsa harita onlarda kalır.
            locateOnMap(!focused && !state.recommended.size && !state.onDutyPharmacies.length);
        } catch (error) {
            if (request !== state.request) return;
            discoveryMap.setMessage("İşletmeler yüklenemedi.");
            const message = document.getElementById("discovery-map-message");
            if (message) {
                const retry = document.createElement("button");
                retry.className = "outline-button";
                retry.textContent = "Tekrar dene";
                retry.onclick = () => renderHome(openAdmin);
                message.append(" ", retry);
            }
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
        state.recommended = new Map();
        shell(discoveryLayout(isCategoryPage, filters), "categories");
        leaveAccount = window.OnerseneFeedback.mountPrompt(document.querySelector("[data-feedback-prompt]"));
        try {
            const data = await loadCatalog(filters);
            if (request !== state.request) return;
            applyCatalog(data);
            discoveryItems = data.businesses;
            // Kategori değişince artık bu kategoride bulunmayan olanak seçimlerini temizle ve URL'yi güncelle.
            const validAmenityKeys = new Set(state.amenities.map(item => item.key));
            const prunedAmenities = filters.amenities.filter(key => validAmenityKeys.has(key));
            if (prunedAmenities.length !== filters.amenities.length) {
                filters.amenities = prunedAmenities;
                history.replaceState(history.state, "", discoveryUrl({ amenities: prunedAmenities }));
                const count = prunedAmenities.length + (filters.minRating ? 1 : 0) + (filters.sort ? 1 : 0);
                const summary = document.querySelector(".discovery-more-filters > summary");
                if (summary) {
                    summary.innerHTML = `${icon("plus", { size: 16 })}Daha fazla filtre${count ? ` <span class="discovery-filter-count">${count}</span>` : ""}`;
                }
                const clearButton = document.querySelector("[data-clear-filters]");
                if (clearButton) clearButton.hidden = !hasActiveFilters(filters);
            }
            const filtered = filteredBusinesses();
            hiddenKey = filtered.filter(item => store.isHidden(item.id)).map(item => item.id).join(",");
            state.businesses = visibleBusinesses(filtered);
            document.querySelector(".discovery-categories")?.replaceWith(
                document.createRange().createContextualFragment(categoryControls(filters.categoryId, isCategoryPage))
            );
            const amenityBox = document.querySelector("[data-amenity-controls]");
            if (amenityBox) amenityBox.innerHTML = amenityControls(filters.amenities);
            updateUnknownHoursNote();
            setResults(state.businesses);
        } catch (error) {
            if (request !== state.request) return;
            state.businesses = [];
            setResults([], error);
        }
    }

    function detailContent(business, returnTo) {
        const category = state.categories.find(item => item.id === business.categoryId);
        const saved = Boolean(store.getSaved(business.id));
        const hasPhoto = Boolean(business.coverPhoto);
        return `<main class="content-page discovery-detail-page">
            <div class="content-wrap discovery-detail-wrap">
                <a href="${escapeHtml(returnTo)}" data-back class="outline-button">${icon("arrow-left", { size: 18 })}Keşfe dön</a>
                <article class="panel discovery-detail-card detail-redesigned">
                    <div class="detail-hero-grid${hasPhoto ? " has-photo" : ""}">
                        <div class="detail-hero-media">
                            ${hasPhoto
                                ? `<img class="discovery-detail-photo" src="${escapeHtml(business.coverPhoto)}" alt="${escapeHtml(business.name)}">`
                                : `<div class="detail-mini-map" id="detail-mini-map" aria-label="İşletme konumu haritası">
                                    <div class="detail-mini-fallback">${categoryIcon(category, { size: 28 })}<span>${escapeHtml(business.categoryName)}</span></div>
                                </div>`}
                        </div>
                        <div class="detail-hero-info">
                            <span class="discovery-eyebrow">${escapeHtml(business.categoryName)} · Ankara</span>
                            <h1>${escapeHtml(business.name)}</h1>
                            <p class="discovery-detail-meta">${business.rating == null ? "Yeni işletme" : `${icon("star", { size: 15 })} ${escapeHtml(business.rating)}`}${verifiedBadge(business)}</p>
                            ${business.description ? `<p class="detail-description">${escapeHtml(business.description)}</p>` : ""}
                            <p class="detail-address-row">${icon("pin", { size: 16 })}<span>${escapeHtml(business.address)}</span></p>
                            <div class="detail-action-bar">
                                <button type="button" class="saved-control detail-save-btn" data-save-id="${business.id}" aria-pressed="${saved}">${icon("bookmark", { size: 16 })}<span>${saved ? "Kaydedildi" : "Kaydet"}</span></button>
                                <a class="saved-control saved-directions" data-visit-directions="${business.id}" href="https://www.google.com/maps/dir/?api=1&amp;destination=${(business.localSample || business.approximate)?encodeURIComponent(business.name+" "+business.address+" Ankara"):escapeHtml(business.latitude)+","+escapeHtml(business.longitude)}" target="_blank" rel="noopener noreferrer">${icon("locate", { size: 16 })}Yol tarifi al</a>
                                <button type="button" class="saved-control detail-share-btn" data-share-business="${business.id}" data-share-title="${escapeHtml(business.name)}">${icon("compass", { size: 16 })}<span>Paylaş</span></button>
                                <a class="primary-button" href="/?focus=${business.id}" data-nav>${icon("pin", { size: 16 })}Haritada gör</a>
                            </div>
                        </div>
                    </div>
                    <div class="detail-sections">
                        <div class="os-detail-extras" data-business-extras></div>
                        <section class="saved-detail" data-saved-detail aria-label="Mekân kaydı"></section>
                        <section class="feedback-detail" data-feedback-detail aria-label="Mekânı değerlendir"></section>
                    </div>
                </article>
            </div>
        </main>`;
    }

    function detailMiniMapStyle(themeName = theme()) {
        return themeName === "dark"
            ? (window.DiscoveryMap?.DARK_STYLE || "https://tiles.openfreemap.org/styles/dark")
            : "https://tiles.openfreemap.org/styles/liberty";
    }

    function mountDetailMiniMap(business) {
        const container = document.getElementById("detail-mini-map");
        if (!container || !window.maplibregl || !Number.isFinite(business.latitude) || !Number.isFinite(business.longitude)) {
            return () => {};
        }
        try {
            const mini = new window.maplibregl.Map({
                container,
                style: detailMiniMapStyle(),
                center: [business.longitude, business.latitude],
                zoom: 15,
                interactive: false,
                attributionControl: false
            });
            const pin = document.createElement("div");
            pin.className = "discovery-pin selected";
            pin.innerHTML = pinIcon(business);
            new window.maplibregl.Marker({ element: pin, anchor: "bottom" })
                .setLngLat([business.longitude, business.latitude])
                .addTo(mini);
            container.querySelector(".detail-mini-fallback")?.remove();
            const onTheme = event => {
                if (typeof mini.setStyle === "function") {
                    try {
                        mini.setStyle(detailMiniMapStyle(event?.detail?.theme));
                    } catch {
                        // Ignore style errors during teardown.
                    }
                }
            };
            window.addEventListener("onersene:theme", onTheme);
            return () => {
                window.removeEventListener("onersene:theme", onTheme);
                mini.remove();
            };
        } catch {
            return () => {};
        }
    }

    async function renderDetail() {
        const request = ++state.request;
        discoveryMap.clear();
        const returnTo = history.state?.returnTo || "/";
        const idText = new URLSearchParams(location.search).get("id");
        const id = Number(idText);
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><a href="${escapeHtml(returnTo)}" data-back class="outline-button">${icon("arrow-left", { size: 18 })}Keşfe dön</a><div class="panel ui-skeleton-detail" aria-busy="true"><span class="sr-only">İşletme yükleniyor…</span><div class="ui-skeleton ui-skeleton-banner" aria-hidden="true"></div><div class="ui-skeleton ui-skeleton-title" aria-hidden="true"></div><div class="ui-skeleton ui-skeleton-text" aria-hidden="true"></div><div class="ui-skeleton ui-skeleton-text short" aria-hidden="true"></div></div></div></main>`);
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
            const leaveMiniMap = business.coverPhoto ? () => {} : mountDetailMiniMap(business);
            const leaveDetail = window.OnerseneAccount.mountDetail(document.querySelector("[data-saved-detail]"), business.id);
            const leaveFeedback = window.OnerseneFeedback.mountDetail(document.querySelector("[data-feedback-detail]"), business.id);
            const leaveExtras = window.OnerseneBusiness.mountExtras(document.querySelector("[data-business-extras]"), business.id);
            leaveAccount = () => { leaveMiniMap(); leaveDetail(); leaveFeedback(); leaveExtras(); };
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
            "/auth": "Giriş ve kayıt", "/reset-password": "Şifre sıfırlama", "/profile": "Profil", "/profile.html": "Profil",
            "/business-profile": "İşletme paneli", "/business-campaigns": "Kampanya yönetimi",
            "/menu": "Menü yönetimi", "/ai-chat": "Yeri sohbeti", "/campaigns": "Kampanyalar"
        };
        const name = names[location.pathname] || "Bu sayfa";
        shell(`<main class="content-page discovery-detail-page"><div class="content-wrap discovery-detail-wrap"><div class="panel discovery-status"><span class="discovery-eyebrow">Önersene · İlk aşama</span><h1>${escapeHtml(name)} yakında</h1><p>Bu özellik demo sürümünde henüz kullanılmıyor. Şimdilik örnek mekânları keşfedebilirsiniz.</p><a class="primary-button" href="/" data-nav>Keşfe dön</a></div></div></main>`);
    }

    const USER_ONLY = new Set(["/", "/categories", "/campaigns", "/ai-chat"]);

    function adminWorkspace() {
        const user = store.currentUser();
        return user?.role === "admin" && user.adminOnly === true;
    }

    function renderAdminWorkspace() {
        ++state.request;
        discoveryMap.clear();
        if (location.pathname !== "/" || location.search) history.replaceState({}, "", "/");
        document.title = "Yönetici Paneli · Önersene";
        app.innerHTML = `<div class="app-shell" data-admin-workspace>
            <header class="topbar">
                ${brand()}
                <button type="button" class="outline-button os-small" data-admin-signout>Çıkış yap</button>
            </header>
            <div role="alert" class="saved-message" data-admin-session-error></div>
            <div data-admin-content></div>
        </div>`;
        const button = app.querySelector("[data-admin-signout]");
        button.addEventListener("click", async () => {
            button.disabled = true;
            try {
                await store.logout();
            } catch {
                button.disabled = false;
                app.querySelector("[data-admin-session-error]").textContent = "Çıkış yapılamadı. Tekrar dene.";
            }
        });
        window.OnerseneAdmin.renderAdmin(app.querySelector("[data-admin-content]"));
    }

    function route() {
        if (!["/", "/categories", "/search"].includes(location.pathname)) catalogSnapshot = null;
        leaveAccount?.();
        leaveAccount = null;
        if (adminWorkspace()) return renderAdminWorkspace();
        document.title = "Önersene";
        // Business accounts manage their place; the visitor map and assistant are for users.
        if (isBusinessUser() && USER_ONLY.has(location.pathname)) {
            history.replaceState({}, "", "/panel");
        }
        // Öneri asistanı artık ana sayfada; eski adres oraya yönlenir.
        if (location.pathname === "/ai-chat") history.replaceState({}, "", "/");
        const businessRoute = window.OnerseneBusiness.routes[location.pathname];
        if (businessRoute) {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = businessRoute();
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
        if (location.pathname === "/reset-password") {
            ++state.request;
            discoveryMap.clear();
            return window.OnerseneAccount.renderResetPassword();
        }
        if (location.pathname === "/admin") {
            const admin = store.currentUser()?.role === "admin";
            history.replaceState({}, "", "/");
            if (isBusinessUser()) return route();
            return renderHome(admin);
        }
        if (location.pathname === "/profile" || location.pathname === "/profile.html") {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = window.OnerseneAccount.renderProfile();
            return;
        }
        if (location.pathname === "/business-detail") return renderDetail();
        if (location.pathname === "/pharmacies" && window.OnersenePharmacies?.render) {
            ++state.request;
            discoveryMap.clear();
            leaveAccount = window.OnersenePharmacies.render();
            return;
        }
        if (location.pathname === "/") return renderHome();
        if (location.pathname === "/categories") {
            const filters = queryState();
            if (filters.categoryId === "8" || /eczane/i.test(filters.q)) return replaceRoute("/pharmacies");
            return renderDiscovery(true);
        }
        return renderSoon();
    }

    function navigate(url, detail = false) {
        const destination = new URL(url, location.origin);
        if (destination.pathname + destination.search === location.pathname + location.search) return;
        const pathChanged = destination.pathname !== location.pathname;
        const stateForHistory = detail ? { returnTo: location.pathname + location.search } : {};
        history.pushState(stateForHistory, "", destination.pathname + destination.search);
        route();
        if (pathChanged) window.scrollTo({ top: 0, behavior: "instant" });
    }

    function replaceRoute(url) {
        history.replaceState({}, "", url);
        route();
        window.scrollTo({ top: 0, behavior: "instant" });
    }

    window.OnerseneDiscovery = {
        shell,
        escapeHtml,
        navigate,
        categoryIcon,
        replaceRoute,
        filterAndSortBusinesses,
        filterMapBusinesses,
        buildMapFilterItems,
        renderMapPopupHtml,
        getBusinessPhoto,
        getCampaignPhoto,
        formatDistance,
        shortNeighborhood,
        isBusinessOpen,
        getOpenStatus: id => state.openStatuses?.get(String(id)) || null
    };

    document.addEventListener("keydown", event => {
        if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey) {
            const active = document.activeElement;
            const editable = active && (
                active.tagName === "INPUT" ||
                active.tagName === "TEXTAREA" ||
                active.tagName === "SELECT" ||
                active.isContentEditable
            );
            if (!editable) {
                const target = document.getElementById("discovery-query") || document.getElementById("os-chat-input");
                if (target) {
                    event.preventDefault();
                    target.focus();
                    if (target.tagName === "INPUT" && typeof target.select === "function") target.select();
                    return;
                }
            }
        }
        if (event.key === "Escape" && document.querySelector('[data-place-menu][aria-expanded="true"]')) {
            event.preventDefault();
            closePlaceMenu(true);
            return;
        }
        if (event.key === "Escape" && state.selectedId !== null && document.getElementById("discovery-map")) {
            event.preventDefault();
            clearSelectedBusiness();
        }
    });

    document.addEventListener("click", event => {
        const compareBtn = event.target.closest("[data-compare-toggle]");
        if (compareBtn) {
            toggleComparePlace(Number(compareBtn.dataset.compareToggle));
            return;
        }
        const compareRemove = event.target.closest("[data-compare-remove]");
        if (compareRemove) {
            toggleComparePlace(Number(compareRemove.dataset.compareRemove));
            return;
        }
        if (event.target.closest("[data-compare-clear]")) {
            state.compareIds = [];
            updateCompareUI();
            return;
        }
        if (event.target.closest("[data-compare-open]")) {
            openCompareModal();
            return;
        }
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
        const adminButton = event.target.closest("[data-home-admin]");
        if (adminButton) return toggleAdmin(adminButton);
        const link = event.target.closest("a[data-nav], a[data-back]");
        if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey && event.button === 0) {
            event.preventDefault();
            const opened = document.querySelector('[data-home-admin][aria-expanded="true"]');
            if (opened && link.getAttribute("href") === "/") return toggleAdmin(opened);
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
                document.createRange().createContextualFragment(`<button class="icon-button discovery-theme-button" type="button" data-theme-toggle aria-label="${next === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}" title="${next === "dark" ? "Açık tema" : "Koyu tema"}">${icon(next === "dark" ? "sun" : "moon")}</button>`)
            );
            discoveryMap.setTheme?.(next);
            if (typeof window.CustomEvent === "function" && typeof window.dispatchEvent === "function") {
                window.dispatchEvent(new CustomEvent("onersene:theme", { detail: { theme: next } }));
            }
            return;
        }
        const amenityButton = event.target.closest("[data-amenity]");
        if (amenityButton) {
            const key = amenityButton.dataset.amenity;
            const current = queryState().amenities;
            navigate(discoveryUrl({ amenities: current.includes(key) ? current.filter(item => item !== key) : [...current, key] }));
            document.querySelector(`[data-amenity="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
            return;
        }
        const categoryButton = event.target.closest("[data-category]");
        if (categoryButton) {
            navigate(discoveryUrl({ categoryId: categoryButton.dataset.category }));
            return;
        }
        if (event.target.closest("[data-campaign-filter]")) {
            navigate(discoveryUrl({ campaignOnly: !queryState().campaignOnly }));
            document.querySelector("[data-campaign-filter]")?.focus({ preventScroll: true });
            return;
        }
        if (event.target.closest("[data-open-filter]")) {
            navigate(discoveryUrl({ openOnly: !queryState().openOnly }));
            document.querySelector("[data-open-filter]")?.focus({ preventScroll: true });
            return;
        }
        if (event.target.closest("[data-saved-filter]")) {
            navigate(discoveryUrl({ savedOnly: !queryState().savedOnly }));
            document.querySelector("[data-saved-filter]")?.focus({ preventScroll: true });
            return;
        }
        if (event.target.closest("[data-clear-filters]")) {
            navigate(location.pathname);
            return;
        }
        const shareButton = event.target.closest("[data-share-business]");
        if (shareButton) {
            const id = shareButton.dataset.shareBusiness;
            const title = shareButton.dataset.shareTitle || "Önersene";
            const shareUrl = `${location.origin}/business-detail?id=${encodeURIComponent(id)}`;
            const label = shareButton.querySelector("span");
            const showCopied = () => {
                if (!label) return;
                label.textContent = "Bağlantı kopyalandı";
                if (typeof setTimeout === "function") {
                    setTimeout(() => { label.textContent = "Paylaş"; }, 2200);
                }
            };
            if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
                navigator.share({ title: `${title} · Önersene`, url: shareUrl }).catch(() => {});
            } else if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
                navigator.clipboard.writeText(shareUrl).then(showCopied).catch(() => {});
            } else {
                showCopied();
            }
            return;
        }
        const saveButton = event.target.closest("[data-save-id]");
        if (saveButton) {
            toggleSavedCard(saveButton);
            return;
        }
        if (event.target.closest("[data-retry]")) {
            route();
            return;
        }
        if (event.target.closest("[data-map-preview-close]")) {
            clearSelectedBusiness();
            return;
        }
        const mapFilterBtn = event.target.closest("[data-map-filter]");
        if (mapFilterBtn) {
            applyMapFilter(mapFilterBtn.dataset.mapFilter);
            return;
        }
        if (event.target.closest("[data-locate]")) {
            locateOnMap(true);
        }
    });

    document.addEventListener("submit", event => {
        if (event.target.id !== "discovery-search") return;
        event.preventDefault();
        navigate(discoveryUrl({ q: document.getElementById("discovery-query").value }));
    });
    document.addEventListener("change", event => {
        if (event.target.matches("[data-include-new]")) {
            navigate(discoveryUrl({ includeNew: event.target.checked }));
            document.querySelector("[data-include-new]")?.focus({ preventScroll: true });
            return;
        }
        const select = event.target.closest("[data-filter-rating], [data-filter-sort]");
        if (!select) return;
        navigate(discoveryUrl(select.hasAttribute("data-filter-rating") ? { minRating: select.value } : { sort: select.value }));
        document.querySelector(select.hasAttribute("data-filter-rating") ? "[data-filter-rating]" : "[data-filter-sort]")?.focus({ preventScroll: true });
    });
    if (typeof window.matchMedia === "function") {
        const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
        systemDark?.addEventListener?.("change", event => {
            if ((document.documentElement.getAttribute("data-theme-preference") || "system") !== "system") return;
            const next = event.matches ? "dark" : "light";
            document.documentElement.setAttribute("data-theme", next);
            document.documentElement.style.colorScheme = next;
            discoveryMap.setTheme?.(next);
            if (typeof window.CustomEvent === "function" && typeof window.dispatchEvent === "function") {
                window.dispatchEvent(new CustomEvent("onersene:theme", { detail: { theme: next } }));
            }
        });
    }
    window.addEventListener("popstate", route);
    // Wait for the session so the first screen already knows the account type.
    document.addEventListener("DOMContentLoaded", () => store.ready().finally(route));
    store.subscribe(() => {
        const role = store.currentUser()?.role || null;
        if (document.querySelector("[data-admin-workspace]") && !adminWorkspace()) {
            return replaceRoute("/auth?role=admin");
        }
        // The sign-in screen moves on by itself after a login.
        if (document.querySelector(".bottom-nav") && role !== navRole && location.pathname !== "/auth") route();
    });
})();

/* yerel20 */
