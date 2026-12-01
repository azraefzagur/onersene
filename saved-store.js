/* Browser storage for saved places. */
(() => {
    const key = "onersene_local_v1";
    const hintKey = "onersene_signup_hint_dismissed";
    const expiredMessage = "Oturumun sona erdi, tekrar giriş yap";
    const importError = "Kayıtların aktarılamadı, daha sonra tekrar denenecek";
    const statuses = Object.freeze({
        want: Object.freeze({ label: "Gitmek istiyorum", icon: "🔖" }),
        visited: Object.freeze({ label: "Gittim", icon: "✓" }),
        favorite: Object.freeze({ label: "Favorim", icon: "❤" })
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

    function notify() {
        for (const listener of listeners) listener();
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
        if (!available) throw new Error(unavailableMessage);
        try {
            data = readData();
        } catch {
            available = false;
            notify();
            throw new Error(unavailableMessage);
        }
        const next = { ...data, saved: { ...data.saved } };
        change(next.saved);
        try {
            localStorage.setItem(key, JSON.stringify(next));
        } catch {
            available = false;
            notify();
            throw new Error(unavailableMessage);
        }
        if (Object.keys(data.saved).length < 3 && Object.keys(next.saved).length >= 3) hintShown = true;
        data = next;
        notify();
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
            if (event.key !== key) hintDismissed ||= localStorage.getItem(hintKey) === "1";
            if (event.key !== hintKey) {
                const next = readData();
                if (Object.keys(data.saved).length < 3 && Object.keys(next.saved).length >= 3) hintShown = true;
                data = next;
            }
        } catch {
            available = false;
        }
        notify();
    });

    function clearSession(message) {
        generation++;
        user = null;
        serverSaved = {};
        pending.clear();
        notice = message ? { text: message, error: true } : null;
        notify();
    }

    async function request(method, path, body, session) {
        let response;
        try {
            response = await fetch(path, {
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

    async function importLocal(session) {
        if (!available) return;
        try {
            const snapshot = readData().saved;
            if (Object.keys(snapshot).length === 0) return;
            const result = await request("POST", "/api/me/import", { saved: snapshot }, session);
            if (session !== generation) return;
            const current = readData();
            for (const [id, entry] of Object.entries(snapshot)) {
                const latest = current.saved[id];
                if (latest && latest.updatedAt === entry.updatedAt &&
                    latest.status === entry.status && latest.note === entry.note) {
                    delete current.saved[id];
                }
            }
            localStorage.setItem(key, JSON.stringify(current));
            data = current;
            notice = { text: result.imported + " kaydın hesabına aktarıldı" };
        } catch {
            if (session === generation) notice = { text: importError, error: true };
        }
    }

    async function activate(account) {
        const session = ++generation;
        notice = null;
        serverSaved = {};
        pending.clear();
        await importLocal(session);
        if (session !== generation) return;
        try {
            const records = await request("GET", "/api/me/saved", undefined, session);
            if (session !== generation) return;
            serverSaved = Object.fromEntries(records.map(record => [record.businessId, record]));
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
        await activate(account);
        if (!user) throw new Error(expiredMessage);
        return user;
    }

    async function logout() {
        await request("POST", "/api/auth/logout");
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

    window.OnerseneStore = {
        statuses, noteLimit, unavailableMessage, getSaved, listSaved, setStatus, setNote,
        isAvailable: () => Boolean(user) || available,
        ready: () => startup,
        currentUser: () => user,
        currentNotice: () => notice,
        api: (method, path, body) => request(method, path, body, user ? generation : undefined),
        showSignupHint: () => !user && hintShown && !hintDismissed,
        dismissSignupHint,
        login: credentials => authenticate("/api/auth/login", credentials),
        register: credentials => authenticate("/api/auth/register", credentials),
        logout,
        getPreferences: () => preferences("GET"),
        setPreferences: value => preferences("PUT", value),
        subscribe(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        }
    };
})();
