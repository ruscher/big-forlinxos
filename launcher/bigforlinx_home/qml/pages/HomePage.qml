// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: ""
    property var hints: [{btn: "A", text: qsTr("Open")}, {btn: "MENU", text: qsTr("Control center")}]
    focus: true
    Component.onCompleted: tiles.itemAt(0).forceActiveFocus()
    // the wide card: the selected one (stays wide while the rows below have the focus)
    property int current: 0

    // Static model: rebuilding it would destroy the focused tile.
    readonly property var modes: [
        {id: "games", icon: "home-games", title: qsTr("Games"), tint: "#22d3ee", tint2: "#2563eb"},
        {id: "remote", icon: "home-remote", title: qsTr("Remote Play"), tint: "#a78bfa", tint2: "#7c3aed"},
        {id: "store", icon: "home-store", title: qsTr("Store"), tint: "#fb923c", tint2: "#c2410c"},
        {id: "browser", icon: "home-browser", title: qsTr("Browser"), tint: "#38bdf8", tint2: "#0369a1"},
        {id: "media", icon: "home-media", title: qsTr("Media"), tint: "#fb7185", tint2: "#be123c"},
        {id: "desktop", icon: "home-desktop", title: qsTr("Desktop"), tint: "#34d399", tint2: "#047857"},
        {id: "system", icon: "home-system", title: qsTr("System"), tint: "#fbbf24", tint2: "#c2410c"},
        {id: "settings", icon: "home-settings", title: qsTr("Settings"), tint: "#60a5fa", tint2: "#334155"}
    ]
    function subtitle(id) {
        switch (id) {
        case "games": return home.gameCount === 0 ? qsTr("Retro consoles and your library")
                           : (home.gameCount === 1 ? qsTr("1 game in your library") : qsTr("%1 games in your library").arg(home.gameCount))
        case "remote": return home.hosts.length === 0 ? qsTr("Play your PC games on this screen")
                           : (home.hosts.length === 1 ? qsTr("1 computer paired") : qsTr("%1 computers paired").arg(home.hosts.length))
        case "store": return qsTr("Games for Linux, downloaded to your USB drive or disk")
        case "browser": return qsTr("Firefox with the controller as mouse and keyboard")
        case "media": return qsTr("Videos and music with hardware decoding")
        case "desktop": return qsTr("Full Linux desktop · the controller is the mouse")
        case "system": return qsTr("Live hardware status")
        case "settings": return qsTr("Appearance, streaming, sessions")
        }
        return ""
    }

    function activate(id) {
        switch (id) {
        case "games": win.open("GamesPage"); break
        case "remote": win.open("RemotePage"); break
        case "store": win.open("StorePage"); break
        case "browser": openBrowser(); break
        case "media": win.open("MediaPage"); break
        case "desktop": home.switchSession("desktop"); break
        case "system": win.open("SystemPage"); break
        case "settings": win.open("SettingsPage"); break
        }
    }

    // Browser: where downloads go (a storage device, never the internal
    // memory) and how the controller works, before Firefox takes the screen
    function openBrowser() {
        if (!home.browserAvailable) { home.openBrowser(""); return }
        const devs = store.devices()
        const help = qsTr("Left stick: pointer · A: click · right stick: scroll · B: back · X: keyboard · SELECT: address bar · LB/RB: tabs. Hold START for 3 s to close the browser.")
        if (devs.length === 0) {
            win.ask({title: qsTr("Browser"), icon: "browser", text: help,
                     warning: qsTr("No storage device: downloads are blocked. Connect a USB drive, HDD, SSD or SD card to download files."),
                     actions: [{id: "open", label: qsTr("Open without downloads")}, {id: "", label: qsTr("Cancel")}]},
                    (id) => { if (id) home.openBrowser("") })
            return
        }
        const last = settings.get("browserDevice") || ""
        devs.sort((a, b) => (b.path === last) - (a.path === last))
        const acts = devs.map(d => ({id: d.path, label: qsTr("Downloads to %1").arg(d.name), detail: qsTr("%1 free").arg(d.freeText)}))
        acts.push({id: "", label: qsTr("Cancel")})
        win.ask({title: qsTr("Browser"), icon: "browser", text: help, actions: acts}, (id) => {
            if (!id) return
            settings.set("browserDevice", id)
            home.openBrowser(id)
        })
    }

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: content.implicitHeight + Theme.px(40)
        clip: true
        interactive: true
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: content
            x: Theme.margin
            width: page.width - 2 * Theme.margin
            spacing: Theme.px(40)

            Item { Layout.preferredHeight: Theme.px(10) }

            // ---- greeting ----
            Column {
                spacing: Theme.px(6)
                Text {
                    text: {
                        const h = new Date().getHours()
                        return (h >= 5 && h < 12) ? qsTr("Good morning") : ((h >= 12 && h < 18) ? qsTr("Good afternoon") : qsTr("Good evening"))
                    }
                    color: Theme.text
                    font { family: Theme.font; pixelSize: Theme.fontHuge; weight: Font.Black }
                }
                Text {
                    text: qsTr("What do you want to play today?")
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontLarge }
                }
            }

            // ---- modes: expanding cards (the selected one is wide) ----
            Row {
                id: modeRow
                spacing: Theme.gap
                Layout.preferredHeight: Theme.px(400)
                readonly property real ratio: 2.6
                readonly property int others: page.modes.length - 1
                readonly property real narrowW: Math.floor((content.width - others * Theme.gap) / (others + ratio))
                readonly property real wideW: content.width - others * Theme.gap - others * narrowW
                Repeater {
                    id: tiles
                    model: page.modes
                    Tile {
                        id: tileItem
                        icon: modelData.icon
                        title: modelData.title
                        subtitle: page.subtitle(modelData.id)
                        tint: modelData.tint
                        tint2: modelData.tint2
                        art: "../art/" + modelData.id + ".jpg"
                        expanded: index === page.current
                        wideWidth: modeRow.wideW
                        width: expanded ? modeRow.wideW : modeRow.narrowW
                        Behavior on width { NumberAnimation { duration: Theme.slow; easing.type: Easing.OutCubic } }
                        height: Theme.px(390)
                        KeyNavigation.left: index > 0 ? tiles.itemAt(index - 1) : null
                        KeyNavigation.right: index < tiles.count - 1 ? tiles.itemAt(index + 1) : null
                        KeyNavigation.down: recentRow.count > 0 ? recentRow : (hostRow.count > 0 ? hostRow : null)
                        onActivated: page.activate(modelData.id)
                        onActiveFocusChanged: if (activeFocus) { page.current = index; flick.contentY = 0 }
                        // entry: tiles rise into place one after the other
                        transform: Translate { id: rise }
                        Connections { target: win; function onHomeReveal() { enter.restart() } }
                        SequentialAnimation {
                            id: enter
                            PropertyAction { target: rise; property: "y"; value: Theme.animations ? Theme.px(60) : 0 }
                            PropertyAction { target: tileItem; property: "opacity"; value: Theme.animations ? 0 : 1 }
                            PauseAnimation { duration: Theme.animations ? index * 45 : 0 }
                            ParallelAnimation {
                                NumberAnimation { target: tileItem; property: "opacity"; to: 1; duration: Theme.mPage }
                                NumberAnimation { target: rise; property: "y"; to: 0; duration: Theme.mPage * 1.6; easing.type: Theme.easeEmph }
                            }
                        }
                    }
                }
            }

            // ---- continue playing ----
            SectionTitle {
                text: qsTr("Continue playing")
                visible: home.recent.length > 0
            }
            ListView {
                id: recentRow
                visible: count > 0
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.px(220)
                orientation: ListView.Horizontal
                spacing: Theme.gap
                clip: false
                model: home.recent
                keyNavigationEnabled: true
                highlightMoveDuration: Theme.normal
                preferredHighlightBegin: 0
                preferredHighlightEnd: width * 0.8
                highlightRangeMode: ListView.ApplyRange
                KeyNavigation.up: tiles.itemAt(page.current)
                KeyNavigation.down: hostRow.count > 0 ? hostRow : null
                onActiveFocusChanged: if (activeFocus) flick.contentY = Math.max(0, recentRow.y - Theme.px(80))
                delegate: GameCard {
                    game: modelData
                    focus: ListView.isCurrentItem
                    onActivated: home.launchGame(modelData.path)
                    onFavorite: home.toggleFavorite(modelData.path)
                }
            }

            // ---- empty library hint ----
            Rectangle {
                visible: home.gameCount === 0
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.px(150)
                radius: Theme.radius
                color: Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
                border.color: Theme.border
                RowLayout {
                    anchors { fill: parent; margins: Theme.px(32) }
                    spacing: Theme.px(28)
                    Icon { name: "folder"; size: Theme.px(64); color: Theme.accent }
                    Column {
                        Layout.fillWidth: true
                        spacing: Theme.px(6)
                        Text {
                            text: qsTr("Your library is empty")
                            color: Theme.text
                            font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
                        }
                        Text {
                            width: parent.width
                            wrapMode: Text.WordWrap
                            text: qsTr("Plug in a USB drive, memory card or disk with your games: you will be asked whether to add them. Or copy them to %1/<console>. Big ForlinxOS does not include games or BIOS files.").arg(home.gamesDir)
                            color: Theme.textDim
                            font { family: Theme.font; pixelSize: Theme.fontSmall }
                        }
                    }
                }
            }

            // ---- paired computers ----
            SectionTitle {
                text: qsTr("Your computers")
                visible: home.hosts.length > 0
            }
            ListView {
                id: hostRow
                visible: count > 0
                Layout.fillWidth: true
                Layout.preferredHeight: Theme.px(140)
                orientation: ListView.Horizontal
                spacing: Theme.gap
                model: home.hosts
                KeyNavigation.up: recentRow.count > 0 ? recentRow : tiles.itemAt(page.current)
                onActiveFocusChanged: if (activeFocus) flick.contentY = Math.max(0, hostRow.y - Theme.px(120))
                delegate: ListRow {
                    width: Theme.px(440)
                    height: Theme.px(120)
                    focus: ListView.isCurrentItem
                    icon: "remote"
                    title: modelData.name
                    subtitle: modelData.address + (modelData.paired ? "" : " · " + qsTr("not paired"))
                    onActivated: home.streamHost(modelData.address)
                }
            }
            Item { Layout.preferredHeight: Theme.px(20) }
        }
    }
}
