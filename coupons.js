(() => {
    const store = window.OnerseneStore;
    const { escapeHtml: esc, navigate } = window.OnerseneDiscovery;
    const post = (url, body = {}) => store.api("POST", url, body);
    const get = url => store.api("GET", url);

    function couponLabel(item) {
        const title = item.title.trim();
        const discount = (item.discount || "").trim();
        return !discount || title.toLocaleLowerCase("tr-TR")
            .includes(discount.toLocaleLowerCase("tr-TR"))
            ? title : title + " · " + discount;
    }

    function popup(title) {
        const d = document.createElement("dialog");
        d.className = "coupon-window";
        d.setAttribute("aria-label", title);
        d.innerHTML = '<h2></h2><section></section><p role="status"></p><button class="outline-button">Kapat</button>';
        d.querySelector("h2").textContent = title;
        d.querySelector("button").onclick = () => d.close();
        d.addEventListener("close", () => d.remove());
        document.body.append(d);
        d.showModal();
        return { d, box: d.querySelector("section"), note: d.querySelector("p") };
    }

    async function ticket(cid) {
        if (!store.currentUser()) return navigate(window.OnerseneAccount.authLink());
        const { d, box, note } = popup("Kasada göster");
        note.textContent = "Kupon hazırlanıyor…";
        try {
            const t = await post("/api/campaigns/" + cid + "/redeem");
            if (!d.open) return;
            const qr = qrcode(0, "M");
            qr.addData(t.code);
            qr.make();
            box.innerHTML = '<p>' + esc(couponLabel(t)) + '</p>' +
                qr.createSvgTag(7, 28) + '<strong>' + t.code + '</strong><time></time>' +
                '<button hidden class="primary-button">Kullanımı onayla</button>';
            const button = box.querySelector("button");
            const path = "/api/me/coupons/" + t.id;
            const end = Date.now() + Date.parse(t.expiresAt) - Date.parse(t.now);
            let next = 0, busy = false, done = false;
            function finish(message) {
                done = true;
                box.replaceChildren();
                note.textContent = message;
            }
            async function tick() {
                if (!d.open || done) return;
                const seconds = Math.ceil((end - Date.now()) / 1000);
                if (seconds <= 0) {
                    finish("Süresi dolmuş");
                    box.innerHTML = '<button class="primary-button">Yeni kod al</button>';
                    box.firstChild.onclick = () => { d.close(); ticket(cid); };
                    return;
                }
                box.querySelector("time").textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
                if (busy || Date.now() < next) return;
                busy = true;
                next = Date.now() + 2000;
                try {
                    const s = await get(path);
                    if (done) return;
                    if (s.used) return finish("Kupon kullanıldı.");
                    note.textContent = s.approved ? "Onaylandı. İşletmenin işlemi tamamlaması bekleniyor." :
                        s.challenge ? "Yalnızca kasadaysan onayla." : "İşletme kodu doğruladığında buradan onay ver.";
                    button.hidden = !s.challenge || s.approved;
                    button.onclick = async () => {
                        button.disabled = true;
                        try { await post(path, { challenge: s.challenge }); next = 0; }
                        catch (e) { note.textContent = e.message; button.disabled = false; }
                    };
                } catch (e) { note.textContent = e.message; }
                finally { busy = false; }
            }
            const timer = setInterval(tick, 500);
            d.addEventListener("close", () => {
                clearInterval(timer);
                if (note.textContent === "Kupon kullanıldı.") location.reload();
            });
            tick();
        } catch (e) { note.textContent = e.message; }
    }

    function verify() {
        const { d, box, note } = popup("Kupon doğrula");
        box.innerHTML = '<form class="os-form"><label>Kupon kodu<input required maxlength="20" placeholder="ONR-…" autocomplete="off"></label>' +
            '<button class="primary-button">Doğrula</button></form><button hidden class="outline-button">QR okut</button>' +
            '<video hidden muted playsinline></video><button hidden class="primary-button">Kullanıldı olarak işaretle</button>';
        const [submit, scan, use] = box.querySelectorAll("button");
        const input = box.querySelector("input");
        const video = box.querySelector("video");
        let stream;
        function stop() {
            stream?.getTracks().forEach(track => track.stop());
            video.hidden = true;
            video.srcObject = null;
        }
        d.addEventListener("close", stop);
        input.oninput = () => { use.hidden = true; note.textContent = ""; };
        box.querySelector("form").onsubmit = async event => {
            event.preventDefault();
            stop();
            const code = input.value.trim().toUpperCase();
            submit.disabled = true;
            use.hidden = true;
            try {
                const r = await post("/api/my/redemptions/verify", { code });
                if (code !== input.value.trim().toUpperCase()) return;
                note.textContent = "Geçerli · " + couponLabel(r) + ". Müşteriden onay iste.";
                use.hidden = false;
                use.onclick = async () => {
                    use.disabled = true;
                    try {
                        await post("/api/my/redemptions/" + encodeURIComponent(code) + "/use");
                        note.textContent = "Kupon kullanıldı.";
                        use.hidden = true;
                        stats();
                    } catch (e) { note.textContent = e.message; }
                    finally { use.disabled = false; }
                };
            } catch (e) { note.textContent = e.message; }
            finally { submit.disabled = false; }
        };
        if (navigator.mediaDevices?.getUserMedia && window.BarcodeDetector) {
            BarcodeDetector.getSupportedFormats().then(list => { scan.hidden = !list.includes("qr_code"); }).catch(() => {});
        }
        scan.onclick = async () => {
            scan.disabled = true;
            try {
                const detector = new BarcodeDetector({ formats: ["qr_code"] });
                stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
                if (!d.open) return;
                video.hidden = false;
                video.srcObject = stream;
                await video.play();
                while (d.open && !video.hidden) {
                    const [hit] = await detector.detect(video);
                    if (hit && d.open && !video.hidden) {
                        input.value = hit.rawValue;
                        box.querySelector("form").requestSubmit();
                        break;
                    }
                    await new Promise(resolve => setTimeout(resolve, 250));
                }
            } catch { note.textContent = "Kamera kullanılamıyor. Kodu elle gir."; }
            finally { stop(); scan.disabled = false; }
        };
    }

    async function stats() {
        const el = document.querySelector("[data-coupon-stats]");
        if (!el) return;
        try {
            const rows = await get("/api/my/redemptions/stats");
            el.innerHTML = rows.map(r => '<p><b>' + esc(r.title) + '</b><br>' +
                r.views + ' görüntülenme · ' + r.saves + ' kayıt · ' + r.issued + ' kod · ' + r.used + ' kullanım</p>').join("") || "Henüz kampanya yok.";
        } catch (e) { el.textContent = e.message; }
    }

    async function history(el, user) {
        el.hidden = !user;
        el.replaceChildren();
        if (!user) return;
        try {
            const rows = await get("/api/me/redemptions");
            if (user !== store.currentUser()) return;
            el.innerHTML = '<h2>Kullandıklarım</h2>' + (rows.map(r => '<p>' + esc(r.title) + ' · ' +
                new Date(r.redeemedAt).toLocaleString("tr-TR", { timeZone: "Europe/Istanbul" }) + '</p>').join("") || "Henüz kupon kullanmadın.");
        } catch (e) { if (user === store.currentUser()) el.textContent = e.message; }
    }

    document.addEventListener("click", event => {
        const b = event.target.closest("[data-ticket],[data-verify]");
        if (b) b.dataset.ticket ? ticket(b.dataset.ticket) : verify();
    });
    const views = new IntersectionObserver(entries => {
        for (const item of entries) if (item.isIntersecting) {
            views.unobserve(item.target);
            post("/api/campaigns/" + item.target.dataset.ticket + "/view").catch(() => {});
        }
    });
    const watch = root => root.querySelectorAll("[data-ticket]").forEach(b => views.observe(b));
    new MutationObserver(records => {
        for (const record of records) {
            for (const node of record.addedNodes) if (node.querySelectorAll) watch(node);
            for (const node of record.removedNodes) node.querySelectorAll?.("[data-ticket]").forEach(b => views.unobserve(b));
        }
    }).observe(document.getElementById("app"), { subtree: true, childList: true });
    window.Coupons = { stats, history };
})();
