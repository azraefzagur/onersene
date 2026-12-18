/* Visit prompts and private feedback controls. */
(() => {
    const store = window.OnerseneStore;
    const { escapeHtml } = window.OnerseneDiscovery;
    const reasons = Object.freeze({
        1: { quiet: "Sessizdi", fast_service: "Hızlı servis", good_price: "Uygun fiyat",
            view: "Manzara", work_friendly: "Çalışmaya uygun", tasty: "Lezzetliydi" },
        "-1": { crowded: "Kalabalıktı", expensive: "Pahalı", closed: "Kapalıydı",
            wrong_info: "Bilgi yanlıştı", slow_service: "Servis yavaş" }
    });

    function button(label, attributes) {
        return `<button class="saved-control feedback-button" type="button" ${attributes}>${label}</button>`;
    }

    function answerForm(panel, place, visitId, onClose) {
        const isPrompt = visitId != null;
        const controls = document.createElement("div");
        controls.innerHTML = `<div class="feedback-actions" role="group" aria-label="Değerlendirme">
            ${button(`${window.OnerseneIcons.icon("thumbs-up", { size: 16 })} Beğendim`, 'data-feedback-value="1" aria-pressed="false"')}
            ${button(`${window.OnerseneIcons.icon("thumbs-down", { size: 16 })} Beğenmedim`, 'data-feedback-value="-1" aria-pressed="false"')}
            ${isPrompt ? button("Gitmedim", "data-feedback-dismiss") : ""}
            ${button(`${window.OnerseneIcons.icon("x", { size: 16 })} Kapat`, "data-feedback-close")}
        </div>
        <div data-feedback-reasons hidden></div>
        <p class="feedback-message" data-feedback-error role="alert"></p>`;
        panel.append(controls);
        const options = controls.querySelector("[data-feedback-reasons]");
        const error = controls.querySelector("[data-feedback-error]");
        let value;
        let picked = new Set();
        let busy = false;

        async function perform(action) {
            if (busy) return;
            busy = true;
            const buttons = [...controls.querySelectorAll("button:not(:disabled)")];
            buttons.forEach(button => { button.disabled = true; });
            error.textContent = "";
            try { await action(); }
            catch (failure) { error.textContent = failure.message; }
            finally { busy = false; buttons.forEach(button => { button.disabled = false; }); }
        }

        controls.addEventListener("click", event => {
            const target = event.target.closest("button");
            if (!target || busy) return;
            if (target.hasAttribute("data-feedback-close") || target.hasAttribute("data-feedback-dismiss")) {
                return perform(async () => {
                    if (isPrompt) await store.dismissPrompt(visitId);
                    onClose(null);
                });
            }
            if (target.dataset.feedbackValue) {
                value = Number(target.dataset.feedbackValue);
                picked = new Set();
                for (const choice of controls.querySelectorAll("[data-feedback-value]")) {
                    choice.setAttribute("aria-pressed", String(Number(choice.dataset.feedbackValue) === value));
                }
                options.hidden = false;
                options.innerHTML = `<p>Sebepler isteğe bağlıdır. En fazla 5 sebep seçebilirsin.</p>
                    <div class="feedback-actions">
                        ${Object.entries(reasons[value]).map(([code, label]) =>
                            button(label, `data-feedback-reason="${code}" aria-pressed="false"`)).join("")}
                    </div>
                    <div class="feedback-actions">
                        ${button("Gönder", "data-feedback-send")}${button("Geç", "data-feedback-skip")}
                    </div>`;
                options.querySelector("button").focus({ preventScroll: true });
                return;
            }
            const code = target.dataset.feedbackReason;
            if (code) {
                if (picked.has(code)) picked.delete(code);
                else if (picked.size < 5) picked.add(code);
                else { error.textContent = "En fazla 5 sebep seçebilirsin."; return; }
                error.textContent = "";
                target.setAttribute("aria-pressed", String(picked.has(code)));
                return;
            }
            if (target.hasAttribute("data-feedback-send") || target.hasAttribute("data-feedback-skip")) {
                return perform(async () => {
                    await store.sendFeedback({
                        businessId: place, value, visitId,
                        reasons: target.hasAttribute("data-feedback-skip") ? [] : [...picked]
                    });
                    onClose(value);
                });
            }
        });
        return controls.querySelector("button");
    }

    function thank(panel, businessId, value, after) {
        panel.innerHTML = '<p class="feedback-message" role="status" tabindex="-1">Teşekkürler, geri bildirimin kaydedildi.</p>';
        const status = panel.querySelector("[role=status]");
        if (value === 1 && store.getSaved(businessId)?.status !== "favorite") {
            panel.insertAdjacentHTML("beforeend", `<div class="feedback-favorite">
                <p>Favorilerine ekleyelim mi?</p><div class="feedback-actions">
                    ${button("Ekle", "data-feedback-favorite")}${button("Hayır", "data-feedback-no-favorite")}
                </div><p class="feedback-message" role="alert"></p></div>`);
            const offer = panel.querySelector(".feedback-favorite");
            const add = offer.querySelector("[data-feedback-favorite]");
            const no = offer.querySelector("[data-feedback-no-favorite]");
            no.onclick = () => {
                offer.remove();
                status.focus({ preventScroll: true });
                after?.();
            };
            add.onclick = async () => {
                add.disabled = no.disabled = true;
                try {
                    await store.setStatus(businessId, "favorite");
                    offer.remove();
                    status.textContent = "Teşekkürler, geri bildirimin kaydedildi. Mekân favorilerine eklendi.";
                    status.focus({ preventScroll: true });
                    after?.();
                } catch (failure) {
                    offer.querySelector("[role=alert]").textContent = failure.message;
                    add.disabled = no.disabled = false;
                }
            };
            add.focus({ preventScroll: true });
        } else {
            status.focus({ preventScroll: true });
            after?.();
        }
    }

    function mountPrompt(panel) {
        let active = true;
        let answered = false;
        let shown;
        let version = 0;
        let user = store.currentUser();

        async function load() {
            const request = ++version;
            try {
                const visit = await store.getFeedbackPrompt();
                if (!active || answered || request !== version || shown?.id === visit?.id) return;
                shown = visit;
                panel.hidden = !visit;
                panel.replaceChildren();
                if (!visit) return;
                panel.innerHTML = `<h2>${escapeHtml(visit.businessName)}’ye gittin mi? Nasıldı?</h2>`;
                answerForm(panel, visit.businessId, visit.id, vote => {
                    if (!active) return;
                    answered = true;
                    if (vote === null) {
                        panel.hidden = true;
                        panel.replaceChildren();
                        document.getElementById("discovery-query")?.focus({ preventScroll: true });
                    } else {
                        thank(panel, visit.businessId, vote, () => {
                            setTimeout(() => {
                                if (!active || !answered) return;
                                const focused = panel.contains(document.activeElement);
                                panel.hidden = true;
                                panel.replaceChildren();
                                if (focused) document.getElementById("discovery-query")?.focus({ preventScroll: true });
                            }, 4000);
                        });
                    }
                });
            } catch { /* The discovery panel remains usable if the prompt is unavailable. */ }
        }

        const unsubscribe = store.subscribe(change => {
            const current = store.currentUser();
            if (current !== user) {
                user = current;
                shown = undefined;
                answered = false;
                panel.hidden = true;
                panel.replaceChildren();
            } else if (change !== "history" || answered || (shown && !store.isHidden(shown.businessId))) {
                return;
            }
            load();
        });
        load();
        return () => { active = false; unsubscribe(); };
    }

    function mountDetail(panel, id) {
        panel.innerHTML = `${button("Değerlendir", 'data-open-feedback aria-expanded="false" aria-controls="feedback-detail-form"')}
            <div id="feedback-detail-form" hidden></div>`;
        const trigger = panel.querySelector("[data-open-feedback]");
        const body = panel.querySelector("#feedback-detail-form");

        function close() {
            body.hidden = true;
            body.replaceChildren();
            trigger.setAttribute("aria-expanded", "false");
            trigger.focus({ preventScroll: true });
        }

        trigger.onclick = () => {
            if (!body.hidden) return close();
            body.hidden = false;
            body.replaceChildren();
            trigger.setAttribute("aria-expanded", "true");
            answerForm(body, id, null, vote => {
                if (vote === null) close();
                else thank(body, id, vote);
            }).focus({ preventScroll: true });
        };
        const sync = () => {
            trigger.disabled = !store.isAvailable();
            if (trigger.disabled && !body.hidden) close();
        };
        sync();
        return store.subscribe(sync);
    }

    function dateLabel(value) {
        const date = new Date(value);
        return Number.isFinite(+date) ? date.toLocaleString("tr-TR") : "";
    }

    function mountHistory(panel) {
        panel.innerHTML = `<section class="feedback-profile" aria-label="Geçmiş"><h2>Geçmiş</h2>
            <p class="feedback-message" role="alert" data-history-error></p>
            <div data-feedback-history aria-live="polite">Geçmiş yükleniyor…</div></section>
            <section class="feedback-profile" aria-label="Gizlenen mekânlar"><h2>Gizlenen mekânlar</h2>
                <div data-feedback-hidden aria-live="polite">Gizlenen mekânlar yükleniyor…</div></section>`;
        const history = panel.querySelector("[data-feedback-history]");
        const hidden = panel.querySelector("[data-feedback-hidden]");
        const error = panel.querySelector("[data-history-error]");
        let user = store.currentUser();
        let revision = 0;
        let active = true;
        let busy = false;

        async function load() {
            const request = ++revision;
            try {
                const [visits, entries, places] = await Promise.all([
                    store.listVisits(), store.listFeedback(), store.listHidden()
                ]);
                if (!active || request !== revision) return;
                const name = entry => escapeHtml(entry.businessName || "Bu mekân artık listede yok");
                history.innerHTML = `<h3>Ziyaretler</h3>${visits.length ? `<ul class="feedback-history-items">
                    ${visits.map(visit => `<li><strong>${name(visit)}</strong>
                        <span>${visit.source === "directions" ? "Yol tarifi" : "Elle eklendi"} · ${escapeHtml(dateLabel(visit.createdAt))}</span></li>`).join("")}
                    </ul>` : "<p>Henüz ziyaret kaydın yok.</p>"}
                    <h3>Değerlendirmeler</h3>${entries.length ? `<ul class="feedback-history-items">
                    ${entries.map(entry => `<li><strong>${window.OnerseneIcons.icon(entry.value === 1 ? "thumbs-up" : "thumbs-down", { size: 16 })} ${entry.value === 1 ? "Beğendim" : "Beğenmedim"} · ${name(entry)}</strong>
                        <span>${escapeHtml(dateLabel(entry.createdAt))}</span>
                        ${entry.reasons.length ? `<span>${escapeHtml(entry.reasons.map(code => reasons[entry.value]?.[code]).filter(Boolean).join(" · "))}</span>` : ""}
                        ${button("Geri bildirimi sil", `data-delete-feedback="${escapeHtml(entry.id)}"`)}</li>`).join("")}</ul>` :
                    "<p>Henüz geri bildirimin yok.</p>"}`;
                hidden.innerHTML = places.length ? `<ul class="feedback-history-items">${places.map(place =>
                    `<li><strong>${name(place)}</strong>${button("Gizlemeyi kaldır", `data-profile-unhide="${place.businessId}"`)}</li>`).join("")}
                    </ul>` : "<p>Henüz gizlenen mekân yok.</p>";
            } catch (failure) {
                if (!active || request !== revision) return;
                error.textContent = failure.message;
                history.innerHTML = button("Tekrar dene", "data-history-retry");
                hidden.replaceChildren();
            }
        }

        panel.addEventListener("click", async event => {
            const target = event.target.closest("button");
            if (!target || busy) return;
            error.textContent = "";
            if (target.hasAttribute("data-history-retry")) return load();
            if (!target.hasAttribute("data-delete-feedback") && !target.hasAttribute("data-profile-unhide")) return;
            if (target.hasAttribute("data-delete-feedback") && !confirm("Bu geri bildirimi silmek istiyor musun?")) return;
            busy = true;
            target.disabled = true;
            const targetSection = target.closest("section");
            try {
                if (target.hasAttribute("data-delete-feedback")) {
                    const id = target.dataset.deleteFeedback;
                    await store.deleteFeedback(store.currentUser() ? Number(id) : id);
                } else {
                    await store.unhide(Number(target.dataset.profileUnhide));
                }
                if (!active) return;
                await load();
                const next = targetSection.querySelector("button") || targetSection.querySelector("h2");
                if (next) {
                    if (next.tagName === "H2") next.tabIndex = -1;
                    next.focus({ preventScroll: true });
                }
            } catch (failure) {
                if (active) error.textContent = failure.message;
            } finally {
                busy = false;
                target.disabled = false;
            }
        });

        const unsubscribe = store.subscribe(change => {
            const current = store.currentUser();
            if (current !== user) {
                user = current;
                error.textContent = "";
                history.textContent = "Geçmiş yükleniyor…";
                hidden.textContent = "Gizlenen mekânlar yükleniyor…";
                load();
            } else if (change === "history" && !busy) load();
        });
        load();
        return () => { active = false; unsubscribe(); };
    }

    function preferenceSummary(preferences) {
        if (!preferences) return "";
        const { preferenceChoices } = window.OnerseneAccount;
        const title = (group, value) => preferenceChoices[group].find(([code]) => value === code)?.[1];
        const values = [title("budget", preferences.budget), title("ambience", preferences.ambience),
            ...preferences.diet.map(value => title("diet", value))].filter(Boolean);
        return `<h3>Tercihler</h3><p>${values.length ? escapeHtml(values.join(" · ")) : "Henüz tercih seçmedin."}
            <a href="#account-preferences" data-insights-edit>Düzenle</a></p>`;
    }

    function mountInsights(panel) {
        panel.innerHTML = `<h2 tabindex="-1">Önersene seni nasıl tanıyor?</h2>
            <p class="feedback-message" role="alert"></p>
            <div data-insights-results aria-live="polite">İçgörüler yükleniyor…</div>`;
        const heading = panel.querySelector("h2");
        const output = panel.querySelector("[data-insights-results]");
        const error = panel.querySelector("[role=alert]");
        let user = store.currentUser();
        let revision = 0;
        let active = true;
        let busy = false;

        function group(title, entries) {
            if (!entries.length) return "";
            return `<h3>${title}</h3><ul class="insights-items">${entries.map(entry =>
                `<li><span><strong>${escapeHtml(entry.label)}</strong> · ${entry.count} geri bildirimden</span>
                    <button type="button" class="saved-control" data-forget-reason="${escapeHtml(entry.code)}"
                        aria-label="${escapeHtml(entry.label)} sebebini unut">Bunu unut</button></li>`).join("")}</ul>`;
        }

        async function load() {
            const request = ++revision;
            try {
                const summary = await store.getInsights();
                if (!active || request !== revision) return;
                const totals = summary.totals;
                const categories = summary.favoriteCategories;
                const reasonsShown = summary.likes.length || summary.dislikes.length;
                const preference = summary.preferences;
                const anyPreferences = preference && (preference.ambience || preference.budget || preference.diet.length);
                output.innerHTML = `
                    ${reasonsShown || categories.length || anyPreferences ? "" :
                        "<p>Henüz seni tanıyacak kadar veri yok. Gittiğin yerleri değerlendirdikçe burası dolacak.</p>"}
                    ${group("Sevdiklerin", summary.likes)}${group("Sevmediklerin", summary.dislikes)}
                    ${categories.length ? `<h3>En sevdiğin kategoriler</h3><ul class="insights-items">
                        ${categories.map(entry => `<li>${escapeHtml(entry.name)} · ${entry.count} favori</li>`).join("")}</ul>` : ""}
                    ${preferenceSummary(preference)}
                    ${totals.saved || totals.visits || totals.feedback ? `
                        <p>${totals.saved} kayıt · ${totals.visits} ziyaret · ${totals.feedback} geri bildirim</p>` : ""}
                    ${button("Tüm geçmişi sıfırla", `data-reset-history ${store.isAvailable() ? "" : "disabled"}`)}`;
            } catch (failure) {
                if (!active || request !== revision) return;
                error.textContent = failure.message;
                output.innerHTML = button("Tekrar dene", "data-insights-retry");
            }
        }

        panel.addEventListener("click", async event => {
            const link = event.target.closest("[data-insights-edit]");
            if (link) {
                event.preventDefault();
                const preferences = document.getElementById("account-preferences");
                preferences?.focus({ preventScroll: true });
                preferences?.scrollIntoView({ block: "start" });
                return;
            }
            const selected = event.target.closest("[data-forget-reason], [data-reset-history], [data-insights-retry]");
            if (!selected || busy) return;
            error.textContent = "";
            if (selected.hasAttribute("data-insights-retry")) return load();
            const code = selected.dataset.forgetReason;
            const message = code
                ? "Bu sebep tüm geri bildirimlerinden kaldırılacak. Değerlendirmeler kalacak. Devam edilsin mi?"
                : "Tüm ziyaretlerin, geri bildirimlerin ve kapattığın kartların kayıtları silinecek. Kaydettiğin yerler, listelerin, gizlediğin mekânlar ve tercihlerin kalacak. Geçmişi sıfırlamak istiyor musun?";
            if (!confirm(message)) return;
            busy = true;
            selected.disabled = true;
            try {
                await (code ? store.forgetReason(code) : store.resetHistory());
                if (active) {
                    await load();
                    heading.focus({ preventScroll: true });
                }
            } catch (failure) {
                if (active) error.textContent = failure.message;
            } finally {
                busy = false;
                selected.disabled = false;
            }
        });

        const unsubscribe = store.subscribe(change => {
            const current = store.currentUser();
            if (current !== user) {
                user = current;
                output.textContent = "İçgörüler yükleniyor…";
                error.textContent = "";
                load();
            } else if (!busy && (change === "history" || change === "preferences")) load();
        });
        load();
        return () => { active = false; unsubscribe(); };
    }

    document.addEventListener("click", event => {
        const link = event.target.closest("a[data-visit-directions]");
        if (link) store.recordVisit(Number(link.dataset.visitDirections), "directions").catch(() => {});
    });

    window.OnerseneFeedback = { reasons, mountPrompt, mountDetail, mountHistory, mountInsights };
})();
