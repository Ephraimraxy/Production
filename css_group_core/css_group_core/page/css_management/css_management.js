frappe.pages["css-management"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Management Dashboard"), single_column: true });
	const root = $('<div class="css-mgmt"></div>').appendTo(page.main)[0];

	function el(tag, cls, text) {
		const node = document.createElement(tag);
		if (cls) node.className = cls;
		if (text !== undefined && text !== null) node.textContent = text;
		return node;
	}

	const company = page.add_field({ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
		default: frappe.defaults.get_user_default("Company"), change: () => load() });
	const unit = page.add_field({ fieldname: "unit", label: __("Unit"), fieldtype: "Link", options: "CSS Organizational Unit", change: () => load() });
	const from = page.add_field({ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -29), change: () => load() });
	const to = page.add_field({ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), change: () => load() });
	page.add_inner_button(__("Refresh"), () => load());

	function fmt(value, suffix) {
		if (value === null || value === undefined) return "—";
		return (Math.round(value * 100) / 100).toLocaleString() + (suffix ? " " + suffix : "");
	}

	function tile(data, t) {
		const key = t.key, label = t.label, suffix = t.unit;
		const box = el("div", "css-mgmt-tile" + (t.status ? " " + t.status : ""));
		box.title = t.description + (t.target !== null && t.target !== undefined ? " " + __("Target: {0}", [fmt(t.target, suffix)]) : "");
		box.appendChild(el("div", "css-mgmt-tile-label", label));
		box.appendChild(el("div", "css-mgmt-tile-value", fmt(data.headline[key], suffix)));
		if (t.route) {
			box.classList.add("clickable");
			box.setAttribute("role", "link");
			box.tabIndex = 0;
			box.appendChild(el("div", "css-mgmt-tile-open", __("Open the records")));
			const open = () => { window.location.href = t.route; };
			box.addEventListener("click", open);
			box.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
		}
		const change = data.changes[key];
		if (change && change.direction !== "none") {
			const arrow = change.direction === "up" ? "▲" : change.direction === "down" ? "▼" : "■";
			const tone = change.good === true ? "good" : change.good === false ? "bad" : "flat";
			const text = change.direction === "flat" ? __("no change") : arrow + " " + fmt(Math.abs(change.delta), suffix) + " " + __("vs previous period");
			box.appendChild(el("div", "css-mgmt-tile-change " + tone, text));
		}
		return box;
	}

	function table(headers, rows) {
		const t = el("table", "table table-bordered css-mgmt-table");
		const head = el("tr");
		headers.forEach((h) => head.appendChild(el("th", "", h)));
		t.appendChild(head);
		rows.forEach((cells) => {
			const tr = el("tr");
			cells.forEach((c) => {
				const td = el("td");
				if (c instanceof Node) td.appendChild(c); else td.textContent = c;
				tr.appendChild(td);
			});
			t.appendChild(tr);
		});
		return t;
	}

	function recordLink(doctype, name) {
		const a = el("a", "", name);
		a.href = "/app/" + frappe.router.slug(doctype) + "/" + encodeURIComponent(name);
		return a;
	}

	function drawCharts(data) {
		const points = data.trend.points;
		const labels = points.map((p) => p.date.slice(5));
		const box1 = el("div", "css-mgmt-chart");
		const box2 = el("div", "css-mgmt-chart");
		const box3 = el("div", "css-mgmt-chart");
		root.appendChild(el("h5", "css-mgmt-h", __("Trend") + " (" + (data.trend.granularity === "week" ? __("per week") : __("per day")) + ")"));
		const wrap = el("div", "css-mgmt-charts");
		wrap.appendChild(box1);
		wrap.appendChild(box2);
		wrap.appendChild(box3);
		root.appendChild(wrap);
		if (!points.some((p) => p.runs)) {
			box1.appendChild(el("p", "text-muted", __("No runs in this period yet.")));
			return;
		}
		new frappe.Chart(box1, { title: __("Average OEE (%)"), type: "line", height: 220, colors: ["#14357a"],
			data: { labels, datasets: [{ name: __("OEE"), values: points.map((p) => p.average_oee === null ? 0 : p.average_oee) }] } });
		new frappe.Chart(box2, { title: __("Good output"), type: "bar", height: 220, colors: ["#14357a"],
			data: { labels, datasets: [{ name: __("Good output"), values: points.map((p) => p.good_output) }] } });
		new frappe.Chart(box3, { title: __("Downtime (hours)"), type: "bar", height: 220, colors: ["#f97316"],
			data: { labels, datasets: [{ name: __("Downtime (h)"), values: points.map((p) => p.downtime_hours) }] } });
	}

	function render(data) {
		root.textContent = "";
		const tiles = el("div", "css-mgmt-tiles");
		data.tiles.forEach((t) => tiles.appendChild(tile(data, t)));
		root.appendChild(tiles);
		if (data.report_statuses) {
			const chips = el("div", "css-mgmt-statuses");
			chips.appendChild(el("span", "css-mgmt-status-label", __("Report status:")));
			Object.keys(data.report_statuses).forEach((k) => {
				if (!data.report_statuses[k]) return;
				chips.appendChild(el("span", "css-mgmt-status css-mgmt-status-" + k.toLowerCase().replace(" ", "-"), k + " " + data.report_statuses[k]));
			});
			root.appendChild(chips);
		}
		root.appendChild(el("p", "text-muted css-mgmt-note",
			__("Compared with {0} to {1}. Only submitted runs are counted. Hover a number for its definition. A dash means it cannot be worked out yet, not zero.", [data.previous.from_date, data.previous.to_date])));

		drawCharts(data);

		root.appendChild(el("h5", "css-mgmt-h", __("Units side by side")));
		if (!data.units.length) root.appendChild(el("p", "text-muted", __("No units have records in this period.")));
		else root.appendChild(table([__("Unit"), __("Runs"), __("Average OEE %"), __("Good output"), __("Downtime (h)"), __("Flagged"), __("Unexplained loss %"), __("Over tolerance")],
			data.units.map((u) => [recordLink("CSS Organizational Unit", u.unit), u.runs, fmt(u.average_oee), fmt(u.good_output), fmt(u.downtime_hours), u.flagged_runs, fmt(u.unexplained_loss_percent), u.over_tolerance])));

		root.appendChild(el("h5", "css-mgmt-h", __("Needs attention") + " (" + data.exceptions.total + ")"));
		if (!data.exceptions.items.length) root.appendChild(el("p", "text-muted", __("Nothing needs attention in this period.")));
		else {
			root.appendChild(table([__("What"), __("Record"), __("Unit"), __("Date"), __("Detail")],
				data.exceptions.items.map((x) => [x.kind, recordLink(x.doctype, x.name), x.unit || "", x.date, x.detail])));
			if (data.exceptions.total > data.exceptions.items.length)
				root.appendChild(el("p", "text-muted", __("Showing the {0} most serious of {1}.", [data.exceptions.items.length, data.exceptions.total])));
		}
	}

	function load() {
		const co = company.get_value();
		if (!co) {
			root.textContent = "";
			root.appendChild(el("p", "text-muted", __("Choose a company above to see its numbers.")));
			return;
		}
		root.textContent = "";
		root.appendChild(el("p", "text-muted", __("Loading…")));
		frappe.call({ method: "css_group_core.management_dashboard.get_dashboard",
			args: { company: co, from_date: from.get_value(), to_date: to.get_value(), css_organizational_unit: unit.get_value() || null } })
			.then((r) => render(r.message));
	}
	if (company.get_value()) load();
	else frappe.db.get_list("Company", { fields: ["name"], limit: 1 }).then((rows) => {
		if (rows.length) company.set_value(rows[0].name);  // the change handler loads the numbers
		else load();
	});
};
