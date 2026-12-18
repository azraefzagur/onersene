/* Private lists and public sharing screens. */
(() => {
    const store = window.OnerseneStore;
    const { shell, escapeHtml, replaceRoute } = window.OnerseneDiscovery;
    const api = (...args) => store.api(...args);
    const listUrl = id => "/lists?id=" + encodeURIComponent(id);
    const detailUrl = id => "/business-detail?id=" + encodeURIComponent(id);
    const sharedUrl = token => "/shared?token=" + encodeURIComponent(token);
    const inviteUrl = token => sharedUrl(token) + "&join=1";
    const authUrl = () => "/auth?" + new URLSearchParams({ returnTo: location.pathname + location.search });
    const icon = window.OnerseneIcons.icon;
    const backLink = () => `<a href="/profile?tab=lists" data-nav>${icon("arrow-left", { size: 16 })} Listelerim</a>`;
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
                function section(title, role, empty) {
                    const entries = lists.filter(list => list.role === role);
                    const cards = entries.map(list => `<article class="list-item">
                        <a href="${listUrl(list.id)}" data-nav><strong>${escapeHtml(list.name)}</strong></a>
                        <p>${list.itemCount} öğe · ${visibilityLabels[list.visibility]}</p>
                        ${role === "owner" ? nameForm("Yeniden adlandır", list.name, list.id) : ""}
                        ${role === "owner" ? button("Listeyi sil", `data-list-delete="${list.id}"`) : ""}
                    </article>`).join("");
                    return `<section class="list-profile-group"><h3>${title}</h3>${cards || `<p>${empty}</p>`}</section>`;
                }
                collection.innerHTML = section("Sahip olduğum listeler", "owner", "Henüz listen yok.") +
                    section("Üye olduğum listeler", "editor", "Henüz ortak bir listeye üye değilsin.");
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
                            ${escapeHtml(list.name)}${added ? ` ${icon("check", { size: 14 })} Eklendi` : ""}</button>`;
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
        const message = document.getElementById(messageId);
        const fallback = "Harita açılamadı. Mekânları aşağıdaki listeden inceleyebilirsiniz.";
        const normalize = () => {
            if (!message.hidden && message.textContent !== fallback) message.textContent = fallback;
        };
        const observer = new MutationObserver(normalize);
        observer.observe(message, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
        let started = false;
        return {
            show(items) {
                const businesses = items.filter(item => item.available && item.business).map(item =>
                    ({ ...item.business, id: item.businessId }));
                const onSelect = id => document.querySelector(`[data-list-item="${id}"]`)?.scrollIntoView({ block: "nearest" });
                if (started) map.setBusinesses(businesses, { onSelect });
                else {
                    started = map?.render(businesses, { onSelect }) || false;
                    if (!started) {
                        message.hidden = false;
                        normalize();
                    }
                }
            },
            clear() { observer.disconnect(); map?.clear(); }
        };
    }

    function itemMarkup(item, { readOnly, owner, length, favorite }) {
        const business = item.business;
        const canEdit = !readOnly && item.canEdit;
        const voteLabel = item.votedByMe ? "Oyu geri al" : "Oy ver";
        return `<li class="list-item" data-list-item="${item.businessId}">
            <h3>${business ? escapeHtml(business.name) : "Bu mekân artık listede yok"}</h3>
            ${favorite ? '<span class="list-favorite">Grubun favorisi</span>' : ""}
            ${business ? `<p>${escapeHtml(business.categoryName)} · ${escapeHtml(business.address)}</p>
                <a href="${detailUrl(item.businessId)}" data-nav>İşletme detayını gör</a>` : ""}
            ${!readOnly ? `<p>Ekleyen: ${escapeHtml(item.addedByName || "Silinmiş kullanıcı")}</p>` : ""}
            ${canEdit ? `<form class="list-form" data-list-note>
                <label>Liste notu <textarea name="note" maxlength="500" rows="2">${escapeHtml(item.note)}</textarea></label>
                <button class="saved-control list-button" type="submit" aria-label="Notu kaydet">Notu kaydet</button>
            </form>` : item.note ? `<p class="list-note">${escapeHtml(item.note)}</p>` : ""}
            ${readOnly ? "" : `<div class="list-actions">
                <button type="button" class="saved-control list-button" data-list-vote aria-label="${voteLabel}, ${item.votes} oy"
                    aria-pressed="${item.votedByMe}">${icon("thumbs-up", { size: 16 })} ${item.votes}</button>
                ${owner ? button("Yukarı", 'data-move="-1"', item.position === 0) : ""}
                ${owner ? button("Aşağı", 'data-move="1"', item.position >= length - 1) : ""}
                ${canEdit ? button("Kaldır", "data-remove-item") : ""}
            </div>`}
        </li>`;
    }

    function rank(items) {
        return items.sort((a, b) => b.votes - a.votes || a.position - b.position);
    }

    function itemsMarkup(items, readOnly = false, owner = false) {
        return items.length ? `<ul class="list-items">${items.map((item, index) => itemMarkup(item, {
            readOnly, owner, length: items.length, favorite: !readOnly && index === 0 && item.votes > 0
        })).join("")}</ul>` : "<p>Bu listede henüz mekân yok.</p>";
    }

    function pageFrame(marker, prefix, active = "profile") {
        shell(`<main class="content-page list-page"><div class="list-wrap" ${marker}>
            <div data-list-heading><p>Liste yükleniyor…</p></div>
            <p class="list-message" role="alert" data-list-error></p>
            <div data-list-content hidden>${mapSection(prefix)}<div data-list-items></div></div>
        </div></main>`, active);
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
            items.innerHTML = itemsMarkup(list.items, false, list.role === "owner");
            if (markers) map.show(list.items);
        }

        function renderMembers() {
            const owner = list.role === "owner";
            heading.querySelector("[data-list-members]").innerHTML = `<h2>Üyeler</h2><ul class="list-members">
                ${list.members.map(member => `<li><span>${escapeHtml(member.displayName)} · ${member.role === "owner" ? "Sahip" : "Editör"}</span>
                    ${owner && member.role === "editor" ? `<button type="button" class="saved-control list-button" data-remove-member="${member.userId}"
                        aria-label="${escapeHtml(member.displayName)} adlı üyeyi çıkar">Çıkar</button>` : ""}
                </li>`).join("")}</ul>`;
        }

        async function load() {
            try {
                list = await api("GET", endpoint);
                if (!active) return;
                const owner = list.role === "owner";
                heading.innerHTML = `${backLink()}
                    <h1>${escapeHtml(list.name)}</h1>
                    <div class="list-actions" data-list-controls>
                        ${owner ? `<label>Gizlilik <select data-list-visibility>
                            ${Object.entries(visibilityLabels).map(([value, label]) =>
                                `<option value="${value}" ${value === list.visibility ? "selected" : ""}>${label}</option>`).join("")}
                        </select></label>
                        ${button("Bağlantıyı kopyala", "data-list-copy")}
                        ${button("Bağlantıyı yenile", "data-list-rotate")}` : button("Listeden ayrıl", "data-list-leave")}
                        ${button("Listemden öner", "data-list-suggest")}
                    </div>
                    ${owner ? `<div class="list-actions">
                        <label class="list-switch"><input type="checkbox" role="switch" data-list-collaborative ${list.isCollaborative ? "checked" : ""}>
                            Arkadaşlarınla birlikte düzenle</label>
                        <span data-list-invite ${list.isCollaborative ? "" : "hidden"}>${button("Davet bağlantısını kopyala", "data-list-copy-invite")}</span>
                    </div>` : ""}
                    <div data-list-link role="status"></div><section data-list-members class="list-member-panel"></section>
                    <div data-list-suggestion aria-live="polite"></div>`;
                renderMembers();
                content.hidden = false;
                renderItems();
            } catch (failure) {
                if (active) {
                    heading.innerHTML = backLink();
                    error.textContent = failure.message;
                }
            }
        }

        async function edit(action, rollback) {
            if (busy) return;
            busy = true;
            page.setAttribute("aria-busy", "true");
            error.textContent = "";
            try { await action(); }
            catch (failure) {
                if (active) {
                    rollback?.();
                    error.textContent = failure.message;
                }
            } finally {
                busy = false;
                page.removeAttribute("aria-busy");
            }
        }

        async function copy(invite = false) {
            const url = new URL(invite ? inviteUrl(list.editToken) : sharedUrl(list.viewToken), location.origin).href;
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
                    <a data-visit-directions="${place.id}" href="https://www.google.com/maps/dir/?api=1&amp;destination=${escapeHtml(place.latitude)},${escapeHtml(place.longitude)}"
                        target="_blank" rel="noopener noreferrer">Yol tarifi al</a>
                    ${button("Başka öner", "data-list-another", seen.length >= 50)}</div>` : ""}
            </section>`;
        }

        page.addEventListener("change", event => {
            const toggle = event.target.closest("[data-list-collaborative]");
            if (toggle) {
                if (busy) { toggle.checked = list.isCollaborative; return; }
                toggle.disabled = true;
                edit(async () => {
                    try {
                        const updated = await api("PUT", endpoint, { isCollaborative: toggle.checked });
                        list.isCollaborative = updated.isCollaborative;
                        heading.querySelector("[data-list-invite]").hidden = !list.isCollaborative;
                        heading.querySelector("[data-list-link]").textContent = "";
                    } finally { toggle.disabled = false; }
                }, () => { toggle.checked = list.isCollaborative; });
                return;
            }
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
            if (control.hasAttribute("data-list-copy-invite")) return copy(true);
            if (control.hasAttribute("data-list-leave")) {
                if (confirm("Bu listeden ayrılmak istiyor musun?")) {
                    edit(async () => {
                        await api("DELETE", endpoint + "/members/me");
                        if (active) replaceRoute("/profile?tab=lists");
                    });
                }
                return;
            }
            if (control.hasAttribute("data-remove-member")) {
                if (confirm("Bu üyeyi listeden çıkarmak istiyor musun?")) {
                    const id = Number(control.dataset.removeMember);
                    edit(async () => {
                        await api("DELETE", endpoint + "/members/" + id);
                        list.members = list.members.filter(member => member.userId !== id);
                        if (active) {
                            renderMembers();
                            heading.querySelector("[data-list-collaborative]")?.focus({ preventScroll: true });
                        }
                    });
                }
                return;
            }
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
            if (!row) return;
            const businessId = Number(row.dataset.listItem);
            const before = list.items;
            const entry = before.find(item => item.businessId === businessId);
            if (control.hasAttribute("data-list-vote")) {
                const focusVote = () => items.querySelector(`[data-list-item="${businessId}"] [data-list-vote]`)
                    ?.focus({ preventScroll: true });
                const renderVotes = () => { renderItems(false); focusVote(); };
                const add = !entry.votedByMe;
                edit(async () => {
                    list.items = rank(before.map(item => item === entry
                        ? { ...item, votedByMe: add, votes: item.votes + (add ? 1 : -1) } : item));
                    renderVotes();
                    await api(add ? "POST" : "DELETE", endpoint + "/items/" + businessId + "/vote");
                    try {
                        const updated = await api("GET", endpoint);
                        if (active) { list.items = updated.items; renderVotes(); }
                    } catch { /* The vote was confirmed by the write request. */ }
                }, () => { list.items = before; renderVotes(); });
                return;
            }
            if (!control.hasAttribute("data-move") && !control.hasAttribute("data-remove-item")) return;
            const removing = control.hasAttribute("data-remove-item");
            const target = entry.position + Number(control.dataset.move);
            edit(async () => {
                const next = before.filter(item => item !== entry).sort((a, b) => a.position - b.position);
                if (!removing) next.splice(target, 0, entry);
                list.items = rank(next.map((item, position) => ({ ...item, position })));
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
            else { heading.innerHTML = backLink(); error.textContent = "Liste bulunamadı"; }
        });
        return () => { active = false; unsubscribe?.(); map.clear(); };
    }

    function renderShared() {
        const page = pageFrame("data-shared-page", "list-shared", "shared");
        const map = listMap("list-shared");
        const heading = page.querySelector("[data-list-heading]");
        const content = page.querySelector("[data-list-content]");
        const params = new URLSearchParams(location.search);
        const token = params.get("token");
        const wantsJoin = params.get("join") === "1";
        const error = page.querySelector("[data-list-error]");
        let active = true;
        let leaveJoin;

        async function load() {
            try {
                if (!token || !/^[A-Za-z0-9_-]{22}$/.test(token)) throw new Error(errorText);
                const list = await api("GET", "/api/shared/" + encodeURIComponent(token));
                if (!active) return;
                heading.innerHTML = `<h1>${escapeHtml(list.name)}</h1><p>${escapeHtml(list.ownerName)} tarafından paylaşıldı</p>
                    <a href="/" data-nav>Önersene'de keşfet</a><div class="list-join" data-list-join></div>`;
                if (wantsJoin && list.joinable) {
                    await store.ready();
                    if (!active) return;
                    leaveJoin = mountAccountSection(heading.querySelector("[data-list-join]"), (user, current) => {
                        const container = heading.querySelector("[data-list-join]");
                        container.innerHTML = user ? button("Bu listeye katıl", "data-join-list")
                            : loginLink("Katılmak için giriş yap");
                        const join = container.querySelector("button");
                        if (!join) return;
                        join.addEventListener("click", async () => {
                            join.disabled = true;
                            error.textContent = "";
                            try {
                                const result = await api("POST", "/api/shared/" + encodeURIComponent(token) + "/join");
                                if (current()) replaceRoute(listUrl(result.listId));
                            } catch (failure) {
                                if (active) error.textContent = failure.message;
                            } finally { join.disabled = false; }
                        });
                    });
                }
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
        return () => { active = false; leaveJoin?.(); map.clear(); };
    }

    window.OnerseneLists = { mountProfile, mountBusiness, renderList, renderShared };
})();
