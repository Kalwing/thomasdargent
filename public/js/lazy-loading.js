// Decorative images only shown in dark mode: load them only once dark mode is on,
// so light-mode visitors don't download them.
const images = {
	flowers: new URL('../img/flowers.webp', import.meta.url),
	flowers_r: new URL('../img/flowers_r.webp', import.meta.url),
	flowers_l: new URL('../img/flowers_l.webp', import.meta.url),
	sakine: new URL('../img/sakine.webp', import.meta.url),
};

const html = document.documentElement;

function loadDarkImages() {
	if (!html.classList.contains('dark')) return false;
	for (const [id, url] of Object.entries(images)) {
		document.getElementById(id)?.setAttribute('src', url.href);
	}
	return true;
}

if (!loadDarkImages()) {
	// Wait for the theme switch to turn dark mode on
	const observer = new MutationObserver(() => {
		if (loadDarkImages()) observer.disconnect();
	});
	observer.observe(html, { attributes: true, attributeFilter: ['class'] });
}
