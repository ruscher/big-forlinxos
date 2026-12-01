// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Window
import "."
import "components"
import "pages"

ApplicationWindow {
    id: win
    width: 1920
    height: 1080
    // While a game or app runs, hide the launcher: the compositor shows the
    // app, and the launcher stops rendering and polling (zero background cost).
    property bool windowed: Qt.application.arguments.indexOf("--windowed") >= 0
    visibility: runner.running ? Window.Hidden : (windowed ? Window.Windowed : Window.FullScreen)
    color: Theme.bg
    // the first-run wizard keeps the keyboard focus while it is open (pages
    // behind it try to take it when they are created)
    onActiveFocusItemChanged: {
        if (welcome.shown && !welcome.activeFocus)
            Qt.callLater(() => { if (welcome.shown) welcome.forceActiveFocus() })
        else if (firstRunLoader.active && firstRunLoader.item && !firstRunLoader.item.activeFocus)
            Qt.callLater(() => { if (firstRunLoader.item) firstRunLoader.item.forceActiveFocus() })
        else if (choicePrompt.shown && !choicePrompt.activeFocus)
            Qt.callLater(() => { if (choicePrompt.shown) choicePrompt.forceActiveFocus() })
        else if (mediaPrompt.shown && !mediaPrompt.activeFocus)
            Qt.callLater(() => { if (mediaPrompt.shown) mediaPrompt.forceActiveFocus() })
    }
    title: "Big ForlinxOS"
    font.family: Theme.font

    Component.onCompleted: {
        Theme.name = Qt.binding(() => settings.theme)
        Theme.animations = Qt.binding(() => settings.animations)
        Theme.scale = Qt.binding(() => Math.min(win.width / 1920, win.height / 1080) * settings.uiScale)
        system.setActive(true)
        knownPads = gamepads.names
        if (welcomeAllowed && settings.welcome && !firstRun.pending) welcome.show()
        else Qt.callLater(win.homeReveal)
    }
    // the home screen plays its entry animation when this fires
    signal homeReveal()
    onVisibilityChanged: (v) => system.setActive(v !== Window.Hidden)

    // ---- background ---------------------------------------------------------
    Item {
        id: bgLayer
        anchors.fill: parent
        Image {
            anchors.fill: parent
            source: "wallpaper.jpg"
            sourceSize: Qt.size(win.width, win.height)
            fillMode: Image.PreserveAspectCrop
            visible: Theme.name === "dark" || Theme.name === "gamer"
            opacity: Theme.name === "gamer" ? 0.55 : 1
            asynchronous: true
            cache: true
        }
        // the honeycomb is high-contrast: shade the top (greeting, title) and the
        // bottom (hints) so small text stays readable; the middle stays vivid
        Rectangle {
            anchors.fill: parent
            visible: Theme.name === "dark" || Theme.name === "gamer"
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.62) }
                GradientStop { position: 0.32; color: Qt.rgba(0, 0, 0, 0.30) }
                GradientStop { position: 0.72; color: Qt.rgba(0, 0, 0, 0.30) }
                GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.66) }
            }
        }
        Rectangle {
            anchors.fill: parent
            visible: Theme.name !== "dark" && Theme.name !== "gamer"
            gradient: Gradient {
                GradientStop { position: 0; color: Theme.bg2 }
                GradientStop { position: 1; color: Theme.bg }
            }
        }
    }
    // Frosted copy of the background for the glass cards (Tile.qml): drawn at
    // a quarter of the size and blurred. The background is static, so this is
    // rendered again only when it changes (theme, window size).
    ShaderEffectSource {
        id: bgSmall
        sourceItem: bgLayer
        textureSize: Qt.size(Math.max(1, Math.round(win.width / 4)), Math.max(1, Math.round(win.height / 4)))
        visible: false
    }
    MultiEffect {
        id: frostFx
        width: Math.max(1, Math.round(win.width / 4))
        height: Math.max(1, Math.round(win.height / 4))
        source: bgSmall
        autoPaddingEnabled: false
        blurEnabled: true
        blur: 1.0
        blurMax: 10
        brightness: 0.04
    }
    ShaderEffectSource {
        id: frostTex
        sourceItem: frostFx
        hideSource: true
        visible: false
    }
    readonly property var frost: frostTex
    // last pointer position seen by a card (hover focus needs real movement)
    property var lastPointer: null

    // Dynamic backdrop for pages that provide one (backdropKey/Tint/Art/Label):
    // fades over the static wallpaper, behind the top bar too
    readonly property var page: stack.currentItem
    // high contrast: no decorative backdrop (black stays black)
    readonly property bool pageBackdrop: page !== null && page.backdropKey !== undefined && Theme.name !== "contrast"
    Backdrop {
        anchors.fill: parent
        visible: opacity > 0
        opacity: win.pageBackdrop ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.mPage } }
        key: win.pageBackdrop ? win.page.backdropKey : ""
        tint: win.pageBackdrop ? win.page.backdropTint : Theme.accent
        art: win.pageBackdrop ? win.page.backdropArt : ""
        label: win.pageBackdrop ? win.page.backdropLabel : ""
    }
    // selection memory per page (e.g. the console and game last chosen)
    property var nav: ({})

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
        // behind the first-run wizard nothing may take the keyboard focus
        enabled: !firstRunLoader.active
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

    // First-run wizard: over everything until the administrator password exists
    Loader {
        id: firstRunLoader
        anchors.fill: parent
        z: 200
        active: firstRun.pending
        source: "pages/FirstRunPage.qml"
        onLoaded: item.forceActiveFocus()
        onActiveChanged: if (!active) Qt.callLater(() => stack.currentItem ? stack.currentItem.forceActiveFocus() : stack.forceActiveFocus())
    }
    // B / Backspace erase text in forms instead of going back
    readonly property bool textEntryActive: firstRunLoader.active
        || (stack.currentItem !== null && stack.currentItem.textEntry === true)

    // "Look for games on this device?" - asked on every storage device plugged in
    MediaPrompt {
        id: mediaPrompt
        anchors.fill: parent
        z: 250
        // never under the welcome screen: the A pressed there would answer it unseen
        suspended: firstRunLoader.active || welcome.shown
        onShownChanged: {
            if (shown) forceActiveFocus()
            else Qt.callLater(() => stack.currentItem ? stack.currentItem.forceActiveFocus() : stack.forceActiveFocus())
        }
    }

    // Smart Game Repair: a game did not start (shown when the launcher is back)
    RepairPrompt {
        id: repairPrompt
        anchors.fill: parent
        z: 260
        onShownChanged: {
            if (shown) forceActiveFocus()
            else Qt.callLater(() => mediaPrompt.shown ? mediaPrompt.forceActiveFocus()
                                   : stack.currentItem ? stack.currentItem.forceActiveFocus() : stack.forceActiveFocus())
        }
    }
    Connections {
        target: home
        function onRepairNeeded(info) { repairPrompt.open(info) }
        function onGameEnded(path) { win.showGame(path) }
    }

    // a question with a few answers (a game's options, "delete for good?"...)
    ChoicePrompt {
        id: choicePrompt
        anchors.fill: parent
        z: 270
        onShownChanged: {
            if (shown) forceActiveFocus()
            else Qt.callLater(() => repairPrompt.shown ? repairPrompt.forceActiveFocus()
                                   : mediaPrompt.shown ? mediaPrompt.forceActiveFocus()
                                   : stack.currentItem ? stack.currentItem.forceActiveFocus() : stack.forceActiveFocus())
        }
    }
    // opts: {title, subtitle, text, warning, icon, actions: [{id, label, danger, detail}], choice}
    function ask(opts, callback) { choicePrompt.ask(opts, callback) }

    Toast { id: toast; z: 300 }

    // Welcome screen: over everything when the launcher starts
    WelcomeOverlay {
        id: welcome
        anchors.fill: parent
        z: 450
        onDismissed: {
            win.homeReveal()
            // a storage prompt waiting behind the welcome screen gets the controller first
            Qt.callLater(() => mediaPrompt.shown ? mediaPrompt.forceActiveFocus()
                                : stack.currentItem ? stack.currentItem.forceActiveFocus() : stack.forceActiveFocus())
        }
    }

    // controllers plugged in / removed (gamepad.py rescans every 2 s)
    property var knownPads: []
    Connections {
        target: gamepads
        function onDevicesChanged() {
            const now = gamepads.names
            for (const n of now) if (win.knownPads.indexOf(n) < 0) toast.show("ok", qsTr("Controller connected: %1").arg(n))
            for (const n of win.knownPads) if (now.indexOf(n) < 0) toast.show("warn", qsTr("Controller disconnected: %1").arg(n))
            win.knownPads = now
        }
    }

    // TV first: the pointer fades out after 10 s without mouse movement and
    // is back at once when the mouse moves (clicks pass through untouched).
    // A system cursor can only be shown or hidden, so over the launcher it is
    // always blank and this one is drawn in its place.
    MouseArea {
        id: pointer
        anchors.fill: parent
        z: 1000
        acceptedButtons: Qt.NoButton
        hoverEnabled: true
        cursorShape: Qt.BlankCursor
        // the first position is where the pointer already was (the window
        // appearing under it): only real movement shows it
        property point last: Qt.point(-1, -1)
        onPositionChanged: (m) => {
            const moved = last.x >= 0 && (Math.abs(m.x - last.x) > 1 || Math.abs(m.y - last.y) > 1)
            last = Qt.point(m.x, m.y)
            arrow.x = m.x; arrow.y = m.y
            if (!moved) return
            pointerFade.stop()
            arrow.opacity = 1
            pointerIdle.restart()
        }
        Timer { id: pointerIdle; interval: 10000; onTriggered: pointerFade.start() }
        NumberAnimation { id: pointerFade; target: arrow; property: "opacity"; to: 0; duration: 900; easing.type: Easing.InOutQuad }
    }
    Image {
        id: arrow
        z: 1001
        width: Math.round(24 * Math.max(1, win.height / 1080)); height: Math.round(width * 1.5)
        source: "cursor.svg"
        sourceSize: Qt.size(width, height)
        opacity: 0
        visible: opacity > 0
    }
    ControlCenter { id: controlCenter; z: 90; anchors.fill: parent }
    Sounds { id: sounds }

    Connections {
        target: home
        function onToast(kind, message) { toast.show(kind, message) }
    }
    // a device started pairing with this console (Moonlight shows a PIN):
    // ask for it on the TV, wherever the person is in the launcher
    Connections {
        target: share
        function onPinRequested(device, address) {
            if (win.page && win.page.pinEntry) return
            win.open("RemoteEntryPage", {mode: "pin", device: device, address: address})
        }
    }

    // ---- navigation -------------------------------------------------------------
    function open(page, props) {
        sounds.select()
        stack.push(Qt.resolvedUrl("pages/" + page + ".qml"), props || {})
    }
    function back() {
        if (controlCenter.opened) { controlCenter.close(); return }
        // a page with views of its own (Storage and games) steps back inside first
        if (stack.currentItem && stack.currentItem.handleBack && stack.currentItem.handleBack()) { sounds.back(); return }
        if (stack.depth > 1) { sounds.back(); stack.pop() }
    }
    function goHome() {
        controlCenter.close()
        while (stack.depth > 1) stack.pop(null, StackView.Immediate)
    }
    // a game closed: the launcher comes back in Games, on that game, wherever
    // it was started from (home screen, search, store...)
    function showGame(path) {
        controlCenter.close()
        if (stack.currentItem && stack.currentItem.showGame) { stack.currentItem.showGame(path); return }
        while (stack.depth > 1) stack.pop(null, StackView.Immediate)
        stack.push(Qt.resolvedUrl("pages/GamesPage.qml"), {focusPath: path}, StackView.Immediate)
    }

    // Qt.ApplicationShortcut: the launcher is the session's only window. With
    // the default (WindowShortcut) these keys - B, Guide and START on a
    // controller - did nothing whenever the window was not the active one
    // (e.g. a game that did not hand the focus back; also under Xvfb).
    Shortcut { context: Qt.ApplicationShortcut; sequences: ["Esc", "Back", "Backspace"]; enabled: !win.textEntryActive && !mediaPrompt.shown && !repairPrompt.shown && !choicePrompt.shown && !welcome.shown; onActivated: win.back() }
    Shortcut { context: Qt.ApplicationShortcut; sequence: "Home"; enabled: !firstRunLoader.active && !mediaPrompt.shown && !choicePrompt.shown && !welcome.shown; onActivated: win.goHome() }
    Shortcut { context: Qt.ApplicationShortcut; sequences: ["Menu", "Ctrl+Q"]; enabled: !firstRunLoader.active && !mediaPrompt.shown && !choicePrompt.shown && !welcome.shown
               onActivated: controlCenter.opened ? controlCenter.close() : controlCenter.open() }
    Shortcut { context: Qt.ApplicationShortcut; sequence: "F11"; onActivated: win.windowed = !win.windowed }
}
