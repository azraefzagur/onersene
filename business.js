/* Campaigns page, AI recommendation chat, business detail extras and the business owner panel. */
(() => {
    const store = window.OnerseneStore;
    const { shell, escapeHtml, navigate } = window.OnerseneDiscovery;
    const icon = window.OnerseneIcons.icon;
    let aiLabel = "Yapay zekâ";
    const ANKARA = [32.8458, 39.924];
    const MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";
    function currentMapStyle(themeName) {
        return window.DiscoveryMap?.styleForTheme?.(themeName) || MAP_STYLE;
    }
    const state = { request: 0, chat: [], location: readLocation(), categories: null, amenities: null, map: null, panelCampaigns: [] };

    window.addEventListener("onersene:theme", event => {
        if (state.map && typeof state.map.setStyle === "function") {
            try {
                state.map.setStyle(currentMapStyle(event?.detail?.theme));
            } catch {
                // Ignore style reload errors if picker map was removed.
            }
        }
    });

    // ---------- helpers ----------
    function api(path, method = "GET", body) {
        return store.api(method, path, body);
    }

    function readLocation() {
        try {
            const saved = JSON.parse(sessionStorage.getItem("onersene_location") || "null");
            return saved && Number.isFinite(saved.latitude) && Number.isFinite(saved.longitude) ? saved : null;
        } catch {
            return null;
        }
    }

    function requestLocation() {
        return new Promise((resolve, reject) => {
            if (!navigator.geolocation) return reject(new Error("Tarayıcın konum paylaşımını desteklemiyor."));
            navigator.geolocation.getCurrentPosition(position => {
                state.location = { latitude: position.coords.latitude, longitude: position.coords.longitude };
                try {
                    sessionStorage.setItem("onersene_location", JSON.stringify(state.location));
                } catch {
                    // Private mode: keep the location for this page only.
                }
                const status = document.getElementById("os-location-status");
                if (status) status.innerHTML = locationStatus();
                window.dispatchEvent(new CustomEvent("onersene:location", { detail: state.location }));
                resolve(state.location);
            }, () => reject(new Error("Konum izni verilmedi.")), { timeout: 8000, maximumAge: 300000 });
        });
    }

    function formatDistance(km) {
        if (km == null) return "";
        return km < 1 ? `${Math.round(km * 100) * 10} m` : `${km.toFixed(1).replace(".", ",")} km`;
    }

    function formatDate(iso) {
        if (!iso) return "";
        const [year, month, day] = iso.split("-");
        return `${day}.${month}.${year}`;
    }

    function formatPrice(value) {
        return Number(value).toLocaleString("tr-TR", { maximumFractionDigits: 2 }) + " ₺";
    }

    function today() {
        const now = new Date();
        return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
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

    function chips(labels, extra = "") {
        return labels?.length ? `<ul class="os-chips ${extra}">${labels.map(label => `<li>${escapeHtml(label)}</li>`).join("")}</ul>` : "";
    }

    function page(content, active, extraClass = "") {
        shell(`<main class="content-page os-page ${extraClass}"><div class="os-wrap">${content}</div></main>`, active);
    }

    function loading(active, text = "Yükleniyor…") {
        page(`<div class="ui-skeleton-grid" aria-busy="true">
            <span class="sr-only">${escapeHtml(text)}</span>
            <div class="ui-skeleton-card" aria-hidden="true"><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div><div class="ui-skeleton ui-skeleton-text short"></div></div>
            <div class="ui-skeleton-card" aria-hidden="true"><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div><div class="ui-skeleton ui-skeleton-text short"></div></div>
            <div class="ui-skeleton-card" aria-hidden="true"><div class="ui-skeleton ui-skeleton-title"></div><div class="ui-skeleton ui-skeleton-text"></div><div class="ui-skeleton ui-skeleton-text short"></div></div>
        </div>`, active);
    }

    function errorPage(active, message) {
        page(`<div class="panel discovery-status" role="alert"><h1>${escapeHtml(message)}</h1>
            <button type="button" class="primary-button" data-retry>Tekrar dene</button></div>`, active);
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
                data[element.name] ||= [];
                if (element.checked) data[element.name].push(element.value);
            } else if (element.type === "checkbox") {
                data[element.name] = element.checked;
            } else {
                data[element.name] = element.value;
            }
        }
        return data;
    }

    async function referenceData() {
        if (!state.categories || !state.amenities) {
            [state.categories, state.amenities] = await Promise.all([api("/api/categories"), api("/api/amenities")]);
        }
    }

    function leave() {
        state.request++;
        state.map?.remove();
        state.map = null;
    }

    function begin() {
        leave();
        return state.request;
    }

    // ---------- campaigns shown to visitors ----------
    const savedPath = "/api/me/saved-campaigns";

    function daysLeft(endsOn, now = new Date()) {
        if (!endsOn) return null;
        const today = new Intl.DateTimeFormat("sv-SE", {
            timeZone: "Europe/Istanbul"
        }).format(now);
        return Math.max(0, (Date.parse(endsOn) - Date.parse(today)) / 86400000);
    }

    function deadline(campaign) {
        const left = daysLeft(campaign.endsOn);
        if (left === null) return { text: "Süresiz", urgent: false };
        if (left === 0) return { text: "Bugün son gün", urgent: true };
        if (left === 1) return { text: "Yarın bitiyor", urgent: true };
        if (left <= 7) return { text: `${left} gün kaldı`, urgent: true };
        return { text: `${formatDate(campaign.endsOn)} tarihine kadar`, urgent: false };
    }

    function campaignSaveLabel(saved) {
        return `${icon(saved ? "check" : "bookmark", { size: 16 })}${saved ? "Kaydı kaldır" : "Kaydet"}`;
    }

    function cleanCampaignDesc(description, businessName) {
        let text = String(description || "").trim();
        if (!text || !businessName) return text;
        const prefix = businessName + " · ";
        if (text.startsWith(prefix)) text = text.slice(prefix.length).trim();
        const dashPrefix = businessName + " - ";
        if (text.startsWith(dashPrefix)) text = text.slice(dashPrefix.length).trim();
        return text;
    }

    function campaignHeroCard(campaign, business, saved = false) {
        const until = deadline(campaign);
        const photoUrl = window.OnerseneDiscovery.getCampaignPhoto(campaign, business);
        const desc = cleanCampaignDesc(campaign.description, business?.name);
        const value = escapeHtml(campaign.discountText || "Fırsat");
        const category = business && (state.categories || []).find(item => item.id === business.categoryId);
        return `<article class="os-campaign-hero">
            <div class="os-campaign-hero-body">
                <span class="os-hero-eyebrow">Günün Öne Çıkan Fırsatı</span>
                <div class="os-hero-value">${value}${/^%\d+$/.test(campaign.discountText || "") ? " İndirim" : ""}</div>
                <h2>${escapeHtml(campaign.title)}</h2>
                ${business ? `<a href="/business-detail?id=${business.id}" data-nav class="os-hero-business">${window.OnerseneDiscovery.categoryIcon(category, { size: 15 })}<span>${escapeHtml(business.name)}</span> · <span>${escapeHtml(business.categoryName)}</span></a>` : ""}
                ${desc ? `<p class="os-hero-desc">${escapeHtml(desc)}</p>` : ""}
                <div class="os-hero-meta">
                    <span class="os-coupon-deadline${until.urgent ? " is-urgent" : ""}">${icon(until.urgent ? "hourglass" : "clock", { size: 15 })}${until.text}</span>
                </div>
                <div class="os-hero-actions">
                    ${campaign.id > 0 ? `<button type="button" class="primary-button" data-ticket="${campaign.id}" ${campaign.soldOut ? "disabled" : ""}>${campaign.soldOut ? "Tükendi" : "Kuponu Kullan"}</button>` : ""}
                    <button type="button" class="${campaign.id > 0 ? "outline-button" : "primary-button"} os-save-campaign os-hero-save"
                        data-save-campaign="${campaign.id}" aria-pressed="${saved}"
                        ${store.currentUser() && !saved ? "disabled" : ""}>${campaignSaveLabel(saved)}</button>
                </div>
            </div>
            <div class="os-campaign-hero-media">
                <img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(campaign.title)}" loading="eager" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
            </div>
        </article>`;
    }

    // Kupon görünümlü kampanya kartı: üstte fotoğraf ve indirim rozeti, ortada başlık/işletme, altta kesikli ayırıcı ve bitiş.
    function campaignCard(campaign, business, saved = false) {
        const category = business && (state.categories || []).find(item => item.id === business.categoryId);
        const until = deadline(campaign);
        const photoUrl = window.OnerseneDiscovery.getCampaignPhoto(campaign, business);
        const desc = cleanCampaignDesc(campaign.description, business?.name);
        return `<article class="os-campaign-card os-coupon">
            <div class="os-coupon-media">
                <span class="discovery-card-fallback" aria-hidden="true">${window.OnerseneDiscovery.categoryIcon(category, { size: 24 })}</span>
                <img class="os-campaign-img" src="${escapeHtml(photoUrl)}" alt="${escapeHtml(campaign.title)}" loading="lazy" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
                <span class="os-coupon-badge">${escapeHtml(campaign.discountText || "Fırsat")}</span>
                ${business ? `<span class="os-coupon-category">${window.OnerseneDiscovery.categoryIcon(category, { size: 14 })}${escapeHtml(business.categoryName)}</span>` : ""}
            </div>
            <div class="os-coupon-body">
                <h3>${escapeHtml(campaign.title)}</h3>
                ${business ? `<a href="/business-detail?id=${business.id}" data-nav class="os-campaign-business">${escapeHtml(business.name)}${icon("arrow-right", { size: 14 })}</a>` : ""}
                ${desc ? `<p>${escapeHtml(desc)}</p>` : ""}
            </div>
            <div class="os-coupon-foot">
                <span class="os-coupon-deadline${until.urgent ? " is-urgent" : ""}">${icon(until.urgent ? "hourglass" : "clock", { size: 14 })}${until.text}</span>
                <div class="os-coupon-foot-actions">
                    ${campaign.id > 0 ? `<button type="button" class="primary-button os-coupon-use" data-ticket="${campaign.id}" ${campaign.soldOut ? "disabled" : ""}>${campaign.soldOut ? "Tükendi" : "Kullan"}</button>` : ""}
                    <button type="button" class="saved-control os-save-campaign"
                        data-save-campaign="${campaign.id}" aria-pressed="${saved}"
                        ${store.currentUser() && !saved ? "disabled" : ""}>${campaignSaveLabel(saved)}</button>
                </div>
            </div>
        </article>`;
    }

    async function loadSavedCampaigns(root, profile = false) {
        const user = store.currentUser();
        if (!user || (!profile && !root.querySelector("[data-save-campaign]"))) return;
        try {
            const items = await api(savedPath);
            if (profile) await referenceData().catch(() => {}); // kategori simgeleri için
            if (!root.isConnected || user !== store.currentUser()) return;
            if (profile) {
                root.innerHTML = items.length
                    ? items.map(c => campaignCard(c, c.business, true)).join("")
                    : '<p class="account-info">Geçerli kayıtlı kampanyan yok. <a href="/campaigns" data-nav>Kampanyaları keşfet</a></p>';
                return;
            }
            const ids = new Set(items.map(c => c.id));
            for (const button of root.querySelectorAll("[data-save-campaign]")) {
                setCampaignButton(button, ids.has(Number(button.dataset.saveCampaign)));
                button.disabled = false;
            }
        } catch (error) {
            if (!root.isConnected || user !== store.currentUser()) return;
            if (profile) root.textContent = error.message;
            else toast(error.message, "error");
        }
    }

    function setCampaignButton(button, saved) {
        button.setAttribute("aria-pressed", String(saved));
        button.innerHTML = campaignSaveLabel(saved);
    }

    async function toggleCampaign(button) {
        if (!store.currentUser()) return navigate(window.OnerseneAccount.authLink());
        const profile = button.closest("[data-profile-campaigns]");
        const save = button.getAttribute("aria-pressed") !== "true";
        button.disabled = true;
        try {
            await api(savedPath + "/" + button.dataset.saveCampaign, save ? "PUT" : "DELETE");
            if (!button.isConnected) return;
            setCampaignButton(button, save);
            toast(save ? "Kampanya kaydedildi." : "Kampanya kayıtlardan kaldırıldı.", "success");
            if (profile) await loadSavedCampaigns(profile, true);
        } catch (error) {
            if (button.isConnected) toast(error.message, "error");
        } finally {
            button.disabled = false;
        }
    }

    async function toggleRecommendation(button) {
        if (!store.currentUser()) return navigate(window.OnerseneAccount.authLink());
        const id = Number(button.dataset.saveRecommendation);
        const remove = Boolean(store.getSaved(id));
        button.disabled = true;
        try {
            await store.setStatus(id, remove ? null : "want");
            if (!button.isConnected) return;
            for (const item of document.querySelectorAll(`[data-save-recommendation="${id}"]`)) {
                item.setAttribute("aria-pressed", String(!remove));
                item.textContent = remove ? "Kaydet" : "Kaydı kaldır";
            }
        } catch (error) {
            if (button.isConnected) toast(error.message, "error");
        } finally {
            button.disabled = false;
        }
    }

    function renderCampaigns() {
        const request = begin();
        loading("campaigns", "Kampanyalar yükleniyor…");
        Promise.all([api("/api/campaigns"), referenceData()]).then(([campaigns]) => {
            if (request !== state.request) return;
            const selected = new URLSearchParams(location.search).get("categoryId") || "";
            const categoryIds = new Set(campaigns.map(c => String(c.business.categoryId)));
            const categories = state.categories.filter(item => categoryIds.has(String(item.id)));
            const shown = campaigns
                .filter(c => !selected || String(c.business.categoryId) === selected)
                .sort((a, b) => (a.endsOn || "9999").localeCompare(b.endsOn || "9999"));
            const businessCount = new Set(campaigns.map(c => c.businessId)).size;
            page(`<header class="os-page-head os-campaigns-head">
                    <div><span class="discovery-eyebrow">Şu an geçerli</span><h1>Kampanyalar</h1>
                        <p class="os-muted">${businessCount} işletmede ${campaigns.length} kampanya. Bitişi yakın olanlar önce.</p></div>
                    <div class="os-row">
                        <a class="outline-button" href="/" data-nav>${icon("pin", { size: 16 })}Haritada gör</a>
                        <a class="outline-button" href="/categories?campaign=1" data-nav>${icon("grid", { size: 16 })}İşletmeleri listele</a>
                    </div>
                </header>
                ${categories.length > 1 ? `<div class="discovery-categories os-campaign-filters" aria-label="Kategoriye göre süz">
                    <a class="discovery-category ${selected ? "" : "active"}" href="/campaigns" data-nav ${selected ? "" : 'aria-current="true"'}>Tümü</a>
                    ${categories.map(item => `<a class="discovery-category ${String(item.id) === selected ? "active" : ""}" href="/campaigns?categoryId=${item.id}" data-nav
                        ${String(item.id) === selected ? 'aria-current="true"' : ""}>${window.OnerseneDiscovery.categoryIcon(item)}${escapeHtml(item.name)}</a>`).join("")}
                </div>` : ""}
                ${shown.length ? `
                    ${campaignHeroCard(shown[0], shown[0].business)}
                    ${shown.length > 1 ? `<div class="os-campaign-grid">${shown.slice(1).map(c => campaignCard(c, c.business)).join("")}</div>` : ""}`
                    : (selected ? `<div class="ui-empty-state"><span class="ui-empty-icon">${icon("percent", { size: 22 })}</span><strong>Bu kategoride kampanya yok</strong><p>Diğer kategorilerdeki geçerli kampanyalara göz atabilirsin.</p><a class="outline-button" href="/campaigns" data-nav>Tüm kampanyaları gör</a></div>`
                        : `<div class="ui-empty-state"><span class="ui-empty-icon">${icon("percent", { size: 22 })}</span><strong>Şu anda aktif kampanya yok</strong><p>Yeni kampanyalar eklendiğinde burada listelenir.</p><a class="outline-button" href="/categories" data-nav>İşletmeleri keşfet</a></div>`)}`, "campaigns", "os-campaigns-page");
            loadSavedCampaigns(document.querySelector(".os-wrap"));
        }).catch(() => {
            if (request === state.request) errorPage("campaigns", "Kampanyalar yüklenemedi.");
        });
        return leave;
    }

    function menuHtml(menu) {
        if (!menu.length) return "";
        const sections = {};
        for (const item of menu) (sections[item.section] ||= []).push(item);
        return `<section class="os-detail-block"><h2>Menü</h2>${Object.entries(sections).map(([section, items]) => `
            <h3 class="os-menu-section">${escapeHtml(section)}</h3>
            <ul class="os-menu-list">${items.map(item => {
                const soldOut = item.isAvailable === false;
                return `<li class="os-menu-row${item.imageUrl ? " has-photo" : ""}${soldOut ? " os-menu-item-sold-out" : ""}">
                ${item.imageUrl ? `<img class="os-menu-detail-thumb" src="${escapeHtml(item.imageUrl)}" alt="${escapeHtml(item.name)}" loading="lazy">` : ""}
                <span class="os-menu-row-text"><strong>${escapeHtml(item.name)}</strong>${soldOut ? ` <span class="os-sold-out-badge">Tükendi</span>` : ""}${item.description ? `<small>${escapeHtml(item.description)}</small>` : ""}</span>
                <span class="os-price">${formatPrice(item.price)}</span>
            </li>`;
            }).join("")}</ul>`).join("")}
        </section>`;
    }

    function formatReviewDate(iso) {
        if (!iso) return "";
        return formatDate(iso.slice(0, 10));
    }

    function reviewItemHtml(item, options = {}) {
        const replyBlock = item.ownerReply
            ? `<div class="os-owner-reply">
                <div class="os-review-head">
                    <strong>İşletme yanıtı</strong>
                    ${item.ownerRepliedAt ? `<small class="os-muted">${formatReviewDate(item.ownerRepliedAt)}</small>` : ""}
                </div>
                <p class="os-review-comment">${escapeHtml(item.ownerReply)}</p>
            </div>`
            : "";
        const replyForm = options.allowReply
            ? `<form class="os-owner-reply-form" data-business-form="ownerReply" data-review-id="${item.id}">
                <label class="os-muted">İşletme yanıtın
                    <input type="text" name="reply" maxlength="500" required value="${escapeHtml(item.ownerReply || "")}" placeholder="Müşterine kısa ve nazik bir yanıt yaz…">
                </label>
                <p class="os-form-error" role="alert" hidden></p>
                <div class="os-row">
                    <button type="submit" class="outline-button os-small">${item.ownerReply ? "Yanıtı güncelle" : "Yanıtla"}</button>
                    ${item.ownerReply ? `<button type="button" class="outline-button os-small os-danger" data-delete-owner-reply="${item.id}">Yanıtı sil</button>` : ""}
                </div>
            </form>`
            : "";
        return `<li class="os-review-item">
            <div class="os-review-head">
                <strong>${escapeHtml(item.authorName)}</strong>
                <span class="discovery-rating" aria-label="Puan ${item.rating}">${icon("star", { size: 14 })} ${item.rating}/5</span>
                <small class="os-muted">${formatReviewDate(item.updatedAt)}</small>
            </div>
            ${item.comment ? `<p class="os-review-comment">${escapeHtml(item.comment)}</p>` : ""}
            ${replyBlock}
            ${replyForm}
        </li>`;
    }

    function renderReviewsHtml(businessId, data) {
        const user = store.currentUser();
        const mine = data.mine;
        const summary = data.count
            ? `<span class="discovery-rating">${icon("star", { size: 15 })} ${escapeHtml(data.average)}</span> <span class="os-muted">(${data.count} değerlendirme)</span>`
            : `<span class="os-muted">Henüz değerlendirme yok</span>`;
        let controls = "";
        if (!user) {
            controls = `<p class="os-muted">Puan ve yorum bırakmak için <a href="${escapeHtml(window.OnerseneAccount.authLink())}" data-nav>giriş yap</a>.</p>`;
        } else if (data.isOwner) {
            controls = `<p class="os-muted">Kendi işletmeni puanlayamazsın.</p>`;
        } else {
            const currentRating = mine ? mine.rating : 5;
            controls = `<form class="os-form os-review-form" data-business-form="review" data-business-id="${businessId}">
                <fieldset class="os-review-stars">
                    <legend>${mine ? "Değerlendirmeni güncelle" : "Puan ver"}</legend>
                    <div class="os-star-options">${[1, 2, 3, 4, 5].map(score => `
                        <label class="os-star-choice">
                            <input type="radio" name="rating" value="${score}" ${currentRating === score ? "checked" : ""} required>
                            <span>${icon("star", { size: 14 })} ${score}</span>
                        </label>`).join("")}
                    </div>
                </fieldset>
                <label>Yorum (isteğe bağlı)<textarea name="comment" maxlength="500" rows="2" placeholder="Deneyimini kısaca paylaş…">${escapeHtml(mine?.comment || "")}</textarea></label>
                <p class="os-form-error" role="alert" hidden></p>
                <div class="os-row">
                    <button type="submit" class="primary-button os-small">${mine ? "Güncelle" : "Gönder"}</button>
                    ${mine ? `<button type="button" class="outline-button os-small os-danger" data-delete-review="${businessId}">Değerlendirmemi sil</button>` : ""}
                </div>
            </form>`;
        }
        return `<div class="os-section-head"><h2>Değerlendirmeler</h2><div>${summary}</div></div>
            ${controls}
            ${data.items.length ? `<ul class="os-review-list">${data.items.map(reviewItemHtml).join("")}</ul>`
                : `<p class="os-muted">İlk değerlendirmeyi sen bırakabilirsin.</p>`}`;
    }

    async function loadBusinessReviews(container, businessId) {
        if (!container || !container.isConnected) return;
        try {
            const data = await api(`/api/businesses/${businessId}/reviews`);
            if (!container.isConnected) return;
            container.innerHTML = renderReviewsHtml(businessId, data);
        } catch {
            if (container.isConnected) container.innerHTML = "";
        }
    }

    function openPhotoLightbox(photos, startIndex = 0) {
        if (!Array.isArray(photos) || !photos.length) return;
        let current = Math.max(0, Math.min(startIndex, photos.length - 1));
        const previousFocus = document.activeElement;
        const overlay = document.createElement("div");
        overlay.className = "os-lightbox";
        overlay.setAttribute("role", "dialog");
        overlay.setAttribute("aria-modal", "true");
        overlay.setAttribute("aria-label", "Fotoğraf galerisi");
        overlay.dataset.photoLightbox = "true";
        overlay.innerHTML = `
            <button type="button" class="os-lightbox-close" data-lightbox-close aria-label="Galeriyi kapat">${icon("x", { size: 20 })}</button>
            ${photos.length > 1 ? `<button type="button" class="os-lightbox-nav is-prev" data-lightbox-prev aria-label="Önceki fotoğraf">${icon("arrow-left", { size: 22 })}</button>` : ""}
            <figure class="os-lightbox-stage">
                <img data-lightbox-img alt="İşletme fotoğrafı">
                <figcaption class="os-lightbox-counter" data-lightbox-counter></figcaption>
            </figure>
            ${photos.length > 1 ? `<button type="button" class="os-lightbox-nav is-next" data-lightbox-next aria-label="Sonraki fotoğraf">${icon("arrow-right", { size: 22 })}</button>` : ""}`;
        const img = overlay.querySelector("[data-lightbox-img]");
        const counter = overlay.querySelector("[data-lightbox-counter]");
        const update = () => {
            const photo = photos[current];
            img.src = photo.url;
            img.alt = photo.isCover ? "Kapak fotoğrafı" : `İşletme fotoğrafı ${current + 1}`;
            counter.textContent = `${current + 1} / ${photos.length}`;
        };
        const close = () => {
            document.removeEventListener("keydown", onKey);
            overlay.remove();
            previousFocus?.focus?.();
        };
        const step = delta => {
            current = (current + delta + photos.length) % photos.length;
            update();
        };
        const onKey = event => {
            if (event.key === "Escape") close();
            else if (event.key === "ArrowLeft" && photos.length > 1) step(-1);
            else if (event.key === "ArrowRight" && photos.length > 1) step(1);
        };
        overlay.addEventListener("click", event => {
            if (event.target === overlay || event.target.closest("[data-lightbox-close]")) close();
            else if (event.target.closest("[data-lightbox-prev]")) step(-1);
            else if (event.target.closest("[data-lightbox-next]")) step(1);
        });
        document.addEventListener("keydown", onKey);
        document.body.appendChild(overlay);
        update();
        overlay.querySelector("[data-lightbox-close]")?.focus();
    }

    function renderDetailHours(extras) {
        const rows = Array.isArray(extras.scheduleRows) ? extras.scheduleRows : [];
        if (rows.length === 7) {
            const st = extras.openStatus || { state: "unknown", label: "" };
            return `<section class="os-detail-hours-card" data-hours-table>
                <div class="os-detail-hours-head">
                    <strong>${icon("clock", { size: 15 })} Çalışma saatleri</strong>
                    ${st.label ? `<span class="os-open-badge os-open-${escapeHtml(st.state)}">${escapeHtml(st.label)}</span>` : ""}
                </div>
                <ul class="os-detail-hours-list">
                    ${rows.map(r => `<li class="${r.day === extras.todayDay ? "is-today" : ""}${r.mode === "closed" ? " is-closed" : ""}">
                        <span>${escapeHtml(r.label)}${r.day === extras.todayDay ? ` <em class="os-today-pill">Bugün</em>` : ""}</span>
                        <strong>${escapeHtml(r.text)}</strong>
                    </li>`).join("")}
                </ul>
            </section>`;
        }
        if (extras.openingHours) {
            return `<p><strong>Çalışma saatleri:</strong> ${escapeHtml(extras.openingHours)}</p>`;
        }
        return extras.openStatus?.state === "unknown"
            ? `<p class="os-hours-unknown"><strong>Çalışma saatleri:</strong> Saat bilgisi yok</p>`
            : "";
    }

    /* Detail page: physical conditions, opening hours, campaigns, menu and user reviews. */
    function mountExtras(container, businessId) {
        let active = true;
        api(`/api/businesses/${businessId}/extras`).then(extras => {
            if (!active || !container.isConnected) return;
            const photos = Array.isArray(extras.photos) ? extras.photos : [];
            container.innerHTML = `
                ${renderDetailHours(extras)}
                ${extras.phone ? `<p><strong>Telefon:</strong> <a href="tel:${escapeHtml(extras.phone.replace(/\s/g, ""))}">${escapeHtml(extras.phone)}</a></p>` : ""}
                ${chips(extras.amenityLabels)}
                ${photos.length > 1 ? `<section class="os-detail-block"><h2>Fotoğraflar</h2><div class="os-photo-gallery">${photos.map((photo, idx) => `<button type="button" class="os-photo-gallery-btn" data-lightbox-index="${idx}" aria-label="Fotoğrafı büyüt (${idx + 1}/${photos.length})"><img src="${escapeHtml(photo.url)}" alt="${photo.isCover ? "Kapak fotoğrafı" : `İşletme fotoğrafı ${idx + 1}`}" loading="lazy"></button>`).join("")}</div></section>` : ""}
                ${extras.campaigns.length ? `<section class="os-detail-block"><h2>Kampanyalar</h2><div class="os-campaign-grid">${extras.campaigns.map(c => campaignCard(c)).join("")}</div></section>` : ""}
                ${menuHtml(extras.menu)}
                <section class="os-detail-block os-reviews" data-business-reviews="${businessId}"></section>`;
            if (photos.length) {
                container.querySelectorAll("[data-lightbox-index]").forEach(btn => {
                    btn.addEventListener("click", () => openPhotoLightbox(photos, Number(btn.dataset.lightboxIndex)));
                });
                const heroPhoto = document.querySelector(".discovery-detail-photo");
                if (heroPhoto && !heroPhoto.dataset.lightboxBound) {
                    heroPhoto.dataset.lightboxBound = "1";
                    heroPhoto.classList.add("is-clickable");
                    heroPhoto.addEventListener("click", () => openPhotoLightbox(photos, 0));
                }
            }
            loadSavedCampaigns(container);
            loadBusinessReviews(container.querySelector("[data-business-reviews]"), businessId);
            const menuSection = container.querySelector(".os-menu-list")?.closest(".os-detail-block");
            if (menuSection) {
                menuSection.id = "menu";
                menuSection.setAttribute("data-detail-menu", "true");
                if (location.hash === "#menu") {
                    menuSection.scrollIntoView({ behavior: "smooth", block: "start" });
                }
            }
        }).catch(() => {
            if (active && container.isConnected) container.innerHTML = "";
        });
        return () => { active = false; };
    }

    // ---------- AI chat ----------
    const tl32 = k => (k/100).toLocaleString("tr-TR",{maximumFractionDigits:2})+" TL";
    const tlNum = v => Number(v || 0).toLocaleString("tr-TR",{maximumFractionDigits:2})+" TL";
    function trip32(r) {
        const d=r.trip, e=escapeHtml;
        const stops=d.items.map((s,i)=>{
          const hasDisc = !d.compare && s.savings > 0 && s.discountedTotal != null;
          const priceHtml = s.product
            ? `<div>${d.compare?"":d.count+" × "}${e(s.product)} ${hasDisc
                ? `<del class="trip32-original">${tl32(s.originalPrice)}</del> <b>${tl32(s.discountedTotal)}</b> <span class="trip32-discount-badge">${e(s.appliedCampaign?.discountText || "İndirim")}</span>`
                : `<b>${tl32(s.price*(d.compare?1:d.count))}</b>`}</div>${hasDisc ? `<small class="trip32-savings">-${tl32(s.savings)} tasarruf · ${e(s.appliedCampaign?.title || "Aktif kampanya")}</small>` : ""}`
            : "";
          return `<div class="stop32">
          <small>${i+1} · ${e(s.category)}${s.open===false?" · Şu an kapalı":s.open===true?" · Şu an açık":""}${s.distance!=null?" · Sana "+formatDistance(s.distance/1000):""}</small>
          <a data-nav href="/business-detail?id=${s.id}">${e(s.name)} ↗</a>
          ${priceHtml}
          <small>${e(s.features.join(" · "))}${s.rating!=null?" ★ "+e(String(s.rating)):""}</small></div>`;
        }).join("");
        const [a,b]=d.items;
        const route=a&&b&&!d.compare?`<div class="foot32" data-points="${a.lng},${a.lat};${b.lng},${b.lat}">
          <span>Kuş uçuşu ${d.straight} m</span>
          <a target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps/dir/?api=1&amp;origin=${a.lat},${a.lng}&amp;destination=${b.lat},${b.lng}&amp;travelmode=walking">Yaya rotasını aç ↗</a></div>`:"";
        const hasTotalDisc = d.savings > 0 && d.originalCost != null;
        return `<div class="os-msg os-msg-bot trip32">
        <small>${d.compare?"KARŞILAŞTIRMA":d.count+" KİŞİ · "+(d.limit==null?"YEMEK VE KAFE":tl32(d.limit)+" BÜTÇE")}</small>
        <p>${e(r.intro)}</p>${stops}${route}
        ${d.cost!=null?`<div class="sum32">Tahmini toplam ${hasTotalDisc?`<del class="trip32-original">${tl32(d.originalCost)}</del> `:""}<b>${tl32(d.cost)}</b>${hasTotalDisc?` <span class="trip32-savings">-${tl32(d.savings)} tasarruf</span>`:""}</div>${d.limit!=null?`<small>Kalan bütçe · ${tl32(d.remaining!=null?d.remaining:d.limit-d.cost)}</small>`:""}`:d.minimum!=null&&!a&&d.limit!=null&&d.minimum>d.limit?`<b>En düşük toplam ${tl32(d.minimum)}</b>`:""}
        ${a&&!d.compare?'<div class="opts32"><button type="button" data-suggest="Daha ucuz bir plan öner">Daha ucuz</button><button type="button" data-suggest="Kafeyi değiştir">Kafeyi değiştir</button></div>':""}
        ${a?`<small>${hasTotalDisc?"Uygun aktif kampanyalar ve güncel menü fiyatlarıyla hesaplandı.":"Menü fiyatlarıyla hesaplandı."} Ulaşım hariç. Mesafeler yaklaşık.</small>`:""}
        <small>${escapeHtml(aiLabel)}${d.items.some(s=>s.sample)?" · Örnek menü":""}</small></div>`;
    }
    const footCache32=new Map();
    let nextFoot32=0;
    async function walking32(el){
        const key=el.dataset.points;
        if(!/^[0-9.,;-]+$/.test(key))return;
        if(!footCache32.has(key)){
            const wait=Math.max(0,nextFoot32-Date.now());
            nextFoot32=Date.now()+wait+1100;
            footCache32.set(key,(async()=>{
                await new Promise(resolve=>setTimeout(resolve,wait));
                const ctrl=new AbortController(), timeout=setTimeout(()=>ctrl.abort(),6500);
                try {
                    const res=await fetch("https://routing.openstreetmap.de/routed-foot/route/v1/driving/"+key+"?overview=false&steps=false",{signal:ctrl.signal,credentials:"omit"});
                    if(!res.ok)return null;
                    const data=await res.json(), path=data.routes?.[0];
                    if(data.code==="Ok"&&Number.isFinite(path?.distance)&&Number.isFinite(path.duration)&&path.distance>0&&data.waypoints?.every(w=>w.distance<150))return path;
                }catch{}finally{clearTimeout(timeout)}
                return null;
            })());
        }
        const p=await footCache32.get(key);
        if(p&&el.isConnected)el.querySelector("span").innerHTML=`Yürüyerek ${Math.round(p.distance)} m · ~${Math.max(1,Math.round(p.duration/60))} dk<br><small>OSRM · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a> · <a target="_blank" rel="noopener" href="https://www.openstreetmap.org/fixthemap">Haritayı düzelt</a></small>`;
    }
    const SUGGESTIONS = [
        { label: "Sessiz kafe", icon: "coffee", query: "Laptopla çalışabileceğim sessiz bir kafe" },
        { label: "Kampanyalı market", icon: "cart", query: "Yakınımda kampanyalı bir market" },
        { label: "Nöbetçi eczane", icon: "medical", query: "Yakınımdaki nöbetçi eczaneler" },
        { label: "En yüksek puanlı restoran", icon: "star", query: "En yüksek puanlı restoranları göster" }
    ];

    const ANKARA_PHARMACY_DISTRICTS = [
        "Akyurt", "Altındağ", "Ayaş", "Bala", "Beypazarı", "Çamlıdere", "Çankaya",
        "Çubuk", "Elmadağ", "Etimesgut", "Evren", "Gölbaşı", "Güdül", "Haymana",
        "Kahramankazan", "Kalecik", "Keçiören", "Kızılcahamam", "Mamak", "Nallıhan",
        "Polatlı", "Pursaklar", "Sincan", "Şereflikoçhisar", "Yenimahalle"
    ];

    const ANKARA_SEMT_TO_DISTRICT = {
        kizilay: "Çankaya",
        besevler: "Çankaya",
        bahcelievler: "Çankaya",
        cukurambar: "Çankaya",
        umitkoy: "Çankaya",
        cayyolu: "Çankaya",
        balgat: "Çankaya",
        dikmen: "Çankaya",
        ayranci: "Çankaya",
        oran: "Çankaya",
        cebeci: "Çankaya",
        tunali: "Çankaya",
        maltepe: "Çankaya",
        batikent: "Yenimahalle",
        demetevler: "Yenimahalle",
        ostim: "Yenimahalle",
        eryaman: "Etimesgut",
        elvankent: "Etimesgut",
        baglica: "Etimesgut",
        etlik: "Keçiören",
        incirli: "Keçiören",
        ulus: "Altındağ",
        sihhiye: "Çankaya",
        lalahan: "Mamak",
        kazan: "Kahramankazan"
    };

    function foldTr(value) {
        return String(value || "")
            .replace(/İ/g, "i")
            .replace(/I/g, "ı")
            .toLowerCase()
            .replace(/ı/g, "i")
            .normalize("NFKD")
            .replace(/[\u0300-\u036f]/g, "");
    }

    function isOnDutyPharmacyQuery(message) {
        const norm = foldTr(message);
        if (/eczane/.test(norm)) {
            return true;
        }
        if (/\bnobetci\b/.test(norm) && !/(restoran|kafe|cafe|market|firin|spor)/.test(norm)) {
            return true;
        }
        return false;
    }

    function extractPharmacyFilter(message) {
        const norm = foldTr(message);
        for (const district of ANKARA_PHARMACY_DISTRICTS) {
            if (norm.includes(foldTr(district))) {
                return { district, semt: "" };
            }
        }
        for (const [semt, district] of Object.entries(ANKARA_SEMT_TO_DISTRICT)) {
            if (norm.includes(semt)) {
                return { district, semt };
            }
        }
        return { district: "", semt: "" };
    }

    function formatPharmacyPhone(raw) {
        if (window.OnersenePharmacies?.formatPhone) {
            return window.OnersenePharmacies.formatPhone(raw);
        }
        const digits = String(raw || "").replace(/\D/g, "");
        if (digits.length === 11 && digits.startsWith("0")) {
            return `${digits.slice(0, 4)} ${digits.slice(4, 7)} ${digits.slice(7, 9)} ${digits.slice(9)}`;
        }
        return raw || "";
    }

    function formatPharmacyDate(iso) {
        if (window.OnersenePharmacies?.formatTurkishDate) {
            return window.OnersenePharmacies.formatTurkishDate(iso);
        }
        return formatDate(iso);
    }

    function cleanPharmacyAddress(name, address) {
        const cleanAddr = String(address || "").trim();
        const cleanName = String(name || "").trim();
        if (cleanName && foldTr(cleanAddr).startsWith(foldTr(cleanName))) {
            return cleanAddr.slice(cleanName.length).replace(/^[\s\-:,/]+/, "").trim() || cleanAddr;
        }
        return cleanAddr;
    }

    function pharmacyChatEntry(entry) {
        if (entry.error) {
            return `<div class="os-msg os-msg-bot os-pharmacy-chat">
                <p>${escapeHtml(entry.error)}</p>
                <div class="os-pharmacy-chat-foot">
                    <button type="button" class="outline-button os-small" data-retry-pharmacy>Tekrar dene</button>
                    <a data-aeo-link href="https://www.aeo.org.tr/nobetci-eczaneler" target="_blank" rel="noopener noreferrer">Ankara Eczacı Odası ↗</a>
                </div>
            </div>`;
        }
        const data = entry.data || {};
        const items = (data.items || []).slice(0, 5);
        const isUserLoc = data.locationSource === "user";
        const dateLabel = formatPharmacyDate(data.date);
        const districtLabel = entry.district || "";
        const allHref = districtLabel ? `/pharmacies?district=${encodeURIComponent(districtLabel)}` : "/pharmacies";

        const intro = districtLabel
            ? `${dateLabel} için <strong>${escapeHtml(districtLabel)}</strong> ilçesindeki nöbetçi eczaneler (${isUserLoc ? "konumuna en yakından uzağa" : "Ankara merkezine göre"}):`
            : `${dateLabel} için ${isUserLoc ? "<strong>konumuna en yakın</strong>" : "<strong>Ankara merkezine en yakın</strong>"} nöbetçi eczaneler:`;

        const cardsHtml = items.length
            ? `<div class="os-pharmacy-chat-list">${items.map((item, idx) => {
                const digits = String(item.phone || "").replace(/\D/g, "");
                const distText = item.distanceKm != null ? formatDistance(item.distanceKm) : "";
                const isClosest = idx === 0 && isUserLoc;
                return `<article class="os-pharmacy-chat-card${isClosest ? " is-closest" : ""}">
                    <div class="os-pharmacy-chat-head">
                        <div class="os-pharmacy-chat-badges">
                            <span class="os-pharmacy-chat-rank">${idx + 1}</span>
                            <span class="pharmacy-duty-badge">${icon("medical", { size: 11 })} Nöbetçi</span>
                            <span class="pharmacy-district-pill">${escapeHtml(item.district)}</span>
                            ${isClosest ? `<span class="pharmacy-closest-pill">En yakın</span>` : ""}
                        </div>
                        ${distText ? `<span class="os-pharmacy-chat-dist">${icon("pin", { size: 12 })}${escapeHtml(distText)}</span>` : ""}
                    </div>
                    <h4>${escapeHtml(item.name)}</h4>
                    <p class="os-pharmacy-chat-addr">${escapeHtml(cleanPharmacyAddress(item.name, item.address))}</p>
                    ${item.note ? `<p class="os-pharmacy-chat-note">${escapeHtml(item.note)}</p>` : ""}
                    <div class="os-pharmacy-chat-actions">
                        ${digits ? `<a class="outline-button os-small" href="tel:${escapeHtml(digits)}">${icon("phone", { size: 13 })}<span>${escapeHtml(formatPharmacyPhone(item.phone))}</span></a>` : ""}
                        <a class="primary-button os-small" href="${escapeHtml(item.mapsUrl)}" target="_blank" rel="noopener noreferrer">${icon("locate", { size: 13 })}<span>Yol tarifi</span></a>
                        ${Number.isFinite(item.latitude) && Number.isFinite(item.longitude) ? `<button type="button" class="outline-button os-small" data-pharmacy-chat-focus="${item.id}">${icon("pin", { size: 13 })}<span>Harita</span></button>` : ""}
                    </div>
                </article>`;
            }).join("")}</div>`
            : `<p>Bu filtreye uygun nöbetçi eczane bulunamadı. Tüm Ankara listesini inceleyebilirsin.</p>`;

        const locatePrompt = !isUserLoc
            ? `<button type="button" class="outline-button os-small" data-share-location>${icon("locate", { size: 13 })}Konumuma göre sırala</button>`
            : "";

        return `<div class="os-msg os-msg-bot os-pharmacy-chat">
            <p>${intro}</p>
            ${cardsHtml}
            <div class="os-pharmacy-chat-foot">
                <a class="primary-button os-small" href="${escapeHtml(allHref)}" data-nav>${icon("medical", { size: 14 })}Tüm nöbetçi eczaneler (${escapeHtml(String(data.total ?? items.length))})</a>
                ${locatePrompt}
            </div>
            <small class="os-source">Kaynak: <a data-aeo-link href="${escapeHtml(data.sourceUrl || "https://www.aeo.org.tr/nobetci-eczaneler")}" target="_blank" rel="noopener noreferrer">${escapeHtml(data.source || "Ankara Eczacı Odası")} ↗</a> · Gitmeden önce telefonla teyit etmeni öneririz.</small>
        </div>`;
    }

    async function fetchPharmacyChatResult(filter) {
        const buildUrl = (district, q) => {
            const params = new URLSearchParams();
            if (state.location) {
                params.set("lat", String(state.location.latitude));
                params.set("lng", String(state.location.longitude));
            }
            if (district) params.set("district", district);
            if (q) params.set("q", q);
            return "/api/pharmacies/on-duty" + (params.toString() ? `?${params.toString()}` : "");
        };
        let data = await api(buildUrl(filter.district, ""));
        if (filter.district && !(data.items && data.items.length)) {
            data = await api(buildUrl("", ""));
            return { role: "pharmacy", district: "", filter, data };
        }
        return { role: "pharmacy", district: filter.district || "", filter, data };
    }

    async function refreshLatestPharmacyChat() {
        const index = [...state.chat].map(e => e.role).lastIndexOf("pharmacy");
        if (index === -1) return;
        const current = state.chat[index];
        const filter = current.filter || { district: current.district || "", semt: "" };
        try {
            const updated = await fetchPharmacyChatResult(filter);
            if (state.chat[index] === current) {
                state.chat[index] = updated;
                renderChatLog();
                chatHooks.onPharmacies?.((updated.data?.items || []).slice(0, 5));
            }
        } catch {
            // Keep existing pharmacy entry if refresh fails.
        }
    }

    function recommendationCard(item, index) {
        const business = item.business;
        const photoUrl = window.OnerseneDiscovery.getBusinessPhoto(business);
        const openStatus = window.OnerseneDiscovery.getOpenStatus?.(business.id);
        const metaParts = [];
        if (business.rating != null) {
            metaParts.push(`<span class="os-rec-rating" aria-label="Puan ${escapeHtml(business.rating)}">${icon("star", { size: 12 })} ${escapeHtml(Number(business.rating).toFixed(1).replace(".", ","))}</span>`);
        }
        if (item.distanceKm != null) metaParts.push(`<span>${formatDistance(item.distanceKm)}</span>`);
        else metaParts.push(`<span>${escapeHtml(business.categoryName)}</span>`);
        return `<article class="os-rec-card">
            <div class="os-rec-thumb">
                <span class="os-rec-rank" aria-hidden="true">${index + 1}</span>
                <img class="os-rec-photo" src="${escapeHtml(photoUrl)}" alt="${escapeHtml(business.name)}" loading="lazy" onerror="this.parentElement.classList.add('img-fallback');this.remove()">
            </div>
            <div class="os-rec-body">
                <h3>${escapeHtml(business.name)}</h3>
                <p class="os-rec-meta">${metaParts.join('<span aria-hidden="true">·</span>')}</p>
                <div class="os-rec-badges">
                    ${openStatus?.state === "open" ? `<span class="os-open-badge os-open-open os-open-compact"><span class="os-open-dot" aria-hidden="true"></span>Açık</span>` : ""}
                    ${item.campaigns.slice(0, 1).map(c => {
                        const text = c.discountText || c.title;
                        return `<span class="os-campaign-chip">${escapeHtml(text)}</span>`;
                    }).join("")}
                </div>
                <p class="os-rec-reason">${escapeHtml(item.reason)}</p>
                ${chips(item.matchedAmenities, "os-chips-small")}
                <div class="os-rec-actions">
                    <button class="saved-control" type="button" data-save-recommendation="${business.id}"
                        aria-pressed="${Boolean(store.getSaved(business.id))}">${store.getSaved(business.id) ? "Kaydı kaldır" : "Kaydet"}</button>
                    <a href="/business-detail?id=${business.id}" data-nav class="outline-button">Detay</a>
                    <button type="button" class="outline-button" data-rec-focus="${business.id}">${icon("pin", { size: 14 })}Harita</button>
                </div>
            </div>
        </article>`;
    }

    function recommendationList(items) {
        if (!items.length) return "";
        const alternatives = items.slice(1);
        let transition = "";
        if (alternatives.length) {
            const names = alternatives.map(item => escapeHtml(item.business.name)).join(" ve ");
            const phrase = alternatives.length === 1
                ? `Bir diğer seçenek de <strong>${names}</strong> olabilir.`
                : `Başka seçeneklere de bakmak istersen <strong>${names}</strong> iyi birer alternatif olabilir.`;
            transition = `<p class="os-alternatives">${phrase}</p>`;
        }
        return `<div class="os-rec-list">${recommendationCard(items[0], 0)}${transition}
            ${alternatives.map((item, i) => recommendationCard(item, i + 1)).join("")}</div>`;
    }

    function catalogDetails(item) {
        const groups = new Map();
        for (const row of item.menu) {
            if (!groups.has(row.section)) groups.set(row.section, []);
            groups.get(row.section).push(row);
        }
        const menu = [...groups].map(([section, rows]) => `
            <h4>${escapeHtml(section)}</h4>
            ${rows.map(row => `<p style="display:flex;justify-content:space-between;gap:8px;padding:4px 0">
                <span>${escapeHtml(row.name)}</span><strong style="white-space:nowrap">${formatPrice(row.price)}</strong></p>`).join("")}`).join("");
        const offers = item.campaigns.map(c => `<div style="padding:8px 0">
            <strong>${escapeHtml(c.title)}</strong> ${escapeHtml(c.discountText || "")}
            <p>${escapeHtml(c.description || "")}</p>
            ${c.endsOn ? `<small>${escapeHtml(formatDate(c.endsOn))} tarihine kadar</small>` : ""}
        </div>`).join("");
        return `<details ${item.showMenu ? "open" : ""}>
            <summary style="cursor:pointer"><strong>${item.filtered ? "Bütçeye uyan ürünler" : "Menü"} (${item.menu.length})</strong></summary>
            ${menu || (item.filtered ? "<p>Uygun ürün bulunamadı.</p>" : "<p>Henüz menü eklenmemiş.</p>")}</details>
            <details ${item.showOffers ? "open" : ""}>
            <summary style="cursor:pointer"><strong>Kampanyalar (${item.campaigns.length})</strong></summary>
            ${offers || "<p>Aktif kampanya yok.</p>"}</details>`;
    }

    function chatEntry(entry) {
        if (entry.role === "user") return `<div class="os-msg os-msg-user"><p>${escapeHtml(entry.text)}</p></div>`;
        if (entry.role === "pending") return `<div class="os-msg os-msg-bot"><p class="os-typing">Yazıyor…</p></div>`;
        if (entry.role === "error") return `<div class="os-msg os-msg-bot os-msg-error" role="alert"><p>${escapeHtml(entry.text)}</p>${entry === state.chat.at(-1) && entry.retry ? '<button type="button" class="outline-button os-small" data-retry-chat>Tekrar dene</button>' : ""}</div>`;
        if (entry.role === "pharmacy") return pharmacyChatEntry(entry);
        const result = entry.result;
        if(result.trip)return trip32(result);
        if (["catalog", "catalog_ai"].includes(result.source)) {
            const item = result.recommendations[0];
            const bs = result.budgetSummary;
            const summaryHtml = bs && bs.savingsTL > 0 ? `<div class="catalog-budget-summary">
                <div class="catalog-budget-row"><span>Liste toplamı</span><del class="trip32-original">${tlNum(bs.originalTL)}</del></div>
                <div class="catalog-budget-row"><span>${escapeHtml(bs.campaignTitle || "Kampanya")} <span class="trip32-discount-badge">${escapeHtml(bs.discountText || "")}</span></span><span class="trip32-savings">-${tlNum(bs.savingsTL)}</span></div>
                <div class="catalog-budget-row catalog-budget-final"><span>İndirimli toplam</span><strong>${tlNum(bs.finalTL)}</strong></div>
                ${bs.remainingTL != null ? `<small class="catalog-budget-remaining">Kalan bütçe · ${tlNum(bs.remainingTL)}</small>` : ""}
            </div>` : "";
            return `<div class="os-msg os-msg-bot">
                <p>${escapeHtml(result.intro)}</p>
                ${summaryHtml}
                ${item ? recommendationList([item]) + catalogDetails(item) : ""}
                <small class="os-source">${result.source === "catalog_ai" ? escapeHtml(aiLabel) + " · Önersene kataloğu" : "Önersene kataloğu"}</small></div>`;
        }
        if (result.mode === "chat") {
            const label = result.source === "ai" ? escapeHtml(aiLabel) : "Yerel mod";
            return `<div class="os-msg os-msg-bot"><p>${escapeHtml(result.intro)}</p><small class="os-source">${label}</small></div>`;
        }
        return `<div class="os-msg os-msg-bot">
            <p>${escapeHtml(result.intro)}</p>
            ${recommendationList(result.recommendations)}
            <small class="os-source">${result.source === "ai" ? escapeHtml(aiLabel) : result.intentUsed ? escapeHtml(aiLabel) + " analizi · Yerel filtreler" : "Yerel kurallar kullanıldı"}${result.locationUsed || !result.recommendations.length ? "" : " · Konum paylaşılmadı, Ankara Bilim Üniversitesi çevresi kullanıldı"}</small>
        </div>`;
    }

    function chatHistoryPayload() {
        const turns = [];
        for (let i = 0; i < state.chat.length; i++) {
            const current = state.chat[i];
            const next = state.chat[i + 1];
            if (current.role === "user" && next && next.role === "bot") {
                turns.push({
                    namedPlace: ["catalog", "catalog_ai"].includes(next.result.source),
                    message: current.text.slice(0, 300),
                    reply: next.result.trip && !next.result.trip.compare ? "[Plan] "+next.result.trip.count+" kisi "+(next.result.trip.reverse?"ters ":"")+(next.result.trip.study?"ders ":"")+next.result.trip.needs.map(k=>({outlets:"priz",quiet:"sessiz",wifi:"wifi"})[k]).join(" ")+" "+(next.result.trip.limit==null?"":(next.result.trip.limit/100).toFixed(2).replace(".",",")+" TL") : String(next.result.intro || "").slice(0, 600),
                    mode: next.result.mode || "places",
                    categoryId: next.result.category ? next.result.category.id : null,
                    amenities: (next.result.detectedAmenities || []).map(a => a.key),
                    recommendations: (next.result.recommendations || []).slice(0, 3).map(r => ({
                        businessId: r.business.id,
                        name: String(r.business.name || "").slice(0, 80)
                    }))
                });
                i++;
            }
        }
        return turns.slice(-6);
    }

    function updateNewChatButton() {
        const button = document.querySelector("[data-new-chat]");
        if (button) button.hidden = !state.chat.length;
    }

    function renderChatLog() {
        const log = document.getElementById("os-chat-log");
        if (!log) return;
        const welcome = `<div class="os-msg os-msg-bot os-welcome"><p><strong>Merhaba! 👋</strong> Bugün nasıl bir yer arıyorsun?</p></div>`;
        log.innerHTML = welcome + (state.chat.length ? state.chat.map(chatEntry).join("") : `<div class="os-chat-empty">
            <p class="os-chat-empty-label">Şunları deneyebilirsin</p>
            <div class="os-suggestions">${SUGGESTIONS.map(item => `<button type="button" class="os-suggest-chip" data-suggest="${escapeHtml(item.query)}">${icon(item.icon, { size: 15 })}<span>${escapeHtml(item.label)}</span></button>`).join("")}</div>
        </div>`);
        log.querySelectorAll(".foot32").forEach(walking32);
        const last = log.lastElementChild;
        const lastEntry = state.chat.at(-1);
        const hasCards = Boolean(lastEntry?.result?.recommendations?.length || lastEntry?.role === "pharmacy");
        if (!state.chat.length) log.scrollTop = 0;
        else if (hasCards && last) {
            log.scrollTop = last.getBoundingClientRect().top - log.getBoundingClientRect().top + log.scrollTop - 10;
        } else log.scrollTop = log.scrollHeight;
        updateNewChatButton();
    }

    function locationStatus() {
        return state.location
            ? `<span>${icon("locate", { size: 14 })} Konumun kullanılıyor</span>`
            : `<span>Konum paylaşılmadı; Ankara Bilim Üniversitesi çevresi kullanılır.</span> <button type="button" class="outline-button os-small" data-share-location>Konumumu paylaş</button>`;
    }

    // Ana sayfanın sol panelinde gösterilir. hooks.onResults öneriler gelince, hooks.onFocus "Haritada gör"e basılınca çağrılır.
    let chatHooks = {};

    function chatPanel() {
        return `<section class="os-chat os-chat-home" aria-labelledby="os-chat-title">
                <header class="os-chat-head">
                    <div><span class="discovery-eyebrow">Önersene</span><h1 id="os-chat-title">Mekân asistanı</h1>
                        <details class="os-chat-info"><summary>Veri ve gizlilik</summary>
                        <p class="os-chat-lead">Örnek teklifler işletmelerde geçmez. Yaya rotası için iki mekânın koordinatları OpenStreetMap yönlendirme servisine gider. <span data-ai-disclosure>Yapay zekâ hizmeti bilgisi yükleniyor.</span></p></details></div>
                    <div class="os-chat-head-row">
                        <p class="os-location-status" id="os-location-status">${locationStatus()}</p>
                        <button type="button" class="outline-button os-small" data-new-chat ${state.chat.length ? "" : "hidden"}>Yeni sohbet</button>
                    </div>
                </header>
                <div class="os-chat-log" id="os-chat-log" aria-live="polite"></div>
                <form class="os-chat-form" data-business-form="chat">
                    <label class="os-visually-hidden" for="os-chat-input">Mesajın</label>
                    <input id="os-chat-input" name="message" maxlength="500" autocomplete="off" placeholder="Örn. Kızılay’da sessiz bir kafe" required>
                    <button class="primary-button" type="submit">Gönder</button>
                </form>
            </section>`;
    }

    function lastRecommendations() {
        const last = [...state.chat].reverse().find(entry => entry.role === "bot" && entry.result.mode !== "chat");
        return last ? last.result.recommendations : [];
    }

    function mountChat(container, hooks = {}) {
        chatHooks = hooks;
        container.innerHTML = chatPanel();
        api("/api/config").then(config => {
            if (!container.isConnected) return;
            const disclosure = container.querySelector("[data-ai-disclosure]");
            aiLabel = config.aiProvider?.name || "Yapay zekâ";
            disclosure.textContent = config.aiEnabled
                ? `Yanıtı ${aiLabel} hazırlar. Mesajın, son konuşmaların ve tercihlerin ${config.aiProvider?.recipient || aiLabel} ile paylaşılır.`
                : "Yerel mod açık; mesajların dış bir yapay zekâ hizmetine gönderilmez.";
            renderChatLog();
        }).catch(() => {
            const disclosure = container.querySelector("[data-ai-disclosure]");
            if (disclosure) disclosure.textContent = "Yapay zekâ açıksa mesajın, son konuşmaların ve tercihlerin seçili sağlayıcıya gönderilir.";
        });
        renderChatLog();
        const latestEntry = state.chat.at(-1);
        if (latestEntry?.role === "pharmacy" && latestEntry.data?.items?.length) {
            hooks.onPharmacies?.(latestEntry.data.items.slice(0, 5));
        } else {
            const previous = lastRecommendations();
            if (previous.length) hooks.onResults?.(previous);
        }
        return () => {
            if (chatHooks === hooks) chatHooks = {};
        };
    }

    window.addEventListener("onersene:clear-chat", () => resetChat(false));

    function resetChat(focus = true) {
        state.chat = [];
        renderChatLog();
        chatHooks.onPharmacies?.([]);
        chatHooks.onResults?.([]);
        const input = document.getElementById("os-chat-input");
        if (input) {
            input.value = "";
            if (focus) input.focus();
        }
    }

    async function sendChat(message) {
        message = message.trim();
        if (!message || state.chat.some(entry => entry.role === "pending")) return;
        if (isOnDutyPharmacyQuery(message)) {
            const filter = extractPharmacyFilter(message);
            const pending = { role: "pending" };
            state.chat.push({ role: "user", text: message }, pending);
            renderChatLog();
            let entry;
            try {
                entry = await fetchPharmacyChatResult(filter);
            } catch (error) {
                entry = {
                    role: "pharmacy",
                    filter,
                    error: error?.message || "Nöbetçi eczane listesi şu anda alınamadı. Resmi listeden kontrol edebilirsin."
                };
            }
            if (!state.chat.includes(pending)) return;
            state.chat = state.chat.filter(item => item !== pending);
            state.chat.push(entry);
            renderChatLog();
            chatHooks.onPharmacies?.((entry.data?.items || []).slice(0, 5));
            return;
        }
        const history = chatHistoryPayload();
        const pending = { role: "pending" };
        state.chat.push({ role: "user", text: message }, pending);
        renderChatLog();
        let entry;
        try {
            const payload = { message, ...(state.location || {}) };
            if (history.length) payload.history = history;
            entry = { role: "bot", result: await api("/api/ai/recommend", "POST", payload) };
        } catch (error) {
            entry = { role: "error", text: error.message, retry: /Gemini|EVREN|Yapay zekâ/.test(error.message) };
        }
        if (!state.chat.includes(pending)) return;
        state.chat = state.chat.filter(item => item !== pending);
        state.chat.push(entry);
        renderChatLog();
        if (entry.role === "bot" && entry.result.mode !== "chat") chatHooks.onResults?.(entry.result.recommendations);
    }

    // ---------- business panel ----------
    function requireOwner(active) {
        const user = store.currentUser();
        if (!user) {
            navigate("/auth?" + new URLSearchParams({ returnTo: location.pathname, role: "business" }));
            return false;
        }
        if (user.role !== "business") {
            page(`<div class="panel discovery-status"><h1>Bu sayfa işletme hesapları içindir</h1>
                <p>İşletmeni eklemek için çıkış yapıp bir işletme hesabıyla giriş yapabilir ya da yeni bir işletme hesabı açabilirsin.</p>
                <a class="primary-button" href="/" data-nav>Keşfe dön</a></div>`, active);
            return false;
        }
        return true;
    }

    const WEEK_DAYS = [
        ["mon", "Pazartesi"],
        ["tue", "Salı"],
        ["wed", "Çarşamba"],
        ["thu", "Perşembe"],
        ["fri", "Cuma"],
        ["sat", "Cumartesi"],
        ["sun", "Pazar"]
    ];

    function istanbulTodayKey() {
        try {
            const short = new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Istanbul", weekday: "short" }).format(new Date()).toLowerCase();
            if (WEEK_DAYS.some(([k]) => k === short)) return short;
        } catch {
            // Fallback to local clock if Intl timeZone is unavailable.
        }
        return WEEK_DAYS[(new Date().getDay() + 6) % 7][0];
    }

    function parseInitialSchedule(rawHours) {
        const makeUniform = (open = "09:00", close = "22:00", mode = "hours") =>
            Object.fromEntries(WEEK_DAYS.map(([k]) => [k, mode === "hours" ? { mode: "hours", open, close } : { mode }]));
        if (!rawHours) return makeUniform("09:00", "22:00");
        if (typeof rawHours === "object") return rawHours;
        const trimmed = String(rawHours).trim();
        if (trimmed.startsWith("{")) {
            try {
                const parsed = JSON.parse(trimmed);
                if (WEEK_DAYS.every(([k]) => parsed && typeof parsed[k] === "object")) return parsed;
            } catch {
                // Fall through to legacy text parser.
            }
        }
        if (/7\s*\/\s*24|24\s*saat/i.test(trimmed)) return makeUniform("00:00", "23:59", "24h");
        const m = trimmed.match(/([01]?\d|2[0-3])[.:]([0-5]\d)\s*[-–—]\s*([01]?\d|2[0-3])[.:]([0-5]\d)/);
        if (m) {
            return makeUniform(`${m[1].padStart(2, "0")}:${m[2]}`, `${m[3].padStart(2, "0")}:${m[4]}`);
        }
        return makeUniform("09:00", "22:00");
    }

    function hoursEditorHtml(openingHours) {
        const schedule = parseInitialSchedule(openingHours);
        const todayKey = istanbulTodayKey();
        const todayClosed = schedule[todayKey]?.mode === "closed";
        return `<fieldset class="os-fieldset os-form-card os-hours-editor" data-hours-editor data-today-key="${todayKey}">
            <div class="os-hours-editor-head">
                <div>
                    <legend>Çalışma saatleri</legend>
                    <p class="os-muted">Gün bazlı açılış-kapanış saatlerini seç; “Şu an açık” filtresi buna göre çalışır.</p>
                </div>
                <div class="os-hours-quick-actions">
                    <button type="button" class="outline-button os-small os-hours-today-btn${todayClosed ? " is-closed-today" : ""}" data-hours-close-today aria-pressed="${todayClosed}">
                        ${todayClosed ? "Bugün tekrar aç" : "Bugün kapalı"}
                    </button>
                    <button type="button" class="outline-button os-small" data-hours-copy-all title="Pazartesi saatini tüm günlere uygular">Tüm haftaya kopyala</button>
                </div>
            </div>
            <input type="hidden" name="openingHours" value="">
            <div class="os-hours-rows">
                ${WEEK_DAYS.map(([key, label]) => {
                    const entry = schedule[key] || { mode: "hours", open: "09:00", close: "22:00" };
                    const mode = ["hours", "closed", "24h"].includes(entry.mode) ? entry.mode : "hours";
                    const openVal = entry.open || "09:00";
                    const closeVal = entry.close || "22:00";
                    const isToday = key === todayKey;
                    return `<div class="os-hours-row${isToday ? " is-today" : ""}${mode === "closed" ? " is-closed" : ""}" data-hours-day="${key}">
                        <div class="os-hours-day-label">
                            <strong>${label}</strong>
                            ${isToday ? `<span class="os-today-pill">Bugün</span>` : ""}
                        </div>
                        <select class="os-hours-mode" data-hours-mode="${key}" aria-label="${label} çalışma durumu">
                            <option value="hours" ${mode === "hours" ? "selected" : ""}>Açık</option>
                            <option value="closed" ${mode === "closed" ? "selected" : ""}>Kapalı</option>
                            <option value="24h" ${mode === "24h" ? "selected" : ""}>24 saat açık</option>
                        </select>
                        <div class="os-hours-times" data-hours-times="${key}" ${mode === "hours" ? "" : "hidden"}>
                            <input type="time" data-hours-open="${key}" value="${escapeHtml(openVal)}" aria-label="${label} açılış saati">
                            <span class="os-hours-sep">–</span>
                            <input type="time" data-hours-close="${key}" value="${escapeHtml(closeVal)}" aria-label="${label} kapanış saati">
                        </div>
                        <span class="os-hours-state-text" data-hours-text="${key}" ${mode === "hours" ? "hidden" : ""}>
                            ${mode === "24h" ? "24 saat kesintisiz açık" : "Bu gün hizmet verilmiyor"}
                        </span>
                    </div>`;
                }).join("")}
            </div>
        </fieldset>`;
    }

    function readHoursEditor(form) {
        const editor = form.querySelector("[data-hours-editor]");
        if (!editor) return null;
        const schedule = {};
        for (const [key, label] of WEEK_DAYS) {
            const mode = editor.querySelector(`[data-hours-mode="${key}"]`)?.value || "hours";
            if (mode === "closed" || mode === "24h") {
                schedule[key] = { mode };
            } else {
                const open = (editor.querySelector(`[data-hours-open="${key}"]`)?.value || "").trim();
                const close = (editor.querySelector(`[data-hours-close="${key}"]`)?.value || "").trim();
                if (!open || !close) {
                    const err = new Error(`${label} için açılış ve kapanış saatini seçin.`);
                    err.field = "openingHours";
                    throw err;
                }
                if (open === close) {
                    const err = new Error(`${label} için açılış ve kapanış saati aynı olamaz (24 saat açık seçeneğini kullanın).`);
                    err.field = "openingHours";
                    throw err;
                }
                schedule[key] = { mode: "hours", open, close };
            }
        }
        return schedule;
    }

    function bindHoursEditor(form) {
        const editor = form?.querySelector("[data-hours-editor]");
        if (!editor) return;
        const todayKey = editor.dataset.todayKey || istanbulTodayKey();
        const hiddenInput = editor.querySelector('input[name="openingHours"]');
        const todayBtn = editor.querySelector("[data-hours-close-today]");

        const syncRowUI = () => {
            const draft = {};
            for (const [key] of WEEK_DAYS) {
                const row = editor.querySelector(`[data-hours-day="${key}"]`);
                const mode = editor.querySelector(`[data-hours-mode="${key}"]`)?.value || "hours";
                const times = editor.querySelector(`[data-hours-times="${key}"]`);
                const txt = editor.querySelector(`[data-hours-text="${key}"]`);
                const open = editor.querySelector(`[data-hours-open="${key}"]`)?.value || "09:00";
                const close = editor.querySelector(`[data-hours-close="${key}"]`)?.value || "22:00";
                row?.classList.toggle("is-closed", mode === "closed");
                if (times) times.hidden = mode !== "hours";
                if (txt) {
                    txt.hidden = mode === "hours";
                    txt.textContent = mode === "24h" ? "24 saat kesintisiz açık" : "Bu gün hizmet verilmiyor";
                }
                draft[key] = mode === "hours" ? { mode, open, close } : { mode };
            }
            if (hiddenInput) hiddenInput.value = JSON.stringify(draft);
            const isClosedToday = draft[todayKey]?.mode === "closed";
            if (todayBtn) {
                todayBtn.setAttribute("aria-pressed", String(isClosedToday));
                todayBtn.classList.toggle("is-closed-today", isClosedToday);
                todayBtn.textContent = isClosedToday ? "Bugün tekrar aç" : "Bugün kapalı";
            }
        };

        editor.addEventListener("change", syncRowUI);
        editor.addEventListener("input", syncRowUI);

        todayBtn?.addEventListener("click", () => {
            const modeSelect = editor.querySelector(`[data-hours-mode="${todayKey}"]`);
            if (!modeSelect) return;
            modeSelect.value = modeSelect.value === "closed" ? "hours" : "closed";
            syncRowUI();
        });

        editor.querySelector("[data-hours-copy-all]")?.addEventListener("click", () => {
            const monMode = editor.querySelector('[data-hours-mode="mon"]')?.value || "hours";
            const monOpen = editor.querySelector('[data-hours-open="mon"]')?.value || "09:00";
            const monClose = editor.querySelector('[data-hours-close="mon"]')?.value || "22:00";
            for (const [key] of WEEK_DAYS) {
                if (key === "mon") continue;
                const ms = editor.querySelector(`[data-hours-mode="${key}"]`);
                const op = editor.querySelector(`[data-hours-open="${key}"]`);
                const cl = editor.querySelector(`[data-hours-close="${key}"]`);
                if (ms) ms.value = monMode;
                if (op) op.value = monOpen;
                if (cl) cl.value = monClose;
            }
            syncRowUI();
            toast("Pazartesi saatleri tüm haftaya uygulandı.", "success");
        });

        syncRowUI();
    }

    function businessForm(business) {
        const b = business || { name: "", categoryId: "", description: "", address: "", phone: "", openingHours: "", amenities: [], latitude: "", longitude: "" };
        return `<form data-business-form="business" class="os-form os-business-form" data-mode="${business ? "update" : "create"}">
            <div class="os-business-form-grid">
                <div class="os-form-column">
                    <div class="os-form-card">
                        <h2>Temel bilgiler ve iletişim</h2>
                        <div class="os-grid-2">
                            <label>İşletme adı<input name="name" value="${escapeHtml(b.name)}" required maxlength="80"></label>
                            <label>Kategori<select name="categoryId" required>
                                <option value="">Seç</option>
                                ${state.categories.map(c => `<option value="${c.id}" ${c.id === b.categoryId ? "selected" : ""}>${escapeHtml(c.name)}</option>`).join("")}
                            </select></label>
                        </div>
                        <label>Açıklama<textarea name="description" maxlength="500" rows="3">${escapeHtml(b.description)}</textarea></label>
                        <label>Telefon<input name="phone" value="${escapeHtml(b.phone)}" maxlength="30" inputmode="tel" placeholder="0312 …"></label>
                    </div>
                    ${hoursEditorHtml(b.openingHours)}
                    <fieldset class="os-fieldset os-form-card">
                        <legend>Fiziki şartlar</legend>
                        <p class="os-muted">Öneri asistanı kullanıcı isteklerini bu özelliklerle eşleştirir.</p>
                        <div class="os-checks">${state.amenities.map(a => `<label class="os-check"><input type="checkbox" name="amenities" data-list value="${a.key}" ${b.amenities.includes(a.key) ? "checked" : ""}> ${escapeHtml(a.label)}</label>`).join("")}</div>
                    </fieldset>
                </div>
                <fieldset class="os-fieldset os-form-card">
                    <legend>Adres ve haritadaki konum</legend>
                    <div class="os-address-row">
                        <label>Adres<input name="address" value="${escapeHtml(b.address)}" required maxlength="200" placeholder="Mahalle, ilçe, şehir"></label>
                        <button type="button" class="outline-button os-geocode-btn" data-geocode-address>${icon("search", { size: 16 })}Haritada bul</button>
                    </div>
                    <p class="os-muted os-geocode-status" data-geocode-status aria-live="polite" hidden></p>
                    <p class="os-muted">Haritaya tıklayarak işaretçiyi işletmenin yerine koy.</p>
                    <div class="os-picker-map" id="os-picker-map"></div>
                    <div class="os-grid-2 os-coords">
                        <label>Enlem<input name="latitude" value="${escapeHtml(b.latitude)}" inputmode="decimal" required></label>
                        <label>Boylam<input name="longitude" value="${escapeHtml(b.longitude)}" inputmode="decimal" required></label>
                    </div>
                    <button type="button" class="outline-button os-small" data-picker-locate>${icon("locate", { size: 15 })}Konumumu kullan</button>
                </fieldset>
            </div>
            <p class="os-form-error" role="alert" hidden></p>
            <div class="os-form-submit">
                <button class="primary-button" type="submit">${business ? "Değişiklikleri kaydet" : "İşletmeyi oluştur"}</button>
            </div>
        </form>`;
    }

    function initPicker(form) {
        bindHoursEditor(form);
        state.map?.remove();
        state.map = null;
        const lat = form.elements.latitude;
        const lng = form.elements.longitude;
        let place = (lngLat) => {
            lat.value = lngLat[1].toFixed(6);
            lng.value = lngLat[0].toFixed(6);
        };
        if (window.maplibregl) {
            const known = Number(lat.value) && Number(lng.value);
            const start = known ? [Number(lng.value), Number(lat.value)] : ANKARA;
            try {
                state.map = new maplibregl.Map({ container: "os-picker-map", style: currentMapStyle(), center: start, zoom: known ? 15 : 11.5 });
                state.map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
            } catch {
                state.map = null;
            }
            if (state.map) {
                const map = state.map;
                let marker = null;
                place = (lngLat, fly) => {
                    lat.value = lngLat[1].toFixed(6);
                    lng.value = lngLat[0].toFixed(6);
                    if (!marker) {
                        const pin = document.createElement("div");
                        pin.className = "discovery-pin selected";
                        marker = new maplibregl.Marker({ element: pin, anchor: "bottom", offset: [0, -7], draggable: true }).setLngLat(lngLat).addTo(map);
                        marker.on("dragend", () => {
                            const point = marker.getLngLat();
                            place([point.lng, point.lat]);
                        });
                    } else {
                        marker.setLngLat(lngLat);
                    }
                    if (fly) map.flyTo({ center: lngLat, zoom: 15 });
                };
                if (known) place(start);
                map.on("click", event => place([event.lngLat.lng, event.lngLat.lat]));
                form.addEventListener("change", event => {
                    if ((event.target === lat || event.target === lng) && Number(lat.value) && Number(lng.value)) {
                        place([Number(lng.value), Number(lat.value)], true);
                    }
                });
            }
        }
        form.querySelector("[data-picker-locate]")?.addEventListener("click", async () => {
            try {
                const here = await requestLocation();
                place([here.longitude, here.latitude], true);
            } catch (error) {
                toast(error.message, "error");
            }
        });
        const geocodeButton = form.querySelector("[data-geocode-address]");
        const geocodeStatus = form.querySelector("[data-geocode-status]");
        const setStatus = (message, isError = false) => {
            if (!geocodeStatus) return;
            geocodeStatus.textContent = message || "";
            geocodeStatus.hidden = !message;
            geocodeStatus.classList.toggle("os-geocode-error", isError);
        };
        geocodeButton?.addEventListener("click", async () => {
            const address = (form.elements.address?.value || "").trim();
            if (address.length < 3) {
                setStatus("Konum aramak için önce en az 3 karakterlik bir adres yaz.", true);
                form.elements.address?.focus();
                return;
            }
            geocodeButton.disabled = true;
            setStatus("Adres haritada aranıyor…");
            try {
                const result = await api("/api/my/geocode?q=" + encodeURIComponent(address));
                if (!form.isConnected) return;
                place([result.longitude, result.latitude], true);
                setStatus(`Konum önerildi (${result.displayName}). İşaretçiyi sürükleyerek düzeltebilirsin.`);
            } catch (error) {
                if (!form.isConnected) return;
                setStatus(error.message || "Adres bulunamadı. Haritaya tıklayarak konumu elle seçebilirsin.", true);
            } finally {
                if (geocodeButton.isConnected) geocodeButton.disabled = false;
            }
        });
    }

    function deltaText(stat) {
        const diff = stat.last7 - stat.previous7;
        if (!stat.last7 && !stat.previous7) return "Henüz veri yok";
        if (diff === 0) return "Önceki 7 günle aynı";
        return `${icon(diff > 0 ? "trend-up" : "trend-down", { size: 14 })} ${Math.abs(diff)} · önceki 7 güne göre`;
    }

    // note güvenilir HTML'dir (sayılar, sabit metin ve simgeler); kullanıcı verisi buraya girmez.
    function shortDayLabel(iso) {
        if (!iso || iso.length < 10) return "";
        const months = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
        const month = Number(iso.slice(5, 7));
        const day = Number(iso.slice(8, 10));
        return `${day} ${months[month - 1] || ""}`.trim();
    }

    function trendChartHtml(views, recommended) {
        const vDaily = Array.isArray(views?.daily) ? views.daily : [];
        const rDaily = Array.isArray(recommended?.daily) ? recommended.daily : [];
        const count = Math.max(vDaily.length, rDaily.length);
        if (!count) return "";
        const days = Array.from({ length: count }, (_, i) => vDaily[i]?.day || rDaily[i]?.day || "");
        const vVals = Array.from({ length: count }, (_, i) => Number(vDaily[i]?.count || 0));
        const rVals = Array.from({ length: count }, (_, i) => Number(rDaily[i]?.count || 0));
        const maxVal = Math.max(1, ...vVals, ...rVals);
        const niceMax = maxVal <= 4 ? maxVal : Math.ceil(maxVal / 2) * 2;
        const w = 560, h = 172, padL = 34, padR = 16, padT = 18, padB = 30;
        const plotW = w - padL - padR;
        const plotH = h - padT - padB;
        const xAt = i => count === 1 ? padL + plotW / 2 : padL + (i / (count - 1)) * plotW;
        const yAt = v => padT + plotH - (v / niceMax) * plotH;
        const linePath = vals => vals.map((v, i) => `${i === 0 ? "M" : "L"}${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(" ");
        const areaPath = vals => `${linePath(vals)} L${xAt(count - 1).toFixed(1)},${(padT + plotH).toFixed(1)} L${xAt(0).toFixed(1)},${(padT + plotH).toFixed(1)} Z`;
        const gridTicks = [0, niceMax / 2, niceMax].filter((t, i, arr) => arr.indexOf(t) === i);
        const total = vVals.reduce((a, b) => a + b, 0) + rVals.reduce((a, b) => a + b, 0);
        return `<section class="panel os-section os-pro-card os-trend-section" data-trend-chart aria-label="Son 7 gün trend grafiği">
            <div class="os-section-head os-trend-head">
                <div>
                    <h2>Son 7 gün trendi</h2>
                    <p class="os-muted">${total ? "Günlük görüntülenme ve öneri asistanı performansı." : "Henüz hareket yok; ziyaretler ve öneriler geldikçe grafik burada oluşur."}</p>
                </div>
                <div class="os-trend-legend">
                    <span class="os-trend-legend-item"><i class="os-legend-dot is-views"></i>Görüntülenme <strong>${escapeHtml(views?.last7 ?? 0)}</strong></span>
                    <span class="os-trend-legend-item"><i class="os-legend-dot is-recs"></i>Öneri asistanı <strong>${escapeHtml(recommended?.last7 ?? 0)}</strong></span>
                </div>
            </div>
            <div class="os-trend-chart-wrap">
                <svg class="os-trend-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Son 7 günlük görüntülenme ve öneri grafiği">
                    <defs>
                        <linearGradient id="os-views-area" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" class="os-area-stop-top"></stop>
                            <stop offset="100%" class="os-area-stop-bottom"></stop>
                        </linearGradient>
                    </defs>
                    ${gridTicks.map(tick => {
                        const y = yAt(tick).toFixed(1);
                        const label = Number.isInteger(tick) ? tick : tick.toFixed(1);
                        return `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" class="os-trend-grid" />
                            <text x="${padL - 8}" y="${Number(y) + 4}" text-anchor="end" class="os-trend-axis-label">${escapeHtml(label)}</text>`;
                    }).join("")}
                    <path d="${areaPath(vVals)}" fill="url(#os-views-area)" />
                    <path d="${linePath(vVals)}" class="os-trend-line is-views" />
                    <path d="${linePath(rVals)}" class="os-trend-line is-recs" />
                    ${vVals.map((v, i) => `<circle cx="${xAt(i).toFixed(1)}" cy="${yAt(v).toFixed(1)}" r="3.5" class="os-trend-dot is-views"><title>${escapeHtml(shortDayLabel(days[i]))}: ${v} görüntülenme</title></circle>`).join("")}
                    ${rVals.map((v, i) => `<circle cx="${xAt(i).toFixed(1)}" cy="${yAt(v).toFixed(1)}" r="3.5" class="os-trend-dot is-recs"><title>${escapeHtml(shortDayLabel(days[i]))}: ${v} öneri</title></circle>`).join("")}
                    ${days.map((day, i) => `<text x="${xAt(i).toFixed(1)}" y="${h - 8}" text-anchor="middle" class="os-trend-axis-label">${escapeHtml(shortDayLabel(day))}</text>`).join("")}
                </svg>
            </div>
        </section>`;
    }

    function statTile(label, value, note, help = "", iconName = "") {
        return `<div class="os-stat os-stat-pro" title="${escapeHtml(help)}">
            ${iconName ? `<span class="os-stat-icon">${icon(iconName, { size: 17 })}</span>` : ""}
            <span class="os-stat-label">${escapeHtml(label)}</span>
            <strong class="os-stat-value">${escapeHtml(value)}</strong>
            <span class="os-stat-note">${note}</span>
        </div>`;
    }

    function liveCampaignRow(c) {
        const soon = c.daysLeft !== null && c.daysLeft <= 7;
        const left = c.daysLeft === null ? "Süresiz" : c.daysLeft === 0 ? "Bugün bitiyor" : `${c.daysLeft} gün kaldı`;
        return `<li>
            <div><strong>${escapeHtml(c.title)}</strong> ${c.discountText ? `<span class="os-discount os-small">${escapeHtml(c.discountText)}</span>` : ""}
                <small>${c.endsOn ? formatDate(c.endsOn) + " tarihine kadar" : "Bitiş tarihi yok"}</small></div>
            <span class="os-status ${soon ? "os-status-planned" : "os-status-live"}">${soon ? icon("hourglass", { size: 14 }) : ""}${left}</span>
        </li>`;
    }

    let activeQrBusiness = null;

    function slugifyFilename(name) {
        return String(name || "menu")
            .toLocaleLowerCase("tr-TR")
            .replace(/ğ/g, "g").replace(/ü/g, "u").replace(/ş/g, "s")
            .replace(/ı/g, "i").replace(/ö/g, "o").replace(/ç/g, "c")
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "") || "menu";
    }

    function roundRectPath(ctx, x, y, w, h, r) {
        ctx.beginPath();
        ctx.moveTo(x + r, y);
        ctx.arcTo(x + w, y, x + w, y + h, r);
        ctx.arcTo(x + w, y + h, x, y + h, r);
        ctx.arcTo(x, y + h, x, y, r);
        ctx.arcTo(x, y, x + w, y, r);
        ctx.closePath();
    }

    function wrapCanvasText(ctx, text, maxWidth, maxLines = 2) {
        const words = String(text || "").trim().split(/\s+/).filter(Boolean);
        if (!words.length) return [""];
        const lines = [];
        let current = words[0];
        for (let i = 1; i < words.length; i++) {
            const candidate = current + " " + words[i];
            if (ctx.measureText(candidate).width <= maxWidth) {
                current = candidate;
            } else {
                lines.push(current);
                current = words[i];
            }
        }
        lines.push(current);
        if (lines.length > maxLines) {
            const trimmed = lines.slice(0, maxLines);
            trimmed[maxLines - 1] = trimmed[maxLines - 1].replace(/\s*\S*$/, "") + "…";
            return trimmed;
        }
        return lines;
    }

    function drawQrMenuCanvas(canvas, business, targetUrl, variant = "warm") {
        const ctx = canvas.getContext("2d");
        const W = 900, H = 1180;
        canvas.width = W;
        canvas.height = H;
        const dark = variant === "dark";
        const palette = dark ? {
            bg: "#0f141e",
            card: "#171e2b",
            border: "#2c384b",
            pillBg: "rgba(249, 115, 22, 0.18)",
            pillText: "#fdba74",
            title: "#f8fafc",
            sub: "#94a3b8",
            qrBox: "#ffffff",
            qrBorder: "#334155",
            qrDark: "#0f172a",
            accent: "#f97316",
            footer: "#64748b"
        } : {
            bg: "#f8f7f4",
            card: "#ffffff",
            border: "#e6e3dc",
            pillBg: "#fff5ed",
            pillText: "#c2410c",
            title: "#0f172a",
            sub: "#64748b",
            qrBox: "#ffffff",
            qrBorder: "#e6e3dc",
            qrDark: "#0f172a",
            accent: "#ea580c",
            footer: "#64748b"
        };

        // Background
        ctx.fillStyle = palette.bg;
        ctx.fillRect(0, 0, W, H);

        // Main card
        roundRectPath(ctx, 44, 44, W - 88, H - 88, 40);
        ctx.fillStyle = palette.card;
        ctx.fill();
        ctx.lineWidth = 3;
        ctx.strokeStyle = palette.border;
        ctx.stroke();

        // Top accent bar
        roundRectPath(ctx, W / 2 - 64, 88, 128, 8, 4);
        ctx.fillStyle = palette.accent;
        ctx.fill();

        // Eyebrow pill
        const eyebrow = (business.categoryName ? `${business.categoryName} · Dijital Menü` : "Dijital QR Menü").toLocaleUpperCase("tr-TR");
        ctx.font = "700 22px Inter, Arial, sans-serif";
        const pillW = Math.min(W - 200, ctx.measureText(eyebrow).width + 52);
        roundRectPath(ctx, (W - pillW) / 2, 126, pillW, 46, 23);
        ctx.fillStyle = palette.pillBg;
        ctx.fill();
        ctx.fillStyle = palette.pillText;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(eyebrow, W / 2, 150);

        // Business Name
        ctx.fillStyle = palette.title;
        ctx.font = "800 54px 'Plus Jakarta Sans', Inter, Arial, sans-serif";
        const nameLines = wrapCanvasText(ctx, business.name || "İşletme Menüsü", W - 180, 2);
        let titleY = nameLines.length === 1 ? 245 : 222;
        for (const line of nameLines) {
            ctx.fillText(line, W / 2, titleY);
            titleY += 64;
        }

        // QR Frame
        const qr = window.qrcode(0, "M");
        qr.addData(targetUrl);
        qr.make();
        const modules = qr.getModuleCount();
        const frameSize = 540;
        const frameX = (W - frameSize) / 2;
        const frameY = 340;
        roundRectPath(ctx, frameX, frameY, frameSize, frameSize, 32);
        ctx.fillStyle = palette.qrBox;
        ctx.fill();
        ctx.lineWidth = 2.5;
        ctx.strokeStyle = palette.qrBorder;
        ctx.stroke();

        const quietZone = 44;
        const usable = frameSize - quietZone * 2;
        const cell = usable / modules;
        const offset = frameX + quietZone;
        const offsetY = frameY + quietZone;
        ctx.fillStyle = palette.qrDark;
        for (let r = 0; r < modules; r++) {
            for (let c = 0; c < modules; c++) {
                if (qr.isDark(r, c)) {
                    ctx.fillRect(
                        Math.floor(offset + c * cell),
                        Math.floor(offsetY + r * cell),
                        Math.ceil(cell),
                        Math.ceil(cell)
                    );
                }
            }
        }

        // Call-to-action instruction
        ctx.fillStyle = palette.title;
        ctx.font = "700 30px 'Plus Jakarta Sans', Inter, Arial, sans-serif";
        ctx.fillText("Menüyü görmek için telefonunuzla okutun", W / 2, 948);

        ctx.fillStyle = palette.sub;
        ctx.font = "500 22px Inter, Arial, sans-serif";
        ctx.fillText("Güncel ürünler, fotoğraflar ve kampanyalar ekranınızda", W / 2, 992);

        // Divider + Footer
        ctx.beginPath();
        ctx.moveTo(160, 1044);
        ctx.lineTo(W - 160, 1044);
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = palette.border;
        ctx.stroke();

        ctx.fillStyle = palette.footer;
        ctx.font = "600 21px Inter, Arial, sans-serif";
        ctx.fillText("Önersene · Masa QR Menü", W / 2, 1086);
    }

    function openQrMenuModal(business) {
        if (!business) return;
        if (typeof window.qrcode !== "function") {
            return toast("QR oluşturucu yüklenemedi.", "error");
        }
        document.querySelector("[data-qr-menu-dialog]")?.remove();
        const targetUrl = `${location.origin}/business-detail?id=${encodeURIComponent(business.id)}#menu`;
        let variant = "warm";
        const dialog = document.createElement("dialog");
        dialog.className = "os-qr-dialog";
        dialog.dataset.qrMenuDialog = "true";
        dialog.setAttribute("aria-labelledby", "os-qr-dialog-title");
        dialog.innerHTML = `
            <div class="os-qr-dialog-head">
                <div>
                    <span class="discovery-eyebrow">Masaya Koymalık Kart</span>
                    <h2 id="os-qr-dialog-title">Yazdırılabilir QR Menü</h2>
                </div>
                <button type="button" class="outline-button os-small" data-qr-close>Kapat</button>
            </div>
            <div class="os-segmented os-qr-theme-switch" role="group" aria-label="Kart teması">
                <button type="button" data-qr-variant="warm" aria-pressed="true">Sıcak Krem</button>
                <button type="button" data-qr-variant="dark" aria-pressed="false">Koyu Kontrast</button>
            </div>
            <div class="os-qr-preview-wrap">
                <canvas class="os-qr-canvas" data-qr-canvas aria-label="${escapeHtml(business.name)} QR Menü kartı önizlemesi"></canvas>
            </div>
            <p class="os-muted os-qr-url-note">${escapeHtml(targetUrl)}</p>
            <div class="os-row os-qr-actions">
                <button type="button" class="primary-button" data-download-qr-png>${icon("qr", { size: 16 })}PNG Olarak İndir</button>
                <button type="button" class="outline-button" data-print-qr-card>Yazdır</button>
                <button type="button" class="outline-button" data-copy-qr-url>Bağlantıyı Kopyala</button>
            </div>`;
        document.body.appendChild(dialog);
        const canvas = dialog.querySelector("[data-qr-canvas]");
        const redraw = () => drawQrMenuCanvas(canvas, business, targetUrl, variant);
        redraw();

        dialog.addEventListener("close", () => dialog.remove());
        dialog.addEventListener("click", event => {
            if (event.target === dialog || event.target.closest("[data-qr-close]")) {
                dialog.close();
                return;
            }
            const variantBtn = event.target.closest("[data-qr-variant]");
            if (variantBtn) {
                variant = variantBtn.dataset.qrVariant;
                for (const b of dialog.querySelectorAll("[data-qr-variant]")) {
                    b.setAttribute("aria-pressed", String(b.dataset.qrVariant === variant));
                }
                redraw();
                return;
            }
            if (event.target.closest("[data-download-qr-png]")) {
                const link = document.createElement("a");
                link.download = `qr-menu-${slugifyFilename(business.name)}.png`;
                link.href = canvas.toDataURL("image/png");
                link.click();
                toast("QR Menü kartı PNG olarak indirildi.", "success");
                return;
            }
            if (event.target.closest("[data-print-qr-card]")) {
                const dataUrl = canvas.toDataURL("image/png");
                const win = window.open("", "_blank", "noopener,noreferrer,width=720,height=920");
                if (!win) {
                    toast("Yazdırma penceresi engellendi; PNG indirip yazdırabilirsin.", "error");
                    return;
                }
                win.document.write(`<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8"><title>${escapeHtml(business.name)} — QR Menü</title><style>body{margin:0;display:grid;place-items:center;min-height:100vh;background:#fff}img{max-width:12cm;width:100%;height:auto}@page{margin:1cm}</style></head><body><img src="${dataUrl}" alt="QR Menü"><script>window.onload=function(){window.print();}<\/script></body></html>`);
                win.document.close();
                return;
            }
            if (event.target.closest("[data-copy-qr-url]")) {
                navigator.clipboard?.writeText(targetUrl)
                    .then(() => toast("Menü bağlantısı panoya kopyalandı.", "success"))
                    .catch(() => toast("Bağlantı kopyalanamadı.", "error"));
            }
        });

        if (typeof dialog.showModal === "function") dialog.showModal();
        else dialog.setAttribute("open", "");
    }

    function verificationBanner(b) {
        const status = b.status || (b.verified ? "approved" : "draft");
        const meta = {
            approved: {
                label: "Onaylandı",
                cls: "os-status-approved",
                note: "İşletmen doğrulandı ve keşif ekranında doğrulanmış rozetiyle görünüyor.",
                canSubmit: false
            },
            pending: {
                label: "Onay bekliyor",
                cls: "os-status-planned",
                note: "Doğrulama başvurun yönetici incelemesinde. Sonuçlandığında durum burada güncellenir.",
                canSubmit: false
            },
            rejected: {
                label: "Reddedildi",
                cls: "os-status-rejected",
                note: b.statusNote ? `Red gerekçesi: ${b.statusNote}` : "Doğrulama başvurun reddedildi. Bilgilerini güncelleyip tekrar gönderebilirsin.",
                canSubmit: true
            },
            draft: {
                label: "Taslak",
                cls: "",
                note: "İşletmenin keşif ekranında doğrulanmış rozeti alması için başvurunu yönetici onayına gönder.",
                canSubmit: true
            }
        }[status] || { label: status, cls: "", note: "", canSubmit: false };
        return `<section class="panel os-section os-verification-banner os-verification-${escapeHtml(status)}" data-verification-status="${escapeHtml(status)}">
                <div class="os-verification-info">
                    <div class="os-row os-verification-head">
                        <span class="os-verification-icon">${icon(status === "approved" ? "check" : status === "pending" ? "hourglass" : "sparkles", { size: 17 })}</span>
                        <strong>İşletme doğrulama durumu</strong>
                        <span class="os-status ${meta.cls}">${escapeHtml(meta.label)}</span>
                    </div>
                    <p class="os-muted">${escapeHtml(meta.note)}</p>
                </div>
                ${meta.canSubmit ? `<form class="os-form" data-business-form="verification" style="flex:1 1 100%;min-width:0">
                    <label>Doğrulama açıklaması
                        <textarea name="note" required maxlength="500" rows="3" placeholder="İşletmeyle ilişkinizi ve başvuru nedeninizi kısaca yazın."></textarea>
                    </label>
                    <p class="os-form-error" role="alert" hidden></p>
                    <button type="submit" class="primary-button os-small" data-submit-verification>${status === "rejected" ? "Tekrar doğrulama için gönder" : "Doğrulama için gönder"}</button>
                </form>` : ""}
            </section>`;
    }

    function dashboardHtml(d) {
        const b = d.business;
        activeQrBusiness = b;
        const done = d.checklist.filter(item => item.done).length;
        const percent = Math.round(done / d.checklist.length * 100);
        const missing = d.checklist.filter(item => !item.done);
        const photoUrl = window.OnerseneDiscovery.getBusinessPhoto(b);
        return `<header class="os-merchant-hero">
                <div class="os-merchant-hero-left">
                    <div class="os-merchant-avatar">
                        <img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(b.name)}" loading="lazy" onerror="this.remove()">
                    </div>
                    <div class="os-merchant-identity">
                        <span class="discovery-eyebrow">${escapeHtml(b.categoryName)} · İşletme paneli</span>
                        <h1>${escapeHtml(b.name)}</h1>
                        <div class="os-merchant-meta">
                            <span>${icon("pin", { size: 14 })}${escapeHtml(b.address)}</span>
                            <span class="os-count-pill os-small">${icon("bookmark", { size: 12 })} ${d.savedCount} kayıt</span>
                        </div>
                        ${b.rating == null ? `<small class="os-muted">Henüz puanın yok; kullanıcılar değerlendirdikçe oluşacak.</small>` : ""}
                    </div>
                </div>
                <div class="os-row os-merchant-actions">
                    <button type="button" class="outline-button" data-open-qr-menu>${icon("qr", { size: 15 })}QR Menü Kartı</button>
                    <a class="outline-button" href="/business-detail?id=${b.id}" data-nav>Ziyaretçi görünümü</a>
                    <a class="primary-button" href="/panel/edit" data-nav>${icon("pencil", { size: 15 })}Bilgileri düzenle</a>
                </div>
            </header>
            ${verificationBanner(b)}
            <section class="os-stats os-stats-5" aria-label="Son 7 gün">
                ${statTile("Profil görüntülenme", d.views.last7, deltaText(d.views), "Son 7 günde işletme detay sayfanı açan ziyaretçi sayısı (kendi görüntülemelerin sayılmaz)", "user")}
                ${statTile("Öneri asistanında", d.recommended.last7, deltaText(d.recommended), "Son 7 günde öneri asistanının seni kaç kez önerdiği", "sparkles")}
                ${statTile("Ortalama puan", d.reviewSummary?.average ?? "—", d.reviewSummary?.count ? `${d.reviewSummary.count} değerlendirme` : "Henüz puan yok", "", "star")}
                ${statTile("Yayındaki kampanya", d.liveCampaigns.length, d.plannedCampaigns.length ? `${d.plannedCampaigns.length} planlı` : `${d.campaignCount} toplam`, "", "percent")}
                ${statTile("Menüdeki ürün", d.menuCount, d.menuCount ? "Detay sayfanda görünüyor" : "Menü boş", "", "book")}
            </section>
            <p class="os-muted os-stats-caption">Görüntülenme ve öneri sayıları son 7 günü kapsar.</p>
            ${trendChartHtml(d.views, d.recommended)}
            <div class="os-dash-grid">
                <section class="panel os-section os-pro-card">
                    <div class="os-section-head"><h2>Yayındaki kampanyalar</h2><a href="/panel/campaigns" data-nav class="os-link">Tümü</a></div>
                    ${d.liveCampaigns.length ? `<ul class="os-manage-list os-compact-list">${d.liveCampaigns.map(liveCampaignRow).join("")}</ul>`
                        : `<p class="os-muted">Yayında kampanyan yok. Kampanyalı işletmeler kullanıcıların haritasında turuncu görünür ve öneri asistanında öne çıkar.</p>
                           <a class="primary-button os-cta" href="/panel/campaigns" data-nav>Kampanya oluştur</a>`}
                </section>
                <section class="panel os-section os-pro-card">
                    <div class="os-section-head"><h2>Profil doluluğu</h2><span class="os-meter-figure">%${percent}</span></div>
                    <div class="os-meter" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-label="Profil doluluğu"><span style="width:${percent}%"></span></div>
                    ${missing.length ? `<p class="os-muted">Eksiksiz profiller öneri asistanında daha iyi eşleşir.</p>
                        <ul class="os-todo">${missing.map(item => `<li><a href="${item.href}" data-nav>${escapeHtml(item.label)} ${icon("arrow-right", { size: 14 })}</a></li>`).join("")}</ul>`
                        : `<p class="os-muted">${icon("check", { size: 16 })} Profilin eksiksiz.</p>`}
                </section>
            </div>
            <section class="panel os-section os-pro-card">
                <div class="os-section-head">
                    <h2>Son yorumlar</h2>
                    <span class="os-muted">${d.reviewSummary?.count ? `${d.reviewSummary.average} / 5 · ${d.reviewSummary.count} değerlendirme` : "Henüz yorum yok"}</span>
                </div>
                ${(d.recentReviews || []).length ? `<ul class="os-review-list">${d.recentReviews.map(item => reviewItemHtml(item, { allowReply: true })).join("")}</ul>`
                    : `<p class="os-muted">Kullanıcılar işletmeni değerlendirdikçe son yorumlar burada görünür.</p>`}
            </section>
            <section class="panel os-section os-pro-card">
                <h2>Hızlı işlemler</h2>
                <div class="os-quick">
                    <a href="/panel/campaigns" data-nav><span>${icon("percent")}</span>Yeni kampanya</a>
                    <a href="/panel/menu" data-nav><span>${icon("book")}</span>Menüye ürün ekle</a>
                    <button type="button" class="os-quick-button" data-open-qr-menu><span>${icon("qr")}</span>QR Menü indir</button>
                    <a href="/panel/edit" data-nav><span>${icon("pencil")}</span>Bilgileri düzenle</a>
                </div>
            </section>`;
    }

    function renderPanel() {
        const request = begin();
        if (!requireOwner("summary")) return leave;
        loading("summary");
        Promise.all([referenceData(), api("/api/my/dashboard")]).then(([, data]) => {
            if (request !== state.request) return;
            if (!data.business) {
                page(`<header class="os-page-head"><span class="discovery-eyebrow">İşletme paneli</span><h1>İşletmeni ekle</h1>
                        <p class="os-muted">Bilgilerini kaydettiğinde işletmen kullanıcıların haritasında görünür; ardından kampanya ve menü ekleyebilirsin.</p></header>
                    <section class="panel os-section os-pro-card">${businessForm(null)}</section>`, "summary");
                initPicker(document.querySelector("[data-business-form=business]"));
                return;
            }
            page(dashboardHtml(data) + `<section class="panel os-section os-pro-card"><div class="os-section-head"><h2>Kampanya ve kupon istatistikleri</h2><button class="primary-button os-small" data-verify>${icon("check", { size: 15 })}Kupon doğrula</button></div><div data-coupon-stats></div></section>`, "summary", "os-dashboard");
            window.Coupons.stats();
        }).catch(error => {
            if (request === state.request) errorPage("summary", error.message);
        });
        return leave;
    }

    const ALLOWED_PHOTO_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
    const MAX_PHOTO_BYTES = 2 * 1024 * 1024;

    function photosSection(photos) {
        const hasCover = photos.some(photo => photo.isCover);
        const full = photos.length >= 5;
        return `<section class="panel os-section os-photo-manager" data-photo-manager>
            <div class="os-section-head">
                <h2>Fotoğraflar</h2>
                <span class="os-muted">${photos.length}/5</span>
            </div>
            <p class="os-muted">Kapak fotoğrafın keşif listesinde, işletme detayında ve öneri kartlarında görünür. JPEG, PNG veya WebP · en fazla 2 MB.</p>
            <div class="os-row os-photo-controls">
                <label class="primary-button os-file-button${full && !hasCover ? " is-disabled" : ""}">
                    <span>${hasCover ? "Kapak fotoğrafını değiştir" : "Kapak fotoğrafı yükle"}</span>
                    <input type="file" accept="image/jpeg,image/png,image/webp" data-photo-upload="${hasCover ? "replaceCover" : "cover"}" hidden>
                </label>
                ${photos.length > 0 && !full ? `<label class="outline-button os-file-button">
                    <span>Ek fotoğraf ekle</span>
                    <input type="file" accept="image/jpeg,image/png,image/webp" data-photo-upload="extra" hidden>
                </label>` : ""}
            </div>
            <p class="os-form-error" data-photo-error role="alert" hidden></p>
            ${photos.length ? `<div class="os-photo-grid">${photos.map(photo => `
                <figure class="os-photo-card">
                    <img src="${escapeHtml(photo.url)}" alt="${photo.isCover ? "Kapak fotoğrafı" : "İşletme fotoğrafı"}" loading="lazy">
                    <figcaption class="os-photo-actions">
                        ${photo.isCover ? `<span class="os-status os-status-live">Kapak</span>`
                            : `<button type="button" class="outline-button os-small" data-set-cover-photo="${photo.id}">Kapak yap</button>`}
                        <button type="button" class="outline-button os-small os-danger" data-delete-photo="${photo.id}">Sil</button>
                    </figcaption>
                </figure>`).join("")}</div>` : `<p class="os-muted">Henüz fotoğraf yüklemedin. Fotoğraf yokken kategori simgesi gösterilir.</p>`}
        </section>`;
    }

    async function uploadPhoto(input) {
        const file = input.files?.[0];
        if (!file) return;
        const mode = input.dataset.photoUpload;
        const errorBox = document.querySelector("[data-photo-error]");
        const setError = message => {
            if (!errorBox) return;
            errorBox.textContent = message || "";
            errorBox.hidden = !message;
        };
        setError("");
        if (!ALLOWED_PHOTO_TYPES.has(file.type)) {
            input.value = "";
            return setError("Yalnızca JPEG, PNG veya WebP fotoğraf yüklenebilir.");
        }
        if (file.size > MAX_PHOTO_BYTES) {
            input.value = "";
            return setError("Fotoğraf en fazla 2 MB olabilir.");
        }
        const query = mode === "replaceCover" ? "?replaceCover=1" : mode === "cover" ? "?cover=1" : "";
        input.disabled = true;
        try {
            const response = await fetch("/api/my/photos" + query, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": file.type, "X-Onersene-Request": "1" },
                body: file
            });
            const payload = await response.json().catch(() => null);
            if (!response.ok) throw new Error(payload?.message || "Fotoğraf yüklenemedi.");
            toast(mode === "extra" ? "Fotoğraf eklendi." : "Kapak fotoğrafı kaydedildi.", "success");
            renderPanelEdit();
        } catch (error) {
            setError(error.message);
        } finally {
            input.disabled = false;
            input.value = "";
        }
    }

    function renderPanelEdit() {
        const request = begin();
        if (!requireOwner("summary")) return leave;
        loading("summary");
        Promise.all([referenceData(), api("/api/my/business"), api("/api/my/photos").catch(() => [])]).then(([, data, photos]) => {
            if (request !== state.request) return;
            if (!data.business) return navigate("/panel");
            page(`<header class="os-page-head os-subpanel-head">
                    <div><span class="discovery-eyebrow">İşletme paneli</span><h1>Bilgileri düzenle</h1></div>
                    <a href="/panel" data-nav class="outline-button os-small">${icon("arrow-left", { size: 16 })}Özete dön</a>
                </header>
                ${photosSection(Array.isArray(photos) ? photos : [])}
                <section class="panel os-section os-pro-card">${businessForm(data.business)}</section>`, "summary");
            initPicker(document.querySelector("[data-business-form=business]"));
        }).catch(error => {
            if (request === state.request) errorPage("summary", error.message);
        });
        return leave;
    }

    function noBusinessYet(active) {
        page(`<div class="panel discovery-status"><h1>Önce işletme bilgilerini kaydet</h1><p>Kampanya ve menü eklemek için işletmenin oluşturulmuş olması gerekiyor.</p>
            <a class="primary-button" href="/panel" data-nav>İşletme bilgilerine git</a></div>`, active);
    }

    let pendingCampaignImageUrl = null;

    function revokePendingCampaignImage() {
        if (pendingCampaignImageUrl) {
            URL.revokeObjectURL(pendingCampaignImageUrl);
            pendingCampaignImageUrl = null;
        }
    }

    function parseSingleBudgetDiscount(text) {
        const cleaned = String(text || "").trim();
        if (!cleaned) return null;
        const pctPrefix = cleaned.match(/(?<!-)%\s*(\d+(?:[.,]\d{1,2})?)/);
        const pctSuffix = cleaned.match(/(?<![\d-])(\d+(?:[.,]\d{1,2})?)\s*%/);
        const pctMatch = pctPrefix || pctSuffix;
        if (pctMatch) {
            const pct = Number(pctMatch[1].replace(",", "."));
            if (Number.isFinite(pct) && pct > 0 && pct <= 100) {
                return { type: "percent", label: `%${pct.toLocaleString("tr-TR", { maximumFractionDigits: 2 })}` };
            }
            return null;
        }
        if (/\b\d+\s*\+\s*\d+\b|\b\d+\s*al\s*\d+\s*[oö]de\b|ücretsiz|ucretsiz|bedava|hediye/i.test(cleaned)) {
            return null;
        }
        if (/-\s*(?:₺\s*)?\d/.test(cleaned)) return null;
        const toNum = (whole, frac) => Number(String(whole).replace(/\./g, "") + (frac ? "." + frac : ""));
        const fixedDisc = cleaned.match(/(?<![\d.,-])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s*(?:tl|₺|lira)\s*(?:indirim|iskonto)/i);
        if (fixedDisc) {
            const val = toNum(fixedDisc[1], fixedDisc[2]);
            if (Number.isFinite(val) && val > 0) {
                return { type: "fixed", label: `${val.toLocaleString("tr-TR", { maximumFractionDigits: 2 })} TL` };
            }
            return null;
        }
        const fixedSimple = cleaned.match(/(?:₺\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?|(?<![\d.,-])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s*(?:tl|₺|lira))(?!(?:\s*(?:üzeri|uzeri|üstü|ustu|altı|alti|ve\s+üzeri|ve\s+uzeri)))/i);
        if (fixedSimple) {
            const val = fixedSimple[1] !== undefined
                ? toNum(fixedSimple[1], fixedSimple[2])
                : toNum(fixedSimple[3], fixedSimple[4]);
            if (Number.isFinite(val) && val > 0) {
                return { type: "fixed", label: `${val.toLocaleString("tr-TR", { maximumFractionDigits: 2 })} TL` };
            }
        }
        return null;
    }

    function describeBudgetDiscount(discountText, title = "") {
        const parsed = parseSingleBudgetDiscount(discountText) || parseSingleBudgetDiscount(title);
        if (parsed) {
            return {
                eligible: true,
                kind: "eligible",
                label: parsed.label,
                message: `Yapay zekâ bütçe hesabında geçerli: ${parsed.label} indirim`
            };
        }
        const hasText = Boolean(String(discountText || "").trim() || String(title || "").trim());
        if (hasText && String(discountText || "").trim()) {
            return {
                eligible: false,
                kind: "info",
                label: "",
                message: "Bilgilendirme kampanyası · Tutar indirimi olarak uygulanmaz"
            };
        }
        return {
            eligible: false,
            kind: "muted",
            label: "",
            message: "Örn. %20 veya 50 TL yazarsan yapay zekâ bütçe hesabına dahil edilir."
        };
    }

    function campaignForm(campaign) {
        revokePendingCampaignImage();
        const c = campaign || { title: "", discountText: "", description: "", startsOn: today(), endsOn: "", isActive: true, imageUrl: null };
        const hasImage = Boolean(c.imageUrl);
        const discPreview = describeBudgetDiscount(c.discountText, c.title);
        return `<form data-business-form="campaign" class="os-form" ${campaign ? `data-id="${campaign.id}"` : ""} data-existing-image="${escapeHtml(c.imageUrl || "")}">
            <div class="os-section-head">
                <h2>${campaign ? "Kampanyayı düzenle" : "Yeni kampanya"}</h2>
                ${campaign ? `<span class="os-status os-status-planned">Düzenleme modu</span>` : ""}
            </div>
            <div class="os-menu-form-layout">
                <div class="os-menu-form-upload">
                    <div class="os-menu-form-preview${hasImage ? " has-image" : ""}" data-campaign-preview>
                        ${hasImage
                            ? `<img src="${escapeHtml(c.imageUrl)}" alt="${escapeHtml(c.title || "Kampanya görseli")}">`
                            : `<span class="os-menu-placeholder-icon">${icon("percent", { size: 22 })}</span><small>Kampanya görseli</small>`}
                    </div>
                    <label class="outline-button os-small os-file-button os-menu-upload-label">
                        <span data-campaign-pick-label>${hasImage ? "Görseli değiştir" : "Görsel seç"}</span>
                        <input type="file" accept="image/jpeg,image/png,image/webp" data-campaign-form-image hidden>
                    </label>
                    <button type="button" class="outline-button os-small os-danger" data-clear-campaign-form-image ${hasImage ? "" : "hidden"}>Görseli kaldır</button>
                    <small class="os-muted os-menu-upload-hint">JPEG, PNG, WebP · maks. 2 MB</small>
                </div>
                <div class="os-menu-form-fields">
                    <div class="os-grid-2">
                        <label>Başlık<input name="title" value="${escapeHtml(c.title)}" required maxlength="80" placeholder="Örn. Filtre kahvede %20 indirim"></label>
                        <label>İndirim etiketi<input name="discountText" value="${escapeHtml(c.discountText)}" maxlength="30" placeholder="%20, 1+1, 250 TL"></label>
                    </div>
                    <p class="os-discount-preview is-${discPreview.kind}" data-campaign-discount-preview>${escapeHtml(discPreview.message)}</p>
                    <label>Açıklama<textarea name="description" maxlength="500" rows="2" placeholder="Koşullar, saatler…">${escapeHtml(c.description)}</textarea></label>
                    <div class="os-grid-2">
                        <label>Başlangıç<input type="date" name="startsOn" value="${escapeHtml(c.startsOn)}" required></label>
                        <label>Bitiş (isteğe bağlı)<input type="date" name="endsOn" value="${escapeHtml(c.endsOn || "")}"></label>
                    </div>
                    <div class="os-grid-2">
                        <label>Kişi başı sınır<input name="perUserLimit" type="number" min="1" required value="${c.perUserLimit ?? 1}"></label>
                        <label>Toplam sınır<input name="totalLimit" type="number" min="1" placeholder="Sınırsız" value="${c.totalLimit ?? ""}"></label>
                    </div>
                    <label class="os-check"><input type="checkbox" name="isActive" ${c.isActive ? "checked" : ""}> Yayında</label>
                    <p class="os-form-error" role="alert" hidden></p>
                    <div class="os-row">
                        <button class="primary-button" type="submit">${campaign ? "Kaydet" : "Kampanyayı yayınla"}</button>
                        ${campaign ? `<button type="button" class="outline-button" data-cancel-edit>Vazgeç</button>` : ""}
                    </div>
                </div>
            </div>
        </form>`;
    }

    function campaignStatus(c) {
        if (!c.isActive) return ["Durduruldu", "off"];
        if (c.startsOn > today()) return ["Planlandı", "planned"];
        if (c.endsOn && c.endsOn < today()) return ["Süresi doldu", "off"];
        return ["Yayında", "live"];
    }

    async function ownerData(resource) {
        const [business, items] = await Promise.all([
            api("/api/my/business").then(data => data.business),
            api(resource).catch(error => {
                if (error.status === 404) return null;
                throw error;
            })
        ]);
        return business && items ? { business, items } : null;
    }

    function renderPanelCampaigns(editId = null) {
        const request = begin();
        if (!requireOwner("pcampaigns")) return leave;
        if (editId === null) loading("pcampaigns");
        ownerData("/api/my/campaigns").then(data => {
            if (request !== state.request) return;
            if (!data) return noBusinessYet("pcampaigns");
            const campaigns = data.items;
            state.panelCampaigns = campaigns;
            const liveCount = campaigns.filter(c => campaignStatus(c)[1] === "live").length;
            page(`<header class="os-page-head os-subpanel-head">
                    <div>
                        <span class="discovery-eyebrow">İşletme paneli · Kampanya yönetimi</span>
                        <h1>${escapeHtml(data.business.name)}</h1>
                        <p class="os-muted">${campaigns.length ? `${campaigns.length} kampanya · ${liveCount} yayında` : "Kampanya oluşturup haritada turuncu pinle öne çık."}</p>
                    </div>
                    <a href="/panel" data-nav class="outline-button os-small">${icon("arrow-left", { size: 16 })}Özete dön</a>
                </header>
                <section class="panel os-section os-pro-card">${campaignForm(campaigns.find(c => c.id === editId))}</section>
                <section class="panel os-section os-pro-card">
                    <div class="os-section-head">
                        <h2>Kampanyaların</h2>
                        ${campaigns.length ? `<span class="os-count-pill">${liveCount}/${campaigns.length} yayında</span>` : ""}
                    </div>
                    ${campaigns.length ? `<div class="os-campaign-manage-list">${campaigns.map(c => {
                        const [label, kind] = campaignStatus(c);
                        const views = c.stats?.views || { last7: 0, total: 0 };
                        const recs = c.stats?.recommended || { last7: 0, total: 0 };
                        return `<article class="os-campaign-manage-card">
                            <div class="os-campaign-manage-top">
                                <div class="os-campaign-manage-media${c.imageUrl ? " has-image" : ""}">
                                    ${c.imageUrl
                                        ? `<img src="${escapeHtml(c.imageUrl)}" alt="${escapeHtml(c.title)}" loading="lazy">`
                                        : icon("percent", { size: 22 })}
                                </div>
                                <div class="os-campaign-manage-body">
                                    <div class="os-campaign-manage-title-row">
                                        <strong>${escapeHtml(c.title)}</strong>
                                        <span class="os-status os-status-${kind}">${label}</span>
                                    </div>
                                    <div class="os-campaign-manage-meta">
                                        ${c.discountText ? `<span class="os-discount os-small">${escapeHtml(c.discountText)}</span>` : ""}
                                        ${describeBudgetDiscount(c.discountText, c.title).eligible ? `<span class="os-discount-ai-tag">AI bütçe uyumlu</span>` : ""}
                                        <small>${icon("clock", { size: 13 })} ${formatDate(c.startsOn)} – ${c.endsOn ? formatDate(c.endsOn) : "süresiz"}</small>
                                    </div>
                                    ${c.description ? `<p class="os-campaign-manage-desc">${escapeHtml(c.description)}</p>` : ""}
                                    <div class="os-campaign-manage-stats">
                                        <span class="os-metric-pill">Görüntülenme · 7g <strong>${views.last7}</strong> / Toplam <strong>${views.total}</strong></span>
                                        <span class="os-metric-pill">Öneri · 7g <strong>${recs.last7}</strong> / Toplam <strong>${recs.total}</strong></span>
                                    </div>
                                </div>
                            </div>
                            <div class="os-campaign-manage-actions">
                                <label class="outline-button os-small os-file-button">
                                    <span>${c.imageUrl ? "Görseli değiştir" : "Görsel yükle"}</span>
                                    <input type="file" accept="image/jpeg,image/png,image/webp" data-campaign-image="${c.id}" hidden>
                                </label>
                                ${c.imageUrl ? `<button type="button" class="outline-button os-small" data-delete-campaign-image="${c.id}">Görseli sil</button>` : ""}
                                <button type="button" class="outline-button os-small" data-edit-campaign="${c.id}">Düzenle</button>
                                <button type="button" class="outline-button os-small" data-toggle-campaign="${c.id}">${c.isActive ? "Durdur" : "Yayına al"}</button>
                                <button type="button" class="outline-button os-small os-danger" data-delete-campaign="${c.id}">Sil</button>
                            </div>
                        </article>`;
                    }).join("")}</div>` : `<div class="ui-empty-state ui-empty-compact"><span class="ui-empty-icon">${icon("percent", { size: 20 })}</span><strong>Henüz kampanya yok</strong><p>Yayındaki kampanyalar haritada turuncu işaretle görünür ve öneri asistanında öne çıkar.</p></div>`}
                </section>`, "pcampaigns");
        }).catch(error => {
            if (request === state.request) errorPage("pcampaigns", error.message);
        });
        return leave;
    }

    let panelMenuItems = [];

    function menuForm(item, sections) {
        const m = item || { section: "", name: "", description: "", price: "", imageUrl: null, isAvailable: true };
        return `<form data-business-form="menu" class="os-form os-menu-form" ${item ? `data-id="${item.id}"` : ""}>
            <div class="os-section-head">
                <h2>${item ? "Ürünü düzenle" : "Menüye yeni ürün ekle"}</h2>
                ${item ? `<span class="os-status os-status-planned">Düzenleme modu</span>` : ""}
            </div>
            <div class="os-menu-form-layout">
                <div class="os-menu-form-upload">
                    <div class="os-menu-form-preview${m.imageUrl ? " has-image" : ""}" data-menu-form-preview>
                        ${m.imageUrl
                            ? `<img src="${escapeHtml(m.imageUrl)}" alt="${escapeHtml(m.name || "Ürün görseli")}">`
                            : `<span class="os-menu-placeholder-icon">${icon("book", { size: 22 })}</span><small>Ürün görseli</small>`}
                    </div>
                    <label class="outline-button os-small os-file-button os-menu-upload-label">
                        <span>${m.imageUrl ? "Görseli değiştir" : "Görsel seç"}</span>
                        <input type="file" name="menuPhoto" accept="image/jpeg,image/png,image/webp" data-menu-form-photo hidden>
                    </label>
                    <small class="os-muted os-menu-upload-hint">JPEG, PNG, WebP · maks. 2 MB</small>
                </div>
                <div class="os-menu-form-fields">
                    <div class="os-grid-2">
                        <label>Bölüm<input name="section" value="${escapeHtml(m.section)}" list="os-sections" required maxlength="50" placeholder="Örn. Kahveler"></label>
                        <label>Ürün adı<input name="name" value="${escapeHtml(m.name)}" required maxlength="80" placeholder="Örn. Filtre Kahve"></label>
                    </div>
                    <datalist id="os-sections">${sections.map(s => `<option value="${escapeHtml(s)}">`).join("")}</datalist>
                    <div class="os-grid-2">
                        <label>Açıklama<input name="description" value="${escapeHtml(m.description)}" maxlength="200" placeholder="İçerik, porsiyon veya not…"></label>
                        <label>Fiyat (₺)<input name="price" type="number" min="0" step="0.01" value="${escapeHtml(m.price)}" required placeholder="0.00"></label>
                    </div>
                    <label class="os-check"><input type="checkbox" name="isAvailable" ${m.isAvailable !== false ? "checked" : ""}> Satışta <small class="os-muted">(işareti kaldırınca “Tükendi” görünür)</small></label>
                    <p class="os-form-error" role="alert" hidden></p>
                    <div class="os-row">
                        <button class="primary-button" type="submit">${item ? "Değişiklikleri kaydet" : "Ürünü ekle"}</button>
                        ${item ? `<button type="button" class="outline-button" data-cancel-edit>Vazgeç</button>` : ""}
                    </div>
                </div>
            </div>
        </form>`;
    }

    function renderPanelMenu(editId = null) {
        const request = begin();
        if (!requireOwner("pmenu")) return leave;
        if (editId === null) loading("pmenu");
        ownerData("/api/my/menu").then(data => {
            if (request !== state.request) return;
            if (!data) return noBusinessYet("pmenu");
            activeQrBusiness = data.business;
            const menu = data.items;
            panelMenuItems = menu;
            const sections = [...new Set(menu.map(item => item.section))];
            page(`<header class="os-page-head os-subpanel-head">
                    <div>
                        <span class="discovery-eyebrow">İşletme paneli · Menü yönetimi</span>
                        <h1>${escapeHtml(data.business.name)}</h1>
                        <p class="os-muted">${menu.length ? `${sections.length} bölüm · ${menu.length} ürün` : "Ürünlerini fotoğraf ve fiyatlarıyla sergile."}</p>
                    </div>
                    <div class="os-row">
                        <button type="button" class="outline-button os-small" data-open-qr-menu>${icon("qr", { size: 15 })}QR Menü Kartı</button>
                        <a href="/panel" data-nav class="outline-button os-small">${icon("arrow-left", { size: 16 })}Özete dön</a>
                    </div>
                </header>
                <section class="panel os-section os-pro-card">${menuForm(menu.find(item => item.id === editId), sections)}</section>
                <section class="panel os-section os-pro-card">
                    <div class="os-section-head">
                        <h2>Menüdeki ürünler</h2>
                        ${menu.length ? `<span class="os-count-pill">${menu.length} ürün</span>` : ""}
                    </div>
                    ${sections.length ? sections.map(section => {
                        const group = menu.filter(item => item.section === section);
                        return `<div class="os-menu-group">
                            <div class="os-menu-group-head">
                                <h3 class="os-menu-section">${escapeHtml(section)}</h3>
                                <span class="os-count-pill os-small">${group.length}</span>
                            </div>
                            <div class="os-menu-manage-grid">${group.map(item => {
                                const soldOut = item.isAvailable === false;
                                return `<article class="os-menu-manage-card${soldOut ? " os-menu-item-sold-out" : ""}">
                                <div class="os-menu-manage-main">
                                    <div class="os-menu-thumb${item.imageUrl ? " has-image" : ""}">
                                        ${item.imageUrl
                                            ? `<img src="${escapeHtml(item.imageUrl)}" alt="${escapeHtml(item.name)}" loading="lazy">`
                                            : icon("book", { size: 22 })}
                                    </div>
                                    <div class="os-menu-manage-info">
                                        <div class="os-menu-manage-title-row">
                                            <strong>${escapeHtml(item.name)}</strong>
                                            ${soldOut ? `<span class="os-sold-out-badge">Tükendi</span>` : ""}
                                            <span class="os-price-pill">${formatPrice(item.price)}</span>
                                        </div>
                                        ${item.description ? `<p>${escapeHtml(item.description)}</p>` : `<p class="os-muted">Açıklama eklenmemiş</p>`}
                                    </div>
                                </div>
                                <div class="os-menu-manage-actions">
                                    <button type="button" class="outline-button os-small" data-toggle-menu="${item.id}" aria-pressed="${soldOut}">${soldOut ? "Satışa al" : "Tükendi"}</button>
                                    <label class="outline-button os-small os-file-button">
                                        <span>${item.imageUrl ? "Görseli değiştir" : "Görsel yükle"}</span>
                                        <input type="file" accept="image/jpeg,image/png,image/webp" data-menu-image="${item.id}" hidden>
                                    </label>
                                    ${item.imageUrl ? `<button type="button" class="outline-button os-small" data-delete-menu-image="${item.id}">Görseli sil</button>` : ""}
                                    <button type="button" class="outline-button os-small" data-edit-menu="${item.id}">Düzenle</button>
                                    <button type="button" class="outline-button os-small os-danger" data-delete-menu="${item.id}">Sil</button>
                                </div>
                            </article>`;
                            }).join("")}</div>
                        </div>`;
                    }).join("")
                    : `<div class="ui-empty-state ui-empty-compact"><span class="ui-empty-icon">${icon("book", { size: 20 })}</span><strong>Menün henüz boş</strong><p>Yukarıdaki formdan görselli ürün eklediğinde işletme detay sayfasında modern kartlar olarak görünür.</p></div>`}
                </section>`, "pmenu");
        }).catch(error => {
            if (request === state.request) errorPage("pmenu", error.message);
        });
        return leave;
    }

    // ---------- events ----------
    const formHandlers = {
        async verification(form) {
            const note = form.elements.note.value.trim();
            if (!note) {
                form.elements.note.focus();
                showFormError(form, { field: "note", message: "Lütfen kısa bir doğrulama açıklaması yaz." });
                return;
            }
            await api("/api/my/business/submit", "POST", { note });
            toast("Doğrulama başvurun yönetici onayına gönderildi.", "success");
            renderPanel();
        },
        async business(form) {
            const create = form.dataset.mode === "create";
            const payload = formData(form);
            const schedule = readHoursEditor(form);
            if (schedule) {
                payload.schedule = schedule;
                payload.openingHours = JSON.stringify(schedule);
            }
            await api("/api/my/business", create ? "POST" : "PUT", payload);
            toast(create ? "İşletmen oluşturuldu ve haritada görünüyor." : "Bilgiler kaydedildi.", "success");
            if (location.pathname === "/panel") renderPanel();
            else navigate("/panel");
        },
        async campaign(form) {
            const id = form.dataset.id;
            const fileInput = form.querySelector("[data-campaign-form-image]");
            const selectedFile = fileInput?.files?.[0] || null;
            const removeExisting = form.dataset.removeImage === "1";
            const saved = await api("/api/my/campaigns" + (id ? "/" + id : ""), id ? "PUT" : "POST", formData(form));
            const targetId = id || saved?.id;
            let imageNotice = "";
            if (targetId && selectedFile) {
                try {
                    await uploadCampaignImageFile(targetId, selectedFile);
                } catch (error) {
                    imageNotice = ` Görsel yüklenemedi: ${error.message}`;
                }
            } else if (id && removeExisting) {
                try {
                    await api(`/api/my/campaigns/${id}/image`, "DELETE");
                } catch (error) {
                    imageNotice = ` Görsel kaldırılamadı: ${error.message}`;
                }
            }
            revokePendingCampaignImage();
            toast((id ? "Kampanya güncellendi." : "Kampanya yayınlandı.") + imageNotice, imageNotice ? "error" : "success");
            renderPanelCampaigns();
        },
        async menu(form) {
            const id = form.dataset.id;
            const fileInput = form.querySelector("[data-menu-form-photo]");
            const file = fileInput?.files?.[0] || null;
            const payload = formData(form);
            delete payload.menuPhoto;
            const saved = await api("/api/my/menu" + (id ? "/" + id : ""), id ? "PUT" : "POST", payload);
            if (file && saved?.id) {
                if (!ALLOWED_PHOTO_TYPES.has(file.type)) {
                    toast("Ürün kaydedildi ancak yalnızca JPEG, PNG veya WebP görsel yüklenebilir.", "error");
                } else if (file.size > MAX_PHOTO_BYTES) {
                    toast("Ürün kaydedildi ancak görsel en fazla 2 MB olabilir.", "error");
                } else {
                    const response = await fetch(`/api/my/menu/${saved.id}/image`, {
                        method: "POST",
                        credentials: "same-origin",
                        headers: { "Content-Type": file.type, "X-Onersene-Request": "1" },
                        body: file
                    });
                    if (!response.ok) {
                        const err = await response.json().catch(() => null);
                        toast(err?.message || "Ürün kaydedildi ancak görsel yüklenemedi.", "error");
                    } else {
                        toast(id ? "Ürün ve görseli güncellendi." : "Ürün ve görseli eklendi.", "success");
                        return renderPanelMenu();
                    }
                }
            } else {
                toast(id ? "Ürün güncellendi." : "Ürün eklendi.", "success");
            }
            renderPanelMenu();
        },
        async ownerReply(form) {
            const reviewId = Number(form.dataset.reviewId);
            const reply = (form.elements.reply?.value || "").trim();
            await api(`/api/my/reviews/${reviewId}/reply`, "PUT", { reply });
            toast("Yoruma yanıtın kaydedildi.", "success");
            renderPanel();
        },
        async review(form) {
            const businessId = Number(form.dataset.businessId);
            const selected = form.querySelector('input[name="rating"]:checked');
            const rating = selected ? Number(selected.value) : 0;
            const comment = form.elements.comment?.value || "";
            const result = await api(`/api/businesses/${businessId}/reviews/me`, "PUT", { rating, comment });
            toast("Değerlendirmen kaydedildi.", "success");
            const meta = document.querySelector(".discovery-detail-meta");
            if (meta && result.average != null) {
                const categoryName = meta.textContent.split("·")[0].trim();
                meta.innerHTML = `${escapeHtml(categoryName)} · ${icon("star", { size: 14 })} ${escapeHtml(result.average)}`;
            }
            await loadBusinessReviews(document.querySelector(`[data-business-reviews="${businessId}"]`), businessId);
        },
        async chat(form) {
            const input = form.elements.message;
            const text = input.value;
            input.value = "";
            await sendChat(text);
            input.focus();
        }
    };

    async function confirmAndRun(message, task) {
        if (!confirm(message)) return;
        try {
            await task();
        } catch (error) {
            toast(error.message, "error");
        }
    }

    document.addEventListener("input", event => {
        const input = event.target;
        if (!input || (input.name !== "discountText" && input.name !== "title")) return;
        const form = input.closest('form[data-business-form="campaign"]');
        if (!form) return;
        const preview = form.querySelector("[data-campaign-discount-preview]");
        if (!preview) return;
        const info = describeBudgetDiscount(form.elements.discountText?.value || "", form.elements.title?.value || "");
        preview.textContent = info.message;
        preview.className = `os-discount-preview is-${info.kind}`;
    });

    document.addEventListener("submit", async event => {
        const form = event.target;
        const handler = formHandlers[form.dataset.businessForm];
        if (!handler) return;
        event.preventDefault();
        const button = form.querySelector("[type=submit]");
        if (button) button.disabled = true;
        showFormError(form, null);
        try {
            await handler(form);
        } catch (error) {
            showFormError(form, error);
        } finally {
            if (button) button.disabled = false;
        }
    });

    document.addEventListener("click", event => {
        const target = event.target.closest("button");
        if (!target) return;
        const data = target.dataset;
        if ("saveCampaign" in data) return toggleCampaign(target);
        if ("saveRecommendation" in data) return toggleRecommendation(target);
        if ("retryChat" in data) {
            const previous = state.chat.at(-2);
            if (state.chat.at(-1)?.retry && previous?.role === "user") {
                state.chat.splice(-2);
                return sendChat(previous.text);
            }
            return;
        }
        if ("suggest" in data) return sendChat(data.suggest);
        if ("newChat" in data) return resetChat();
        if ("recFocus" in data) return chatHooks.onFocus?.(Number(data.recFocus));
        if ("pharmacyChatFocus" in data) return chatHooks.onFocusPharmacy?.(Number(data.pharmacyChatFocus));
        if ("retryPharmacy" in data) {
            refreshLatestPharmacyChat();
            return;
        }
        if ("shareLocation" in data) {
            requestLocation()
                .then(() => refreshLatestPharmacyChat())
                .catch(error => toast(error.message, "error"));
            return;
        }
        if ("openQrMenu" in data) {
            if (activeQrBusiness) openQrMenuModal(activeQrBusiness);
            else api("/api/my/business").then(res => {
                if (res?.business) {
                    activeQrBusiness = res.business;
                    openQrMenuModal(res.business);
                }
            }).catch(err => toast(err.message, "error"));
            return;
        }
        if ("cancelEdit" in data) return location.pathname === "/panel/menu" ? renderPanelMenu() : renderPanelCampaigns();
        if ("editCampaign" in data) {
            renderPanelCampaigns(Number(data.editCampaign));
            return window.scrollTo({ top: 0, behavior: "smooth" });
        }
        if ("editMenu" in data) {
            renderPanelMenu(Number(data.editMenu));
            return window.scrollTo({ top: 0, behavior: "smooth" });
        }
        if ("toggleCampaign" in data) {
            const campaign = state.panelCampaigns.find(c => c.id === Number(data.toggleCampaign));
            if (!campaign) return;
            api(`/api/my/campaigns/${campaign.id}`, "PUT", { ...campaign, isActive: !campaign.isActive })
                .then(() => {
                    toast(campaign.isActive ? "Kampanya durduruldu." : "Kampanya yayında.", "success");
                    renderPanelCampaigns();
                })
                .catch(error => toast(error.message, "error"));
            return;
        }
        if ("clearCampaignFormImage" in data) {
            const form = target.closest("form[data-business-form=campaign]");
            if (!form) return;
            const input = form.querySelector("[data-campaign-form-image]");
            const preview = form.querySelector("[data-campaign-preview]");
            const pickLabel = form.querySelector("[data-campaign-pick-label]");
            revokePendingCampaignImage();
            if (input) input.value = "";
            form.dataset.removeImage = form.dataset.existingImage ? "1" : "";
            if (preview) {
                preview.classList.remove("has-image");
                preview.innerHTML = `<span class="os-menu-placeholder-icon">${icon("percent", { size: 22 })}</span><small>Kampanya görseli</small>`;
            }
            if (pickLabel) pickLabel.textContent = "Görsel seç";
            target.hidden = true;
            return;
        }
        if ("deleteCampaignImage" in data) {
            return confirmAndRun("Kampanya görseli kaldırılsın mı?", async () => {
                await api(`/api/my/campaigns/${data.deleteCampaignImage}/image`, "DELETE");
                toast("Kampanya görseli kaldırıldı.");
                renderPanelCampaigns();
            });
        }
        if ("deleteCampaign" in data) {
            return confirmAndRun("Bu kampanya silinsin mi?", async () => {
                await api(`/api/my/campaigns/${data.deleteCampaign}`, "DELETE");
                toast("Kampanya silindi.");
                renderPanelCampaigns();
            });
        }
        if ("deleteMenuImage" in data) {
            return confirmAndRun("Ürün görseli kaldırılsın mı?", async () => {
                await api(`/api/my/menu/${data.deleteMenuImage}/image`, "DELETE");
                toast("Ürün görseli kaldırıldı.");
                renderPanelMenu();
            });
        }
        if ("toggleMenu" in data) {
            const item = panelMenuItems.find(entry => entry.id === Number(data.toggleMenu));
            if (!item) return;
            const nextAvailable = item.isAvailable === false;
            target.disabled = true;
            api(`/api/my/menu/${item.id}`, "PUT", { ...item, isAvailable: nextAvailable })
                .then(() => {
                    toast(nextAvailable ? "Ürün tekrar satışta." : "Ürün tükendi olarak işaretlendi.", "success");
                    renderPanelMenu();
                })
                .catch(error => {
                    target.disabled = false;
                    toast(error.message, "error");
                });
            return;
        }
        if ("deleteMenu" in data) {
            return confirmAndRun("Bu ürün menüden silinsin mi?", async () => {
                await api(`/api/my/menu/${data.deleteMenu}`, "DELETE");
                toast("Ürün silindi.");
                renderPanelMenu();
            });
        }
        if ("setCoverPhoto" in data) {
            api(`/api/my/photos/${data.setCoverPhoto}`, "PUT", { isCover: true })
                .then(() => {
                    toast("Kapak fotoğrafı güncellendi.", "success");
                    renderPanelEdit();
                })
                .catch(error => toast(error.message, "error"));
            return;
        }
        if ("deletePhoto" in data) {
            return confirmAndRun("Bu fotoğraf silinsin mi?", async () => {
                await api(`/api/my/photos/${data.deletePhoto}`, "DELETE");
                toast("Fotoğraf silindi.");
                renderPanelEdit();
            });
        }
        if ("deleteOwnerReply" in data) {
            const reviewId = Number(data.deleteOwnerReply);
            return confirmAndRun("İşletme yanıtın silinsin mi?", async () => {
                await api(`/api/my/reviews/${reviewId}/reply`, "DELETE");
                toast("İşletme yanıtı silindi.");
                renderPanel();
            });
        }
        if ("deleteReview" in data) {
            const businessId = Number(data.deleteReview);
            return confirmAndRun("Değerlendirmen silinsin mi?", async () => {
                await api(`/api/businesses/${businessId}/reviews/me`, "DELETE");
                toast("Değerlendirmen silindi.");
                await loadBusinessReviews(document.querySelector(`[data-business-reviews="${businessId}"]`), businessId);
            });
        }
    });

    async function uploadCampaignImage(input) {
        const file = input.files?.[0];
        if (!file) return;
        const id = input.dataset.campaignImage;
        if (!ALLOWED_PHOTO_TYPES.has(file.type)) {
            input.value = "";
            return toast("Yalnızca JPEG, PNG veya WebP görsel yüklenebilir.", "error");
        }
        if (file.size > MAX_PHOTO_BYTES) {
            input.value = "";
            return toast("Görsel en fazla 2 MB olabilir.", "error");
        }
        input.disabled = true;
        try {
            const response = await fetch(`/api/my/campaigns/${id}/image`, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": file.type, "X-Onersene-Request": "1" },
                body: file
            });
            const payload = await response.json().catch(() => null);
            if (!response.ok) throw new Error(payload?.message || "Görsel yüklenemedi.");
            toast("Kampanya görseli kaydedildi.", "success");
            renderPanelCampaigns();
        } catch (error) {
            toast(error.message, "error");
        } finally {
            input.disabled = false;
            input.value = "";
        }
    }

    async function uploadMenuImage(input) {
        const file = input.files?.[0];
        if (!file) return;
        const id = input.dataset.menuImage;
        if (!ALLOWED_PHOTO_TYPES.has(file.type)) {
            input.value = "";
            return toast("Yalnızca JPEG, PNG veya WebP görsel yüklenebilir.", "error");
        }
        if (file.size > MAX_PHOTO_BYTES) {
            input.value = "";
            return toast("Görsel en fazla 2 MB olabilir.", "error");
        }
        input.disabled = true;
        try {
            const response = await fetch(`/api/my/menu/${id}/image`, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": file.type, "X-Onersene-Request": "1" },
                body: file
            });
            const payload = await response.json().catch(() => null);
            if (!response.ok) throw new Error(payload?.message || "Görsel yüklenemedi.");
            toast("Ürün görseli kaydedildi.", "success");
            renderPanelMenu();
        } catch (error) {
            toast(error.message, "error");
        } finally {
            input.disabled = false;
            input.value = "";
        }
    }

    function previewMenuFormPhoto(input) {
        const file = input.files?.[0];
        const preview = input.closest("form")?.querySelector("[data-menu-form-preview]");
        if (!preview || !file) return;
        if (!ALLOWED_PHOTO_TYPES.has(file.type)) {
            input.value = "";
            return toast("Yalnızca JPEG, PNG veya WebP görsel seçilebilir.", "error");
        }
        if (file.size > MAX_PHOTO_BYTES) {
            input.value = "";
            return toast("Görsel en fazla 2 MB olabilir.", "error");
        }
        const url = URL.createObjectURL(file);
        preview.classList.add("has-image");
        preview.innerHTML = `<img src="${escapeHtml(url)}" alt="Seçilen ürün görseli">`;
    }

    async function uploadCampaignImageFile(id, file) {
        const response = await fetch(`/api/my/campaigns/${id}/image`, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": file.type, "X-Onersene-Request": "1" },
            body: file
        });
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.message || "Görsel yüklenemedi.");
        return payload;
    }

    function previewCampaignFormImage(input) {
        const form = input.closest("form[data-business-form=campaign]");
        if (!form) return;
        const preview = form.querySelector("[data-campaign-preview]");
        const pickLabel = form.querySelector("[data-campaign-pick-label]");
        const clearBtn = form.querySelector("[data-clear-campaign-form-image]");
        const file = input.files?.[0];
        if (!file) return;
        if (!ALLOWED_PHOTO_TYPES.has(file.type)) {
            input.value = "";
            return toast("Yalnızca JPEG, PNG veya WebP görsel seçilebilir.", "error");
        }
        if (file.size > MAX_PHOTO_BYTES) {
            input.value = "";
            return toast("Görsel en fazla 2 MB olabilir.", "error");
        }
        revokePendingCampaignImage();
        pendingCampaignImageUrl = URL.createObjectURL(file);
        form.dataset.removeImage = "";
        if (preview) {
            preview.classList.add("has-image");
            preview.innerHTML = `<img src="${escapeHtml(pendingCampaignImageUrl)}" alt="Seçilen kampanya görseli önizlemesi">`;
        }
        if (pickLabel) pickLabel.textContent = "Görseli değiştir";
        if (clearBtn) clearBtn.hidden = false;
    }

    document.addEventListener("change", event => {
        if (event.target.matches("[data-photo-upload]")) uploadPhoto(event.target);
        if (event.target.matches("[data-campaign-image]")) uploadCampaignImage(event.target);
        if (event.target.matches("[data-campaign-form-image]")) previewCampaignFormImage(event.target);
        if (event.target.matches("[data-menu-image]")) uploadMenuImage(event.target);
        if (event.target.matches("[data-menu-form-photo]")) previewMenuFormPhoto(event.target);
    });

    window.OnerseneBusiness = {
        renderCampaigns, mountChat, mountExtras, loadSavedCampaigns, requestLocation,
        currentLocation: () => state.location,
        renderPanel, renderPanelEdit, renderPanelCampaigns, renderPanelMenu,
        routes: {
            "/campaigns": renderCampaigns, "/panel": renderPanel,
            "/panel/edit": renderPanelEdit, "/panel/campaigns": renderPanelCampaigns, "/panel/menu": renderPanelMenu
        }
    };
})();
