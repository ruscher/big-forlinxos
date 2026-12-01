// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Settings")
    property var hints: [{btn: "A", text: qsTr("Change")}, {btn: "B", text: qsTr("Back")}]
    focus: true
    Component.onCompleted: { list.forceActiveFocus(); network.refresh() }

    readonly property var themes: ["dark", "light", "gamer", "retro", "contrast"]
    readonly property var themeNames: ({dark: qsTr("Dark"), light: qsTr("Light"), gamer: qsTr("Gamer"),
                                        retro: qsTr("Retro"), contrast: qsTr("High contrast")})
    readonly property var scales: [0.8, 0.9, 1.0, 1.1, 1.25, 1.4]

    function cycle(list, cur, step) {
        const i = list.indexOf(cur)
        return list[(Math.max(0, i) + step + list.length) % list.length]
    }
    function nearestScale() {
        let best = 2
        for (let i = 0; i < scales.length; i++)
            if (Math.abs(scales[i] - settings.uiScale) < Math.abs(scales[best] - settings.uiScale)) best = i
        return best
    }
    function step(id, dir) {
        switch (id) {
        case "theme": settings.set("theme", cycle(themes, settings.theme, dir)); break
        case "scale": settings.set("uiScale", scales[Math.max(0, Math.min(scales.length - 1, nearestScale() + dir))]); break
        case "anim": settings.set("animations", !settings.animations); break
        case "sounds": settings.set("sounds", !settings.sounds); break
        case "welcome": settings.set("welcome", !settings.welcome); break
        case "topViewers": settings.set("topViewers", !settings.topViewers); break
        case "topLatency": settings.set("topLatency", !settings.topLatency); break
        case "topFps": settings.set("topFps", !settings.topFps); break
        case "mangohud": if (home.mangohudAvailable) settings.set("mangohud", !settings.mangohud); break
        case "covers": settings.set("onlineCovers", !settings.onlineCovers); break
        case "session":
            if (settings.defaultSession === "gaming" && !home.desktopAvailable) {
                home.switchSession("desktop")   // only explains that it is not installed
                break
            }
            settings.set("defaultSession", settings.defaultSession === "gaming" ? "desktop" : "gaming")
            break
        }
    }

    function networkSummary() {
        for (const d of network.devices)
            if (d.state === "connected") return d.type === "wifi" ? d.connection : qsTr("Cable")
        return network.wifiAvailable ? qsTr("Not connected") : qsTr("Cable")
    }

    readonly property var rows: [
        {id: "network", icon: "wifi", title: qsTr("Network and Wi-Fi"), value: page.networkSummary()},
        {id: "theme", icon: "settings", title: qsTr("Theme"), value: themeNames[settings.theme]},
        {id: "scale", icon: "search", title: qsTr("Interface size"), value: Math.round(settings.uiScale * 100) + "%"},
        {id: "anim", icon: "chart", title: qsTr("Animations"), value: settings.animations ? qsTr("On") : qsTr("Off")},
        {id: "sounds", icon: "media", title: qsTr("Interface sounds"), value: settings.sounds ? qsTr("On") : qsTr("Off")},
        {id: "datetime", icon: "info", title: qsTr("Date and time"), value: datetime.timezone.split("/").pop().replace(/_/g, " ")},
        {id: "controllers", icon: "pad", title: qsTr("Controllers"), value: controllers.devices.length + ""},
        {id: "welcome", icon: "pad", title: qsTr("Welcome screen"), value: settings.welcome ? qsTr("On") : qsTr("Off")},
        {id: "topViewers", icon: "remote", title: qsTr("Top bar: devices watching"), value: settings.topViewers ? qsTr("On") : qsTr("Off")},
        {id: "topLatency", icon: "chart", title: qsTr("Top bar: stream latency"), value: settings.topLatency ? qsTr("On") : qsTr("Off")},
        {id: "topFps", icon: "play", title: qsTr("Top bar: stream FPS"), value: settings.topFps ? qsTr("On") : qsTr("Off")},
        {id: "mangohud", icon: "chart", title: qsTr("MangoHud in games (FPS, CPU, GPU)"),
         value: !home.mangohudAvailable ? qsTr("Not installed") : settings.mangohud ? qsTr("On") : qsTr("Off")},
        {id: "session", icon: "desktop", title: qsTr("Start in"), value: settings.defaultSession === "gaming" ? qsTr("Game mode") : qsTr("Desktop")},
        {id: "password", icon: "lock", title: qsTr("Administrator password"), value: qsTr("Change")},
        {id: "storage", icon: "folder", title: qsTr("Storage and games"), value: storage.devices.length + ""},
        {id: "covers", icon: "games", title: qsTr("Game covers from the internet"), value: settings.onlineCovers ? qsTr("On") : qsTr("Off")},
        {id: "rescan", icon: "refresh", title: qsTr("Rescan game library"), value: home.gameCount + ""},
        {id: "bios", icon: "lock", title: qsTr("BIOS files"), value: biosSummary()},
        {id: "about", icon: "info", title: qsTr("About Big ForlinxOS"), value: home.version}
    ]
    function biosSummary() {
        let ok = 0
        for (const b of home.bios) if (b.state === "ok") ok++
        return ok + " / " + home.bios.length
    }

    StableListView {
        id: list
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        width: Math.min(parent.width - 2 * Theme.margin, Theme.px(1100))
        spacing: Theme.px(12)
        clip: true
        rows: page.rows
        keyNavigationEnabled: true
        highlightMoveDuration: Theme.fast
        delegate: ListRow {
            width: Math.min(list.width, Theme.px(1100))
            focus: ListView.isCurrentItem
            icon: modelData.icon
            title: modelData.title
            value: modelData.value
            subtitle: modelData.id === "bios" ? qsTr("Place your own BIOS files in %1/bios").arg(home.gamesDir) :
                      (modelData.id === "about" ? qsTr("Small hardware. Big possibilities.")
                       : modelData.id === "storage" ? qsTr("Devices, trash, organisation history, hidden games")
                       : modelData.id === "datetime" ? qsTr("Internet time, time zone, clock format")
                       : modelData.id === "controllers" ? qsTr("Test and map the buttons once for every emulator")
                       : modelData.id === "network" ? qsTr("Wi-Fi networks, cable, fixed IP, DNS")
                       : modelData.id === "covers" ? qsTr("Box art from libretro-thumbnails (sends the game names)") : "")
            onActivated: {
                if (modelData.id === "rescan") home.rescanAll()
                else if (modelData.id === "about" || modelData.id === "bios") win.open("SystemPage")
                else if (modelData.id === "password") win.open("PasswordPage")
                else if (modelData.id === "storage") win.open("StoragePage")
                else if (modelData.id === "datetime") win.open("DateTimePage")
                else if (modelData.id === "controllers") win.open("ControllersPage")
                else if (modelData.id === "network") win.open("NetworkPage")
                else page.step(modelData.id, 1)
            }
            onStepLeft: page.step(modelData.id, -1)
            onStepRight: page.step(modelData.id, 1)
        }
    }
}
