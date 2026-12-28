(function () {
	const form = document.getElementById("cssLoginForm");
	const message = document.getElementById("loginMessage");
	const submit = document.getElementById("submitLogin");
	const loginType = document.body.classList.contains("css-admin-login") ? "admin" : "user";
	let authMode = "login";

	const modeCopy = {
		login: {
			kicker: "Operator and specialist access",
			title: "Welcome back",
			intro: "Already have an account? Continue to CSS Operations.",
			button: "Log In",
			footer: "New to CSS Production Suite?",
			action: "Create an account",
			panelTitle: "Your CSS<br>operations workspace",
			panelSubtitle: "Designed for the people who make production happen.",
		},
		signup: {
			kicker: "Create your CSS account",
			title: "Get Started",
			intro: "Create an account, then an administrator will assign your role and unit.",
			button: "Sign Up",
			footer: "Already have an account?",
			action: "Log in",
			panelTitle: "Have your own<br>CSS workspace",
			panelSubtitle: "Built for every team across the CSS production network.",
		},
	};

	async function setMessage(text) {
		if (message) message.textContent = text || "";
	}

	function setAuthMode(mode) {
		authMode = mode;
		const copy = modeCopy[mode];
		document.querySelectorAll(".auth-tab").forEach((tab) => {
			tab.classList.toggle("active", tab.dataset.authMode === mode);
		});
		document.querySelectorAll(".signup-field").forEach((field) => {
			field.hidden = mode !== "signup";
		});
		const passwordField = document.querySelector(".password-field");
		if (passwordField) passwordField.hidden = mode === "signup";

		document.getElementById("auth-kicker").textContent = copy.kicker;
		document.getElementById("auth-title").textContent = copy.title;
		document.getElementById("auth-intro").textContent = copy.intro;
		document.getElementById("submitLogin").textContent = copy.button;
		document.getElementById("auth-footer-text").textContent = copy.footer;
		document.getElementById("auth-footer-action").textContent = copy.action;
		document.getElementById("panel-title").innerHTML = copy.panelTitle;
		document.getElementById("panel-subtitle").textContent = copy.panelSubtitle;
		document.getElementById("password").required = mode === "login";
		document.getElementById("fullName").required = mode === "signup";
		setMessage("");
	}

	document.querySelectorAll(".auth-tab").forEach((tab) => {
		tab.addEventListener("click", () => setAuthMode(tab.dataset.authMode));
	});
	const footerAction = document.getElementById("auth-footer-action");
	if (footerAction) {
		footerAction.addEventListener("click", () => setAuthMode(authMode === "login" ? "signup" : "login"));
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
	if (out) out.addEventListener("click", async function () { await post("logout", {}); window.location.reload(); });

	if (!form) return;
	form.addEventListener("submit", async function (event) {
		event.preventDefault();
		await setMessage("");
		submit.disabled = true;

		const body = new URLSearchParams(new FormData(form));
		try {
			if (authMode === "signup") {
				const fullName = document.getElementById("fullName").value.trim();
				const email = document.getElementById("user").value.trim();
				if (!fullName || !email) {
					await setMessage("Enter your name and email to continue.");
					submit.disabled = false;
					return;
				}
				const response = await fetch(
					"/api/method/frappe.core.doctype.user.user.sign_up",
					{
						method: "POST",
						headers: {"Content-Type": "application/x-www-form-urlencoded"},
						body: new URLSearchParams({
							email: email,
							full_name: fullName,
							redirect_to: "/css-user-login",
						}).toString(),
						credentials: "same-origin",
					}
				);
				const payload = await response.json();
				if (!response.ok || payload.exc) {
					await setMessage(payload.message || "Registration could not be completed.");
					submit.disabled = false;
					return;
				}
				const result = Array.isArray(payload.message) ? payload.message : [payload.message];
				await setMessage(String(result[1] || "Registration request submitted."));
				submit.disabled = false;
				return;
			}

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
