/* Private lists and public sharing screens. */
(() => {
    const store = window.OnerseneStore;
    const { shell, escapeHtml, replaceRoute } = window.OnerseneDiscovery;
    const api = (...args) => store.api(...args);
    const listUrl = id => "/lists?id=" + encodeURIComponent(id);
    const detailUrl = id => "/business-detail?id=" + encodeURIComponent(id);
    const sharedUrl = token => "/shared?token=" + encodeURIComponent(token);
    const authUrl = () => "/auth?" + new URLSearchParams({ returnTo: location.pathname + location.search });
    const errorText = "Bu liste bulunamadı veya paylaşımı kapatıldı.";
    const visibilityLabels = { private: "Gizli", link: "Bağlantıya sahip olanlar" };

    function button(label, attribute, disabled = false) {
        return `<button class="saved-control list-button" type="button" ${attribute} aria-label="${label}" ${disabled ? "disabled" : ""}>${label}</button>`;
    }

    function loginLink(label) {
        return `<a class="saved-control list-button" href="${escapeHtml(authUrl())}" data-nav>${label}</a>`;
    }

    function nameForm(label, name = "", id = "") {
        return `<form class="list-form" data-list-name="${id}">
            <label>Liste adı <input name="name" required maxlength="60" value="${escapeHtml(name)}"></label>
            <button class="saved-control list-button" type="submit" aria-label="${label}">${label}</button>
        </form>`;
    }

    function mountAccountSection(panel, render) {
        let previous;
        let revision = 0;
        function sync() {
            const user = store.currentUser();
            if (user === previous) return;
            previous = user;
            const current = ++revision;
            render(user, () => current === revision && panel.isConnected);
        }
        sync();
        const unsubscribe = store.subscribe(sync);
        return () => { revision++; unsubscribe(); };
    }

    function mountProfile(panel) {
        return mountAccountSection(panel, (user, active) => {
            panel.innerHTML = `<h2>Listelerim</h2>`;
            if (!user) {
                panel.insertAdjacentHTML("beforeend", loginLink("Listeler için giriş yap"));
                return;
            }
            panel.insertAdjacentHTML("beforeend", `${nameForm("Yeni liste")}
                <p class="list-message" role="alert"></p><div data-list-collection>Listeler yükleniyor…</div>`);
            const error = panel.querySelector('[role="alert"]');
            const collection = panel.querySelector("[data-list-collection]");
            const form = panel.querySelector("form");

            async function load() {
                const lists = await api("GET", "/api/lists");
                if (!active()) return;
                collection.innerHTML = lists.length ? lists.map(list => `<article class="list-item">
                    <a href="${listUrl(list.id)}" data-nav><strong>${escapeHtml(list.name)}</strong></a>
                    <p>${list.itemCount} öğe · ${visibilityLabels[list.visibility]}</p>
                    ${nameForm("Yeniden adlandır", list.name, list.id)}
                    ${button("Listeyi sil", `data-list-delete="${list.id}"`)}
                </article>`).join("") : "<p>Henüz listen yok.</p>";
            }

            async function perform(control, action) {
                control.disabled = true;
                error.textContent = "";
                try {
                    await action();
                    await load();
                } catch (failure) {
                    if (active()) error.textContent = failure.message;
                } finally {
                    control.disabled = false;
                }
            }

            form.addEventListener("submit", event => {
                event.preventDefault();
                perform(form.querySelector("button"), async () => {
                    await api("POST", "/api/lists", { name: form.elements.name.value, visibility: "private" });
                    form.reset();
                });
            });
            collection.addEventListener("submit", event => {
                event.preventDefault();
                const edit = event.target;
                perform(edit.querySelector("button"), () => api("PUT", "/api/lists/" + edit.dataset.listName,
                    { name: edit.elements.name.value }));
            });
            collection.addEventListener("click", event => {
                const remove = event.target.closest("[data-list-delete]");
                if (remove && confirm("Bu listeyi silmek istiyor musun?")) {
                    perform(remove, () => api("DELETE", "/api/lists/" + remove.dataset.listDelete));
                }
            });
            load().catch(failure => {
                if (!active()) return;
                error.textContent = failure.message;
                collection.innerHTML = button("Tekrar dene", "data-list-retry");
                collection.querySelector("button").onclick = event => perform(event.target, async () => {});
            });
        });
    }

    function mountBusiness(panel, id) {
        return mountAccountSection(panel, (user, active) => {
            if (!user) {
                panel.innerHTML = loginLink("Listeler için giriş yap");
                return;
            }
            panel.innerHTML = `<details><summary>Listeye ekle</summary>
                <p class="list-message" role="alert"></p><p class="list-message" role="status"></p>
                <div data-list-options></div>${nameForm("Yeni liste oluştur ve ekle")}</details>`;
            const menu = panel.querySelector("details");
            const options = menu.querySelector("[data-list-options]");
            const error = menu.querySelector('[role="alert"]');
            const status = menu.querySelector('[role="status"]');
            const form = menu.querySelector("form");
            let loading = false;
            let loaded = false;

            async function load() {
                loading = true;
                try {
                    const lists = await api("GET", "/api/lists");
                    const membership = [];
                    for (let offset = 0; offset < lists.length; offset += 5) {
                        const group = lists.slice(offset, offset + 5);
                        membership.push(...await Promise.all(group.map(list => api("GET", "/api/lists/" + list.id))));
                        if (!active()) return;
                    }
                    options.innerHTML = membership.map(list => {
                        const added = list.items.some(item => item.businessId === id);
                        return `<button class="saved-control list-button" type="button" data-add-to-list="${list.id}"
                            aria-label="${escapeHtml(list.name)}${added ? " · Eklendi" : " listesine ekle"}" ${added ? "disabled" : ""}>
                            ${escapeHtml(list.name)}${added ? " ✓ Eklendi" : ""}</button>`;
                    }).join("") || "<p>Henüz listen yok.</p>";
                    loaded = true;
                } catch (failure) {
                    if (active()) {
                        error.textContent = failure.message;
                        options.innerHTML = button("Tekrar dene", "data-options-retry");
                    }
                } finally { loading = false; }
            }

            async function add(control, getId) {
                control.disabled = true;
                error.textContent = status.textContent = "";
                try {
                    const listId = await getId();
                    if (!active()) return;
                    await api("POST", `/api/lists/${listId}/items`, { businessId: id });
                    if (!active()) return;
                    status.textContent = "Mekân listeye eklendi";
                    form.reset();
                    if (!loading) await load();
                } catch (failure) {
                    if (active()) {
                        error.textContent = failure.message;
                        if (!loading) await load();
                    }
                } finally { control.disabled = false; }
            }

            menu.addEventListener("toggle", () => {
                if (menu.open && !loaded && !loading) {
                    options.textContent = "Listeler yükleniyor…";
                    load();
                }
            });
            options.addEventListener("click", event => {
                const target = event.target.closest("[data-add-to-list], [data-options-retry]");
                if (!target || loading) return;
                if (target.hasAttribute("data-options-retry")) load();
                else add(target, async () => target.dataset.addToList);
            });
            form.addEventListener("submit", event => {
                event.preventDefault();
                add(form.querySelector("button"), async () => {
                    const list = await api("POST", "/api/lists", { name: form.elements.name.value, visibility: "private" });
                    return list.id;
                });
            });
        });
    }

    function mapSection(prefix) {
        return `<section class="list-map" aria-label="Liste haritası">
            <div class="list-map-canvas" id="${prefix}-map"></div>
            <p class="list-message" id="${prefix}-message" hidden></p>
        </section>`;
    }

    function listMap(prefix) {
        const messageId = prefix + "-message";
        const map = window.DiscoveryMap?.create({ containerId: prefix + "-map", messageId });
        let started = false;
        return {
            show(items) {
                const businesses = items.filter(item => item.available && item.business).map(item =>
                    ({ ...item.business, id: item.businessId }));
                const onSelect = id => document.querySelector(`[data-list-item="${id}"]`)?.scrollIntoView({ block: "nearest" });
                if (started) map.setBusinesses(businesses, { onSelect });
                else if (map) started = map.render(businesses, { onSelect });
                else {
                    const message = document.getElementById(messageId);
                    message.textContent = "Harita yüklenemedi. Listeyi incelemeye devam edebilirsin.";
                    message.hidden = false;
                }
            },
            clear() { map?.clear(); }
        };
    }

    function itemMarkup(item, { readOnly, length } = {}) {
        const business = item.business;
        return `<li class="list-item" data-list-item="${item.businessId}">
            <h3>${business ? escapeHtml(business.name) : "Bu mekân artık listede yok"}</h3>
            ${business ? `<p>${escapeHtml(business.categoryName)} · ${escapeHtml(business.address)}</p>
                <a href="${detailUrl(item.businessId)}" data-nav>İşletme detayını gör</a>` : ""}
            ${readOnly ? (item.note ? `<p class="list-note">${escapeHtml(item.note)}</p>` : "") :
            `<form class="list-form" data-list-note>
                <label>Liste notu <textarea name="note" maxlength="500" rows="2">${escapeHtml(item.note)}</textarea></label>
                <button class="saved-control list-button" type="submit" aria-label="Notu kaydet">Notu kaydet</button>
            </form>
            <div class="list-actions">
                ${button("Yukarı", 'data-move="-1"', item.position === 0)}
                ${button("Aşağı", 'data-move="1"', item.position >= length - 1)}
                ${button("Kaldır", "data-remove-item")}
            </div>`}
        </li>`;
    }

    function itemsMarkup(items, readOnly = false) {
        return items.length ? `<ul class="list-items">${items.map(item => itemMarkup(item,
            { readOnly, length: items.length })).join("")}</ul>` : "<p>Bu listede henüz mekân yok.</p>";
    }

    function pageFrame(marker, prefix) {
        shell(`<main class="content-page list-page"><div class="list-wrap" ${marker}>
            <div data-list-heading><p>Liste yükleniyor…</p></div>
            <p class="list-message" role="alert" data-list-error></p>
            <div data-list-content hidden>${mapSection(prefix)}<div data-list-items></div></div>
        </div></main>`, "profile");
        return document.querySelector("[" + marker + "]");
    }

    function position() {
        return new Promise(resolve => {
            if (!navigator.geolocation) return resolve(null);
            navigator.geolocation.getCurrentPosition(
                value => resolve({ lat: value.coords.latitude, lng: value.coords.longitude }),
                () => resolve(null), { timeout: 5000 }
            );
        });
    }

    function renderList() {
        const page = pageFrame("data-list-page", "list-detail");
        const map = listMap("list-detail");
        const heading = page.querySelector("[data-list-heading]");
        const content = page.querySelector("[data-list-content]");
        const items = content.querySelector("[data-list-items]");
        const error = page.querySelector("[data-list-error]");
        const id = new URLSearchParams(location.search).get("id");
        const endpoint = "/api/lists/" + encodeURIComponent(id || "");
        let list;
        let busy = false;
        let active = true;
        let unsubscribe;
        let seen = [];
        let origin;

        function renderItems(markers = true) {
            items.innerHTML = itemsMarkup(list.items);
            if (markers) map.show(list.items);
        }

        async function load() {
            try {
                list = await api("GET", endpoint);
                if (!active) return;
                heading.innerHTML = `<a href="/profile" data-nav>← Listelerim</a>
                    <h1>${escapeHtml(list.name)}</h1>
                    <div class="list-actions" data-list-controls>
                        <label>Gizlilik <select data-list-visibility>
                            ${Object.entries(visibilityLabels).map(([value, label]) =>
                                `<option value="${value}" ${value === list.visibility ? "selected" : ""}>${label}</option>`).join("")}
                        </select></label>
                        ${button("Bağlantıyı kopyala", "data-list-copy")}
                        ${button("Bağlantıyı yenile", "data-list-rotate")}
                        ${button("Listemden öner", "data-list-suggest")}
                    </div>
                    <div data-list-link></div><div data-list-suggestion aria-live="polite"></div>`;
                content.hidden = false;
                renderItems();
            } catch (failure) {
                if (active) {
                    heading.innerHTML = '<a href="/profile" data-nav>← Listelerim</a>';
                    error.textContent = failure.message;
                }
            }
        }

        async function edit(action, rollback) {
            if (busy) return;
            busy = true;
            error.textContent = "";
            try { await action(); }
            catch (failure) {
                if (active) {
                    rollback?.();
                    error.textContent = failure.message;
                }
            } finally { busy = false; }
        }

        async function copy() {
            const url = new URL(sharedUrl(list.viewToken), location.origin).href;
            const output = heading.querySelector("[data-list-link]");
            try {
                await navigator.clipboard.writeText(url);
                output.textContent = "Bağlantı kopyalandı.";
            } catch {
                output.innerHTML = `<label class="list-form">Paylaşım bağlantısı <input type="text" readonly value="${escapeHtml(url)}"></label>`;
                output.querySelector("input").select();
            }
        }

        async function recommend(another) {
            if (!another) {
                seen = [];
                origin = await position();
            }
            if (!active) return;
            const query = new URLSearchParams(origin || {});
            if (seen.length) query.set("exclude", seen.join(","));
            const data = await api("GET", endpoint + "/suggest?" + query);
            if (!active) return;
            const place = data.business;
            const output = heading.querySelector("[data-list-suggestion]");
            if (place && seen.length < 50) seen.push(place.id);
            output.innerHTML = `<section class="list-suggestion">
                ${place ? `<h2>${escapeHtml(place.name)}</h2>` : ""}
                <p>${escapeHtml(data.reason)}</p>
                ${place ? `<div class="list-actions"><a href="${detailUrl(place.id)}" data-nav>İşletme detayını gör</a>
                    <a href="https://www.google.com/maps/dir/?api=1&amp;destination=${escapeHtml(place.latitude)},${escapeHtml(place.longitude)}"
                        target="_blank" rel="noopener noreferrer">Yol tarifi al</a>
                    ${button("Başka öner", "data-list-another", seen.length >= 50)}</div>` : ""}
            </section>`;
        }

        page.addEventListener("change", event => {
            const control = event.target.closest("[data-list-visibility]");
            if (!control) return;
            if (busy) { control.value = list.visibility; return; }
            edit(async () => {
                const updated = await api("PUT", endpoint, { visibility: control.value });
                list.visibility = updated.visibility;
            }, () => { control.value = list.visibility; });
        });
        page.addEventListener("submit", event => {
            const form = event.target.closest("[data-list-note]");
            if (!form) return;
            event.preventDefault();
            const businessId = Number(form.closest("[data-list-item]").dataset.listItem);
            edit(async () => {
                const submit = form.querySelector("button");
                submit.disabled = true;
                try {
                    const updated = await api("PUT", endpoint + "/items/" + businessId, { note: form.elements.note.value });
                    list.items.find(item => item.businessId === businessId).note = updated.note;
                    submit.textContent = "Not kaydedildi";
                } finally { submit.disabled = false; }
            });
        });
        page.addEventListener("click", event => {
            const control = event.target.closest("button");
            if (!control || !list || busy) return;
            if (control.hasAttribute("data-list-copy")) return copy();
            if (control.hasAttribute("data-list-rotate")) {
                if (confirm("Eski paylaşım bağlantısı geçersiz olacak. Bağlantıyı yenilemek istiyor musun?")) {
                    edit(async () => {
                        Object.assign(list, await api("POST", endpoint + "/share/rotate"));
                        heading.querySelector("[data-list-link]").textContent = "Paylaşım bağlantısı yenilendi.";
                    });
                }
                return;
            }
            if (control.hasAttribute("data-list-suggest") || control.hasAttribute("data-list-another")) {
                return edit(async () => {
                    control.disabled = true;
                    try { await recommend(control.hasAttribute("data-list-another")); }
                    finally { control.disabled = false; }
                });
            }
            const row = control.closest("[data-list-item]");
            if (!row || (!control.hasAttribute("data-move") && !control.hasAttribute("data-remove-item"))) return;
            const businessId = Number(row.dataset.listItem);
            const before = list.items;
            const index = before.findIndex(item => item.businessId === businessId);
            const removing = control.hasAttribute("data-remove-item");
            const target = index + Number(control.dataset.move);
            edit(async () => {
                const next = before.slice();
                const [entry] = next.splice(index, 1);
                if (!removing) next.splice(target, 0, entry);
                list.items = next.map((item, position) => ({ ...item, position }));
                renderItems(removing);
                await api(removing ? "DELETE" : "PUT", endpoint + "/items/" + businessId,
                    removing ? undefined : { position: target });
                if (!active) return;
                (items.querySelector(`[data-list-item="${businessId}"] button:not(:disabled)`) ||
                    heading.querySelector("[data-list-suggest]"))?.focus({ preventScroll: true });
            }, () => {
                list.items = before;
                renderItems(removing);
                items.querySelector(`[data-list-item="${businessId}"] button:not(:disabled)`)?.focus({ preventScroll: true });
            });
        });

        store.ready().then(() => {
            if (!active) return;
            function requireAccount() {
                if (active && !store.currentUser()) replaceRoute(authUrl());
            }
            if (!store.currentUser()) return requireAccount();
            unsubscribe = store.subscribe(requireAccount);
            if (/^[1-9]\d{0,17}$/.test(id || "")) load();
            else { heading.innerHTML = '<a href="/profile" data-nav>← Listelerim</a>'; error.textContent = "Liste bulunamadı"; }
        });
        return () => { active = false; unsubscribe?.(); map.clear(); };
    }

    function renderShared() {
        const page = pageFrame("data-shared-page", "list-shared");
        const map = listMap("list-shared");
        const heading = page.querySelector("[data-list-heading]");
        const content = page.querySelector("[data-list-content]");
        const token = new URLSearchParams(location.search).get("token");
        let active = true;

        async function load() {
            try {
                if (!token || !/^[A-Za-z0-9_-]{22}$/.test(token)) throw new Error(errorText);
                const list = await api("GET", "/api/shared/" + encodeURIComponent(token));
                if (!active) return;
                heading.innerHTML = `<h1>${escapeHtml(list.name)}</h1><p>${escapeHtml(list.ownerName)} tarafından paylaşıldı</p>
                    <a href="/" data-nav>Önersene'de keşfet</a>`;
                content.hidden = false;
                content.querySelector("[data-list-items]").innerHTML = itemsMarkup(list.items, true);
                map.show(list.items);
            } catch (failure) {
                if (!active) return;
                heading.innerHTML = `<a href="/" data-nav>Önersene'de keşfet</a>`;
                page.querySelector("[data-list-error]").textContent = failure.message;
            }
        }
        load();
        return () => { active = false; map.clear(); };
    }

    window.OnerseneLists = { mountProfile, mountBusiness, renderList, renderShared };
})();
