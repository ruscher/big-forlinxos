// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls
import QtQuick.Window
import "."
import "components"
import "pages"

ApplicationWindow {
    id: win
    width: 1920
    height: 1080
    visible: true
    // While a game or app runs, hide the launcher: the compositor shows the
    // app, and the launcher stops rendering and polling (zero background cost).
    property bool windowed: Qt.application.arguments.indexOf("--windowed") >= 0
    visibility: runner.running ? Window.Hidden : (windowed ? Window.Windowed : Window.FullScreen)
    color: Theme.bg
    title: "Big ForlinxOS"
    font.family: Theme.font

    Component.onCompleted: {
        Theme.name = Qt.binding(() => settings.theme)
        Theme.animations = Qt.binding(() => settings.animations)
        Theme.scale = Qt.binding(() => Math.min(win.width / 1920, win.height / 1080) * settings.uiScale)
        system.setActive(true)
    }
    onVisibilityChanged: (v) => system.setActive(v !== Window.Hidden)

    // ---- background ---------------------------------------------------------
    Image {
        anchors.fill: parent
        source: "wallpaper.svg"
        sourceSize: Qt.size(win.width, win.height)
        fillMode: Image.PreserveAspectCrop
        visible: Theme.name === "dark" || Theme.name === "gamer"
        opacity: Theme.name === "gamer" ? 0.55 : 1
        asynchronous: true
        cache: true
    }
    Rectangle {
        anchors.fill: parent
        visible: Theme.name !== "dark" && Theme.name !== "gamer"
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.bg2 }
            GradientStop { position: 1; color: Theme.bg }
        }
    }

    // ---- layout ---------------------------------------------------------------
    TopBar {
        id: topBar
        anchors { left: parent.left; right: parent.right; top: parent.top }
        title: stack.currentItem && stack.currentItem.pageTitle !== undefined ? stack.currentItem.pageTitle : ""
        canGoBack: stack.depth > 1
    }

    StackView {
        id: stack
        anchors { left: parent.left; right: parent.right; top: topBar.bottom; bottom: hints.top }
        initialItem: HomePage {}
        focus: true
        pushEnter: Transition {
            ParallelAnimation {
                NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.normal }
                NumberAnimation { property: "x"; from: Theme.px(60); to: 0; duration: Theme.normal; easing.type: Easing.OutCubic }
            }
        }
        pushExit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.fast } }
        popEnter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.normal } }
        popExit: Transition {
            ParallelAnimation {
                NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.fast }
                NumberAnimation { property: "x"; from: 0; to: Theme.px(60); duration: Theme.fast }
            }
        }
    }

    HintBar {
        id: hints
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        hints: stack.currentItem && stack.currentItem.hints !== undefined ? stack.currentItem.hints : []
    }

    Toast { id: toast; z: 100 }
    PowerMenu { id: powerMenu; z: 90; anchors.fill: parent }
    Sounds { id: sounds }

    Connections {
        target: home
        function onToast(kind, message) { toast.show(kind, message) }
    }

    // ---- navigation -------------------------------------------------------------
    function open(page, props) {
        sounds.select()
        stack.push(Qt.resolvedUrl("pages/" + page + ".qml"), props || {})
    }
    function back() {
        if (powerMenu.opened) { powerMenu.close(); return }
        if (stack.depth > 1) { sounds.back(); stack.pop() }
    }
    function goHome() {
        powerMenu.close()
        while (stack.depth > 1) stack.pop(null, StackView.Immediate)
    }

    Shortcut { sequences: ["Esc", "Back", "Backspace"]; onActivated: win.back() }
    Shortcut { sequence: "Home"; onActivated: win.goHome() }
    Shortcut { sequences: ["Menu", "Ctrl+Q"]; onActivated: powerMenu.opened ? powerMenu.close() : powerMenu.open() }
    Shortcut { sequence: "F11"; onActivated: win.windowed = !win.windowed }
}
