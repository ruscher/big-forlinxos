// SPDX-License-Identifier: GPL-3.0-or-later
// A question over the whole launcher with a few answers: a game's options,
// "delete for good?", which storage device to use... (win.ask in Main.qml).
// Controller: Left/Right/Up/Down choose, A confirms, B answers the last
// choice (always the harmless one: Cancel / Keep). Mouse: click an answer.
import QtQuick
import ".."

FocusScope {
    id: prompt
    property string title: ""
    property string subtitle: ""
    property string text: ""
    property string warning: ""
    property string icon: "info"
    property var actions: []          // [{id, label, danger, detail}]
    property int choice: 0
    property var callback: null
    readonly property bool shown: actions.length > 0
    visible: shown

    // opts: {title, subtitle, text, warning, icon, actions, choice}; callback(id)
    function ask(opts, cb) {
        title = opts.title || ""
        subtitle = opts.subtitle || ""
        text = opts.text || ""
        warning = opts.warning || ""
        icon = opts.icon || "info"
        callback = cb || null
        choice = opts.choice || 0
        actions = opts.actions || []
        sounds.move()
    }
    function close() { actions = []; callback = null }
    function press(i) {
        const a = actions[i]
        if (a === undefined) return
        sounds.select()
        const cb = callback
        close()
        if (cb) cb(a.id)
    }
    function move(d) {
        const n = actions.length
        if (n < 2) return
        choice = (choice + d + n) % n
        sounds.move()
    }
    readonly property int columns: actions.length > 3 ? 2 : Math.max(1, actions.length)

    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_Left) move(-1)
        else if (e.key === Qt.Key_Right) move(1)
        else if (e.key === Qt.Key_Up) { if (columns === 1 || choice - columns >= 0) move(-columns) }
        else if (e.key === Qt.Key_Down) { if (columns === 1 || choice + columns < actions.length) move(columns) }
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) press(choice)
        else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) press(actions.length - 1)
        e.accepted = true                // modal
    }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.62) }
    MouseArea { anchors.fill: parent }   // nothing behind it reacts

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
                width: parent.width
                Icon { id: icn; name: prompt.icon; size: Theme.px(64); color: prompt.warning ? Theme.warn : Theme.accent }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - icn.width - parent.spacing
                    spacing: Theme.px(4)
                    Text {
                        width: parent.width; wrapMode: Text.WordWrap
                        text: prompt.title
                        color: Theme.text; font.pixelSize: Theme.fontTitle; font.bold: true
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        visible: text !== ""
                        text: prompt.subtitle
                        color: Theme.textDim; font.pixelSize: Theme.fontBody
                    }
                }
            }
            Text {
                visible: text !== ""
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.text
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: text !== ""
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.warning
                color: Theme.warn; font.pixelSize: Theme.fontBody
            }

            Grid {
                id: buttons
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(20)
                columns: prompt.columns
                readonly property real slot: Math.min(Theme.px(prompt.actions.length > 3 ? 520 : 420),
                    (body.width - spacing * (columns - 1)) / Math.max(1, columns))
                Repeater {
                    model: prompt.actions
                    Rectangle {
                        required property var modelData
                        required property int index
                        readonly property bool on: prompt.choice === index
                        width: buttons.slot
                        height: modelData.detail ? Theme.px(96) : Theme.px(76)
                        radius: Theme.radiusSmall
                        color: on ? (modelData.danger ? Theme.danger : Theme.accent) : Theme.surface2
                        border.color: on ? color : (modelData.danger ? Theme.danger : Theme.border)
                        scale: on ? 1.05 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        Column {
                            anchors.centerIn: parent
                            width: parent.width - Theme.px(32)
                            spacing: Theme.px(2)
                            Text {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                fontSizeMode: Text.HorizontalFit; minimumPixelSize: Theme.fontSmall
                                text: modelData.label
                                color: on ? Theme.bg : Theme.text
                                font.pixelSize: Theme.fontLarge; font.bold: true
                            }
                            Text {
                                width: parent.width
                                visible: !!modelData.detail
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideMiddle
                                text: modelData.detail || ""
                                color: on ? Theme.bg : Theme.textDim
                                font.pixelSize: Theme.fontSmall
                            }
                        }
                        MouseArea { anchors.fill: parent; onClicked: { prompt.choice = parent.index; prompt.press(parent.index) } }
                    }
                }
            }
            Text {
                anchors.right: parent.right
                text: qsTr("A: confirm  ·  B: back")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
        }
    }
}
