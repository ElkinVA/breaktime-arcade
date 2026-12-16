// Links remain usable without scripting, including in browsers without modal dialogs.
const gallery = document.querySelector("[data-gallery]");
if (gallery?.showModal) {
    const links = [...document.querySelectorAll("[data-gallery-link]")];
    const view = gallery.querySelector("[data-view]");
    const caption = gallery.querySelector("[data-caption]");
    const position = gallery.querySelector("[data-position]");
    const zoom = gallery.querySelector("[data-zoom]");
    let current = 0;
    let opener;

    function setZoom(active) {
        zoom.setAttribute("aria-pressed", String(active));
        zoom.textContent = active ? "−" : "+";
        view.classList.toggle("is-zoomed", active);
        view.scrollTo(0, 0);
    }

    function show(index) {
        current = (index + links.length) % links.length;
        const link = links[current];
        const counter = position ? `${current + 1} / ${links.length}` : "";
        if (position) position.textContent = counter;
        const image = new Image();
        image.alt = link.querySelector("img").alt;
        setZoom(false);
        zoom.disabled = true;
        caption.textContent = image.alt;
        image.onload = () => {
            if (view.contains(image)) zoom.disabled = false;
        };
        image.onerror = () => {
            // A slower, previous request must not overwrite the current slide.
            if (!view.contains(image)) return;
            image.remove();
            caption.textContent = `${caption.dataset.error} ${image.alt}`;
        };
        view.replaceChildren(image);
        image.src = link.href;
    }

    links.forEach((link, index) => {
        link.setAttribute("aria-haspopup", "dialog");
        link.addEventListener("click", (event) => {
            if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey ||
                event.altKey || event.shiftKey) return;
            opener = link;
            gallery.showModal();
            event.preventDefault();
            show(index);
        });
    });

    gallery.querySelectorAll("[data-step]").forEach((button) => {
        button.addEventListener("click", () => show(current + Number(button.dataset.step)));
    });
    gallery.addEventListener("keydown", (event) => {
        if (!position || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
            view.classList.contains("is-zoomed")) return;
        if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
            event.preventDefault();
            show(current + (event.key === "ArrowRight" ? 1 : -1));
        }
    });
    zoom.addEventListener("click", () => {
        const active = !view.classList.contains("is-zoomed");
        setZoom(active);
        if (active) view.focus({ preventScroll: true });
    });
    view.addEventListener("click", (event) => {
        const image = event.target;
        if (!(image instanceof HTMLImageElement) || zoom.disabled) return;
        if (view.classList.contains("is-zoomed")) {
            setZoom(false);
            return;
        }
        // Exclude the letterbox margins from the point being magnified.
        const rect = image.getBoundingClientRect();
        const scale = Math.min(rect.width / image.naturalWidth, rect.height / image.naturalHeight);
        const x = 0.5 + (event.clientX - rect.left - rect.width / 2) / (image.naturalWidth * scale);
        const y = 0.5 + (event.clientY - rect.top - rect.height / 2) / (image.naturalHeight * scale);
        if (x < 0 || x > 1 || y < 0 || y > 1) return;
        setZoom(true);
        view.scrollTo(image.width * x - view.clientWidth / 2, image.height * y - view.clientHeight / 2);
    });
    gallery.querySelector("[data-close]").addEventListener("click", () => gallery.close());
    gallery.addEventListener("close", () => {
        if (gallery.open) return;
        view.replaceChildren();
        opener?.focus({ preventScroll: true });
    });
}
