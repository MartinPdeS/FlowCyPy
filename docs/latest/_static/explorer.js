(() => {
    const form = document.querySelector(".fc-filters");
    if (!form) return;
    const groups = document.querySelectorAll(".fc-topic");
    const fields = ["q", "topic", "level", "type"];
    const normalize = value => value.toLowerCase().replace(/[-_]/g, " ");
    const url = new URL(location.href);
    for (const name of fields) form.elements[name].value = url.searchParams.get(name) || "";

    function update() {
        const {q, topic, level, type} = Object.fromEntries(new FormData(form));
        const terms = normalize(q.trim()).split(/\s+/);
        let total = 0;
        for (const group of groups) {
            let count = 0;
            for (const card of group.querySelectorAll(".mpd-card")) {
                const text = normalize([group.dataset.topic, card.textContent, card.dataset.search].join(" "));
                card.hidden = (topic && topic !== group.dataset.topic)
                    || (level && level !== card.dataset.level)
                    || (type && type !== card.dataset.type)
                    || !terms.every(term => text.includes(term));
                if (!card.hidden) count++;
            }
            group.hidden = count === 0;
            group.querySelector("h2 span").textContent = count;
            total += count;
        }
        form.querySelector("output").textContent = total + (total === 1 ? " example" : " examples");
        document.getElementById("fc-empty").hidden = total !== 0;
    }

    function filter() {
        update();
        const current = new URL(location.href);
        for (const [key, value] of new FormData(form)) {
            if (value) current.searchParams.set(key, value);
            else current.searchParams.delete(key);
        }
        current.hash = "explore";
        // Browsers restrict history updates on local file URLs.
        if (location.protocol !== "file:") history.replaceState(null, "", current);
    }

    form.hidden = false;
    form.addEventListener("input", filter);
    form.addEventListener("reset", () => requestAnimationFrame(filter));
    form.addEventListener("submit", event => event.preventDefault());
    window.addEventListener("pageshow", update);
    update();
})();
