// SPDX-License-Identifier: GPL-3.0-or-later
// A storage device was connected. Nothing happens unless the user says so:
//   ask    -> "look for games on it?"                       (search / not now)
//   scan   -> looking (read-only)
//   choose -> N games, X GB: copy into the internal memory, or play from the
//             device (links: the games leave the library with the device)
//   work   -> filing / copying (progress)
//   done   -> result per console, unplayable sets, missing parent sets
// Controller: Left/Right (and Up/Down) choose, A confirms, B = no / cancel.
import QtQuick
import ".."

FocusScope {
    id: prompt
    property var queue: []
    property var current: null        // {path, name, size}
    property string step: "ask"
    property var scan: ({})
    property var result: ({})
    property int choice: 0
    property int percent: -1
    property string mode: "link"
    property bool suspended: false
    readonly property bool shown: current !== null && !suspended
    visible: shown

    readonly property var buttons: step === "ask" ? [qsTr("Look for games"), qsTr("Not now")]
        : step === "choose" ? [qsTr("Copy to internal memory"), qsTr("Play from the device"), qsTr("Cancel")]
        : step === "done" ? [qsTr("OK")] : []
    // copy is unavailable without enough free space
    function enabledButton(i) { return !(step === "choose" && i === 0 && !scan.canCopy) }

    function enqueue(vol) {
        queue = queue.concat([vol])
        if (current === null) next()
    }
    function drop(path) {
        queue = queue.filter(v => v.path !== path)
        if (current && current.path === path && (step === "ask" || step === "choose")) next()
    }
    function next() {
        current = queue.length ? queue[0] : null
        queue = queue.slice(1)
        step = "ask"; choice = 0; percent = -1
        if (current) sounds.move()
    }
    function press(i) {
        if (!enabledButton(i)) { sounds.back(); return }
        sounds.select()
        if (step === "ask") {
            if (i === 0) { step = "scan"; media.scanVolume(current.path) } else next()
        } else if (step === "choose") {
            if (i === 2) { next(); return }
            mode = i === 0 ? "copy" : "link"
            step = "work"; percent = -1
            media.importVolume(current.path, mode)
        } else if (step === "done") next()
    }
    function move(d) {
        const n = buttons.length
        if (n < 2) return
        let c = choice
        for (let k = 0; k < n; k++) { c = (c + d + n) % n; if (enabledButton(c)) break }
        choice = c; sounds.move()
    }

    Connections {
        target: media
        function onVolumeAdded(vol) { prompt.enqueue(vol) }
        function onVolumeRemoved(path) { prompt.drop(path) }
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
    }

    Keys.onPressed: (e) => {
        if (step === "ask" || step === "choose" || step === "done") {
            if ([Qt.Key_Left, Qt.Key_Up].includes(e.key)) move(-1)
            else if ([Qt.Key_Right, Qt.Key_Down].includes(e.key)) move(1)
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) press(choice)
            else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace)
                press(step === "ask" ? 1 : step === "choose" ? 2 : 0)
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
                        text: prompt.step === "done" ? qsTr("Done") : prompt.step === "choose" ? qsTr("Games found")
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

            // ---- scan / work ----
            Column {
                visible: prompt.step === "scan" || prompt.step === "work"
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
                            running: prompt.visible && (prompt.step === "scan" || prompt.step === "work")
                            from: 0; to: 360; duration: 900; loops: Animation.Infinite
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: prompt.step === "scan" ? qsTr("Looking for games… this can take a while on large drives.")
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
                                             : prompt.step === "done" ? prompt.result.unsupported : []) || []
                visible: list.length > 0
                width: parent.width
                spacing: Theme.px(6)
                Text {
                    text: qsTr("Recognised, but MAME cannot run them (not added): %1").arg(parent.list.length)
                    color: Theme.warn; font.pixelSize: Theme.fontBody; font.bold: true
                }
                Repeater {
                    model: parent.list.slice(0, 5)
                    Text {
                        required property var modelData
                        width: parent.width; elide: Text.ElideRight
                        text: "•  " + modelData.title + " — " + modelData.reason
                        color: Theme.textDim; font.pixelSize: Theme.fontSmall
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
                visible: prompt.buttons.length > 0
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(20)
                // equal widths that always fit inside the card
                readonly property real slot: Math.min(Theme.px(420),
                    (body.width - spacing * (prompt.buttons.length - 1)) / Math.max(1, prompt.buttons.length))
                Repeater {
                    model: prompt.buttons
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
                            text: parent.modelData
                            color: parent.on ? Theme.bg : Theme.text
                            font.pixelSize: Theme.fontLarge; font.bold: true
                        }
                        MouseArea { anchors.fill: parent; onClicked: { prompt.choice = parent.index; prompt.press(parent.index) } }
                    }
                }
            }
            Text {
                visible: prompt.buttons.length > 1
                anchors.right: parent.right
                text: qsTr("A: confirm  ·  B: cancel")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
        }
    }
}
