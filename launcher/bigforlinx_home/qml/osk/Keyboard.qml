// SPDX-License-Identifier: GPL-3.0-or-later
// The controller's on-screen keyboard for other programs (padmouse.py), in
// the style of the Steam Deck's: the launcher's keyboard with accents.
//   live (Xorg desktop): a strip at the bottom that never takes the focus;
//     every key is typed into the program at once.
//   compose (game mode, cage): cage gives a new window the focus, so the text
//     is written here first and typed into the browser when this closes.
// The controller arrives through command(): up/down/left/right move, a
// presses, b erases, y shifts, lb/rb move the text cursor (live), start
// sends; x or select close.
import QtQuick
import QtQuick.Window
import ".."
import "../components"

Window {
    id: w
    readonly property bool live: liveMode
    property bool address: false          // opened for the browser's address bar
    title: qsTr("Keyboard")
    color: "transparent"
    flags: live ? (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
                   | Qt.X11BypassWindowManagerHint)
                : (Qt.Window | Qt.FramelessWindowHint)
    visible: false
    width: live ? panel.width : Screen.width
    height: live ? panel.height : Screen.height
    x: live ? Math.round((Screen.width - width) / 2) : 0
    y: live ? Screen.height - height - Math.round(Screen.height * 0.03) : 0

    Component.onCompleted: Theme.scale = Math.max(0.6, Screen.height / 1080)

    function openKeyboard(forAddress) {
        address = forAddress === true
        preview.text = ""
        kb.mode = 0
        kb.row = 1
        kb.col = 0
        if (live) w.show()
        else w.showFullScreen()
    }
    function closeKeyboard() {
        w.hide()
        osk.hide()
    }
    function send(enter) {
        if (live) { if (enter) osk.key("Return"); return }
        const text = preview.text
        w.hide()
        osk.submit(text, enter)
    }
    function command(name) {
        switch (name) {
        case "up": kb.handle(Qt.Key_Up, ""); break
        case "down": kb.handle(Qt.Key_Down, ""); break
        case "left": kb.handle(Qt.Key_Left, ""); break
        case "right": kb.handle(Qt.Key_Right, ""); break
        case "a": kb.handle(Qt.Key_Return, ""); break
        case "b": kb.handle(Qt.Key_Backspace, ""); break
        case "y": kb.handle(Qt.Key_F2, ""); break
        case "lb": if (live) osk.key("Left"); break
        case "rb": if (live) osk.key("Right"); break
        case "start": send(w.live || w.address); break
        }
    }

    // compose: the page behind shows through where the compositor allows it
    Rectangle {
        anchors.fill: parent
        visible: !w.live
        color: Qt.rgba(0, 0, 0, 0.55)
    }

    Rectangle {
        id: panel
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: w.live ? 0 : Math.round(w.height * 0.04)
        width: kb.implicitWidth + Theme.px(48)
        height: col.implicitHeight + Theme.px(40)
        radius: Theme.radius
        color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.94)
        border.color: Theme.border

        Column {
            id: col
            anchors.centerIn: parent
            spacing: Theme.px(14)
            TextEntry {
                id: preview
                visible: !w.live
                width: kb.implicitWidth
                label: w.address ? qsTr("Address or search") : qsTr("Text to type")
                placeholder: w.address ? "duckduckgo.com" : ""
                current: true
            }
            OnScreenKeyboard {
                id: kb
                target: w.live ? null : preview
                accents: true
                showCursor: true
                focus: true
                okLabel: w.live ? "↵" : qsTr("Send")
                onTyped: (c) => osk.type(c)
                onErased: osk.key("BackSpace")
                onAccepted: w.send(true)
                onCancel: w.closeKeyboard()
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                color: Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontSmall }
                text: w.live
                      ? qsTr("A type · B erase · Y shift · LB/RB move the cursor · START Enter · X close")
                      : qsTr("A type · B erase · Y shift · START send · X close without sending")
            }
        }
    }
}
