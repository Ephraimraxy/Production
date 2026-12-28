var CACHE = "css-dashboard-v1";
var SHELL = [
	"/css-dashboard",
	"/assets/css_group_core/css/dashboard.css",
	"/assets/css_group_core/js/dashboard.js",
	"/assets/css_group_core/images/css-group-logo.png"
];

self.addEventListener("install", function (event) {
	event.waitUntil(
		caches.open(CACHE)
			.then(function (cache) { return cache.addAll(SHELL); })
			.then(function () { return self.skipWaiting(); })
	);
});

self.addEventListener("activate", function (event) {
	event.waitUntil(
		caches.keys().then(function (keys) {
			return Promise.all(keys.filter(function (key) { return key !== CACHE; }).map(function (key) { return caches.delete(key); }));
		}).then(function () { return self.clients.claim(); })
	);
});

self.addEventListener("fetch", function (event) {
	if (event.request.method !== "GET") return;
	event.respondWith(
		fetch(event.request).catch(function () {
			return caches.match(event.request).then(function (cached) {
				return cached || caches.match("/css-dashboard");
			});
		})
	);
});
