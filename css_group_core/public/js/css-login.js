(function () {
	const form = document.getElementById("cssLoginForm");
	const message = document.getElementById("loginMessage");
	const submit = document.getElementById("submitLogin");
	const loginType = document.body.classList.contains("css-admin-login") ? "admin" : "user";

	async function setMessage(text) {
		if (message) message.textContent = text || "";
	}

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
			window.location.href = resolvedPayload.message;
		} catch (error) {
			await setMessage("Could not connect. Check the network and try again.");
			submit.disabled = false;
		}
	});
})();
