/* Browser storage for saved places. */
(() => {
    const key = "onersene_local_v1";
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
    } catch {
        // Browsers can block storage access or writes.
    }

    function notify() {
        for (const listener of listeners) listener();
    }

    function getSaved(id) {
        const entry = validId(id) ? data.saved[id] : undefined;
        return entry ? { ...entry } : null;
    }

    function listSaved(status) {
        return Object.entries(data.saved)
            .filter(([, entry]) => status === undefined || entry.status === status)
            .map(([id, entry]) => ({ businessId: Number(id), ...entry }));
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
        data = next;
        notify();
    }

    async function setStatus(id, status) {
        if (!validId(id) || (status !== null && !validStatus(status))) {
            throw new Error("Geçersiz mekân veya kayıt durumu.");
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
        update(saved => {
            if (!saved[id]) throw new Error("Not eklemek için önce mekânı kaydet.");
            saved[id] = { ...saved[id], note, updatedAt: new Date().toISOString() };
        });
    }

    window.addEventListener("storage", event => {
        if (event.key !== null && event.key !== key) return;
        try {
            if (event.storageArea !== localStorage) return;
            data = readData();
        } catch {
            available = false;
        }
        notify();
    });

    window.OnerseneStore = {
        statuses, noteLimit, unavailableMessage, getSaved, listSaved, setStatus, setNote,
        isAvailable: () => available,
        subscribe(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        }
    };
})();
