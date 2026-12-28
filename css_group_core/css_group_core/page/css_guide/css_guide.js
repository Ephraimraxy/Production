frappe.pages["css-guide"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Guide"), single_column: true });
	const body = $('<div class="css-guide"></div>').appendTo(page.main);

	function el(tag, cls, text) {
		const node = document.createElement(tag);
		if (cls) node.className = cls;
		if (text !== undefined) node.textContent = text;
		return node;
	}

	frappe.call({ method: "css_group_core.help_center.get_guide" }).then((r) => {
		const data = r.message;
		page.set_title(data.mode === "admin" ? __("Administrator guide") : __("User guide"));
		page.add_inner_button(__("Take the tour"), () => window.css_help && window.css_help.startTour());
		page.add_inner_button(__("Ask the assistant"), () => window.css_help && window.css_help.openPanel());
		const root = body[0];
		root.textContent = "";

		const intro = el("p", "css-guide-intro", __("Written in plain words. Use the search box, or open a topic."));
		root.appendChild(intro);
		const search = el("input", "form-control css-guide-search");
		search.type = "search";
		search.placeholder = __("Search the guide");
		root.appendChild(search);

		const list = el("div", "css-guide-list");
		root.appendChild(list);
		const cards = data.topics.map((topic) => {
			const card = el("details", "css-guide-topic");
			const summary = el("summary", "", topic.title);
			card.appendChild(summary);
			card.appendChild(el("p", "css-guide-summary", topic.summary));
			const steps = el("ol", "css-guide-steps");
			topic.steps.forEach((s) => steps.appendChild(el("li", "", s)));
			card.appendChild(steps);
			const open = el("button", "btn btn-primary btn-sm", __("Show me"));
			open.addEventListener("click", () => {
				if (window.css_help) window.css_help.go(topic.route);
			});
			card.appendChild(open);
			card.dataset.text = (topic.title + " " + topic.summary + " " + (topic.keywords || []).join(" ")).toLowerCase();
			list.appendChild(card);
			return card;
		});
		search.addEventListener("input", () => {
			const q = search.value.trim().toLowerCase();
			cards.forEach((c) => (c.hidden = !!q && !c.dataset.text.includes(q)));
		});

		root.appendChild(el("h3", "css-guide-h", __("Words you will see")));
		const dl = el("dl", "css-guide-glossary");
		data.glossary.forEach((g) => {
			dl.appendChild(el("dt", "", g.term));
			dl.appendChild(el("dd", "", g.meaning));
		});
		root.appendChild(dl);
	});
};
