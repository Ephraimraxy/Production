(function () {
	const CORE_USER_ROLE = "CSS Core User";

	function getRoles() {
		return frappe.boot?.user?.roles || [];
	}

	function matches(card, roles) {
		const tokens = (card.dataset.role || "").split(",");
		if (tokens.includes("admin")) {
			return roles.includes("System Manager") || roles.includes("CSS Core Manager");
		}
		if (tokens.includes("core")) {
			return roles.includes(CORE_USER_ROLE) || roles.includes("CSS Attendance Feed");
		}
		if (tokens.includes("user")) return true;
		if (tokens.some((token) => token === "planner")) return roles.includes("CSS Production Planner");
		if (tokens.some((token) => token === "approver")) return roles.some((role) => role.endsWith("Approver"));
		if (tokens.some((token) => token === "capacity")) return roles.includes("CSS Capacity Approver");
		if (tokens.some((token) => token === "executor")) return roles.includes("CSS Production Executor");
		if (tokens.some((token) => token === "reconciliation")) return roles.includes("CSS Reconciliation Approver");
		if (tokens.some((token) => token === "quality")) return roles.some((role) => role.includes("Quality"));
		if (tokens.some((token) => token === "food")) return roles.some((role) => role.includes("Food Safety"));
		if (tokens.some((token) => token === "maintenance")) return roles.some((role) => role.includes("Maintenance"));
		if (tokens.some((token) => token === "safety")) return roles.some((role) => role.includes("Safety"));
		return false;
	}

	function applyCards() {
		const roles = getRoles();
		document.querySelectorAll("#roleCards .card").forEach((card) => {
			card.classList.toggle("hidden", !matches(card, roles));
		});
	}

	function updateConnection() {
		const status = document.getElementById("connectionStatus");
		if (!status) return;
		const text = status.querySelector("span:last-child");
		status.classList.toggle("offline", !navigator.onLine);
		if (text) text.textContent = navigator.onLine ? "Connected" : "Offline - queued entry available";
	}

	window.addEventListener("online", updateConnection);
	window.addEventListener("offline", updateConnection);
	applyCards();
	updateConnection();

	if ("serviceWorker" in navigator) {
		navigator.serviceWorker.register("/css-dashboard-sw.js", { scope: "/css-dashboard" }).catch(function () {});
	}
})();
