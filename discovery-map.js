/* Discovery map module: encapsulates MapLibre lifecycle, markers, popup, and geolocation. */
(() => {
    // Örnek işletmeler Ankara Bilim Üniversitesi (Maltepe) çevresinde.
    const ANKARA = [32.8458, 39.924];
    const DEFAULT_ZOOM = 12.5;
    const SELECT_ZOOM = 14;
    const USER_ZOOM = 13;
    const LIGHT_STYLE = "https://tiles.openfreemap.org/styles/positron";
    const DARK_STYLE = "https://tiles.openfreemap.org/styles/dark";
    const DEFAULT_STYLE = LIGHT_STYLE;

    const CLUSTER_RADIUS = 44;
    const CLUSTER_MAX_ZOOM = 14.2;

    function detectTheme() {
        if (typeof document === "undefined") return "light";
        return document.documentElement?.getAttribute?.("data-theme") === "dark" ? "dark" : "light";
    }

    function styleForTheme(themeName) {
        const resolved = themeName || detectTheme();
        return resolved === "dark" ? DARK_STYLE : LIGHT_STYLE;
    }

    function create(options = {}) {
        const containerId = options.containerId || "discovery-map";
        const messageId = options.messageId || "discovery-map-message";
        const defaultCenter = options.defaultCenter || ANKARA;
        const defaultZoom = options.defaultZoom ?? DEFAULT_ZOOM;
        const selectZoom = options.selectZoom ?? SELECT_ZOOM;
        const customStyleUrl = options.styleUrl || null;
        let currentTheme = options.theme === "dark" || (!options.theme && detectTheme() === "dark") ? "dark" : "light";

        let map = null;
        let popup = null;
        let suppressPopupClose = false;
        let markers = new Map();
        let clusterMarkers = [];
        let allItems = [];
        let lastHandlers = {};
        let selectedId = null;
        let generation = 0;
        let userMarker = null;

        let watch, statusBox;
        function hideStatus() {
            if (watch) clearTimeout(watch);
            watch = null;
            statusBox?.remove();
            statusBox = null;
        }
        function showStatus(failed) {
            const frame = document.getElementById(containerId)?.parentElement;
            if (!frame) return;
            hideStatus();
            statusBox = document.createElement("div");
            statusBox.className = "discovery-map-message";
            statusBox.style.cssText = "top:50%;left:50%;bottom:auto;transform:translate(-50%,-50%);width:max-content;max-width:85%;text-align:center;z-index:5";
            statusBox.setAttribute("role", "status");
            statusBox.textContent = failed ? "Harita yüklenemedi." : "Harita yükleniyor…";
            if (failed) {
                const retry = document.createElement("button");
                retry.type = "button";
                retry.className = "outline-button";
                retry.textContent = "Haritayı yenile";
                retry.onclick = () => {
                    const pos = window.OnerseneBusiness?.currentLocation?.();
                    const list = allItems, handlers = lastHandlers;
                    const focus = list.filter(b => handlers.getClass?.(b)?.split(/\s+/).includes("is-recommended"));
                    render(list, handlers, pos ? {center:[pos.longitude,pos.latitude],zoom:13} : null);
                    if (pos) showUser(pos);
                    if (focus.length) fitTo(focus);
                };
                const link = document.createElement("a");
                link.href = "/categories";
                link.textContent = "Listeyi aç";
                statusBox.append(document.createElement("br"),retry," ",link);
            }
            frame.append(statusBox);
        }
        function setMessage(message) {
            const element = document.getElementById(messageId);
            if (!element) return;
            element.textContent = message || "";
            element.hidden = !message;
        }

        function clearMarkers() {
            for (const entry of markers.values()) {
                entry.marker.remove();
            }
            markers.clear();
            for (const marker of clusterMarkers) {
                marker.remove();
            }
            clusterMarkers = [];
        }

        function activeStyleUrl() {
            return customStyleUrl || styleForTheme(currentTheme);
        }

        function closePopup() {
            if (!popup) return;
            const active = popup;
            popup = null;
            suppressPopupClose = true;
            try {
                active.remove();
            } finally {
                suppressPopupClose = false;
            }
        }

        function clear() {
            generation += 1;
            hideStatus();
            selectedId = null;
            allItems = [];
            lastHandlers = {};
            closePopup();
            clearMarkers();
            userMarker?.remove();
            userMarker = null;
            if (map) {
                map.remove();
                map = null;
            }
        }

        function syncSelectionHighlight(id) {
            selectedId = id ?? null;
            for (const [markerId, entry] of markers) {
                entry.pin.classList.toggle("selected", markerId === selectedId);
            }
        }

        function openPopup(business) {
            closePopup();
            if (!business || !map || !window.maplibregl || typeof window.maplibregl.Popup !== "function") {
                return false;
            }
            const getPopupHtml = lastHandlers?.getPopupHtml;
            if (typeof getPopupHtml !== "function") return false;
            const html = getPopupHtml(business);
            if (!html) return false;
            const nextPopup = new window.maplibregl.Popup({
                offset: [0, -38],
                closeButton: true,
                closeOnClick: false,
                maxWidth: "300px",
                className: "discovery-map-popup"
            })
                .setLngLat([business.longitude, business.latitude])
                .setHTML(html);
            if (typeof nextPopup.on === "function") {
                nextPopup.on("close", () => {
                    if (suppressPopupClose || popup !== nextPopup) return;
                    popup = null;
                    syncSelectionHighlight(null);
                    renderVisibleMarkers();
                    if (typeof lastHandlers?.onDismiss === "function") {
                        lastHandlers.onDismiss();
                    }
                });
            }
            nextPopup.addTo(map);
            popup = nextPopup;
            return true;
        }

        function updatePopup(business) {
            if (!popup) return false;
            const target = business || allItems.find(item => item.id === selectedId);
            if (!target) {
                closePopup();
                return false;
            }
            const html = typeof lastHandlers?.getPopupHtml === "function" ? lastHandlers.getPopupHtml(target) : "";
            if (!html) {
                closePopup();
                return false;
            }
            if (typeof popup.setLngLat === "function") popup.setLngLat([target.longitude, target.latitude]);
            if (typeof popup.setHTML === "function") popup.setHTML(html);
            return true;
        }

        function hasPopup() {
            return Boolean(popup);
        }

        function setTheme(nextTheme) {
            const normalized = nextTheme === "dark" ? "dark" : "light";
            const unchanged = normalized === currentTheme;
            currentTheme = normalized;
            if (!unchanged && map && !customStyleUrl && typeof map.setStyle === "function") {
                try {
                    map.setStyle(activeStyleUrl());
                } catch {
                    // Ignore style reload errors while map is being torn down.
                }
            }
            return currentTheme;
        }

        function createBusinessMarker(business, { getIcon, getIconHtml, getClass, onSelect } = {}) {
            const pin = document.createElement("button");
            pin.type = "button";
            pin.className = "discovery-pin";
            pin.title = business.name;
            pin.setAttribute("aria-label", business.name + " işletmesini seç");
            if (typeof getIconHtml === "function") pin.innerHTML = getIconHtml(business);
            else if (typeof getIcon === "function") pin.textContent = getIcon(business);
            else pin.innerHTML = window.OnerseneIcons.icon("pin", { size: 18 });
            const extraClass = typeof getClass === "function" ? getClass(business) : "";
            if (extraClass) pin.classList.add(...extraClass.split(/\s+/).filter(Boolean));
            if (business.id === selectedId) pin.classList.add("selected");
            if (typeof onSelect === "function") {
                pin.addEventListener("click", () => onSelect(business.id));
            }
            const marker = new window.maplibregl.Marker({ element: pin, anchor: "bottom", offset: [0, -7] })
                .setLngLat([business.longitude, business.latitude])
                .addTo(map);
            markers.set(business.id, { marker, pin, business });
        }

        function renderVisibleMarkers() {
            clearMarkers();
            if (!map || !window.maplibregl) return;
            const handlers = lastHandlers || {};
            const shouldCluster = !handlers.disableClustering && map.getZoom() < CLUSTER_MAX_ZOOM;
            if (!shouldCluster) {
                for (const business of allItems) createBusinessMarker(business, handlers);
                return;
            }

            const singles = [];
            const clusters = [];
            for (const business of allItems) {
                const extraClass = typeof handlers.getClass === "function" ? handlers.getClass(business) : "";
                const pinned = business.id === selectedId || extraClass.split(/\s+/).includes("is-recommended");
                if (pinned) {
                    singles.push(business);
                    continue;
                }
                const pt = map.project([business.longitude, business.latitude]);
                let target = null;
                for (const cluster of clusters) {
                    const dx = pt.x - cluster.x;
                    const dy = pt.y - cluster.y;
                    if (dx * dx + dy * dy <= CLUSTER_RADIUS * CLUSTER_RADIUS) {
                        target = cluster;
                        break;
                    }
                }
                if (target) {
                    const n = target.items.length;
                    target.x = (target.x * n + pt.x) / (n + 1);
                    target.y = (target.y * n + pt.y) / (n + 1);
                    target.lng = (target.lng * n + business.longitude) / (n + 1);
                    target.lat = (target.lat * n + business.latitude) / (n + 1);
                    target.items.push(business);
                } else {
                    clusters.push({ x: pt.x, y: pt.y, lng: business.longitude, lat: business.latitude, items: [business] });
                }
            }

            for (const cluster of clusters) {
                if (cluster.items.length === 1) {
                    createBusinessMarker(cluster.items[0], handlers);
                    continue;
                }
                const el = document.createElement("button");
                el.type = "button";
                el.className = "discovery-cluster-pin";
                el.textContent = String(cluster.items.length);
                el.setAttribute("aria-label", `${cluster.items.length} işletme, yakınlaştırmak için tıkla`);
                const lngLat = [cluster.lng, cluster.lat];
                el.addEventListener("click", () => {
                    map?.flyTo({ center: lngLat, zoom: Math.min(map.getZoom() + 2, 15.5), essential: true });
                });
                clusterMarkers.push(new window.maplibregl.Marker({ element: el, anchor: "center" }).setLngLat(lngLat).addTo(map));
            }
            for (const business of singles) createBusinessMarker(business, handlers);
        }

        function setBusinesses(items, handlers = {}) {
            allItems = Array.isArray(items) ? items : [];
            lastHandlers = handlers || {};
            const selectedItem = selectedId ? allItems.find(item => item.id === selectedId) : null;
            if (!selectedItem) {
                selectedId = null;
                closePopup();
            }
            if (!map || !window.maplibregl) return;
            renderVisibleMarkers();
            if (selectedItem) {
                if (popup) updatePopup(selectedItem);
                else openPopup(selectedItem);
            }
        }

        // view: { center: [lng, lat], zoom } ile harita kullanıcının konumundan başlayabilir.
        function render(items, handlers = {}, view = null) {
            clear();
            const currentGeneration = generation;
            if (!options.theme && typeof document !== "undefined" && document.documentElement?.getAttribute?.("data-theme")) {
                currentTheme = detectTheme();
            }
            allItems = items;
            lastHandlers = handlers;
            if (!window.maplibregl) {
                showStatus(true);
                return false;
            }
            if (!document.getElementById(containerId)) {
                return false;
            }
            try {
                map = new window.maplibregl.Map({
                    container: containerId,
                    style: activeStyleUrl(),
                    center: view?.center || defaultCenter,
                    zoom: view?.zoom ?? defaultZoom
                });
                if (typeof window.setTimeout === "function") {
                    showStatus(false);
                    watch = window.setTimeout(() => {
                        if (generation === currentGeneration) showStatus(true);
                    }, 6500);
                }
                map.on("load", () => {
                    if (generation !== currentGeneration) return;
                    hideStatus();
                    map.resize?.();
                });
                map.on("webglcontextlost", () => {
                    if (generation === currentGeneration) showStatus(true);
                });
                map.on("webglcontextrestored", () => {
                    if (generation === currentGeneration) hideStatus();
                });
                map.on("error", event => {
                    if (generation === currentGeneration && !event?.tile && !map?.getStyle?.()) showStatus(true);
                });
                map.on("zoomend", () => {
                    if (currentGeneration !== generation) return;
                    renderVisibleMarkers();
                });
                setBusinesses(items, handlers);
                return true;
            } catch (error) {
                clear();
                allItems = items; lastHandlers = handlers;
                showStatus(true);
                return false;
            }
        }

        function selectBusiness(business) {
            if (!business) {
                syncSelectionHighlight(null);
                closePopup();
                if (map) renderVisibleMarkers();
                return false;
            }
            selectedId = business.id;
            closePopup();
            if (!map || !window.maplibregl) return false;

            renderVisibleMarkers();
            map.flyTo({
                center: [business.longitude, business.latitude],
                zoom: Math.max(map.getZoom(), selectZoom),
                essential: true
            });
            return openPopup(business);
        }

        // Verilen işletmelerin hepsi görünecek şekilde haritayı kaydırır (öneri sonuçları için).
        function fitTo(items) {
            if (!map || !window.maplibregl || !items.length) return;
            if (items.length === 1) {
                map.flyTo({ center: [items[0].longitude, items[0].latitude], zoom: selectZoom, essential: true });
                return;
            }
            const bounds = new window.maplibregl.LngLatBounds();
            for (const item of items) bounds.extend([item.longitude, item.latitude]);
            map.fitBounds(bounds, { padding: 80, maxZoom: 15, duration: 800 });
        }

        // Kullanıcının konumunu mavi noktayla gösterir; işletme işaretçileri yenilense de yerinde kalır.
        function showUser(location) {
            if (!map || !window.maplibregl || !location) return;
            const lngLat = [location.longitude, location.latitude];
            if (userMarker) {
                userMarker.setLngLat(lngLat);
                return;
            }
            const dot = document.createElement("div");
            dot.className = "os-user-dot";
            dot.title = "Konumun";
            dot.setAttribute("role", "img");
            dot.setAttribute("aria-label", "Konumun");
            userMarker = new window.maplibregl.Marker({ element: dot, anchor: "center" }).setLngLat(lngLat).addTo(map);
        }

        function centerOn(location, zoom = USER_ZOOM) {
            if (!map || !location) return;
            map.flyTo({ center: [location.longitude, location.latitude], zoom, essential: true });
        }

        function getMarkerCount() {
            return markers.size;
        }

        return {
            render,
            setBusinesses,
            selectBusiness,
            updatePopup,
            hasPopup,
            setTheme,
            getStyleUrl: activeStyleUrl,
            fitTo,
            showUser,
            centerOn,
            setMessage,
            clear,
            getMarkerCount
        };
    }

    window.DiscoveryMap = {
        ANKARA,
        LIGHT_STYLE,
        DARK_STYLE,
        DEFAULT_STYLE,
        styleForTheme,
        create
    };
})();
