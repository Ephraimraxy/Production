/* Help button, guided tour and assistant panel for the CSS Production Suite.
 * Everything the assistant or the server sends is shown with textContent, never as HTML.
 * Admin versus user is decided by the server; the browser only displays what it is given. */
(function () {
	const API = "css_group_core.help_center.";
	const ASSISTANT = "css_group_core.assistant.";
	let tourData = null;
	let tourIndex = -1;
	let overlay = null;
	let card = null;
	let history = [];
	let panel = null;

	function el(tag, cls, text) {
		const node = document.createElement(tag);
		if (cls) node.className = cls;
		if (text !== undefined && text !== null) node.textContent = text;
		return node;
	}

	function icon(name) {
		return frappe.utils && frappe.utils.icon ? frappe.utils.icon(name, "sm") : "";
	}

	function helpOn() {
		return !!(frappe.boot && frappe.boot.css_help);
	}

	function go(route) {
		if (!route) return;
		if (route.startsWith("/app/")) {
			frappe.set_route(route.replace(/^\/app\//, "").split("/").map(decodeURIComponent));
		} else {
			window.location.href = route;
		}
	}

	/* ------------------------------------------------------------------ tour */
	function wait(ms) {
		return new Promise((resolve) => setTimeout(resolve, ms));
	}

	function norm(text) {
		/* menu labels are shown without the leading "CSS ", so compare without it */
		return (text || "").replace(/\s+/g, " ").trim().toLowerCase().replace(/^css /, "");
	}

	function findTarget(target) {
		if (!target) return null;
		if (target.selector) return document.querySelector(target.selector);
		const wanted = norm(target.text);
		const root = target.scope === "sidebar" ? document.querySelector(".body-sidebar") : document.querySelector(".layout-main, .page-container, body");
		if (!root) return null;
		const nodes = root.querySelectorAll("a, .sidebar-item-label, .link-content, .widget-title, span, div");
		for (const node of nodes) {
			if (node.children.length > 2) continue;
			if (norm(node.textContent) === wanted && node.offsetParent !== null) {
				return node.closest(".standard-sidebar-item, a, .link-item") || node;
			}
		}
		return null;
	}

	async function waitForTarget(target) {
		for (let i = 0; i < 20; i++) {
			const found = findTarget(target);
			if (found) return found;
			await wait(150);
		}
		return null;
	}

	function endTour(markSeen) {
		if (overlay) overlay.remove();
		if (card) card.remove();
		overlay = card = null;
		document.removeEventListener("keydown", onKey);
		window.removeEventListener("resize", reposition);
		tourIndex = -1;
		if (markSeen) frappe.xcall(API + "mark_tour_seen").catch(() => {});
	}

	function onKey(event) {
		if (event.key === "Escape") endTour(true);
		else if (event.key === "ArrowRight") nextStep();
		else if (event.key === "ArrowLeft") prevStep();
	}

	function ensureLayer() {
		if (!overlay) {
			overlay = el("div", "css-tour-spot");
			document.body.appendChild(overlay);
		}
		if (!card) {
			card = el("div", "css-tour-card");
			card.setAttribute("role", "dialog");
			card.setAttribute("aria-live", "polite");
			document.body.appendChild(card);
			document.addEventListener("keydown", onKey);
			window.addEventListener("resize", reposition);
		}
	}

	function dots(total, active) {
		const row = el("div", "css-tour-dots");
		for (let i = 0; i < total; i++) row.appendChild(el("span", i === active ? "on" : ""));
		return row;
	}

	function button(label, cls, handler) {
		const b = el("button", cls, label);
		b.type = "button";
		b.addEventListener("click", handler);
		return b;
	}

	function reposition() {
		if (!card || tourIndex < 0 || !tourData) return;
		const step = tourData.steps[tourIndex];
		const target = step && findTarget(step.target);
		placeFor(target);
	}

	function placeFor(target) {
		if (!overlay || !card) return;
		if (!target) {
			overlay.style.display = "none";
			card.style.top = "auto";
			card.style.bottom = "16px";
			return;
		}
		const r = target.getBoundingClientRect();
		overlay.style.display = "block";
		overlay.style.top = r.top - 6 + "px";
		overlay.style.left = r.left - 6 + "px";
		overlay.style.width = r.width + 12 + "px";
		overlay.style.height = r.height + 12 + "px";
		const roomBelow = window.innerHeight - r.bottom;
		if (roomBelow > card.offsetHeight + 24) {
			card.style.top = r.bottom + 16 + "px";
			card.style.bottom = "auto";
		} else {
			card.style.top = "auto";
			card.style.bottom = "16px";
		}
	}

	function renderCard(label, title, body, buttons, total, active) {
		card.textContent = "";
		const head = el("div", "css-tour-head");
		head.appendChild(el("span", "css-tour-kicker", label));
		const close = button("×", "css-tour-x", () => endTour(true));
		close.setAttribute("aria-label", __("Close tour"));
		head.appendChild(close);
		card.appendChild(head);
		card.appendChild(el("h3", "css-tour-title", title));
		card.appendChild(el("p", "css-tour-body", body));
		const actions = el("div", "css-tour-actions");
		buttons.forEach((b) => actions.appendChild(b));
		card.appendChild(actions);
		if (total) card.appendChild(dots(total, active));
	}

	async function showStep(index) {
		const steps = tourData.steps;
		tourIndex = index;
		const step = steps[index];
		ensureLayer();
		if (step.route && !window.location.pathname.startsWith(step.route)) {
			go(step.route);
			await wait(700);
		}
		const target = await waitForTarget(step.target);
		const last = index === steps.length - 1;
		const buttons = [];
		buttons.push(index > 0 ? button(__("Back"), "css-btn css-btn-ghost", prevStep) : button(__("Skip tour"), "css-btn css-btn-text", () => endTour(true)));
		buttons.push(button(last ? __("Finish") : __("Next"), "css-btn css-btn-primary", nextStep));
		renderCard(__("Step {0} of {1}", [index + 1, steps.length]), step.title, step.body, buttons, steps.length, index);
		if (target) target.scrollIntoView({ block: "center", behavior: "smooth" });
		await wait(250);
		placeFor(target);
	}

	function nextStep() {
		if (tourIndex < 0) return;
		if (tourIndex >= tourData.steps.length - 1) endTour(true);
		else showStep(tourIndex + 1);
	}

	function prevStep() {
		if (tourIndex > 0) showStep(tourIndex - 1);
	}

	async function startTour() {
		if (!helpOn()) return;
		closePanel();
		tourData = await frappe.xcall(API + "get_tour");
		ensureLayer();
		overlay.style.display = "none";
		card.style.top = "auto";
		card.style.bottom = "16px";
		renderCard(__("Quick tour"), tourData.welcome.title, tourData.welcome.body, [
			button(__("Skip tour"), "css-btn css-btn-text", () => endTour(true)),
			button(__("Start"), "css-btn css-btn-primary", () => showStep(0)),
		], 0, 0);
	}

	/* ------------------------------------------------------------------ assistant panel */
	function closePanel() {
		if (panel) panel.hidden = true;
	}

	/* Calls the assistant without Frappe's own error pop-up, so a failure shows as a kind message in the chat instead. */
	function quiet(method, args) {
		return new Promise((resolve, reject) => {
			Promise.resolve(frappe.call({ method, args: args || {}, silent: true })).then((r) => resolve(r && r.message), (xhr) => reject(xhr || new Error("failed")));
		});
	}

	const USER_KEY = () => "css_help_chat_" + (frappe.session && frappe.session.user ? frappe.session.user : "x");
	const GUIDE_KEY = () => "css_help_guide_" + (frappe.boot.css_help ? frappe.boot.css_help.mode : "user");
	let saved = [];
	let lastQuestion = "";
	let hello = () => "";

	function remember(role, content) {
		saved.push({ role, content: String(content || "").slice(0, 1500) });
		saved = saved.slice(-30);
		try { localStorage.setItem(USER_KEY(), JSON.stringify(saved)); } catch (e) { /* storage full: the chat still works */ }
	}

	function plainError(e) {
		if (!navigator.onLine) return __("You are offline. I will answer from the saved guide until you are back online.");
		let text = "";
		const raw = (e && (e._server_messages || (e.responseJSON && e.responseJSON._server_messages))) || "";
		try {
			const msgs = JSON.parse(raw || "[]");
			if (msgs.length) text = JSON.parse(msgs[0]).message || "";
		} catch (err) { /* not a server message */ }
		if (!text && e && e.responseText) {
			try { text = JSON.parse(JSON.parse(e.responseText)._server_messages || "[]").map((m) => JSON.parse(m).message)[0] || ""; } catch (err) { /* plain failure */ }
		}
		text = String(text || (e && e.message) || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
		if (text && text.length < 300 && !/traceback|exception|error:/i.test(text)) return text;
		return __("I could not answer that just now. That is not your fault. Please try again, or press Read the guide.");
	}

	function addMessage(list, role, text, options) {
		options = options || {};
		const bubble = el("div", "css-chat-msg css-chat-" + role, text);
		if (role === "bot" && !options.transient && text && text.length > 40 && navigator.clipboard) {
			const copy = button(__("Copy"), "css-chat-copy", () => {
				navigator.clipboard.writeText(bubble.firstChild.textContent).then(() => { copy.textContent = __("Copied"); setTimeout(() => (copy.textContent = __("Copy")), 1500); }, () => {});
			});
			bubble.appendChild(copy);
		}
		list.appendChild(bubble);
		list.scrollTop = list.scrollHeight;
		return bubble;
	}

	function typingBubble(list) {
		const bubble = el("div", "css-chat-msg css-chat-bot css-chat-typing");
		bubble.setAttribute("aria-label", __("Thinking"));
		for (let i = 0; i < 3; i++) bubble.appendChild(el("span", "css-dot"));
		list.appendChild(bubble);
		list.scrollTop = list.scrollHeight;
		return bubble;
	}

	function offlineAnswer(text) {
		let guide = null;
		try { guide = JSON.parse(localStorage.getItem(GUIDE_KEY())); } catch (e) { guide = null; }
		if (!guide || !guide.topics) return { reply: __("You are offline and the guide has not been saved on this device yet. Please connect once and open Help, then it will work offline.") };
		const words = (text.toLowerCase().match(/[a-z0-9]{3,}/g) || []).map((w) => w.replace(/(ing|ed|es|s)$/, ""));
		let best = null, bestScore = 0;
		guide.topics.forEach((t) => {
			const hay = (t.title + " " + (t.keywords || []).join(" ") + " " + t.summary).toLowerCase();
			let score = 0;
			words.forEach((w) => { if (w.length > 2 && hay.indexOf(w) >= 0) score += hay.indexOf(w) < t.title.length ? 3 : 1; });
			if (score > bestScore) { best = t; bestScore = score; }
		});
		if (!best) return { reply: __("You are offline and I could not find that in the saved guide. Phone entries still work offline: open /css-entry. Everything else needs a connection.") };
		return { reply: __("You are offline, so this is from the guide saved on this device.") + "\n" + best.title + "\n" + best.summary + "\n" + best.steps.map((x, i) => (i + 1) + ". " + x).join("\n") };
	}

	function addButtons(list, buttons) {
		if (!buttons || !buttons.length) return;
		const row = el("div", "css-chat-buttons");
		buttons.forEach((b) => {
			if (b.tour) row.appendChild(button(b.label, "css-btn css-btn-ghost", () => startTour()));
			else if (b.route) row.appendChild(button(b.label, "css-btn css-btn-ghost", () => { closePanel(); go(b.route); }));
		});
		list.appendChild(row);
		list.scrollTop = list.scrollHeight;
	}

	function addPending(list, items) {
		(items || []).forEach((item) => {
			const box = el("div", "css-chat-pending");
			box.appendChild(el("strong", "", item.label));
			box.appendChild(el("p", "", item.summary));
			const row = el("div", "css-chat-buttons");
			const confirm = button(__("Confirm"), "css-btn css-btn-primary", async () => {
				confirm.disabled = cancel.disabled = true;
				try {
					const r = await quiet(ASSISTANT + "run_action", { action_id: item.action_id, params: JSON.stringify(item.params || {}) });
					box.remove();
					addMessage(list, "bot", r.message);
					history.push({ role: "assistant", content: r.message });
				} catch (e) {
					confirm.disabled = cancel.disabled = false;
					const bad = addMessage(list, "bot", plainError(e));
					bad.classList.add("css-chat-error");
				}
			});
			const cancel = button(__("Cancel"), "css-btn css-btn-text", () => box.remove());
			row.appendChild(confirm);
			row.appendChild(cancel);
			box.appendChild(row);
			list.appendChild(box);
		});
		list.scrollTop = list.scrollHeight;
	}

	function addRetry(list, text, input) {
		const row = el("div", "css-chat-buttons");
		row.appendChild(button(__("Try again"), "css-btn css-btn-ghost", () => { row.remove(); send(list, input, text, true); }));
		list.appendChild(row);
		list.scrollTop = list.scrollHeight;
	}

	function addSuggestions(list, input, items) {
		if (!items || !items.length) return;
		const row = el("div", "css-chat-chips");
		items.forEach((x) => row.appendChild(button(x, "css-chip", () => { row.remove(); send(list, input, x); })));
		list.appendChild(row);
		list.scrollTop = list.scrollHeight;
	}

	async function send(list, input, text, isRetry) {
		text = (text || "").trim();
		if (!text) return;
		lastQuestion = text;
		if (!isRetry) { addMessage(list, "me", text); remember("me", text); }
		input.value = "";
		const thinking = typingBubble(list);
		const done = (reply, extra) => {
			thinking.className = "css-chat-msg css-chat-bot";
			thinking.removeAttribute("aria-label");
			thinking.textContent = reply;
			if (extra && extra.error) thinking.className += " css-chat-error";
			list.scrollTop = list.scrollHeight;
		};
		if (!navigator.onLine) {
			const r = offlineAnswer(text);
			done(r.reply);
			remember("bot", r.reply);
			return;
		}
		try {
			const r = await quiet(ASSISTANT + "ask", {
				message: text,
				history: JSON.stringify(history),
				route: window.location.pathname,
			});
			done(r.reply);
			remember("bot", r.reply);
			history.push({ role: "user", content: text }, { role: "assistant", content: r.reply });
			history = history.slice(-8);
			addButtons(list, r.buttons);
			addPending(list, r.pending);
			addSuggestions(list, input, r.suggest);
		} catch (e) {
			if (!navigator.onLine || (e && e.status === 0)) {
				const r = offlineAnswer(text);
				done(r.reply);
				remember("bot", r.reply);
				return;
			}
			done(plainError(e), { error: true });
			addRetry(list, text, input);
		}
	}

	async function buildActAs() {
		const box = el("details", "css-actas");
		box.appendChild(el("summary", "", __("Administrator: act as a user")));
		const note = el("p", "css-actas-note", __("See the system exactly as that person does and fix things for them. Your reason is recorded and the person is told."));
		box.appendChild(note);
		const select = el("select", "form-control");
		select.setAttribute("aria-label", __("Enrolled users"));
		select.appendChild(new Option(__("Choose a person"), ""));
		box.appendChild(select);
		const reason = el("input", "form-control");
		reason.type = "text";
		reason.placeholder = __("Reason, for example: helping with a downtime entry");
		reason.maxLength = 200;
		box.appendChild(reason);
		const go_ = button(__("Act as this person"), "css-btn css-btn-primary", async () => {
			if (!select.value || reason.value.trim().length < 3) {
				frappe.show_alert({ message: __("Choose a person and give a reason."), indicator: "orange" });
				return;
			}
			go_.disabled = true;
			try {
				await frappe.xcall("frappe.core.doctype.user.user.impersonate", { user: select.value, reason: reason.value.trim() });
				window.location.href = "/app";
			} catch (e) {
				go_.disabled = false;
			}
		});
		box.appendChild(go_);
		try {
			const users = await frappe.xcall(API + "list_enrolled_users");
			users.forEach((u) => select.appendChild(new Option(`${u.full_name || u.name} (${u.name})`, u.name)));
			if (!users.length) note.textContent = __("No other enabled users yet. Add people under User.");
		} catch (e) {
			note.textContent = __("Your account cannot act as other users.");
			select.disabled = reason.disabled = go_.disabled = true;
		}
		return box;
	}

	async function buildPanel() {
		panel = el("div", "css-help-panel");
		panel.setAttribute("role", "dialog");
		panel.setAttribute("aria-label", __("Help"));
		const head = el("div", "css-help-head");
		head.appendChild(el("strong", "", __("Help")));
		const clear = button(__("Clear chat"), "css-btn css-btn-text css-chat-clear", () => {
			saved = []; history = [];
			try { localStorage.removeItem(USER_KEY()); } catch (e) { /* nothing to clear */ }
			list.innerHTML = "";
			addMessage(list, "bot", hello(), { transient: true });
		});
		head.appendChild(clear);
		head.appendChild(button("×", "css-tour-x", closePanel));
		const status = el("div", "css-help-offline", __("Offline. Answers come from the guide saved on this device."));
		status.hidden = navigator.onLine;
		window.addEventListener("online", () => { status.hidden = true; });
		window.addEventListener("offline", () => { status.hidden = false; });
		panel.appendChild(head);
		panel.appendChild(status);
		panel.addEventListener("keydown", (e) => { if (e.key === "Escape") closePanel(); });

		const quick = el("div", "css-help-quick");
		quick.appendChild(button(__("Take the tour"), "css-btn css-btn-ghost", startTour));
		quick.appendChild(button(__("Read the guide"), "css-btn css-btn-ghost", () => { closePanel(); go("/app/css-guide"); }));
		panel.appendChild(quick);

		if (frappe.boot.css_help.mode === "admin") panel.appendChild(await buildActAs());

		const list = el("div", "css-chat-list");
		list.setAttribute("aria-live", "polite");
		panel.appendChild(list);
		const chips = el("div", "css-chat-chips");
		panel.appendChild(chips);

		const form = el("form", "css-chat-form");
		const input = el("input", "form-control");
		input.type = "text";
		input.maxLength = 1000;
		input.placeholder = __("Ask in your own words");
		input.setAttribute("autocomplete", "off");
		input.setAttribute("autocapitalize", "sentences");
		input.setAttribute("enterkeyhint", "send");
		input.setAttribute("aria-label", __("Your question"));
		const sendBtn = button(__("Ask"), "css-btn css-btn-primary", () => {});
		sendBtn.type = "submit";
		form.appendChild(input);
		const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
		if (Recognition) {
			const mic = button("\u{1F3A4}", "css-btn css-btn-ghost css-chat-mic", () => {
				try {
					const rec = new Recognition();
					rec.lang = "en-NG";
					rec.interimResults = false;
					mic.classList.add("css-listening");
					rec.onresult = (ev) => { input.value = ev.results[0][0].transcript; };
					rec.onend = () => { mic.classList.remove("css-listening"); if (input.value.trim()) send(list, input, input.value); };
					rec.onerror = () => mic.classList.remove("css-listening");
					rec.start();
				} catch (e) { mic.classList.remove("css-listening"); }
			});
			mic.type = "button";
			mic.setAttribute("aria-label", __("Speak your question"));
			form.appendChild(mic);
		}
		form.appendChild(sendBtn);
		form.addEventListener("submit", (e) => { e.preventDefault(); send(list, input, input.value); });
		panel.appendChild(form);
		document.body.appendChild(panel);

		let data = null;
		try {
			data = await quiet(API + "get_tour");
			try { localStorage.setItem("css_help_tour_" + data.mode, JSON.stringify({ suggestions: data.suggestions })); } catch (e) { /* storage full */ }
		} catch (e) {
			try { data = Object.assign({ mode: frappe.boot.css_help.mode }, JSON.parse(localStorage.getItem("css_help_tour_" + frappe.boot.css_help.mode))); } catch (err) { data = null; }
			data = data || { mode: frappe.boot.css_help.mode, suggestions: [] };
		}
		hello = () => data.mode === "admin"
			? __("Hello. I know you are an administrator, so I can also help you set things up and run jobs for you, after you confirm. Type in your own words: spelling does not matter.")
			: __("Hello. Ask me how to do anything in the system and I will show you. Spelling does not matter.");
		try { saved = JSON.parse(localStorage.getItem(USER_KEY())) || []; } catch (e) { saved = []; }
		if (saved.length) {
			saved.forEach((m) => addMessage(list, m.role, m.content, { transient: true }));
			history = saved.slice(-8).map((m) => ({ role: m.role === "me" ? "user" : "assistant", content: m.content }));
		} else {
			addMessage(list, "bot", hello(), { transient: true });
		}
		(data.suggestions || []).forEach((x) => chips.appendChild(button(x, "css-chip", () => send(list, input, x))));
		quiet(API + "get_guide").then((g) => {
			try { localStorage.setItem(GUIDE_KEY(), JSON.stringify({ topics: g.topics.map((t) => ({ title: t.title, summary: t.summary, steps: t.steps, keywords: t.keywords || [] })) })); } catch (e) { /* storage full */ }
		}).catch(() => {});
	}

	async function openPanel() {
		if (!helpOn()) return;
		if (!panel) await buildPanel();
		panel.hidden = false;
		const input = panel.querySelector("input");
		if (input) input.focus();
	}

	/* ------------------------------------------------------------------ boot */
	function addFab() {
		if (document.querySelector(".css-help-fab")) return;
		const fab = button(__("Help"), "css-help-fab", () => {
			if (panel && !panel.hidden) closePanel();
			else openPanel();
		});
		fab.setAttribute("aria-label", __("Help"));
		document.body.appendChild(fab);
	}

	function boot() {
		if (!helpOn()) return;
		addFab();
		if (frappe.boot.css_help.tour_due) {
			setTimeout(() => {
				if (tourIndex < 0 && !document.querySelector(".css-tour-card")) startTour();
			}, 1800);
		}
	}

	window.css_help = { startTour, openPanel, go };
	$(document).on("startup", boot);
	if (window.frappe && frappe.boot && document.readyState !== "loading") setTimeout(boot, 1200);
})();
