// SPDX-License-Identifier: GPL-3.0-or-later
// Storage and games: every connected device (space, games), its own trash,
// the organisations made on it (undo), and the games hidden from the library.
// Every action that changes files asks first, with the safe answer focused.
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: view === "trash" ? qsTr("Trash") + " · " + deviceName
                              : view === "history" ? qsTr("Organisation history") + " · " + deviceName
                              : view === "hidden" ? qsTr("Hidden games")
                              : qsTr("Storage and games")
    property var hints: [{btn: "A", text: qsTr("Open")}, {btn: "B", text: qsTr("Back")}]
    focus: true
    Component.onCompleted: list.forceActiveFocus()

    property string view: "main"      // main | trash | history | hidden
    property string device: ""
    property string deviceName: ""
    property var items: []            // the open view's items (trash groups, plans)
    property var askItem: null        // the confirmation shown: {text, actions: [{id, label, danger}], ...}
    property int askChoice: 0

    function openView(v, dev, name) {
        view = v; device = dev || ""; deviceName = name || ""
        reload()
        list.currentIndex = 0
        list.forceActiveFocus()
    }
    function reload() {
        items = view === "trash" ? storage.trash(device) : view === "history" ? storage.history(device) : []
    }
    // rows of the current view: {kind, title, subtitle, value, icon, data}
    readonly property var rows: {
        const out = []
        if (view === "main") {
            for (const d of storage.devices) {
                out.push({kind: "device", icon: "folder", title: d.name,
                          subtitle: qsTr("%1 · %2 free · %3 game(s)").arg(d.size).arg(d.free).arg(d.games),
                          value: d.writable ? "" : qsTr("read only"), data: d})
                out.push({kind: "trash", icon: "store", title: "    " + qsTr("Trash"),
                          subtitle: d.trashCount > 0 ? qsTr("Moving to the trash does not free space until it is emptied.") : "",
                          value: d.trashCount > 0 ? qsTr("%1 · %2").arg(d.trashCount).arg(d.trashSize) : qsTr("empty"), data: d})
                out.push({kind: "history", icon: "refresh", title: "    " + qsTr("Organisation history"),
                          subtitle: "", value: d.history + "", data: d})
            }
            if (storage.devices.length === 0)
                out.push({kind: "none", icon: "info", title: qsTr("No storage device connected"),
                          subtitle: qsTr("Connect a USB drive, an SD card or a disk with your games."), value: ""})
            out.push({kind: "hidden", icon: "lock", title: qsTr("Hidden games"), subtitle: "",
                      value: storage.hidden.length + ""})
        } else if (view === "trash") {
            if (items.length > 0)
                out.push({kind: "empty", icon: "power", title: qsTr("Empty the trash"),
                          subtitle: qsTr("Deletes every game in it for good."), value: ""})
            for (const t of items)
                out.push({kind: "trashItem", icon: "games", title: t.title + (t.platformName ? "  ·  " + t.platformName : ""),
                          subtitle: t.when + "  ·  " + qsTr("%1 file(s)").arg(t.files.length), value: t.sizeText, data: t})
            if (items.length === 0)
                out.push({kind: "none", icon: "info", title: qsTr("The trash is empty"), subtitle: "", value: ""})
        } else if (view === "history") {
            for (const h of items)
                out.push({kind: "plan", icon: "refresh", title: h.when,
                          subtitle: qsTr("%1 game(s) organised").arg(h.done), value: h.status, data: h})
            if (items.length === 0)
                out.push({kind: "none", icon: "info", title: qsTr("Nothing was organised on this device yet"), subtitle: "", value: ""})
        } else {
            for (const g of storage.hidden)
                out.push({kind: "hiddenGame", icon: "games", title: g.title, subtitle: g.platformName,
                          value: qsTr("Show again"), data: g})
            if (storage.hidden.length === 0)
                out.push({kind: "none", icon: "info", title: qsTr("No hidden games"), subtitle: "", value: ""})
        }
        return out
    }

    function activate(r) {
        switch (r.kind) {
        case "trash": openView("trash", r.data.path, r.data.name); break
        case "history": openView("history", r.data.path, r.data.name); break
        case "hidden": openView("hidden"); break
        case "empty":
            ask({text: qsTr("Empty the trash of %1? Every game in it is deleted for good.").arg(deviceName),
                 actions: [{id: "emptyYes", label: qsTr("Empty the trash"), danger: true},
                           {id: "cancel", label: qsTr("Cancel")}]}, 1)
            break
        case "trashItem":
            ask({text: r.data.title + (r.data.reason ? "\n" + qsTr("Removed because: %1").arg(r.data.reason) : ""),
                 group: r.data.group,
                 actions: [{id: "restore", label: qsTr("Restore")},
                           {id: "deleteForever", label: qsTr("Delete for good"), danger: true},
                           {id: "cancel", label: qsTr("Cancel")}]}, 0)
            break
        case "plan":
            ask({text: qsTr("Put the games of this organisation back where they were? Games changed since stay where they are."),
                 plan: r.data.file,
                 actions: [{id: "undo", label: qsTr("Undo the organisation")}, {id: "cancel", label: qsTr("Cancel")}]}, 1)
            break
        case "hiddenGame": storage.unhide(r.data.path); break
        }
    }
    function ask(item, focusIndex) { askItem = item; askChoice = focusIndex; askBox.forceActiveFocus(); sounds.move() }
    function answer(id) {
        const a = askItem
        askItem = null
        list.forceActiveFocus()
        if (id === "cancel" || !a) return
        sounds.select()
        if (id === "restore") storage.restore(device, a.group)
        else if (id === "deleteForever") storage.deleteForever(device, a.group)
        else if (id === "emptyYes") storage.emptyTrash(device)
        else if (id === "undo") storage.undo(device, a.plan)
        reload()
    }

    // B is an application shortcut (Main.qml): it asks here first
    function handleBack() {
        if (askItem !== null) { answer("cancel"); return true }
        if (view !== "main") { view = "main"; list.currentIndex = 0; list.forceActiveFocus(); return true }
        return false
    }
    Connections { target: storage; function onChanged() { page.reload() } }

    ListView {
        id: list
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        spacing: Theme.px(12)
        clip: true
        model: page.rows
        keyNavigationEnabled: true
        highlightMoveDuration: Theme.fast
        delegate: ListRow {
            required property var modelData
            width: Math.min(list.width, Theme.px(1100))
            focus: ListView.isCurrentItem
            icon: modelData.icon
            title: modelData.title
            subtitle: modelData.subtitle
            value: modelData.value
            valueColor: modelData.kind === "empty" ? Theme.danger : Theme.accent
            onActivated: page.activate(modelData)
        }
    }

    // the confirmation: safe answer focused, destructive ones in red
    FocusScope {
        id: askBox
        anchors.fill: parent
        visible: page.askItem !== null
        Keys.onPressed: (e) => {
            const n = page.askItem ? page.askItem.actions.length : 0
            if (e.key === Qt.Key_Left || e.key === Qt.Key_Up) { page.askChoice = (page.askChoice - 1 + n) % n; sounds.move() }
            else if (e.key === Qt.Key_Right || e.key === Qt.Key_Down) { page.askChoice = (page.askChoice + 1) % n; sounds.move() }
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) page.answer(page.askItem.actions[page.askChoice].id)
            else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) page.answer("cancel")
            e.accepted = true
        }
        Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.6) }
        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 2 * Theme.margin, Theme.px(1000))
            height: askCol.implicitHeight + Theme.px(80)
            radius: Theme.radius; color: Theme.surface; border.color: Theme.border
            Column {
                id: askCol
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.px(40) }
                spacing: Theme.px(26)
                Text {
                    width: parent.width; wrapMode: Text.WordWrap
                    text: page.askItem ? page.askItem.text : ""
                    color: Theme.text; font.pixelSize: Theme.fontLarge; font.bold: true
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: Theme.px(20)
                    Repeater {
                        model: page.askItem ? page.askItem.actions : []
                        Rectangle {
                            required property var modelData
                            required property int index
                            readonly property bool on: page.askChoice === index
                            width: Theme.px(300); height: Theme.px(80); radius: Theme.radiusSmall
                            color: on ? (modelData.danger ? Theme.danger : Theme.accent) : Theme.surface2
                            border.color: modelData.danger ? Theme.danger : Theme.border
                            Text {
                                anchors.centerIn: parent; width: parent.width - Theme.px(24)
                                horizontalAlignment: Text.AlignHCenter; fontSizeMode: Text.HorizontalFit
                                minimumPixelSize: Theme.fontSmall
                                text: parent.modelData.label
                                color: parent.on ? Theme.bg : Theme.text
                                font.pixelSize: Theme.fontLarge; font.bold: true
                            }
                            MouseArea { anchors.fill: parent; onClicked: page.answer(parent.modelData.id) }
                        }
                    }
                }
            }
        }
    }
}
