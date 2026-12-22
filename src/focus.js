// SPDX-License-Identifier: GPL-3.0-only
// Plasma 6, loaded for this session by Lyra. No titles or file paths.
(function () {
    function send(event, w) {
        const data = [event, String(w && w.pid || 0),
            String(w && w.resourceClass || "").slice(0, 180),
            String(w && w.resourceName || "").slice(0, 180),
            String(w && w.desktopFileName || "").split("/").pop().slice(0, 180)];
        callDBus("io.github.lyra.MusicOSD", "/Lyra", "io.github.lyra.MusicOSD",
                 "Window", JSON.stringify(data));
    }
    workspace.windowActivated.connect(function (w) { send("active", w); });
    workspace.windowRemoved.connect(function (w) {
        if (w && w.normalWindow) send("removed", w);
    });
    send("active", workspace.activeWindow);
})();
