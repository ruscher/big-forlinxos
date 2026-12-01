// SPDX-License-Identifier: GPL-3.0-or-later
// Library: console pills on top, a dynamic backdrop, the selected game's
// details and a horizontal carousel of its games.
//
// One FocusScope handles every key (two rows: pills and carousel) instead of
// passing focus between nested views - focus can never get lost, and every
// binding below is a plain binding (never assigned), so the carousel always
// follows the selected console (docs/ux/21-BUGS-AND-FIXES.md).
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Games")
    property var hints: row === "games" && currentGames.length > 0
        ? [{btn: "A", text: qsTr("Play")}, {btn: "Y", text: qsTr("Favorite")}, {btn: "SELECT", text: qsTr("Options")},
           {btn: "X", text: qsTr("Search")}, {btn: "LB/RB", text: qsTr("Console")}, {btn: "B", text: qsTr("Back")}]
        : [{btn: "A", text: qsTr("Open")}, {btn: "X", text: qsTr("Search")},
           {btn: "LB/RB", text: qsTr("Console")}, {btn: "B", text: qsTr("Back")}]
    focus: true

    // platforms that have games first, then the rest (dimmed)
    readonly property var sortedPlatforms: {
        const p = home.platforms.map((x, i) => Object.assign({order: i}, x))
        p.sort((a, b) => ((b.count > 0) - (a.count > 0)) || (a.order - b.order))
        return p
    }
    property int platIndex: 0
    readonly property var current: sortedPlatforms.length ? sortedPlatforms[Math.min(platIndex, sortedPlatforms.length - 1)] : null
    // a binding, never assigned: home.gameCount changes on every library change
    readonly property var currentGames: { home.gameCount; return current ? home.games(current.id) : [] }
    readonly property var game: currentGames.length ? currentGames[Math.min(carousel.currentIndex, currentGames.length - 1)] || null : null
    property string row: "games"                 // "pills" | "games"
    property bool launching: false

    // the game to show when the page opens (the one just closed)
    property string focusPath: ""
    // selection memory across visits (win.nav lives as long as the launcher)
    Component.onCompleted: {
        const mem = win.nav.games || {}
        const i = sortedPlatforms.findIndex(p => p.id === mem.platform)
        platIndex = i >= 0 ? i : 0
        restoreGame()
        row = currentGames.length > 0 ? "games" : "pills"
        if (focusPath) showGame(focusPath)
    }
    // select this game (its console, then its card)
    function showGame(path) {
        for (let i = 0; i < sortedPlatforms.length; i++) {
            if (sortedPlatforms[i].count === 0) continue
            const k = home.games(sortedPlatforms[i].id).findIndex(g => g.path === path)
            if (k < 0) continue
            const mem = win.nav.games || {platform: "", index: {}}
            mem.platform = sortedPlatforms[i].id
            mem.index = mem.index || {}
            mem.index[mem.platform] = k
            win.nav.games = mem
            platIndex = i
            row = "games"
            restoreGame()
            Qt.callLater(restoreGame)         // after the carousel took the new console's games
            return
        }
    }
    function remember() {
        if (!current) return
        const mem = win.nav.games || {platform: "", index: {}}
        mem.platform = current.id
        mem.index = mem.index || {}
        mem.index[current.id] = carousel.currentIndex
        win.nav.games = mem
    }
    function restoreGame() {
        const mem = (win.nav.games || {}).index || {}
        const want = current ? (mem[current.id] || 0) : 0
        carousel.currentIndex = Math.max(0, Math.min(want, currentGames.length - 1))
        carousel.positionViewAtIndex(carousel.currentIndex, ListView.SnapPosition)
    }
    function setPlatform(i) {
        if (i < 0 || i >= sortedPlatforms.length || i === platIndex) return
        remember()
        platIndex = i
        sounds.move()
        Qt.callLater(restoreGame)
        if (row === "games" && currentGames.length === 0) row = "pills"
    }
    function launch() {
        if (!game || !current.ready) return
        remember()
        launching = true
        launchTimeout.restart()
        home.launchGame(game.path)
    }

    // SELECT on a game: favorite, delete (to the trash or for good)
    function options(toDelete) {
        const g = game
        if (!g) return
        remember()
        const acts = [{id: "favorite", label: g.favorite ? qsTr("Remove from favorites") : qsTr("Add to favorites")}]
        if (g.platform === "linux") {
            if (g.removable) acts.push({id: "uninstall", label: qsTr("Uninstall"), danger: true})
        } else {
            acts.push({id: "trash", label: qsTr("Move to the trash"), detail: qsTr("Can be restored in Settings › Storage")})
            acts.push({id: "delete", label: qsTr("Delete permanently"), danger: true})
        }
        acts.push({id: "cancel", label: qsTr("Cancel")})
        const start = toDelete ? Math.max(0, acts.findIndex(a => a.id === "trash" || a.id === "uninstall")) : 0
        win.ask({title: g.title, subtitle: g.platformName, icon: "games", actions: acts, choice: start}, (id) => {
            if (id === "favorite") home.toggleFavorite(g.path)
            else if (id === "trash") home.removeGame(g.path, false)
            else if (id === "delete" || id === "uninstall") confirmDelete(g, id)
        })
    }
    function confirmDelete(g, how) {
        win.ask({title: how === "uninstall" ? qsTr("Uninstall %1?").arg(g.title) : qsTr("Delete this game for good?"),
                 subtitle: g.title + "  ·  " + g.platformName, icon: "info",
                 warning: how === "uninstall" ? qsTr("The game is removed from this console. Its saves in your home folder stay.")
                                              : qsTr("The files are deleted and cannot be recovered. Moving to the trash keeps them until you empty it."),
                 actions: [{id: "yes", label: how === "uninstall" ? qsTr("Uninstall") : qsTr("Delete permanently"), danger: true},
                           {id: "cancel", label: qsTr("Cancel")}], choice: 1}, (id) => {
            if (id !== "yes") return
            if (how === "uninstall") store.uninstall(g.path)
            else home.removeGame(g.path, true)
        })
    }

    Keys.onPressed: (e) => {
        if (launching) { e.accepted = true; return }
        switch (e.key) {
        case Qt.Key_Left:
            if (row === "pills") setPlatform(platIndex - 1)
            else if (carousel.currentIndex > 0) { carousel.decrementCurrentIndex(); sounds.move() }
            break
        case Qt.Key_Right:
            if (row === "pills") setPlatform(platIndex + 1)
            else if (carousel.currentIndex < carousel.count - 1) { carousel.incrementCurrentIndex(); sounds.move() }
            break
        case Qt.Key_Up: if (row !== "pills") { row = "pills"; sounds.move() } break
        case Qt.Key_Down: if (row !== "games" && currentGames.length > 0) { row = "games"; sounds.move() } break
        case Qt.Key_PageUp: setPlatform(platIndex - 1); break
        case Qt.Key_PageDown: setPlatform(platIndex + 1); break
        case Qt.Key_Return: case Qt.Key_Enter:
            if (row === "pills") { if (currentGames.length > 0) { row = "games"; sounds.select() } }
            else launch()
            break
        case Qt.Key_F2: if (row === "games" && game) home.toggleFavorite(game.path); break
        case Qt.Key_F1: case Qt.Key_Delete: if (row === "games" && game) options(e.key === Qt.Key_Delete); break
        case Qt.Key_F3: remember(); win.open("SearchPage"); break
        default: return
        }
        e.accepted = true
    }
    Component.onDestruction: remember()

    // the launcher window hides while the game runs; when it is back (or the
    // launch failed: no game process ever started) the overlay goes away
    Connections {
        target: runner
        function onRunningChanged() { if (!runner.running) page.launching = false }
    }
    Timer { id: launchTimeout; interval: 6000; onTriggered: if (!runner.running) page.launching = false }

    // ---- backdrop: drawn by Main.qml behind everything, fed from here --------
    readonly property string backdropKey: (current ? current.id : "") + "/" + (game ? game.path : "")
    readonly property color backdropTint: current && current.color !== "#1f1f1f" ? current.color : Theme.accent2
    readonly property string backdropArt: game ? game.art : ""
    readonly property string backdropLabel: current ? current.name.split(" ")[0] : ""

    // ---- console pills ---------------------------------------------------------
    ListView {
        id: pills
        anchors { left: parent.left; right: parent.right; top: parent.top
                  leftMargin: Theme.margin; rightMargin: Theme.margin }
        height: Theme.px(64)
        orientation: ListView.Horizontal
        spacing: Theme.px(12)
        model: page.sortedPlatforms
        currentIndex: page.platIndex
        interactive: false
        highlightMoveDuration: Theme.mCarousel
        highlightResizeDuration: Theme.mCarousel
        preferredHighlightBegin: width * 0.25
        preferredHighlightEnd: width * 0.75
        highlightRangeMode: ListView.ApplyRange
        highlightFollowsCurrentItem: true
        // the pill that slides between consoles
        highlight: Rectangle {
            radius: height / 2
            color: page.row === "pills" ? Theme.text : Qt.rgba(Theme.text.r, Theme.text.g, Theme.text.b, 0.14)
            Behavior on color { ColorAnimation { duration: Theme.mFocus } }
        }
        delegate: Item {
            width: pillText.implicitWidth + Theme.px(48)
            height: pills.height
            readonly property bool isCurrent: ListView.isCurrentItem
            Text {
                id: pillText
                anchors.centerIn: parent
                text: modelData.name + (modelData.count > 0 ? "  " + modelData.count : "")
                color: parent.isCurrent && page.row === "pills" ? Theme.bg : Theme.text
                opacity: modelData.count > 0 || parent.isCurrent ? 1 : 0.45
                font { family: Theme.font; pixelSize: Theme.fontBody; weight: parent.isCurrent ? Font.Bold : Font.Medium }
                Behavior on color { ColorAnimation { duration: Theme.mFocus } }
            }
            MouseArea { anchors.fill: parent; onClicked: { page.setPlatform(index); page.row = "pills" } }
        }
    }

    // ---- details of the selected game (or the console's status) ---------------
    Item {
        id: details
        anchors { left: parent.left; right: parent.right; top: pills.bottom; bottom: carousel.top
                  leftMargin: Theme.margin; rightMargin: Theme.margin }

        // re-reveal on every change: restartable, so fast scrolling never queues
        property string revealKey: page.backdropKey
        onRevealKeyChanged: { reveal.stop(); reveal.start() }
        SequentialAnimation {
            id: reveal
            PropertyAction { target: info; property: "opacity"; value: Theme.animations ? 0 : 1 }
            PropertyAction { target: info; property: "anchors.bottomMargin"; value: Theme.animations ? Theme.px(14) : Theme.px(28) }
            ParallelAnimation {
                NumberAnimation { target: info; property: "opacity"; to: 1; duration: Theme.mDetail; easing.type: Easing.OutQuad }
                NumberAnimation { target: info; property: "anchors.bottomMargin"; to: Theme.px(28); duration: Theme.mDetail; easing.type: Theme.easeEmph }
            }
        }

        ColumnLayout {
            id: info
            anchors { left: parent.left; bottom: parent.bottom; bottomMargin: Theme.px(28) }
            width: Math.min(parent.width * 0.62, Theme.px(1100))
            spacing: Theme.px(10)

            Text {   // console · emulator
                Layout.fillWidth: true
                text: !page.current ? "" : (page.current.name + "  ·  " +
                      (page.current.id === "linux" ? qsTr("Native games")
                       : page.current.ready ? page.current.emulators[0] : qsTr("Emulator not installed")))
                color: Theme.accent
                font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Bold; letterSpacing: Theme.px(2); capitalization: Font.AllUppercase }
                elide: Text.ElideRight
            }
            Text {   // title
                Layout.fillWidth: true
                text: page.game ? page.game.title : (page.current ? page.current.name : "")
                color: Theme.text
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                font { family: Theme.font; pixelSize: Theme.px(76); weight: Font.Black }
                lineHeight: 0.95
            }
            Text {   // play statistics, or why this console has no games
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontBody }
                text: {
                    if (!page.current) return ""
                    if (page.game) return page.gameMeta(page.game)
                    if (page.current.id === "linux")
                        return qsTr("No Linux games installed yet") + "\n" + qsTr("Get games in the Store (home screen › Store): they show up here.")
                    if (!page.current.ready) return qsTr("Install one of: %1").arg(page.current.packages.join(", "))
                    return qsTr("No games for this console yet") + "\n" +
                        qsTr("Copy your own game files (%1) to %2/%3, then choose Rescan in Settings.")
                            .arg(page.current.id === "arcade" ? ".zip" : qsTr("supported formats"))
                            .arg(home.gamesDir).arg(page.current.folder)
                }
            }
            Row {    // the main action, as a real button
                visible: page.game !== null
                spacing: Theme.px(16)
                Layout.topMargin: Theme.px(8)
                Rectangle {
                    width: playRow.implicitWidth + Theme.px(56)
                    height: Theme.px(68)
                    radius: height / 2
                    color: page.current && page.current.ready ? Theme.text : Qt.rgba(Theme.text.r, Theme.text.g, Theme.text.b, 0.2)
                    Row {
                        id: playRow
                        anchors.centerIn: parent
                        spacing: Theme.px(12)
                        Icon { name: "play"; size: Theme.px(30); color: Theme.bg; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            text: qsTr("Play")
                            color: Theme.bg
                            anchors.verticalCenter: parent.verticalCenter
                            font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
                        }
                    }
                    MouseArea { anchors.fill: parent; onClicked: page.launch() }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: page.current && page.current.expectation === "experimental"
                    text: qsTr("Experimental on this hardware")
                    color: Theme.warn
                    font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Bold }
                }
            }
        }
    }

    function gameMeta(g) {
        const parts = []
        if (g.lastPlayed > 0) parts.push(qsTr("Last played %1").arg(new Date(g.lastPlayed * 1000).toLocaleDateString(Qt.locale(), Locale.ShortFormat)))
        else parts.push(qsTr("Never played"))
        if (g.playSeconds >= 60) {
            const h = Math.floor(g.playSeconds / 3600), m = Math.floor(g.playSeconds % 3600 / 60)
            parts.push(h > 0 ? qsTr("%1 h %2 min played").arg(h).arg(m) : qsTr("%1 min played").arg(m))
        }
        return parts.join("  ·  ")
    }

    // ---- carousel ------------------------------------------------------------------
    ListView {
        id: carousel
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; bottomMargin: Theme.px(24) }
        height: Theme.px(300)
        orientation: ListView.Horizontal
        spacing: -Theme.px(18)                 // unselected cards are scaled down: close the gaps
        model: page.currentGames
        interactive: false
        clip: false
        cacheBuffer: Theme.px(600)
        // the selected card stays near the left edge, aligned with the details
        highlightRangeMode: ListView.StrictlyEnforceRange
        preferredHighlightBegin: Theme.margin - Theme.px(4)
        preferredHighlightEnd: Theme.margin - Theme.px(4) + Theme.px(250)
        highlightMoveDuration: Theme.mCarousel
        highlightMoveVelocity: -1
        opacity: page.row === "games" ? 1 : 0.85
        Behavior on opacity { NumberAnimation { duration: Theme.mFocus } }
        delegate: CoverCard {
            game: modelData
            selected: ListView.isCurrentItem
            lit: page.row === "games"
            anchors.verticalCenter: parent ? parent.verticalCenter : undefined
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: (m) => {
                    page.row = "games"
                    if (m.button === Qt.RightButton) { carousel.currentIndex = index; page.options(false) }
                    else if (carousel.currentIndex === index) page.launch()
                    else carousel.currentIndex = index
                }
            }
        }
    }

    // ---- starting a game: real feedback until the emulator takes the screen ----
    Rectangle {
        id: launchOverlay
        anchors.fill: parent
        parent: win.contentItem
        z: 400
        color: Theme.bg
        visible: opacity > 0
        opacity: page.launching ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.mLaunch; easing.type: Easing.OutQuad } }
        Column {
            anchors.centerIn: parent
            spacing: Theme.px(24)
            CoverCard {
                anchors.horizontalCenter: parent.horizontalCenter
                game: page.game || ({})
                selected: true; lit: true
                scale: page.launching ? 1.15 : 0.9
                Behavior on scale { NumberAnimation { duration: Theme.mLaunch; easing.type: Theme.easeEmph } }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: page.game ? qsTr("Starting %1…").arg(page.game.title) : ""
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: page.current && page.current.ready && page.current.id !== "linux" ? page.current.emulators[0] : ""
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontSmall }
            }
        }
    }
}
