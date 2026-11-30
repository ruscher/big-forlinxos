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
    Component.onCompleted: list.forceActiveFocus()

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
        case "clock": settings.set("clock24h", !settings.clock24h); break
        case "welcome": settings.set("welcome", !settings.welcome); break
        case "session":
            if (settings.defaultSession === "gaming" && !home.desktopAvailable) {
                home.switchSession("desktop")   // only explains that it is not installed
                break
            }
            settings.set("defaultSession", settings.defaultSession === "gaming" ? "desktop" : "gaming")
            break
        }
    }

    readonly property var rows: [
        {id: "theme", icon: "settings", title: qsTr("Theme"), value: themeNames[settings.theme]},
        {id: "scale", icon: "search", title: qsTr("Interface size"), value: Math.round(settings.uiScale * 100) + "%"},
        {id: "anim", icon: "chart", title: qsTr("Animations"), value: settings.animations ? qsTr("On") : qsTr("Off")},
        {id: "sounds", icon: "media", title: qsTr("Interface sounds"), value: settings.sounds ? qsTr("On") : qsTr("Off")},
        {id: "clock", icon: "info", title: qsTr("Clock format"), value: settings.clock24h ? "24h" : "12h"},
        {id: "welcome", icon: "pad", title: qsTr("Welcome screen"), value: settings.welcome ? qsTr("On") : qsTr("Off")},
        {id: "session", icon: "desktop", title: qsTr("Start in"), value: settings.defaultSession === "gaming" ? qsTr("Game mode") : qsTr("Desktop")},
        {id: "password", icon: "lock", title: qsTr("Administrator password"), value: qsTr("Change")},
        {id: "storage", icon: "folder", title: qsTr("Storage and games"), value: storage.devices.length + ""},
        {id: "rescan", icon: "refresh", title: qsTr("Rescan game library"), value: home.gameCount + ""},
        {id: "bios", icon: "lock", title: qsTr("BIOS files"), value: biosSummary()},
        {id: "about", icon: "info", title: qsTr("About Big ForlinxOS"), value: home.version}
    ]
    function biosSummary() {
        let ok = 0
        for (const b of home.bios) if (b.state === "ok") ok++
        return ok + " / " + home.bios.length
    }

    ListView {
        id: list
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        width: Math.min(parent.width - 2 * Theme.margin, Theme.px(1100))
        spacing: Theme.px(12)
        clip: true
        model: page.rows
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
                       : modelData.id === "storage" ? qsTr("Devices, trash, organisation history, hidden games") : "")
            onActivated: {
                if (modelData.id === "rescan") home.rescan()
                else if (modelData.id === "about" || modelData.id === "bios") win.open("SystemPage")
                else if (modelData.id === "password") win.open("PasswordPage")
                else if (modelData.id === "storage") win.open("StoragePage")
                else page.step(modelData.id, 1)
            }
            onStepLeft: page.step(modelData.id, -1)
            onStepRight: page.step(modelData.id, 1)
        }
    }
}
