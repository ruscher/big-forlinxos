// SPDX-License-Identifier: GPL-3.0-or-later
// Smart Game Repair: a game did not start. Shown when the launcher is back.
//   main    -> why (setup problem or damaged file) and only the answers that
//              apply, the likely fix first; destructive answers last
//   details -> the emulator's last lines
//   confirm -> "delete for good?" with Cancel focused
// Controller: Left/Right/Up/Down choose, A confirms, B = keep / back.
import QtQuick
import ".."

FocusScope {
    id: repair
    property var info: null           // {path, title, platform, reason, text, detail, setup, actions, log, emulator}
    property string step: "main"
    property int choice: 0
    readonly property bool shown: info !== null
    visible: shown

    readonly property var actions: step === "details" ? ["back"]
                                  : step === "confirm" ? ["deleteYes", "cancel"]
                                  : (info ? info.actions : [])

    function open(i) { info = i; step = "main"; choice = 0; sounds.move() }
    function close() { info = null }
    function label(a) {
        switch (a) {
        case "fix": return qsTr("Try to fix it automatically")
        case "retry": return qsTr("Try again")
        case "other": return qsTr("Try another emulator")
        case "details": return qsTr("See the problem's details")
        case "keep": return qsTr("Keep it and go back")
        case "hide": return qsTr("Hide from the library")
        case "trash": return qsTr("Move to the trash")
        case "delete": return qsTr("Delete permanently")
        case "deleteYes": return qsTr("Delete permanently")
        case "cancel": return qsTr("Cancel")
        case "back": return qsTr("Back")
        }
        return a
    }
    function danger(a) { return a === "delete" || a === "deleteYes" }
    function backAction() {
        if (step !== "main") return actions.length - 1
        const k = actions.indexOf("keep")
        return k >= 0 ? k : actions.length - 1
    }
    function press(i) {
        const a = actions[i]
        if (a === undefined) return
        sounds.select()
        const path = info.path
        switch (a) {
        case "details": step = "details"; choice = 0; return
        case "back": step = "main"; choice = 0; return
        case "delete": step = "confirm"; choice = 1; return       // Cancel focused
        case "cancel": step = "main"; choice = 0; return
        case "keep": close(); return
        case "deleteYes": close(); home.repairAction(path, "delete"); return
        default: close(); home.repairAction(path, a)
        }
    }
    function move(d) {
        const n = actions.length
        if (n < 2) return
        choice = (choice + d + n) % n
        sounds.move()
    }

    Keys.onPressed: (e) => {
        // two columns past three answers: Up/Down change row; one row: they act like Left/Right
        const rowStep = actions.length > 3 ? 2 : 1
        if (e.key === Qt.Key_Left) move(-1)
        else if (e.key === Qt.Key_Right) move(1)
        else if (e.key === Qt.Key_Up) { if (rowStep === 1 || choice - rowStep >= 0) move(-rowStep) }
        else if (e.key === Qt.Key_Down) { if (rowStep === 1 || choice + rowStep < actions.length) move(rowStep) }
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) press(choice)
        else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) press(backAction())
        e.accepted = true                // modal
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
                Icon { name: "info"; size: Theme.px(64); color: repair.info && !repair.info.setup ? Theme.warn : Theme.accent }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.px(4)
                    Text {
                        text: repair.step === "confirm" ? qsTr("Delete this game for good?")
                              : qsTr("This game did not start")
                        color: Theme.text; font.pixelSize: Theme.fontTitle; font.bold: true
                    }
                    Text {
                        text: repair.info ? repair.info.title + "  ·  " + repair.info.platform : ""
                        color: Theme.textDim; font.pixelSize: Theme.fontBody
                    }
                }
            }

            Text {
                visible: repair.step === "main"
                width: parent.width; wrapMode: Text.WordWrap
                text: repair.info ? qsTr("Likely reason: %1").arg(repair.info.text) : ""
                color: Theme.text; font.pixelSize: Theme.fontLarge; font.bold: true
            }
            Text {
                visible: repair.step === "main"
                width: parent.width; wrapMode: Text.WordWrap
                text: repair.info && repair.info.setup
                      ? qsTr("The game's files are fine: this is about the emulator or the console's setup.")
                      : qsTr("Your files were not changed. You can try again, or remove the game if it cannot be fixed.")
                color: Theme.textDim; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: repair.step === "confirm"
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("The files are deleted and cannot be recovered. Moving to the trash keeps them until you empty it.")
                color: Theme.warn; font.pixelSize: Theme.fontBody
            }
            Rectangle {                      // details: the emulator's last words
                visible: repair.step === "details"
                width: parent.width; height: Theme.px(520); radius: Theme.radiusSmall
                color: Theme.surface2; clip: true
                Flickable {
                    id: logView
                    anchors { fill: parent; margins: Theme.px(16) }
                    contentHeight: logText.paintedHeight
                    Component.onCompleted: contentY = Math.max(0, contentHeight - height)
                    Text {
                        id: logText
                        width: logView.width; wrapMode: Text.WrapAnywhere
                        text: repair.info ? (repair.info.emulator ? qsTr("Emulator: %1").arg(repair.info.emulator) + "\n" : "")
                                            + (repair.info.detail ? "» " + repair.info.detail + "\n\n" : "")
                                            + repair.info.log : ""
                        color: Theme.textDim; font.pixelSize: Theme.fontSmall; font.family: "monospace"
                    }
                }
            }

            Grid {
                id: buttons
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(20)
                columns: repair.actions.length > 3 ? 2 : repair.actions.length
                readonly property real slot: Math.min(Theme.px(repair.actions.length > 3 ? 620 : 420),
                    (body.width - spacing * (columns - 1)) / Math.max(1, columns))
                Repeater {
                    model: repair.actions
                    Rectangle {
                        required property string modelData
                        required property int index
                        readonly property bool on: repair.choice === index
                        width: buttons.slot; height: repair.actions.length > 3 ? Theme.px(72) : Theme.px(84)
                        radius: Theme.radiusSmall
                        color: on ? (repair.danger(modelData) ? Theme.danger : Theme.accent) : Theme.surface2
                        border.color: on ? color : (repair.danger(modelData) ? Theme.danger : Theme.border)
                        scale: on ? 1.05 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        Text {
                            anchors { fill: parent; leftMargin: Theme.px(16); rightMargin: Theme.px(16) }
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                            fontSizeMode: Text.HorizontalFit; minimumPixelSize: Theme.fontSmall
                            text: repair.label(parent.modelData)
                            color: parent.on ? Theme.bg : Theme.text
                            font.pixelSize: Theme.fontLarge; font.bold: true
                        }
                        MouseArea { anchors.fill: parent; onClicked: { repair.choice = parent.index; repair.press(parent.index) } }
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
