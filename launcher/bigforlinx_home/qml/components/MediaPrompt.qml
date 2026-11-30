// SPDX-License-Identifier: GPL-3.0-or-later
// A storage device was connected. Nothing happens unless the user says so:
//   ask          -> "look for games on it?"  (search / create console folders / not now)
//   folders      -> one folder per console created on the device (+ README)
//   scan         -> looking (read-only)
//   choose       -> N games, X GB: copy into the internal memory, or play from the
//                   device (links: the games leave the library with the device)
//   work         -> filing / copying (progress)
//   done         -> result per console; what cannot be played and why
//   confirmTrash -> damaged games: move them to the device's own trash?
//   trashing / trashed
// Controller: Left/Right (and Up/Down) choose, A confirms, B = no / cancel.
import QtQuick
import ".."

FocusScope {
    id: prompt
    property var queue: []
    property var current: null        // {path, name, size, writable, folderRoot, missingFolders}
    property string step: "ask"
    property var scan: ({})
    property var result: ({})
    property var folders: ({})
    property int trashed: 0
    property string trashError: ""
    property int choice: 0
    property int percent: -1
    property string mode: "link"
    property bool suspended: false
    readonly property bool shown: current !== null && !suspended
    readonly property bool canCreateFolders: current !== null && current.writable === true
                                             && (current.missingFolders || 0) > 0
    visible: shown

    readonly property var actions: {
        switch (step) {
        case "ask": return canCreateFolders ? ["search", "folders", "skip"] : ["search", "skip"]
        case "folders": return folders.error ? ["ok"] : ["search", "ok"]
        case "choose": return ["copy", "link", "cancel"]
        case "done": return !result.error && (result.damaged || 0) > 0 && current && current.writable
                            ? ["ok", "trash"] : ["ok"]
        case "confirmTrash": return ["trashYes", "trashNo"]
        case "trashed": return ["ok"]
        }
        return []
    }
    function label(a) {
        switch (a) {
        case "search": return qsTr("Look for games")
        case "folders": return qsTr("Create console folders")
        case "skip": return qsTr("Not now")
        case "copy": return qsTr("Copy to internal memory")
        case "link": return qsTr("Play from the device")
        case "cancel": return qsTr("Cancel")
        case "ok": return qsTr("OK")
        case "trash": return qsTr("Remove damaged files")
        case "trashYes": return qsTr("Move to the device's trash")
        case "trashNo": return qsTr("Keep them")
        }
        return a
    }
    // copy is unavailable without enough free space
    function enabledButton(i) { return !(actions[i] === "copy" && !scan.canCopy) }
    // B / Esc: the last choice of a question, OK on a result
    function backAction() {
        const a = actions
        return a.includes("ok") ? a.indexOf("ok") : a.length - 1
    }

    function enqueue(vol) {
        queue = queue.concat([vol])
        if (current === null) next()
    }
    function drop(path) {
        queue = queue.filter(v => v.path !== path)
        if (current && current.path === path && ["ask", "choose", "folders", "confirmTrash"].includes(step)) next()
    }
    function next() {
        current = queue.length ? queue[0] : null
        queue = queue.slice(1)
        step = "ask"; choice = 0; percent = -1
        if (current) sounds.move()
    }
    function startScan() { step = "scan"; choice = 0; media.scanVolume(current.path) }
    function press(i) {
        if (i < 0 || i >= actions.length) return
        if (!enabledButton(i)) { sounds.back(); return }
        sounds.select()
        switch (actions[i]) {
        case "search": startScan(); break
        case "folders": media.createFolders(current.path); break
        case "skip": case "cancel": case "ok": case "trashNo":
            if (step === "confirmTrash") { step = "done"; choice = 0 } else next()
            break
        case "copy": case "link":
            mode = actions[i]
            step = "work"; percent = -1
            media.importVolume(current.path, mode)
            break
        case "trash": step = "confirmTrash"; choice = 1; break     // "keep" preselected
        case "trashYes": step = "trashing"; media.trashDamaged(current.path); break
        }
    }
    function move(d) {
        const n = actions.length
        if (n < 2) return
        let c = choice
        for (let k = 0; k < n; k++) { c = (c + d + n) % n; if (enabledButton(c)) break }
        choice = c; sounds.move()
    }

    Connections {
        target: media
        function onVolumeAdded(vol) { prompt.enqueue(vol) }
        function onVolumeRemoved(path) { prompt.drop(path) }
        function onFoldersCreated(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.folders = res
            if (!res.error) prompt.current = Object.assign({}, prompt.current, {missingFolders: 0})
            prompt.step = "folders"; prompt.choice = res.error ? 0 : 1
        }
        function onScanFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.scan = res
            if (res.error || !res.total) { prompt.result = res; prompt.step = "done"; prompt.choice = 0; return }
            prompt.step = "choose"
            prompt.choice = res.canCopy ? 0 : 1
        }
        function onImportProgress(path, pct) { if (prompt.current && path === prompt.current.path) prompt.percent = pct }
        function onLibraryPruned(n) {
            toast.show("info", qsTr("Storage device removed: %1 game(s) left the library").arg(n))
        }
        function onImportFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.result = res; prompt.step = "done"; prompt.choice = 0
        }
        function onTrashFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.trashed = res.trashed; prompt.trashError = res.error
            prompt.step = "trashed"; prompt.choice = 0
        }
    }

    Keys.onPressed: (e) => {
        if (actions.length > 0) {
            if ([Qt.Key_Left, Qt.Key_Up].includes(e.key)) move(-1)
            else if ([Qt.Key_Right, Qt.Key_Down].includes(e.key)) move(1)
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) press(choice)
            else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) press(backAction())
        }
        e.accepted = true               // modal: nothing behind it reacts
    }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.62) }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - 2 * Theme.margin, Theme.px(1180))
        height: body.implicitHeight + Theme.px(96)
        radius: Theme.radius
        color: Theme.surface
        border.color: Theme.border

        Column {
            id: body
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Theme.px(48) }
            spacing: Theme.px(22)

            Row {
                spacing: Theme.px(20)
                Icon { name: "folder"; size: Theme.px(64); color: Theme.accent }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.px(4)
                    Text {
                        text: prompt.step === "done" || prompt.step === "trashed" ? qsTr("Done")
                              : prompt.step === "choose" ? qsTr("Games found")
                              : prompt.step === "folders" ? qsTr("Console folders")
                              : prompt.step === "confirmTrash" || prompt.step === "trashing" ? qsTr("Damaged files")
                              : qsTr("Storage device connected")
                        color: Theme.text; font.pixelSize: Theme.fontTitle; font.bold: true
                    }
                    Text {
                        text: prompt.current ? prompt.current.name + "  ·  " + prompt.current.size : ""
                        color: Theme.textDim; font.pixelSize: Theme.fontBody
                    }
                }
            }

            // ---- ask ----
            Text {
                visible: prompt.step === "ask"
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("Look for games on this device? Nothing is changed until you choose what to do with them.")
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: prompt.step === "ask" && prompt.canCreateFolders
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("Tip: create one folder per console in %1 on this device (a README lists the formats of each). A game in its console's folder is always found.")
                      .arg(prompt.current ? prompt.current.folderRoot : "")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }

            // ---- folders / damaged files ----
            Text {
                visible: ["folders", "confirmTrash", "trashed"].includes(prompt.step)
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.step === "folders"
                      ? (prompt.folders.error ? "⚠  " + prompt.folders.error
                         : qsTr("%1 folder(s) created in %2 on the device. Put each game in its console's folder (on a computer, for example) and look for games again.")
                           .arg(prompt.folders.created).arg(prompt.folders.root))
                      : prompt.step === "confirmTrash"
                      ? qsTr("Move %1 damaged game(s) to the device's trash? As they are, they cannot run. On a computer they can still be restored; empty the trash there to free the space.")
                        .arg(prompt.result.damaged || 0)
                      : (prompt.trashError ? "⚠  " + prompt.trashError
                         : qsTr("Moved to the device's trash: %1 file(s).").arg(prompt.trashed))
                color: (prompt.step === "folders" && prompt.folders.error) || (prompt.step === "trashed" && prompt.trashError)
                       ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontBody
            }

            // ---- scan / work ----
            Column {
                visible: prompt.step === "scan" || prompt.step === "work" || prompt.step === "trashing"
                width: parent.width
                spacing: Theme.px(16)
                Row {
                    spacing: Theme.px(18)
                    Rectangle {
                        width: Theme.px(36); height: width; radius: width / 2
                        color: "transparent"; border.width: Theme.px(5); border.color: Theme.accent
                        Rectangle { width: Theme.px(12); height: width; radius: width / 2; color: Theme.surface
                                    anchors { top: parent.top; horizontalCenter: parent.horizontalCenter } }
                        RotationAnimation on rotation {
                            running: prompt.visible && ["scan", "work", "trashing"].includes(prompt.step)
                            from: 0; to: 360; duration: 900; loops: Animation.Infinite
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: prompt.step === "scan" ? qsTr("Looking for games… this can take a while on large drives.")
                              : prompt.step === "trashing" ? qsTr("Moving to the device's trash…")
                              : prompt.mode === "copy"
                                ? (prompt.percent >= 0 ? qsTr("Copying games to the internal memory… %1%").arg(prompt.percent)
                                                       : qsTr("Copying games to the internal memory…"))
                                : qsTr("Adding the games to your library…")
                        color: Theme.text; font.pixelSize: Theme.fontBody
                    }
                }
                Rectangle {                      // copy progress bar
                    visible: prompt.step === "work" && prompt.mode === "copy"
                    width: parent.width; height: Theme.px(14); radius: height / 2
                    color: Theme.surface2
                    Rectangle {
                        width: parent.width * Math.max(0, prompt.percent) / 100; height: parent.height
                        radius: parent.radius; color: Theme.accent
                        Behavior on width { NumberAnimation { duration: Theme.fast } }
                    }
                }
                Text {
                    visible: prompt.step === "work" && prompt.mode === "copy"
                    text: qsTr("Keep the device connected until the copy ends.")
                    color: Theme.textDim; font.pixelSize: Theme.fontSmall
                }
            }

            // ---- choose ----
            Text {
                visible: prompt.step === "choose"
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("%1 game(s), %2. Copy them into the internal memory (they stay when the device is removed), or play them from the device (they leave the library when it is removed)?")
                      .arg(prompt.scan.total || 0).arg(prompt.scan.sizeText || "")
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: prompt.step === "choose"
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.scan.canCopy ? qsTr("Free in the internal memory: %1").arg(prompt.scan.freeText || "")
                      : qsTr("Not enough free space to copy (%1 free). They can be played from the device.").arg(prompt.scan.freeText || "")
                color: prompt.scan.canCopy ? Theme.textDim : Theme.warn
                font.pixelSize: Theme.fontSmall
            }
            Flow {                               // what was found, per console
                visible: prompt.step === "choose" || (prompt.step === "done" && !prompt.result.error)
                width: parent.width
                spacing: Theme.px(12)
                Repeater {
                    model: (prompt.step === "done" ? prompt.result.platforms : prompt.scan.platforms) || []
                    Rectangle {
                        required property var modelData
                        height: Theme.px(52); width: chip.implicitWidth + Theme.px(36)
                        radius: height / 2; color: Theme.surface2
                        Text {
                            id: chip
                            anchors.centerIn: parent
                            text: parent.modelData.name + "  " + parent.modelData.count
                            color: Theme.text; font.pixelSize: Theme.fontBody
                        }
                    }
                }
            }

            // ---- done ----
            Text {
                visible: prompt.step === "done"
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.result.error ? "⚠  " + prompt.result.error
                    : (prompt.result.total > 0
                       ? (prompt.result.mode === "copy" ? qsTr("Games copied to the internal memory: %1").arg(prompt.result.total)
                                                        : qsTr("Games added to your library: %1").arg(prompt.result.total))
                       : qsTr("No games were found on this device."))
                color: prompt.result.error ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontLarge; font.bold: true
            }
            Column {                             // recognised but not playable
                readonly property var list: (prompt.step === "choose" ? prompt.scan.unsupported
                                             : prompt.step === "done" || prompt.step === "confirmTrash"
                                               ? prompt.result.unsupported : []) || []
                visible: list.length > 0
                width: parent.width
                spacing: Theme.px(6)
                Text {
                    text: qsTr("Found, but they cannot be played here (not added): %1").arg(parent.list.length)
                    color: Theme.warn; font.pixelSize: Theme.fontBody; font.bold: true
                }
                Repeater {
                    model: parent.list.slice(0, 5)
                    Text {
                        required property var modelData
                        width: parent.width; elide: Text.ElideRight
                        text: (modelData.damaged ? "⚠  " : "•  ") + modelData.title + " — " + modelData.reason
                        color: modelData.damaged ? Theme.warn : Theme.textDim; font.pixelSize: Theme.fontSmall
                    }
                }
                Text {
                    visible: parent.list.length > 5
                    text: qsTr("… and %1 more").arg(parent.list.length - 5)
                    color: Theme.textDim; font.pixelSize: Theme.fontSmall
                }
            }
            Text {
                readonly property var missing: (prompt.step === "done" ? prompt.result.missingParents
                                                : prompt.step === "choose" ? prompt.scan.missingParents : []) || []
                visible: missing.length > 0
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("Some games are variants and also need their main set: %1").arg(missing.map(n => n + ".zip").join(", "))
                color: Theme.warn; font.pixelSize: Theme.fontSmall
            }

            // ---- buttons ----
            Row {
                id: buttonRow
                visible: prompt.actions.length > 0
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(20)
                // equal widths that always fit inside the card
                readonly property real slot: Math.min(Theme.px(420),
                    (body.width - spacing * (prompt.actions.length - 1)) / Math.max(1, prompt.actions.length))
                Repeater {
                    model: prompt.actions
                    Rectangle {
                        required property string modelData
                        required property int index
                        readonly property bool on: prompt.choice === index
                        readonly property bool usable: prompt.enabledButton(index)
                        width: buttonRow.slot; height: Theme.px(84)
                        radius: Theme.radiusSmall
                        color: on ? Theme.accent : Theme.surface2
                        border.color: on ? Theme.accent : Theme.border
                        opacity: usable ? 1 : 0.4
                        scale: on ? 1.05 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        Text {
                            id: label
                            anchors { fill: parent; leftMargin: Theme.px(16); rightMargin: Theme.px(16) }
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            fontSizeMode: Text.HorizontalFit
                            minimumPixelSize: Theme.fontSmall
                            text: prompt.label(parent.modelData)
                            color: parent.on ? Theme.bg : Theme.text
                            font.pixelSize: Theme.fontLarge; font.bold: true
                        }
                        MouseArea { anchors.fill: parent; onClicked: { prompt.choice = parent.index; prompt.press(parent.index) } }
                    }
                }
            }
            Text {
                visible: prompt.actions.length > 1
                anchors.right: parent.right
                text: qsTr("A: confirm  ·  B: cancel")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
        }
    }
}
