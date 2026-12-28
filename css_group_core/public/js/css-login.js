(function () {
	const form = document.getElementById("cssLoginForm");
	const message = document.getElementById("loginMessage");
	const submit = document.getElementById("submitLogin");
	const loginType = document.body.classList.contains("css-admin-login") ? "admin" : "user";

	async function setMessage(text) {
		if (message) message.textContent = text || "";
	}

	const go = document.getElementById("signinGo");
	const out = document.getElementById("signinOut");
	const picker = document.getElementById("signinAs");
	async function post(method, data) {
		return fetch("/api/method/" + method, {
			method: "POST",
			credentials: "same-origin",
			headers: {"X-Frappe-CSRF-Token": (picker && picker.dataset.csrf) || ""},
			body: new URLSearchParams(data),
		});
	}
	if (go && picker) {
		go.addEventListener("click", async function () {
			if (!picker.value) { window.location.href = "/app/css-administration"; return; }
			go.disabled = true;
			const r = await post("frappe.core.doctype.user.user.impersonate", {
				user: picker.value,
				reason: "Administrator signed in as this person from the administrator page",
			});
			if (r.ok) window.location.href = "/app";
			else { go.disabled = false; await setMessage("Your account is not allowed to act as other people."); }
		});
	}
	if (out) out.addEventListener("click", async function (e) { e.preventDefault(); await post("logout", {}); window.location.reload(); });

	if (!form) return;
	form.addEventListener("submit", async function (event) {
		event.preventDefault();
		await setMessage("");
		submit.disabled = true;

		const body = new URLSearchParams(new FormData(form));
		try {
			const response = await fetch("/api/method/login", {
				method: "POST",
				headers: {"Content-Type": "application/x-www-form-urlencoded"},
				body: body.toString(),
				credentials: "same-origin",
			});
			const payload = await response.json();
			if (!response.ok || payload.exc) {
				await setMessage(payload.message || "The username or password is incorrect.");
				submit.disabled = false;
				return;
			}

			const resolved = await fetch(
				"/api/method/css_group_core.branding.resolve_css_login?login_type=" +
				encodeURIComponent(loginType),
				{credentials: "same-origin"}
			);
			const resolvedPayload = await resolved.json();
			if (!resolved.ok) {
				const error = resolvedPayload.message || resolvedPayload.exc || "This account cannot use this login.";
				await setMessage(String(error).replace(/<[^>]+>/g, ""));
				submit.disabled = false;
				return;
			}
			if (loginType === "admin") window.location.reload(); /* the page then offers "sign in as" */
			else window.location.href = resolvedPayload.message;
		} catch (error) {
			await setMessage("Could not connect. Check the network and try again.");
			submit.disabled = false;
		}
	});
})();
