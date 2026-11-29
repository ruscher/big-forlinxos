// SPDX-License-Identifier: GPL-3.0-or-later
// "A storage device was connected: look for games on it?" Nothing is searched
// unless the user says yes. Controller: Left/Right choose, A confirms, B = no.
import QtQuick
import ".."

FocusScope {
    id: prompt
    property var queue: []           // volumes waiting for an answer
    property var current: null       // {path, name, size}
    property string state_: "ask"    // ask | busy | done
    property var result: ({})
    property int choice: 0           // 0 = search, 1 = not now
    property bool suspended: false   // e.g. while the first-run wizard is open
    readonly property bool shown: current !== null && !suspended
    visible: shown

    function enqueue(vol) {
        queue = queue.concat([vol])
        if (current === null) next()
    }
    function drop(path) {
        queue = queue.filter(v => v.path !== path)
        if (current && current.path === path && state_ === "ask") next()
    }
    function next() {
        current = queue.length ? queue[0] : null
        queue = queue.slice(1)
        state_ = "ask"
        choice = 0
        if (current) sounds.move()
    }
    function answer(yes) {
        if (!current) return
        if (!yes) { sounds.back(); next(); return }
        sounds.select()
        state_ = "busy"
        media.importVolume(current.path)
    }

    Connections {
        target: media
        function onVolumeAdded(vol) { prompt.enqueue(vol) }
        function onVolumeRemoved(path) { prompt.drop(path) }
        function onImportFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.result = res
            prompt.state_ = "done"
        }
    }

    Keys.onPressed: (e) => {
        if (state_ === "ask") {
            if (e.key === Qt.Key_Left || e.key === Qt.Key_Right) { choice = 1 - choice; sounds.move() }
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) answer(choice === 0)
            else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) answer(false)
        } else if (state_ === "done") {
            if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Backspace].includes(e.key)) { sounds.select(); next() }
        }
        e.accepted = true            // modal: nothing behind it reacts
    }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.62) }

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: Math.min(parent.width - 2 * Theme.margin, Theme.px(1080))
        height: body.implicitHeight + Theme.px(96)
        radius: Theme.radius
        color: Theme.surface
        border.color: Theme.border
        border.width: 1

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
                        text: prompt.state_ === "done" ? qsTr("Search finished") : qsTr("Storage device connected")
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
                visible: prompt.state_ === "ask"
                width: parent.width
                wrapMode: Text.WordWrap
                text: qsTr("Look for games on this device? The games found are added to your library by console. Nothing is copied: they stay on the device.")
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Row {
                visible: prompt.state_ === "ask"
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(24)
                Repeater {
                    model: [qsTr("Look for games"), qsTr("Not now")]
                    Rectangle {
                        required property string modelData
                        required property int index
                        readonly property bool on: prompt.choice === index
                        width: Theme.px(360); height: Theme.px(84)
                        radius: Theme.radiusSmall
                        color: on ? Theme.accent : Theme.surface2
                        border.color: on ? Theme.accent : Theme.border
                        scale: on ? 1.05 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        Text {
                            anchors.centerIn: parent
                            text: parent.modelData
                            color: parent.on ? Theme.bg : Theme.text
                            font.pixelSize: Theme.fontLarge; font.bold: true
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: { prompt.choice = parent.index; prompt.answer(parent.index === 0) }
                        }
                    }
                }
            }

            // ---- busy ----
            Row {
                visible: prompt.state_ === "busy"
                spacing: Theme.px(18)
                Rectangle {
                    width: Theme.px(36); height: width; radius: width / 2
                    color: "transparent"; border.width: Theme.px(5); border.color: Theme.accent
                    Rectangle { width: Theme.px(12); height: width; radius: width / 2; color: Theme.bg
                                anchors { top: parent.top; horizontalCenter: parent.horizontalCenter } }
                    RotationAnimation on rotation {
                        running: prompt.state_ === "busy" && prompt.visible
                        from: 0; to: 360; duration: 900; loops: Animation.Infinite
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("Looking for games… this can take a while on large drives.")
                    color: Theme.text; font.pixelSize: Theme.fontBody
                }
            }

            // ---- done ----
            Text {
                visible: prompt.state_ === "done"
                width: parent.width
                wrapMode: Text.WordWrap
                text: prompt.result.error ? "⚠  " + prompt.result.error
                    : (prompt.result.total > 0
                       ? qsTr("Games added to your library: %1").arg(prompt.result.total || 0)
                       : qsTr("No games were found on this device."))
                color: prompt.result.error ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontLarge; font.bold: true
            }
            Flow {
                visible: prompt.state_ === "done" && !prompt.result.error
                width: parent.width
                spacing: Theme.px(12)
                Repeater {
                    model: prompt.result.platforms || []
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
            // recognised by MAME but not playable: say which and why
            Column {
                visible: prompt.state_ === "done" && (prompt.result.unsupported || []).length > 0
                width: parent.width
                spacing: Theme.px(6)
                Text {
                    text: qsTr("Recognised, but MAME cannot run them (not added): %1").arg((prompt.result.unsupported || []).length)
                    color: Theme.warn; font.pixelSize: Theme.fontBody; font.bold: true
                }
                Repeater {
                    model: (prompt.result.unsupported || []).slice(0, 6)
                    Text {
                        required property var modelData
                        width: parent.width
                        elide: Text.ElideRight
                        text: "•  " + modelData.title + " — " + modelData.reason
                        color: Theme.textDim; font.pixelSize: Theme.fontSmall
                    }
                }
                Text {
                    visible: (prompt.result.unsupported || []).length > 6
                    text: qsTr("… and %1 more").arg((prompt.result.unsupported || []).length - 6)
                    color: Theme.textDim; font.pixelSize: Theme.fontSmall
                }
            }
            Text {
                visible: prompt.state_ === "done" && (prompt.result.missingParents || []).length > 0
                width: parent.width
                wrapMode: Text.WordWrap
                text: qsTr("Some games are variants and also need their main set: %1").arg((prompt.result.missingParents || []).map(n => n + ".zip").join(", "))
                color: Theme.warn; font.pixelSize: Theme.fontSmall
            }
            Text {
                visible: prompt.state_ === "done" && (prompt.result.unknown || 0) > 0
                width: parent.width
                wrapMode: Text.WordWrap
                text: qsTr("Files not recognised as games (left out): %1").arg(prompt.result.unknown || 0)
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
            Text {
                visible: prompt.state_ !== "busy"
                anchors.right: parent.right
                text: prompt.state_ === "ask" ? qsTr("A: confirm  ·  B: not now") : qsTr("A: OK")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
        }
    }
}
