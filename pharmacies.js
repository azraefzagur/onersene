/* Ankara daily on-duty pharmacies (Nöbetçi Eczaneler) screen with location sorting and map. */
(() => {
    const { shell, escapeHtml, formatDistance } = window.OnerseneDiscovery;
    const icon = window.OnerseneIcons.icon;
    const ANKARA_CENTER = [32.8458, 39.924];
    const POPULAR_DISTRICTS = [
        "Çankaya", "Yenimahalle", "Keçiören", "Etimesgut",
        "Mamak", "Altındağ", "Sincan", "Gölbaşı", "Pursaklar"
    ];

    const state = {
        request: 0,
        data: null,
        selectedId: null,
        district: "",
        query: "",
        location: readSavedLocation(),
        locating: false,
        locationError: "",
        map: null
    };

    function readSavedLocation() {
        const fromBusiness = window.OnerseneBusiness?.currentLocation?.();
        if (fromBusiness && Number.isFinite(fromBusiness.latitude) && Number.isFinite(fromBusiness.longitude)) {
            return fromBusiness;
        }
        try {
            const saved = JSON.parse(sessionStorage.getItem("onersene_location") || "null");
            if (saved && Number.isFinite(saved.latitude) && Number.isFinite(saved.longitude)) {
                return saved;
            }
        } catch {
            // Private browsing or blocked storage.
        }
        return null;
    }

    function saveLocation(coords) {
        state.location = coords;
        try {
            sessionStorage.setItem("onersene_location", JSON.stringify(coords));
        } catch {
            // Ignore storage errors.
        }
        if (typeof window.CustomEvent === "function" && typeof window.dispatchEvent === "function") {
            window.dispatchEvent(new CustomEvent("onersene:location", { detail: coords }));
        }
    }

    function normalizeTr(value) {
        return String(value || "")
            .replace(/İ/g, "i")
            .replace(/I/g, "ı")
            .toLowerCase()
            .replace(/ı/g, "i")
            .normalize("NFKD")
            .replace(/[\u0300-\u036f]/g, "");
    }

    function formatTurkishDate(isoDate) {
        if (!isoDate) return "";
        const [y, m, d] = isoDate.split("-").map(Number);
        if (!y || !m || !d) return isoDate;
        try {
            const dt = new Date(Date.UTC(y, m - 1, d, 12, 0, 0));
            return new Intl.DateTimeFormat("tr-TR", {
                day: "numeric",
                month: "long",
                year: "numeric",
                weekday: "long",
                timeZone: "UTC"
            }).format(dt);
        } catch {
            return `${String(d).padStart(2, "0")}.${String(m).padStart(2, "0")}.${y}`;
        }
    }

    function formatPhone(raw) {
        const digits = String(raw || "").replace(/\D/g, "");
        if (digits.length === 11 && digits.startsWith("0")) {
            return `${digits.slice(0, 4)} ${digits.slice(4, 7)} ${digits.slice(7, 9)} ${digits.slice(9)}`;
        }
        if (digits.length === 10) {
            return `0${digits.slice(0, 3)} ${digits.slice(3, 6)} ${digits.slice(6, 8)} ${digits.slice(8)}`;
        }
        return raw || "";
    }

    function telHref(raw) {
        const digits = String(raw || "").replace(/\D/g, "");
        return digits ? `tel:${digits}` : "";
    }

    function filteredItems() {
        const items = state.data?.items || [];
        const distNorm = normalizeTr(state.district);
        const queryNorm = normalizeTr(state.query.trim());
        return items.filter(item => {
            if (distNorm && normalizeTr(item.district) !== distNorm) return false;
            if (queryNorm) {
                const hay = normalizeTr(`${item.name} ${item.district} ${item.address} ${item.note || ""}`);
                if (!hay.includes(queryNorm)) return false;
            }
            return true;
        });
    }

    function popupHtml(item) {
        const distLabel = item.distanceKm != null ? formatDistance(item.distanceKm) : "";
        const tel = telHref(item.phone);
        return `<div class="discovery-popup-card pharmacy-popup-card">
            <div class="discovery-popup-head">
                <span class="pharmacy-popup-badge">${icon("medical", { size: 12 })} Nöbetçi · ${escapeHtml(item.district)}</span>
                ${distLabel ? `<span class="discovery-popup-distance">${escapeHtml(distLabel)}</span>` : ""}
            </div>
            <h3 class="discovery-popup-title">${escapeHtml(item.name)}</h3>
            <p class="discovery-popup-address">${escapeHtml(item.address)}</p>
            ${item.note ? `<p class="pharmacy-popup-note">${escapeHtml(item.note)}</p>` : ""}
            <div class="discovery-popup-actions">
                ${tel ? `<a class="outline-button os-small" href="${escapeHtml(tel)}">${icon("phone", { size: 14 })}Ara</a>` : ""}
                <a class="primary-button os-small" href="${escapeHtml(item.mapsUrl)}" target="_blank" rel="noopener noreferrer">${icon("locate", { size: 14 })}Yol tarifi</a>
            </div>
        </div>`;
    }

    function destroyMap() {
        if (state.map) {
            state.map.clear();
            state.map = null;
        }
    }

    function mountMap(items) {
        const container = document.getElementById("pharmacy-map");
        if (!container || !window.DiscoveryMap) return;
        const isUserLoc = state.data?.locationSource === "user";
        const mappable = items
            .filter(item => Number.isFinite(item.latitude) && Number.isFinite(item.longitude))
            .map((item, idx) => ({
                ...item,
                _rank: idx + 1,
                categoryName: "Nöbetçi Eczane",
                categoryId: 8
            }));
        const handlers = {
            disableClustering: true,
            getClass: item => `pharmacy-map-pin${item._rank === 1 && isUserLoc ? " is-closest" : ""}`,
            getIconHtml: item => `<span class="pharmacy-pin-dot">${icon("medical", { size: 13 })}</span><span class="pharmacy-pin-label">${escapeHtml(item.name)}</span>`,
            getPopupHtml: popupHtml,
            onSelect: id => {
                const target = mappable.find(item => item.id === id);
                selectPharmacy(id, true);
                if (target) state.map?.selectBusiness?.(target);
            },
            onDismiss: () => selectPharmacy(null, false)
        };
        if (!state.map) {
            state.map = window.DiscoveryMap.create({
                containerId: "pharmacy-map",
                messageId: "pharmacy-map-message",
                defaultCenter: state.location
                    ? [state.location.longitude, state.location.latitude]
                    : ANKARA_CENTER,
                defaultZoom: state.location ? 12.2 : 11.5,
                selectZoom: 14.5
            });
            state.map.render(mappable, handlers, {
                center: state.location
                    ? [state.location.longitude, state.location.latitude]
                    : ANKARA_CENTER,
                zoom: state.location ? 12.2 : 11.5
            });
        } else {
            state.map.setBusinesses(mappable, handlers);
        }
        if (state.location) {
            state.map.showUser(state.location, false);
        }
        if (!state.selectedId && mappable.length) {
            const fitSubset = state.location ? mappable.slice(0, 6) : mappable.slice(0, 12);
            const fitPoints = state.location ? [...fitSubset, state.location] : fitSubset;
            state.map.fitTo(fitPoints);
        }
    }

    function selectPharmacy(id, scrollCard = false) {
        state.selectedId = id;
        document.querySelectorAll("[data-pharmacy-card]").forEach(el => {
            const active = Number(el.dataset.pharmacyCard) === id;
            el.classList.toggle("is-selected", active);
            if (active && scrollCard) {
                el.scrollIntoView({ behavior: "smooth", block: "nearest" });
            }
        });
    }

    function renderCardsHtml(items) {
        if (!items.length) {
            return `<div class="ui-empty-state">
                <span class="pharmacy-empty-icon">${icon("medical", { size: 28 })}</span>
                <h2>Eşleşen nöbetçi eczane bulunamadı</h2>
                <p>İlçe filtresini veya arama terimini temizleyerek Ankara genelindeki tüm nöbetçi eczaneleri görebilirsin.</p>
                <button type="button" class="outline-button" data-pharmacy-reset>Filtreleri temizle</button>
            </div>`;
        }
        const isUserLoc = state.data?.locationSource === "user";
        return items.map((item, idx) => {
            const distText = item.distanceKm != null ? formatDistance(item.distanceKm) : "";
            const tel = telHref(item.phone);
            const isClosest = idx === 0 && isUserLoc && !state.district && !state.query.trim();
            const isSelected = state.selectedId === item.id;
            const hasCoords = Number.isFinite(item.latitude) && Number.isFinite(item.longitude);
            return `<article class="pharmacy-card${isSelected ? " is-selected" : ""}${isClosest ? " is-closest" : ""}" data-pharmacy-card="${item.id}">
                <div class="pharmacy-card-head">
                    <div class="pharmacy-card-badges">
                        <span class="pharmacy-duty-badge">${icon("medical", { size: 12 })} Nöbetçi</span>
                        <span class="pharmacy-district-pill">${escapeHtml(item.district)}</span>
                        ${isClosest ? `<span class="pharmacy-closest-pill">En yakın</span>` : ""}
                    </div>
                    ${distText ? `<span class="pharmacy-distance-badge" title="${isUserLoc ? "Konumuna kuş uçuşu mesafe" : "Ankara merkezine mesafe"}">${icon("pin", { size: 13 })}${escapeHtml(distText)}</span>` : ""}
                </div>
                <h2 class="pharmacy-card-title">${escapeHtml(item.name)}</h2>
                <p class="pharmacy-card-address">${escapeHtml(item.address)}</p>
                ${item.note ? `<p class="pharmacy-card-note">${icon("compass", { size: 14 })}<span>${escapeHtml(item.note)}</span></p>` : ""}
                <div class="pharmacy-card-actions">
                    ${tel ? `<a class="outline-button os-small pharmacy-call-btn" href="${escapeHtml(tel)}">${icon("phone", { size: 14 })}<span>${escapeHtml(formatPhone(item.phone))}</span></a>` : ""}
                    <a class="primary-button os-small" href="${escapeHtml(item.mapsUrl)}" target="_blank" rel="noopener noreferrer">${icon("locate", { size: 14 })}<span>Yol tarifi</span></a>
                    ${hasCoords ? `<button type="button" class="outline-button os-small" data-pharmacy-focus="${item.id}">${icon("pin", { size: 14 })}<span>Haritada gör</span></button>` : ""}
                </div>
            </article>`;
        }).join("");
    }

    function updateResultsView() {
        const items = filteredItems();
        const listEl = document.getElementById("pharmacy-list");
        const countEl = document.getElementById("pharmacy-count");
        if (listEl) listEl.innerHTML = renderCardsHtml(items);
        if (countEl) {
            const total = state.data?.total ?? 0;
            countEl.textContent = items.length === total
                ? `${total} nöbetçi eczane listeleniyor`
                : `${total} nöbetçi eczaneden ${items.length} tanesi gösteriliyor`;
        }
        document.querySelectorAll("[data-pharmacy-district-chip]").forEach(btn => {
            const active = btn.dataset.pharmacyDistrictChip === state.district;
            btn.classList.toggle("active", active);
            btn.setAttribute("aria-pressed", String(active));
        });
        const selectEl = document.getElementById("pharmacy-district-select");
        if (selectEl && selectEl.value !== state.district) selectEl.value = state.district;
        mountMap(items);
    }

    function renderSkeleton() {
        document.title = "Ankara Nöbetçi Eczaneler · Önersene";
        shell(`<main class="content-page pharmacy-page">
            <div class="content-wrap pharmacy-wrap">
                <header class="pharmacy-hero">
                    <span class="pharmacy-eyebrow">${icon("medical", { size: 14 })} Ankara · Günlük Nöbetçi Eczaneler</span>
                    <h1>Ankara Nöbetçi Eczaneler</h1>
                    <p>Günün nöbetçi eczaneleri Ankara Eczacı Odası üzerinden yükleniyor…</p>
                </header>
                <div class="ui-skeleton-grid" aria-busy="true">
                    <div class="ui-skeleton-card"><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div><div class="ui-skeleton ui-skeleton-text short"></div></div>
                    <div class="ui-skeleton-card"><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div><div class="ui-skeleton ui-skeleton-text short"></div></div>
                    <div class="ui-skeleton-card"><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div><div class="ui-skeleton ui-skeleton-text short"></div></div>
                </div>
            </div>
        </main>`, "pharmacies");
    }

    function renderError(message) {
        destroyMap();
        shell(`<main class="content-page pharmacy-page">
            <div class="content-wrap pharmacy-wrap">
                <div class="panel discovery-status" role="alert">
                    <span class="pharmacy-eyebrow">${icon("medical", { size: 14 })} Ankara Nöbetçi Eczaneler</span>
                    <h1>${escapeHtml(message)}</h1>
                    <p>Güncel resmi listeye doğrudan Ankara Eczacı Odası sayfasından da ulaşabilirsin.</p>
                    <div class="pharmacy-error-actions">
                        <button type="button" class="primary-button" data-pharmacy-retry>Tekrar dene</button>
                        <a class="outline-button" href="https://www.aeo.org.tr/nobetci-eczaneler" target="_blank" rel="noopener noreferrer">Ankara Eczacı Odası</a>
                    </div>
                </div>
            </div>
        </main>`, "pharmacies");
    }

    function renderLoaded() {
        const data = state.data;
        if (!data) return;
        const districts = data.districts || [];
        const quickDistricts = POPULAR_DISTRICTS.filter(d => districts.includes(d));
        const isUserLoc = data.locationSource === "user";
        const dateLabel = formatTurkishDate(data.date);

        destroyMap();
        document.title = `Ankara Nöbetçi Eczaneler (${dateLabel}) · Önersene`;
        shell(`<main class="content-page pharmacy-page">
            <div class="content-wrap pharmacy-wrap">
                <header class="pharmacy-hero">
                    <div class="pharmacy-hero-copy">
                        <span class="pharmacy-eyebrow">${icon("medical", { size: 14 })} Ankara · ${escapeHtml(dateLabel)}</span>
                        <h1>Bugünün Nöbetçi Eczaneleri</h1>
                        <p>Ankara genelindeki nöbetçi eczaneler ${isUserLoc ? "<strong>konumuna en yakından uzağa</strong>" : "<strong>Ankara merkezine göre</strong>"} sıralanır. Nöbetler ertesi gün 08:30’a kadar devam eder.</p>
                    </div>
                    <div class="pharmacy-location-box">
                        <button type="button" class="primary-button pharmacy-locate-btn" data-pharmacy-locate${state.locating ? " disabled" : ""}>
                            ${icon("locate", { size: 16 })}
                            <span>${state.locating ? "Konum alınıyor…" : isUserLoc ? "Konumumu güncelle" : "Konumuma göre sırala"}</span>
                        </button>
                        <span class="pharmacy-location-status${isUserLoc ? " is-active" : ""}">
                            ${isUserLoc ? `${icon("check", { size: 14 })} Konumun aktif · En yakından sıralı` : "Konum paylaşılmadı · Kızılay/Maltepe referanslı"}
                        </span>
                        ${state.locationError ? `<span class="pharmacy-location-error" role="alert">${escapeHtml(state.locationError)}</span>` : ""}
                    </div>
                </header>

                ${data.stale ? `<div class="pharmacy-stale-banner" role="status">Canlı kaynak geçici olarak yanıt vermedi; son önbelleğe alınan liste gösteriliyor.</div>` : ""}

                <section class="pharmacy-toolbar" aria-label="Nöbetçi eczane filtreleri">
                    <div class="pharmacy-controls-row">
                        <label class="pharmacy-search-box" aria-label="Eczane veya adres ara">
                            ${icon("search", { size: 17 })}
                            <input type="search" id="pharmacy-search-input" value="${escapeHtml(state.query)}" placeholder="Eczane adı, mahalle, cadde veya hastane ara…" autocomplete="off">
                        </label>
                        <label class="pharmacy-district-wrap">
                            <span class="sr-only">İlçe seç</span>
                            <select id="pharmacy-district-select" aria-label="İlçe filtrele">
                                <option value="">Tüm ilçeler (${districts.length})</option>
                                ${districts.map(d => `<option value="${escapeHtml(d)}"${state.district === d ? " selected" : ""}>${escapeHtml(d)}</option>`).join("")}
                            </select>
                        </label>
                    </div>
                    <div class="pharmacy-district-chips" role="group" aria-label="Hızlı ilçe seçimi">
                        <button type="button" class="pharmacy-chip${state.district === "" ? " active" : ""}" data-pharmacy-district-chip="" aria-pressed="${state.district === ""}">Tümü (${data.total})</button>
                        ${quickDistricts.map(d => `<button type="button" class="pharmacy-chip${state.district === d ? " active" : ""}" data-pharmacy-district-chip="${escapeHtml(d)}" aria-pressed="${state.district === d}">${escapeHtml(d)}</button>`).join("")}
                    </div>
                    <div class="pharmacy-meta-bar">
                        <span id="pharmacy-count" class="pharmacy-count"></span>
                        <span class="pharmacy-source">Kaynak: <a href="${escapeHtml(data.sourceUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(data.source)}</a></span>
                    </div>
                </section>

                <div class="pharmacy-layout">
                    <section class="pharmacy-list-column" aria-label="Nöbetçi eczane listesi">
                        <div id="pharmacy-list" class="pharmacy-list"></div>
                    </section>
                    <aside class="pharmacy-map-column" aria-label="Nöbetçi eczane haritası">
                        <div class="pharmacy-map-frame">
                            <div id="pharmacy-map" class="pharmacy-map-canvas"></div>
                            <p id="pharmacy-map-message" class="discovery-map-message" hidden></p>
                        </div>
                    </aside>
                </div>
            </div>
        </main>`, "pharmacies");

        updateResultsView();
    }

    async function fetchPharmacies(requestId) {
        const params = new URLSearchParams();
        if (state.location) {
            params.set("lat", String(state.location.latitude));
            params.set("lng", String(state.location.longitude));
        }
        const url = "/api/pharmacies/on-duty" + (params.toString() ? `?${params.toString()}` : "");
        try {
            const response = await fetch(url, { cache: "no-store" });
            if (requestId !== state.request) return;
            const payload = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(payload.message || "Nöbetçi eczane listesi yüklenemedi.");
            }
            state.data = payload;
            state.selectedId = null;
            renderLoaded();
        } catch (error) {
            if (requestId !== state.request) return;
            renderError(error?.message || "Ankara nöbetçi eczane listesi yüklenemedi.");
        }
    }

    function requestUserLocation(requestId, silent = false) {
        if (!navigator.geolocation) {
            if (!silent) {
                state.locationError = "Tarayıcın konum paylaşımını desteklemiyor.";
                renderLoaded();
            }
            return;
        }
        state.locating = !silent;
        if (!silent) {
            state.locationError = "";
            if (state.data) renderLoaded();
        }
        navigator.geolocation.getCurrentPosition(
            position => {
                if (requestId !== state.request) return;
                state.locating = false;
                state.locationError = "";
                saveLocation({
                    latitude: position.coords.latitude,
                    longitude: position.coords.longitude
                });
                fetchPharmacies(requestId);
            },
            () => {
                if (requestId !== state.request) return;
                state.locating = false;
                if (!silent) {
                    state.locationError = "Konum izni alınamadı. Tarayıcı ayarlarından izin verip tekrar deneyebilirsin.";
                    if (state.data) renderLoaded();
                }
            },
            { enableHighAccuracy: true, timeout: 9000, maximumAge: 180000 }
        );
    }

    function maybeAutoLocate(requestId) {
        if (state.location || !navigator.geolocation) return;
        if (navigator.permissions && typeof navigator.permissions.query === "function") {
            navigator.permissions.query({ name: "geolocation" }).then(result => {
                if (requestId !== state.request) return;
                if (result.state === "granted") {
                    requestUserLocation(requestId, true);
                }
            }).catch(() => {});
        }
    }

    function render() {
        const requestId = ++state.request;
        const params = new URLSearchParams(location.search);
        state.district = params.get("district") || "";
        state.query = params.get("q") || "";
        state.location = readSavedLocation();
        state.locationError = "";
        state.locating = false;
        state.selectedId = null;
        renderSkeleton();
        fetchPharmacies(requestId);
        maybeAutoLocate(requestId);

        const onClick = event => {
            const chip = event.target.closest("[data-pharmacy-district-chip]");
            if (chip) {
                state.district = chip.dataset.pharmacyDistrictChip || "";
                state.selectedId = null;
                updateResultsView();
                return;
            }
            if (event.target.closest("[data-pharmacy-reset]")) {
                state.district = "";
                state.query = "";
                state.selectedId = null;
                const input = document.getElementById("pharmacy-search-input");
                if (input) input.value = "";
                updateResultsView();
                return;
            }
            if (event.target.closest("[data-pharmacy-locate]")) {
                requestUserLocation(requestId, false);
                return;
            }
            if (event.target.closest("[data-pharmacy-retry]")) {
                renderSkeleton();
                fetchPharmacies(requestId);
                return;
            }
            const focusBtn = event.target.closest("[data-pharmacy-focus]");
            if (focusBtn) {
                const id = Number(focusBtn.dataset.pharmacyFocus);
                const target = filteredItems().find(item => item.id === id);
                selectPharmacy(id, false);
                if (target) state.map?.selectBusiness?.(target);
                document.getElementById("pharmacy-map")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
            }
        };

        const onInput = event => {
            if (event.target.id === "pharmacy-search-input") {
                state.query = event.target.value;
                state.selectedId = null;
                updateResultsView();
            }
        };

        const onChange = event => {
            if (event.target.id === "pharmacy-district-select") {
                state.district = event.target.value;
                state.selectedId = null;
                updateResultsView();
            }
        };

        const onTheme = event => {
            state.map?.setTheme?.(event?.detail?.theme);
        };

        document.addEventListener("click", onClick);
        document.addEventListener("input", onInput);
        document.addEventListener("change", onChange);
        window.addEventListener("onersene:theme", onTheme);

        return () => {
            state.request++;
            document.removeEventListener("click", onClick);
            document.removeEventListener("input", onInput);
            document.removeEventListener("change", onChange);
            window.removeEventListener("onersene:theme", onTheme);
            destroyMap();
        };
    }

    window.OnersenePharmacies = {
        render,
        formatPhone,
        formatTurkishDate
    };
})();
