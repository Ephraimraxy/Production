/* Login page: illustration panel, and a Staff / Administrator switch.
 * The switch is a convenience: roles on the server decide what anyone can do. If someone who is not an
 * administrator signs in on the Administrator tab, the desk signs them out with a clear message. */
(function () {
	if (!document.body || document.body.dataset.path !== "login") return;
	const SVG =
		'<svg viewBox="0 0 240 200" aria-hidden="true"><ellipse cx="120" cy="178" rx="92" ry="14" fill="#000" opacity="0.18"/>' +
		'<g transform="translate(120 100)">' +
		'<path d="M0 0 L0 -78 A78 78 0 0 1 67.5 39 Z" fill="#ffffff"/>' +
		'<path d="M0 0 L67.5 39 A78 78 0 0 1 -67.5 39 Z" fill="#7aa2e8"/>' +
		'<path d="M0 0 L-67.5 39 A78 78 0 0 1 0 -78 Z" fill="#f97316"/></g>' +
		'<circle cx="34" cy="34" r="12" fill="none" stroke="#fff" stroke-width="4" stroke-dasharray="5 4"/>' +
		'<rect x="196" y="22" width="22" height="22" rx="4" fill="#ffffff"/></svg>';

	function make(tag, cls, text) {
		const n = document.createElement(tag);
		if (cls) n.className = cls;
		if (text) n.textContent = text;
		return n;
	}

	const frame = make("div", "css-login-frame");
	const panel = make("div", "css-login-panel");
	const logo = make("div", "css-login-logo");
	const img = make("img");
	img.src = "/assets/css_group_core/images/css-group-logo-white.png";
	img.alt = "CSS Group";
	logo.appendChild(img);
	panel.appendChild(logo);
	panel.appendChild(make("h2", "", "CSS Group of Companies"));
	panel.appendChild(make("p", "", "Production and Operations Management"));
	const art = make("div");
	art.innerHTML = SVG; /* fixed, trusted markup defined above */
	panel.appendChild(art);
	document.body.prepend(panel);
	document.body.prepend(frame);

})();
