/* Discovery map module: encapsulates MapLibre lifecycle, markers, popup, and geolocation. */
(() => {
    // Örnek işletmeler Ankara Bilim Üniversitesi (Maltepe) çevresinde.
    const ANKARA = [32.8458, 39.924];
    const DEFAULT_ZOOM = 12.5;
    const SELECT_ZOOM = 14;
    const USER_ZOOM = 13;
    const DEFAULT_STYLE = "https://tiles.openfreemap.org/styles/positron";

    function create(options = {}) {
        const containerId = options.containerId || "discovery-map";
        const messageId = options.messageId || "discovery-map-message";
        const defaultCenter = options.defaultCenter || ANKARA;
        const defaultZoom = options.defaultZoom ?? DEFAULT_ZOOM;
        const selectZoom = options.selectZoom ?? SELECT_ZOOM;
        const styleUrl = options.styleUrl || DEFAULT_STYLE;

        let map = null;
        let popup = null;
        let markers = new Map();
        let selectedId = null;
        let generation = 0;
        let userMarker = null;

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
        }

        function clear() {
            generation += 1;
            selectedId = null;
            popup?.remove();
            popup = null;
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

        function setBusinesses(items, { getIcon, getIconHtml, getClass, onSelect } = {}) {
            clearMarkers();
            popup?.remove();
            popup = null;
            selectedId = null;
            if (!map || !window.maplibregl) return;

            for (const business of items) {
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
                if (typeof onSelect === "function") {
                    pin.addEventListener("click", () => onSelect(business.id));
                }
                // The pin's pointer sits 7px below the button, so lift it to touch the location.
                const marker = new window.maplibregl.Marker({ element: pin, anchor: "bottom", offset: [0, -7] })
                    .setLngLat([business.longitude, business.latitude])
                    .addTo(map);
                markers.set(business.id, { marker, pin, business });
            }
        }

        // view: { center: [lng, lat], zoom } ile harita kullanıcının konumundan başlayabilir.
        function render(items, handlers = {}, view = null) {
            clear();
            const currentGeneration = generation;
            if (!window.maplibregl) {
                setMessage("Harita yüklenemedi. İşletmeleri soldaki listeden inceleyebilirsiniz.");
                return false;
            }
            if (!document.getElementById(containerId)) {
                return false;
            }
            try {
                map = new window.maplibregl.Map({
                    container: containerId,
                    style: styleUrl,
                    center: view?.center || defaultCenter,
                    zoom: view?.zoom ?? defaultZoom
                });
                // Yükleme yalnızca kendi hata mesajını temizler; konum mesajı gibi diğerleri kalır.
                let tileError = false;
                map.on("error", () => {
                    if (currentGeneration !== generation) return;
                    if (map && !map.isStyleLoaded()) {
                        tileError = true;
                        setMessage("Harita döşemeleri yüklenemedi. İşletme listesi kullanılabilir.");
                    }
                });
                map.on("load", () => {
                    if (currentGeneration !== generation || !tileError) return;
                    setMessage("");
                });
                setBusinesses(items, handlers);
                return true;
            } catch (error) {
                clear();
                setMessage("Harita açılamadı. İşletmeleri soldaki listeden inceleyebilirsiniz.");
                return false;
            }
        }

        function selectBusiness(business) {
            if (!business) {
                syncSelectionHighlight(null);
                popup?.remove();
                popup = null;
                return;
            }
            syncSelectionHighlight(business.id);
            if (!map || !window.maplibregl) return;

            map.flyTo({
                center: [business.longitude, business.latitude],
                zoom: selectZoom,
                essential: true
            });
            popup?.remove();
            popup = new window.maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 28 })
                .setLngLat([business.longitude, business.latitude])
                .setText(business.name)
                .addTo(map);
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
        create
    };
})();
