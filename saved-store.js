/* Browser storage for saved places. */
(() => {
    const key = "onersene_local_v1";
    const hintKey = "onersene_signup_hint_dismissed";
    const delayKey = "onersene_feedback_delay_minutes";
    const expiredMessage = "Oturumun sona erdi, tekrar giriş yap";
    const importError = "Kayıtların aktarılamadı, daha sonra tekrar denenecek";
    const statuses = Object.freeze({
        want: Object.freeze({ label: "Gitmek istiyorum", icon: "bookmark" }),
        visited: Object.freeze({ label: "Gittim", icon: "check" }),
        favorite: Object.freeze({ label: "Favorim", icon: "heart" })
    });
    const noteLimit = 500;
    const unavailableMessage = "Kaydetme bu tarayıcıda kullanılamıyor";
    const reserved = ["visits", "feedback", "hidden", "dismissedPrompts"];
    const listeners = new Set();
    let available = false;
    let warned = false;
    let user = null;
    let generation = 0;
    let notice = null;
    let serverSaved = {};
    let serverHidden = new Map();
    let businessesRequest;
    const day = 24 * 60 * 60 * 1000;
    const minute = 60 * 1000;
    const pending = new Map();
    let initialized = false;
    let hintDismissed = false;
    let hintShown = false;

    function emptyData() {
        return { version: 1, saved: {}, visits: [], feedback: [], hidden: [], dismissedPrompts: [] };
    }

    function validId(id) {
        return /^[1-9]\d*$/.test(String(id)) && Number.isSafeInteger(Number(id));
    }

    function validStatus(status) {
        return typeof status === "string" && Object.hasOwn(statuses, status);
    }

    function readData() {
        const raw = localStorage.getItem(key);
        if (raw === null) return emptyData();
        try {
            const value = JSON.parse(raw);
            if (value?.version !== 1 || !value.saved || typeof value.saved !== "object" ||
                Array.isArray(value.saved) || reserved.some(field => !Array.isArray(value[field]))) {
                throw new Error("Geçersiz kayıt biçimi");
            }
            for (const [id, entry] of Object.entries(value.saved)) {
                if (!validId(id) || !validStatus(entry?.status) || typeof entry.note !== "string" ||
                    entry.note.length > noteLimit || typeof entry.updatedAt !== "string" ||
                    !Number.isFinite(Date.parse(entry.updatedAt))) {
                    throw new Error("Geçersiz mekân kaydı");
                }
            }
            return value;
        } catch {
            if (!warned) {
                console.warn("Önersene: okunamayan kayıt verisi sıfırlandı.");
                warned = true;
            }
            const value = emptyData();
            localStorage.setItem(key, JSON.stringify(value));
            return value;
        }
    }

    let data = emptyData();
    try {
        data = readData();
        const probe = key + "_probe";
        localStorage.setItem(probe, "1");
        localStorage.removeItem(probe);
        available = true;
        hintDismissed = localStorage.getItem(hintKey) === "1";
    } catch {
        // Browsers can block storage access or writes.
    }

    function notify(change) {
        for (const listener of listeners) listener(change);
    }

    function currentEntry(id) {
        if (!user) return data.saved[id];
        let entry = serverSaved[id];
        for (const operation of pending.get(Number(id)) || []) {
            entry = operation.apply(entry);
        }
        return entry;
    }

    function getSaved(id) {
        const entry = validId(id) ? currentEntry(id) : undefined;
        return entry ? { ...entry } : null;
    }

    function listSaved(status) {
        const ids = user
            ? new Set([...Object.keys(serverSaved).map(Number), ...pending.keys()])
            : Object.keys(data.saved).map(Number);
        const records = [];
        for (const businessId of ids) {
            const entry = currentEntry(businessId);
            if (entry && (status === undefined || entry.status === status)) {
                records.push({ ...entry, businessId });
            }
        }
        return records;
    }

    function update(change) {
        return updateLocal(next => change(next.saved));
    }

    function updateLocal(change, section) {
        if (!available) throw new Error(unavailableMessage);
        try {
            data = readData();
        } catch {
            available = false;
            notify();
            throw new Error(unavailableMessage);
        }
        const next = { ...data, saved: { ...data.saved } };
        const result = change(next);
        try {
            localStorage.setItem(key, JSON.stringify(next));
        } catch {
            available = false;
            notify();
            throw new Error(unavailableMessage);
        }
        if (Object.keys(data.saved).length < 3 && Object.keys(next.saved).length >= 3) hintShown = true;
        data = next;
        notify(section);
        return result;
    }

    async function setStatus(id, status) {
        if (!validId(id) || (status !== null && !validStatus(status))) {
            throw new Error("Geçersiz mekân veya kayıt durumu.");
        }
        if (!initialized) await startup;
        if (user) {
            const updatedAt = new Date().toISOString();
            return enqueue(id, entry => status === null ? null : {
                ...entry, status, note: entry?.note || "", updatedAt, available: entry?.available ?? true
            }, status === null ? "DELETE" : "PUT", status === null ? undefined : { status });
        }
        update(saved => {
            if (status === null) delete saved[id];
            else saved[id] = { status, note: saved[id]?.note || "", updatedAt: new Date().toISOString() };
        });
    }

    async function setNote(id, note) {
        if (!validId(id) || typeof note !== "string" || note.length > noteLimit) {
            throw new Error("Not en fazla 500 karakter olabilir.");
        }
        if (!initialized) await startup;
        if (user) {
            if (!getSaved(id)) throw new Error("Not eklemek için önce mekânı kaydet.");
            const updatedAt = new Date().toISOString();
            return enqueue(id, entry => entry && { ...entry, note, updatedAt }, "PUT",
                entry => ({ status: entry.status, note }));
        }
        update(saved => {
            if (!saved[id]) throw new Error("Not eklemek için önce mekânı kaydet.");
            saved[id] = { ...saved[id], note, updatedAt: new Date().toISOString() };
        });
    }

    window.addEventListener("storage", event => {
        if (event.key !== null && event.key !== key && event.key !== hintKey) return;
        try {
            if (event.storageArea !== localStorage) return;
            if (event.key !== key) hintDismissed = localStorage.getItem(hintKey) === "1";
            if (event.key === null || (event.key === key && event.newValue === null)) hintShown = false;
            if (event.key !== hintKey) {
                const next = readData();
                if (Object.keys(data.saved).length < 3 && Object.keys(next.saved).length >= 3) hintShown = true;
                data = next;
            }
        } catch {
            available = false;
        }
        notify("history");
    });

    const chatBoundary = "onersene_chat_boundary_v1";
    const chatRequests = new Set();
    function discardChat(broadcast = true) {
        for (const controller of chatRequests) controller.abort();
        chatRequests.clear();
        window.dispatchEvent(new Event("onersene:clear-chat"));
        if (broadcast) {
            try { localStorage.setItem(chatBoundary, Date.now() + "-" + Math.random()); }
            catch { /* Storage can be blocked. */ }
        }
    }
    window.addEventListener("storage", event => {
        if (event.key === chatBoundary) discardChat(false);
    });
    window.addEventListener("pageshow", event => {
        if (event.persisted) discardChat(false);
    });

    function clearSession(message, error = true) {
        discardChat();
        generation++;
        user = null;
        serverSaved = {};
        serverHidden.clear();
        pending.clear();
        notice = message ? { text: message, error } : null;
        notify();
    }

    async function request(method, path, body, session) {
        const controller = path === "/api/ai/recommend" ? new AbortController() : null;
        if (controller) chatRequests.add(controller);
        try {
            return await performRequest(method, path, body, session, controller);
        } finally {
            if (controller) chatRequests.delete(controller);
        }
    }

    async function performRequest(method, path, body, session, controller) {
        let response;
        try {
            response = await fetch(path, {
                signal: controller?.signal,
                method, cache: "no-store",
                headers: { "X-Onersene-Request": "1", "Content-Type": "application/json" },
                body: body === undefined ? undefined : JSON.stringify(body)
            });
        } catch {
            throw new Error("Bağlantı kurulamadı. Lütfen tekrar dene.");
        }
        if (response.status === 401 && session !== undefined && session === generation) {
            clearSession(expiredMessage);
            throw new Error(expiredMessage);
        }
        if (response.status === 204) return;
        const value = await response.json().catch(() => null);
        if (!response.ok || value === null) {
            const error = new Error(value?.message || "İşlem tamamlanamadı. Lütfen tekrar dene.");
            error.field = value?.field;
            error.status = response.status;
            throw error;
        }
        return value;
    }

    function enqueue(id, apply, method, body) {
        id = Number(id);
        const session = generation;
        const operations = pending.get(id) || [];
        const previous = operations.at(-1)?.completion;
        const operation = { apply };
        operations.push(operation);
        pending.set(id, operations);
        operation.completion = run();
        notify();
        return operation.completion;

        async function run() {
            try {
                if (previous) await previous.catch(() => {});
                if (session !== generation) throw new Error(expiredMessage);
                const entry = serverSaved[id];
                if (typeof body === "function" && !entry) {
                    throw new Error("Not eklemek için önce mekânı kaydet.");
                }
                const saved = await request(method, "/api/me/saved/" + id,
                    typeof body === "function" ? body(entry) : body, session);
                if (session !== generation) throw new Error(expiredMessage);
                if (saved) serverSaved[id] = saved;
                else delete serverSaved[id];
            } finally {
                if (session === generation) {
                    operations.shift();
                    if (operations.length === 0) pending.delete(id);
                    notify();
                }
            }
        }
    }

    function importBatches(snapshot) {
        const encoder = new TextEncoder();
        const visits = new Map(snapshot.visits.map(visit => [String(visit.id), visit]));
        const batches = [];
        let batch = emptyData();
        let batchVisits = new Set();
        let size = 128;

        function append(section, value, visit) {
            const key = visit && String(visit.id);
            const bytes = entries => encoder.encode(JSON.stringify(entries)).length + 8;
            const related = () => visit && !batchVisits.has(key);
            if (size + bytes(value) + (related() ? bytes(visit) : 0) > 60000 ||
                (section === "saved" ? Object.keys(batch.saved).length : batch[section].length) >= 500 ||
                (related() && batch.visits.length >= 500)) {
                batches.push(batch);
                batch = emptyData();
                batchVisits = new Set();
                size = 128;
            }
            if (related()) {
                batch.visits.push(visit);
                batchVisits.add(key);
                size += bytes(visit);
            }
            if (section === "saved") Object.assign(batch.saved, value);
            else {
                batch[section].push(value);
                if (section === "visits") batchVisits.add(String(value.id));
            }
            size += bytes(value);
        }

        for (const [id, entry] of Object.entries(snapshot.saved)) append("saved", { [id]: entry });
        for (const visit of snapshot.visits) append("visits", visit);
        for (const entry of snapshot.feedback) append("feedback", entry, visits.get(String(entry.visitId)));
        for (const entry of snapshot.hidden) append("hidden", entry);
        for (const id of snapshot.dismissedPrompts) append("dismissedPrompts", id, visits.get(String(id)));
        batches.push(batch);
        return batches;
    }

    async function importLocal(session) {
        if (!available) return;
        try {
            const snapshot = readData();
            if (!Object.keys(snapshot.saved).length && !reserved.some(field => snapshot[field].length)) return;
            let imported = 0;
            for (const { version, ...batch } of importBatches(snapshot)) {
                const result = await request("POST", "/api/me/import", batch, session);
                if (session !== generation) return;
                imported += result.imported + (result.importedVisits || 0) + (result.importedFeedback || 0) +
                    (result.importedHidden || 0) + (result.importedDismissedPrompts || 0);
            }
            const current = readData();
            for (const [id, entry] of Object.entries(snapshot.saved)) {
                const latest = current.saved[id];
                if (latest && latest.updatedAt === entry.updatedAt &&
                    latest.status === entry.status && latest.note === entry.note) {
                    delete current.saved[id];
                }
            }
            for (const field of reserved) {
                const uploaded = new Set(snapshot[field].map(value => JSON.stringify(value)));
                current[field] = current[field].filter(value => !uploaded.has(JSON.stringify(value)));
            }
            localStorage.setItem(key, JSON.stringify(current));
            data = current;
            notice = { text: imported + " kaydın hesabına aktarıldı" };
        } catch {
            if (session === generation) notice = { text: importError, error: true };
        }
    }

    async function activate(account) {
        const session = ++generation;
        notice = null;
        serverSaved = {};
        serverHidden.clear();
        pending.clear();
        if (account.adminOnly && account.role === "admin") {
            user = account;
            notify();
            return;
        }
        await importLocal(session);
        if (session !== generation) return;
        try {
            const [saved, hidden] = await Promise.allSettled([
                request("GET", "/api/me/saved", undefined, session),
                request("GET", "/api/me/hidden", undefined, session)
            ]);
            if (session !== generation) return;
            if (saved.status === "fulfilled") {
                serverSaved = Object.fromEntries(saved.value.map(record => [record.businessId, record]));
            }
            if (hidden.status === "fulfilled") {
                serverHidden = new Map(hidden.value.map(record => [record.businessId, record]));
            }
            const failed = [saved, hidden].find(result => result.status === "rejected");
            if (failed) throw failed.reason;
        } catch (error) {
            if (session !== generation) return;
            notice ||= { text: error.message, error: true };
        }
        user = account;
        notify();
    }

    async function initialize() {
        try {
            const account = await request("GET", "/api/auth/me");
            await activate(account);
        } catch (error) {
            if (error.status !== 401) {
                notice = { text: "Oturum bilgisi alınamadı. Lütfen sayfayı yenile.", error: true };
                notify();
            }
        } finally {
            initialized = true;
        }
    }

    const startup = initialize();

    async function authenticate(path, credentials) {
        await startup;
        const account = await request("POST", path, credentials);
        discardChat();
        await activate(account);
        if (!user) throw new Error(expiredMessage);
        return user;
    }

    async function logout(all = false) {
        if (all === true) await request("POST", "/api/auth/logout-all", {});
        else await request("POST", "/api/auth/logout");
        clearSession();
    }

    function preferences(method, value) {
        if (!user) return Promise.reject(new Error(expiredMessage));
        return request(method, "/api/me/preferences", value, generation);
    }

    function dismissSignupHint() {
        hintDismissed = true;
        try {
            localStorage.setItem(hintKey, "1");
        } catch {
            // The prompt remains dismissed for the current page.
        }
        notify();
    }

    function businessMap() {
        businessesRequest ||= request("GET", "/api/businesses").then(items =>
            new Map(items.map(item => [item.id, item]))).catch(error => {
            businessesRequest = null;
            throw error;
        });
        return businessesRequest;
    }

    function recentFirst(entries) {
        return entries.slice().reverse().sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt));
    }

    async function changeHistory(path, method, body, local) {
        if (!initialized) await startup;
        if (!user) return updateLocal(local, "history");
        const session = generation;
        const result = await request(method, path, body, session);
        if (session === generation) notify("history");
        return result;
    }

    function recordVisit(businessId, source) {
        return changeHistory("/api/visits", "POST", { businessId, source }, next => {
            if (!validId(businessId) || !["directions", "manual"].includes(source)) {
                throw new Error("Geçersiz ziyaret kaydı.");
            }
            const now = new Date();
            const createdAt = now.toISOString();
            const cutoff = source === "directions" ? +now - 10 * minute : Date.parse(createdAt.slice(0, 10) + "T00:00:00Z");
            const existing = next.visits.find(visit => {
                const created = Date.parse(visit.createdAt);
                return visit.businessId === businessId && visit.source === source && created >= cutoff && created <= +now;
            });
            if (existing) return { ...existing };
            const record = { id: crypto.randomUUID(), businessId, source, createdAt };
            next.visits = [...next.visits, record];
            return { ...record };
        });
    }

    async function listHistory(section, path) {
        await startup;
        if (user) return request("GET", path, undefined, generation);
        const businesses = await businessMap();
        const records = recentFirst(data[section]);
        return (section === "visits" ? records.slice(0, 100) : records).map(record => ({
            ...record, businessName: businesses.get(record.businessId)?.name || null
        }));
    }

    function localDelay() {
        try {
            const raw = localStorage.getItem(delayKey);
            if (/^\d{1,4}$/.test(raw || "") && Number(raw) <= 1440) return Number(raw);
        } catch { /* The default delay remains available without storage. */ }
        return 60;
    }

    async function getFeedbackPrompt() {
        await startup;
        if (user) return (await request("GET", "/api/me/feedback-prompts", undefined, generation))[0] || null;
        if (!data.visits.length) return null;
        const businesses = await businessMap();
        const now = Date.now();
        const threshold = now - localDelay() * minute;
        const rated = new Set(data.feedback.map(record => record.visitId));
        const dismissed = new Set(data.dismissedPrompts);
        const visit = data.visits.slice().sort((a, b) => Date.parse(a.createdAt) - Date.parse(b.createdAt)).find(record => {
            const created = Date.parse(record.createdAt);
            return record.source === "directions" && created >= now - 7 * day && created <= threshold &&
                businesses.has(record.businessId) && !isHidden(record.businessId) &&
                !rated.has(record.id) && !dismissed.has(record.id);
        });
        return visit ? { ...visit, businessName: businesses.get(visit.businessId).name } : null;
    }

    function dismissPrompt(id) {
        return changeHistory(`/api/me/feedback-prompts/${encodeURIComponent(id)}/dismiss`, "POST", undefined, next => {
            if (!next.visits.some(visit => visit.id === id)) throw new Error("Ziyaret bulunamadı");
            next.dismissedPrompts = Array.from(new Set([...next.dismissedPrompts, id]));
        });
    }

    function sendFeedback({ businessId, value, reasons = [], visitId = null }) {
        return changeHistory("/api/feedback", "POST", { businessId, value, reasons, visitId }, next => {
            const labels = window.OnerseneFeedback.reasons[value];
            const codes = [...new Set(reasons)].sort();
            if (!validId(businessId) || !labels || codes.length > 5 || codes.some(code => !Object.hasOwn(labels, code))) {
                throw new Error("Geçersiz geri bildirim.");
            }
            if (visitId !== null) {
                if (!next.visits.some(visit => visit.id === visitId && visit.businessId === businessId)) {
                    throw new Error("Ziyaret bulunamadı");
                }
                if (next.feedback.some(entry => entry.visitId === visitId)) {
                    throw new Error("Bu ziyaret daha önce değerlendirildi");
                }
            }
            const result = { id: crypto.randomUUID(), businessId, value, reasons: codes, visitId, createdAt: new Date().toISOString() };
            next.feedback = [...next.feedback, result];
            return { ...result };
        });
    }

    function deleteFeedback(id) {
        return changeHistory("/api/me/feedback/" + encodeURIComponent(id), "DELETE", undefined, next => {
            next.feedback = next.feedback.filter(entry => entry.id !== id);
        });
    }

    function isHidden(id) {
        return user ? serverHidden.has(id) : data.hidden.some(entry => entry.businessId === id);
    }

    async function listHidden() {
        await startup;
        const businesses = await businessMap();
        const hidden = user ? [...serverHidden.values()] : data.hidden;
        return recentFirst(hidden).map(record => ({
            ...record, businessName: businesses.get(record.businessId)?.name || null,
            available: businesses.has(record.businessId)
        }));
    }

    const hiding = new Set();

    async function setHidden(id, hidden) {
        if (!validId(id)) throw new Error("Geçersiz mekân.");
        if (!initialized) await startup;
        const record = { businessId: id, createdAt: new Date().toISOString(), available: true };
        if (!user) {
            return updateLocal(next => {
                next.hidden = next.hidden.filter(entry => entry.businessId !== id);
                if (hidden) next.hidden.push(record);
            }, "history");
        }
        const session = generation;
        const key = session + ":" + id;
        if (hiding.has(key)) throw new Error("Bu mekân için bir işlem sürüyor.");
        hiding.add(key);
        const previous = serverHidden.get(id);
        if (hidden) serverHidden.set(id, previous || record);
        else serverHidden.delete(id);
        notify("history");
        try {
            const saved = await request(hidden ? "PUT" : "DELETE", "/api/me/hidden/" + id, undefined, session);
            if (session === generation && saved) serverHidden.set(id, saved);
        } catch (error) {
            if (session === generation) {
                if (previous) serverHidden.set(id, previous);
                else serverHidden.delete(id);
            }
            throw error;
        } finally {
            hiding.delete(key);
            if (session === generation) notify("history");
        }
    }

    function localInsights(snapshot, businesses) {
        const labels = window.OnerseneFeedback.reasons;
        const recent = new Map();
        for (const entry of recentFirst(snapshot.feedback)) {
            if (!recent.has(entry.businessId)) recent.set(entry.businessId, entry);
        }

        const counters = { 1: new Map(), "-1": new Map() };
        const categories = new Map();
        const categoryNames = new Map();
        function increment(map, key) { map.set(key, (map.get(key) || 0) + 1); }

        for (const entry of recent.values()) {
            for (const code of new Set(entry.reasons)) {
                if (Object.hasOwn(labels[entry.value], code)) increment(counters[entry.value], code);
            }
        }
        const rankReasons = value => [...counters[value]].filter(([, count]) => count >= 2)
            .sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)).slice(0, 5)
            .map(([code, count]) => ({ code, label: labels[value][code], count }));

        for (const [id, entry] of Object.entries(snapshot.saved)) {
            const business = businesses.get(Number(id));
            if (entry.status === "favorite" && business) {
                increment(categories, business.categoryId);
                categoryNames.set(business.categoryId, business.categoryName);
            }
        }
        const favoriteCategories = [...categories].sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, 5)
            .map(([categoryId, count]) => ({ categoryId, name: categoryNames.get(categoryId), count }));
        return {
            likes: rankReasons(1), dislikes: rankReasons(-1), favoriteCategories, preferences: null,
            totals: { saved: Object.keys(snapshot.saved).length, visits: snapshot.visits.length,
                feedback: snapshot.feedback.length }
        };
    }

    async function getInsights() {
        await startup;
        if (user) return request("GET", "/api/me/insights", undefined, generation);
        return localInsights(data, await businessMap());
    }

    function forgetReason(code) {
        return changeHistory("/api/me/insights/reasons/" + encodeURIComponent(code), "DELETE", undefined, next => {
            const labels = window.OnerseneFeedback.reasons;
            if (!Object.values(labels).some(group => Object.hasOwn(group, code))) {
                throw new Error("Geçersiz geri bildirim sebebi");
            }
            next.feedback = next.feedback.map(entry => ({
                ...entry, reasons: entry.reasons.filter(reason => reason !== code)
            }));
        });
    }

    function resetHistory() {
        return changeHistory("/api/me/feedback", "DELETE", { confirm: true }, next => {
            next.visits = [];
            next.feedback = [];
            next.dismissedPrompts = [];
        });
    }

    async function deleteAccount(confirmation) {
        if (!user) throw new Error(expiredMessage);
        const session = generation;
        const payload = (confirmation && typeof confirmation === "object") ? confirmation : { password: confirmation };
        await request("DELETE", "/api/me", payload, session);
        if (session === generation) clearSession("Hesabın ve verilerin silindi", false);
    }

    async function updateProfile(displayName) {
        if (!user) throw new Error(expiredMessage);
        const session = generation;
        const updated = await request("PATCH", "/api/me/profile", { displayName }, session);
        if (session === generation && updated) {
            user = updated;
            notify("account");
        }
        return updated;
    }

    async function updatePassword(payload) {
        if (!user) throw new Error(expiredMessage);
        return request("PUT", "/api/me/password", payload, generation);
    }

    function clearLocalData() {
        try {
            for (const name of [key, hintKey, delayKey]) localStorage.removeItem(name);
        } catch {
            throw new Error("Tarayıcıdaki yerel veriler silinemedi.");
        }
        data = emptyData();
        hintDismissed = false;
        hintShown = false;
        notify("history");
    }

    window.OnerseneStore = {
        statuses, noteLimit, unavailableMessage, getSaved, listSaved, setStatus, setNote,
        isAvailable: () => Boolean(user) || available,
        ready: () => startup,
        currentUser: () => user,
        currentNotice: () => notice,
        exportData: () => request("GET", "/api/me/export", undefined, user ? generation : undefined),
        deleteAccount, updateProfile, updatePassword, clearLocalData,
        api: (method, path, body) => request(method, path, body, user ? generation : undefined),
        showSignupHint: () => !user && hintShown && !hintDismissed,
        dismissSignupHint, recordVisit, getFeedbackPrompt, dismissPrompt, sendFeedback, deleteFeedback,
        listHidden, isHidden, getInsights, forgetReason, resetHistory,
        hide: id => setHidden(id, true), unhide: id => setHidden(id, false),
        listVisits: () => listHistory("visits", "/api/me/visits"),
        listFeedback: () => listHistory("feedback", "/api/me/feedback"),
        login: credentials => authenticate("/api/auth/login", credentials),
        register: credentials => authenticate("/api/auth/register", credentials),
        googleLogin: (credential, role) => authenticate("/api/auth/google", { credential, role }),
        logout,
        getPreferences: () => preferences("GET"),
        async setPreferences(value) {
            const result = await preferences("PUT", value);
            notify("preferences");
            return result;
        },
        subscribe(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        }
    };
})();
