// SPDX-License-Identifier: GPL-3.0-or-later
// Store: the games of Pamac's "Home > Games" category (AppStream Game) that
// this board's repositories have. Sections are pills (LB/RB, or Up from the
// list); the list on the left, the selected game on the right. A downloads
// to the storage device the player chooses (USB drive, HDD, SSD, SD card) -
// never to the internal memory - and installs; installed games are in
// Games > Linux. X searches; Y shows only the installed ones.
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Store")
    readonly property bool textEntry: searching          // Main.qml: B erases while typing
    property var hints: searching
        ? [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase / back")}, {btn: "MENU", text: qsTr("OK")}]
        : row === "pills"
        ? [{btn: "LB/RB", text: qsTr("Section")}, {btn: "A", text: qsTr("Open")}, {btn: "X", text: qsTr("Search")}, {btn: "B", text: qsTr("Back")}]
        : [{btn: "A", text: focusedItem && focusedItem.installed ? qsTr("Options") : qsTr("Install")},
           {btn: "X", text: qsTr("Search")}, {btn: "LB/RB", text: qsTr("Section")}, {btn: "B", text: qsTr("Back")}]
    focus: true

    property int section: 0
    property string row: "list"
    property string query: ""
    property bool searching: false

    Component.onCompleted: {
        store.refresh()
        const mem = win.nav.store
        if (mem !== undefined) section = Math.min(mem, sections.length - 1)
        list.forceActiveFocus()
    }
    Component.onDestruction: win.nav.store = section

    readonly property var sectionNames: ({
        ActionGame: qsTr("Action"), AdventureGame: qsTr("Adventure"), ArcadeGame: qsTr("Arcade"),
        BoardGame: qsTr("Board"), BlocksGame: qsTr("Blocks"), CardGame: qsTr("Cards"), KidsGame: qsTr("Kids"),
        LogicGame: qsTr("Logic"), RolePlaying: qsTr("Role-playing"), Shooter: qsTr("Shooter"),
        Simulation: qsTr("Simulation"), SportsGame: qsTr("Sports"), StrategyGame: qsTr("Strategy")
    })
    // "All", the sub-categories that have games, "Installed"
    readonly property var sections: {
        const out = [{id: "all", name: qsTr("All")}]
        for (const s of store.sections)
            if (store.items.some(g => g.sections.indexOf(s) >= 0)) out.push({id: s, name: sectionNames[s] || s})
        out.push({id: "installed", name: qsTr("Installed")})
        return out
    }
    readonly property string sid: sections[Math.min(section, sections.length - 1)].id
    readonly property var shown: {
        const q = query.toLowerCase()
        return store.items.filter(g =>
            (sid === "all" || (sid === "installed" ? g.installed : g.sections.indexOf(sid) >= 0))
            && (!q || g.name.toLowerCase().indexOf(q) >= 0 || g.summary.toLowerCase().indexOf(q) >= 0 || g.pkg.indexOf(q) >= 0))
    }
    readonly property var focusedItem: list.currentIndex >= 0 && list.currentIndex < shown.length ? shown[list.currentIndex] : null

    function setSection(i) {
        if (i < 0 || i >= sections.length || i === section) return
        section = i
        sounds.move()
        list.currentIndex = 0
    }
    Keys.onPressed: (e) => {
        if (searching) return
        if (e.key === Qt.Key_PageUp) { setSection(section - 1); e.accepted = true }
        else if (e.key === Qt.Key_PageDown) { setSection(section + 1); e.accepted = true }
        else if (e.key === Qt.Key_F3) { openSearch(); e.accepted = true }
        else if (row === "pills") {
            if (e.key === Qt.Key_Left) setSection(section - 1)
            else if (e.key === Qt.Key_Right) setSection(section + 1)
            else if (e.key === Qt.Key_Down || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                row = "list"; list.forceActiveFocus()
            } else return
            e.accepted = true
        }
    }
    function handleBack() {
        if (searching) { closeSearch(); return true }
        if (query) { query = ""; return true }
        return false
    }

    // ---- search ------------------------------------------------------------------------
    function openSearch() { searching = true; searchForm.clear(); searchForm.forceActiveFocus() }
    function closeSearch() { searching = false; list.currentIndex = 0; list.forceActiveFocus() }

    // ---- install / options ------------------------------------------------------------------
    function sizeText(g) {
        const sz = store.sizes(g.pkg)
        if (!sz.length) return qsTr("Calculating size…")
        if (!sz[0] && !sz[1]) return ""
        return qsTr("Download %1 · installed %2").arg(store.humanSize(sz[0]) || "0").arg(store.humanSize(sz[1]))
    }
    function activate(g) {
        if (!g) return
        if (store.busy) { win.ask({title: qsTr("Wait a moment"), text: store.progress, actions: [{id: "ok", label: qsTr("OK")}]}); return }
        if (g.installed) {
            const desk = home.storeDesktop(g.pkg)
            const acts = []
            if (desk) acts.push({id: "play", label: qsTr("Play")})
            acts.push({id: "remove", label: qsTr("Uninstall"), danger: true})
            acts.push({id: "cancel", label: qsTr("Cancel")})
            win.ask({title: g.name, subtitle: g.summary, icon: "store", actions: acts}, (id) => {
                if (id === "play") home.launchGame(desk)
                else if (id === "remove")
                    win.ask({title: qsTr("Uninstall %1?").arg(g.name), icon: "store",
                             warning: qsTr("The game is removed from this console. Its saves in your home folder stay."),
                             actions: [{id: "yes", label: qsTr("Uninstall"), danger: true}, {id: "cancel", label: qsTr("Cancel")}],
                             choice: 1}, (a) => { if (a === "yes") store.uninstall(g.pkg) })
            })
            return
        }
        chooseDevice(g.name, (dev) => store.install(g.pkg, dev))
    }
    // where the download goes: a storage device, always (the internal memory never)
    function chooseDevice(title, then) {
        const devs = store.devices()
        if (devs.length === 0) {
            win.ask({title: qsTr("Connect a storage device"), icon: "folder",
                     text: qsTr("Downloads always go to a storage device: plug in a USB drive, HDD, SSD or SD card and try again. The internal memory is kept for the system."),
                     actions: [{id: "ok", label: qsTr("OK")}]})
            return
        }
        const acts = devs.map(d => ({id: d.path, label: d.name, detail: qsTr("%1 free").arg(d.freeText)}))
        acts.push({id: "", label: qsTr("Cancel")})
        win.ask({title: qsTr("Download %1 to which device?").arg(title), icon: "folder",
                 text: qsTr("The downloaded files are kept in BigForlinxOS/Loja on the device; the game is installed in the system."),
                 actions: acts}, (id) => { if (id) then(id) })
    }

    // ---- section pills ---------------------------------------------------------------------
    ListView {
        id: pills
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: Theme.margin; rightMargin: Theme.margin }
        height: Theme.px(64)
        orientation: ListView.Horizontal
        spacing: Theme.px(12)
        interactive: false
        model: page.sections
        currentIndex: Math.min(page.section, page.sections.length - 1)
        highlightMoveDuration: Theme.mCarousel
        highlightResizeDuration: Theme.mCarousel
        preferredHighlightBegin: width * 0.25
        preferredHighlightEnd: width * 0.75
        highlightRangeMode: ListView.ApplyRange
        highlight: Rectangle {
            radius: height / 2
            color: page.row === "pills" ? Theme.text : Qt.rgba(Theme.text.r, Theme.text.g, Theme.text.b, 0.14)
            Behavior on color { ColorAnimation { duration: Theme.mFocus } }
        }
        delegate: Item {
            width: pillText.implicitWidth + Theme.px(48)
            height: pills.height
            Text {
                id: pillText
                anchors.centerIn: parent
                text: modelData.name
                color: parent.ListView.isCurrentItem && page.row === "pills" ? Theme.bg : Theme.text
                font { family: Theme.font; pixelSize: Theme.fontBody; weight: parent.ListView.isCurrentItem ? Font.Bold : Font.Medium }
            }
            MouseArea { anchors.fill: parent; onClicked: page.setSection(index) }
        }
    }

    RowLayout {
        anchors { left: parent.left; right: parent.right; top: pills.bottom; bottom: parent.bottom
                  leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(24) }
        spacing: Theme.px(40)

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.px(12)

            // what is going on: searching, loading, installing, problems
            Text {
                Layout.fillWidth: true
                visible: text !== ""
                wrapMode: Text.WordWrap
                color: store.busy ? Theme.accent : Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontBody; weight: store.busy ? Font.Bold : Font.Normal }
                text: store.busy ? qsTr("%1: %2").arg(store.job).arg(store.progress)
                    : store.loading ? qsTr("Reading the games catalog…")
                    : page.query ? qsTr("Search: “%1” · %2 games (B clears)").arg(page.query).arg(page.shown.length)
                    : ""
            }
            ListView {
                id: list
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Theme.px(12)
                clip: true
                model: page.shown
                keyNavigationEnabled: true
                focus: true
                highlightMoveDuration: Theme.mFocus
                cacheBuffer: Theme.px(400)
                onActiveFocusChanged: if (activeFocus) page.row = "list"
                Keys.onUpPressed: (e) => {
                    if (currentIndex <= 0) { page.row = "pills"; page.forceActiveFocus(); sounds.move() }
                    else decrementCurrentIndex()
                }
                // the catalog missing: A on the empty list installs it
                Keys.onReturnPressed: page.focusedItem ? page.activate(page.focusedItem) : page.installCatalog()
                Keys.onEnterPressed: page.focusedItem ? page.activate(page.focusedItem) : page.installCatalog()
                delegate: FocusScope {
                    id: rowItem
                    required property var modelData
                    required property int index
                    width: list.width
                    height: Theme.px(104)
                    focus: ListView.isCurrentItem
                    onActiveFocusChanged: if (activeFocus) sounds.move()
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.radiusSmall
                        color: rowItem.activeFocus ? Theme.surface2 : Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
                        border.width: rowItem.activeFocus ? Theme.focusWidth : 1
                        border.color: rowItem.activeFocus ? Theme.accent : Theme.border
                    }
                    RowLayout {
                        anchors { fill: parent; leftMargin: Theme.px(24); rightMargin: Theme.px(28) }
                        spacing: Theme.px(20)
                        Item {
                            Layout.preferredWidth: Theme.px(64); Layout.preferredHeight: Theme.px(64)
                            Image {
                                id: gameIcon
                                anchors.fill: parent
                                source: rowItem.modelData.iconFile ? "file://" + rowItem.modelData.iconFile : ""
                                sourceSize: Qt.size(width, height)
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                            }
                            Icon { anchors.centerIn: parent; visible: gameIcon.status !== Image.Ready; name: "games"; size: Theme.px(44) }
                        }
                        Column {
                            Layout.fillWidth: true
                            spacing: Theme.px(4)
                            Text {
                                width: parent.width; elide: Text.ElideRight
                                text: rowItem.modelData.name
                                color: Theme.text
                                font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.DemiBold }
                            }
                            Text {
                                width: parent.width; elide: Text.ElideRight
                                text: rowItem.modelData.summary
                                color: Theme.textDim
                                font { family: Theme.font; pixelSize: Theme.fontSmall }
                            }
                        }
                        Text {
                            text: store.busy && store.job === rowItem.modelData.pkg ? qsTr("Working…")
                                : rowItem.modelData.installed ? qsTr("Installed") : ""
                            color: Theme.ok
                            font { family: Theme.font; pixelSize: Theme.fontBody; weight: Font.Bold }
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: { list.currentIndex = rowItem.index; list.forceActiveFocus(); page.activate(rowItem.modelData) }
                    }
                }
                // nothing to list: why, and the way out
                Column {
                    anchors.centerIn: parent
                    width: parent.width * 0.8
                    spacing: Theme.px(14)
                    visible: list.count === 0 && !store.loading
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                        color: Theme.text
                        font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
                        text: !store.available ? qsTr("The Store is not installed")
                            : store.error === "catalog" ? qsTr("The games catalog is missing")
                            : store.error === "repos" ? qsTr("Could not read the package repositories")
                            : page.sid === "installed" ? qsTr("No game installed from the Store yet")
                            : qsTr("No game found")
                    }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                        color: Theme.textDim
                        font { family: Theme.font; pixelSize: Theme.fontBody }
                        text: !store.available ? qsTr("Update the system: the Store comes with the package bigforlinx-home.")
                            : store.error === "catalog" ? qsTr("Press A to download it (about 25 MB) to a storage device and install it.")
                            : store.error === "repos" ? qsTr("Check the internet connection and the system's repositories.")
                            : ""
                    }
                }
            }
        }

        // ---- the selected game ---------------------------------------------------------------
        Rectangle {
            id: panel
            Layout.preferredWidth: Theme.px(720)
            Layout.fillHeight: true
            radius: Theme.radius
            color: Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
            border.color: Theme.border
            readonly property var g: page.focusedItem
            Flickable {
                anchors { fill: parent; margins: Theme.px(32) }
                contentHeight: info.implicitHeight
                clip: true
                interactive: true
                Column {
                    id: info
                    width: parent.width
                    spacing: Theme.px(16)
                    visible: panel.g !== null
                    Row {
                        spacing: Theme.px(20)
                        width: parent.width
                        Image {
                            id: bigIcon
                            width: Theme.px(96); height: width
                            source: panel.g && panel.g.iconFile ? "file://" + panel.g.iconFile : ""
                            sourceSize: Qt.size(width, height)
                            fillMode: Image.PreserveAspectFit
                            visible: status === Image.Ready
                        }
                        Column {
                            width: parent.width - (bigIcon.visible ? bigIcon.width + parent.spacing : 0)
                            spacing: Theme.px(6)
                            Text {
                                width: parent.width; wrapMode: Text.WordWrap
                                text: panel.g ? panel.g.name : ""
                                color: Theme.text
                                font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
                            }
                            Text {
                                width: parent.width; wrapMode: Text.WordWrap
                                text: panel.g ? panel.g.summary : ""
                                color: Theme.textDim
                                font { family: Theme.font; pixelSize: Theme.fontBody }
                            }
                        }
                    }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        color: panel.g && panel.g.installed ? Theme.ok : Theme.accent
                        font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.Bold }
                        text: !panel.g ? "" : (panel.g.installed ? qsTr("Installed · in Games › Linux") : page.sizeText(panel.g))
                    }
                    Image {      // the project's own screenshot (only when online)
                        width: parent.width
                        height: status === Image.Ready ? width * implicitHeight / Math.max(1, implicitWidth) : 0
                        visible: status === Image.Ready
                        source: panel.g && panel.g.screenshot && !store.busy ? panel.g.screenshot : ""
                        sourceSize.width: Math.round(width)
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                    }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: panel.g ? panel.g.description : ""
                        color: Theme.text
                        font { family: Theme.font; pixelSize: Theme.fontSmall }
                        lineHeight: 1.1
                    }
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        color: Theme.textDim
                        font { family: Theme.font; pixelSize: Theme.fontSmall }
                        text: !panel.g ? "" : [qsTr("Package: %1 %2").arg(panel.g.pkg).arg(panel.g.version),
                                               panel.g.license ? qsTr("License: %1").arg(panel.g.license) : "",
                                               panel.g.homepage].filter(x => x).join("\n")
                    }
                }
            }
        }
    }
    function installCatalog() {
        if (store.error !== "catalog" || !store.available) return
        chooseDevice(qsTr("the games catalog"), (dev) => store.install("archlinux-appstream-data", dev))
    }

    // ---- search box with the TV keyboard ----------------------------------------------------
    Rectangle {
        anchors.fill: parent
        visible: page.searching
        color: Qt.rgba(0, 0, 0, 0.7)
        MouseArea { anchors.fill: parent }
        EntryForm {
            id: searchForm
            anchors { top: parent.top; topMargin: Theme.px(20); horizontalCenter: parent.horizontalCenter }
            width: Theme.px(1300)
            fields: [{label: qsTr("Search the Store"), placeholder: qsTr("game name")}]
            okLabel: qsTr("Search")
            onSubmitted: (v) => { page.query = (v[0] || "").trim(); page.closeSearch() }
            onCancelled: page.closeSearch()
        }
    }
}
