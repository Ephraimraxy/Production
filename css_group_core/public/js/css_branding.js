(function () {
	const CSS_LOGO = "/assets/css_group_core/images/css-group-logo.png";
	const CSS_LOGO_ON_BLUE = "/assets/css_group_core/images/css-group-logo-white.png"; /* inside the blue sidebar */
	const CSS_TITLE = "CSS Production Suite";

	function isAdmin() {
		const roles = frappe.boot?.user?.roles || [];
		return roles.includes("System Manager") || roles.includes("CSS Core Manager");
	}

	function isSystemManager() {
		const roles = frappe.boot?.user?.roles || [];
		return roles.includes("System Manager");
	}

	function rebrandText(root) {
		if (!root) return;
		const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
		const textNodes = [];
		while (walk.nextNode()) textNodes.push(walk.currentNode);

		textNodes.forEach((node) => {
			const value = node.nodeValue;
			if (!value) return;
			if (value.includes("ERPNext")) node.nodeValue = value.replaceAll("ERPNext", "CSS ERP Suite");
			if (value.includes("Frappe")) node.nodeValue = node.nodeValue.replaceAll("Frappe", CSS_TITLE);
		});

		root.querySelectorAll("img").forEach((img) => {
			const src = img.getAttribute("src") || "";
			if (
				src.includes("erpnext") ||
				src.includes("frappe") ||
				src.includes("splash") ||
				img.classList.contains("app-logo") ||
				img.closest(".sidebar-header")
			) {
				const wanted = img.closest(".body-sidebar") ? CSS_LOGO_ON_BLUE : CSS_LOGO;
				if (src !== wanted) img.setAttribute("src", wanted); /* only when different, or the observer re-triggers itself forever */
			}
		});
	}

	function rebrandAppCards() {
		document.querySelectorAll(".app-card, [data-app-name], [class*=app-icon]").forEach((card) => {
			const text = card.textContent || "";
			if (text.includes("ERPNext")) rebrandText(card);

			const lower = card.className ? String(card.className).toLowerCase() : "";
			if (
				(text.includes("Framework") || lower.includes("frappe")) &&
				!isSystemManager()
			) {
				card.style.display = "none";
			}
			if (
				text.includes("ERPNext") &&
				!isAdmin()
			) {
				card.style.display = "none";
			}
		});

		rebrandText(document.body);
	}

	/* Everything here is for CSS already, so menu and card labels drop the leading "CSS ".
	 * Display only: the records keep their real names. Writes only when the text changes. */
	function dropPrefix() {
		document
			.querySelectorAll(".body-sidebar .sidebar-item-label:not(.header-title), .link-item .link-text")
			.forEach((node) => {
				const text = node.textContent;
				const shorter = text.replace(/^\s*CSS\s+/, "");
				if (shorter !== text && shorter.length) node.textContent = shorter;
			});
	}

	function applyBranding() {
		dropPrefix();
		const title = document.title.replaceAll("ERPNext", "CSS ERP Suite").replaceAll("Frappe", CSS_TITLE);
		if (title !== document.title) document.title = title;
		rebrandAppCards();
	}

	applyBranding();
	document.addEventListener("DOMContentLoaded", applyBranding);
	new MutationObserver(applyBranding).observe(document.documentElement, {
		childList: true,
		subtree: true,
		characterData: true,
		attributes: true,
	});
})();
