// SPDX-License-Identifier: GPL-3.0-or-later
// Settings > Controllers: every connected controller, with a live button
// test, an assistant that maps its buttons one by one, and a way back to
// the default. A saved mapping becomes a virtual Xbox 360 controller that
// every emulator understands (padmapd).
// While testing/mapping the controller does not move the menus: the test
// ends holding B, the assistant skips a step after a few seconds, and its
// last screen saves with A or discards with B. Keyboard and mouse work too.
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: controllers.mode === "" ? qsTr("Controllers") : controllers.deviceName
    property var hints: controllers.mode === "" ? [{btn: "A", text: qsTr("Open")}, {btn: "B", text: qsTr("Back")}] : []
    focus: true
    Component.onCompleted: { controllers.refresh(); list.forceActiveFocus() }
    Component.onDestruction: controllers.stop()

    // controllers come and go (Bluetooth, USB): the list follows by itself
    Timer {
        interval: 2500; repeat: true
        running: controllers.mode === ""
        onTriggered: controllers.refresh()
    }

    function handleBack() {
        if (controllers.mode !== "") { controllers.stop(); return true }
        return false
    }

    readonly property var rows: {
        const out = []
        for (const d of controllers.devices) {
            out.push({kind: "device", icon: "pad", title: d.name,
                      subtitle: d.custom ? qsTr("Your own buttons, in every game and emulator") : qsTr("Default buttons"),
                      value: d.custom ? qsTr("Custom") : qsTr("Default"), data: d})
            out.push({kind: "test", icon: "play", title: "    " + qsTr("Test the buttons"), subtitle: "", value: "", data: d})
            out.push({kind: "wizard", icon: "settings", title: "    " + qsTr("Set up the buttons"),
                      subtitle: qsTr("Press each button when asked; saved for every emulator"), value: "", data: d})
            if (d.custom)
                out.push({kind: "reset", icon: "refresh", title: "    " + qsTr("Back to the default buttons"),
                          subtitle: "", value: "", data: d})
        }
        for (const w of controllers.wrongMode)
            out.push({kind: "none", icon: "info", title: qsTr("%1 controller in a mode Linux cannot use").arg(w),
                      subtitle: qsTr("Switch its mode: usually hold HOME with A, B, X or Y for a few seconds (see its manual) until it shows up here."),
                      value: ""})
        if (controllers.devices.length === 0 && controllers.wrongMode.length === 0)
            out.push({kind: "none", icon: "info", title: qsTr("No controller connected"),
                      subtitle: qsTr("Connect a controller by USB or Bluetooth."), value: ""})

        // ---- virtual controllers: made by software, not plugged in ----
        out.push({kind: "header", icon: "pad", title: qsTr("Virtual controllers"),
                  subtitle: qsTr("Made by the system: your saved buttons, and the players of Share this console"), value: ""})
        for (const v of controllers.virtualPads)
            out.push({kind: "virtual", icon: "pad", title: "    " + v.name,
                      subtitle: page.kindText(v.kind) + " · " + (v.lastInput ? qsTr("last used %1") : qsTr("created %1")).arg(page.when(v.last)),
                      value: v.active ? qsTr("Active") : qsTr("Inactive"), active: v.active, data: v})
        if (controllers.virtualPads.length === 0)
            out.push({kind: "none", icon: "info", title: "    " + qsTr("No virtual controller now"), subtitle: "", value: ""})
        for (const m of controllers.savedMappings)
            out.push({kind: "saved", icon: "settings", title: "    " + qsTr("Saved buttons: %1").arg(m.name),
                      subtitle: (m.connected ? qsTr("Controller connected") : qsTr("Controller not connected")) + " · " + qsTr("saved %1").arg(page.when(m.saved)),
                      value: m.connected ? qsTr("Active") : qsTr("Inactive"), active: m.connected, data: m})
        out.push({kind: "restart", icon: "refresh", title: qsTr("Delete all and reconnect"),
                  subtitle: qsTr("Removes every virtual controller; only the controllers really connected come back"),
                  value: controllers.restarting ? qsTr("Working…") : ""})
        out.push({kind: "none", icon: "info", title: qsTr("Disconnected and connected again, a controller is created again"),
                  subtitle: qsTr("Its virtual controller comes back by itself; saved buttons stay until you delete them."), value: ""})
        return out
    }
    function kindText(k) {
        return k === "padmap" ? qsTr("Your saved buttons (Xbox 360 twin)")
             : k === "sunshine" ? qsTr("Remote player (Share this console)") : qsTr("Made by another program")
    }
    function when(ts) {
        return ts > 0 ? new Date(ts * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat) : "—"
    }
    function activate(r) {
        if (r.kind === "test") controllers.startTest(r.data.key)
        else if (r.kind === "wizard") controllers.startWizard(r.data.key)
        else if (r.kind === "reset") controllers.resetMapping(r.data.key)
        else if (r.kind === "virtual") {
            const v = r.data
            win.ask({title: qsTr("Delete this virtual controller?"), subtitle: v.name + " · " + kindText(v.kind), icon: "pad",
                     text: v.kind === "padmap" ? qsTr("It carries the buttons you saved for a controller. Deleting it deletes those buttons: that controller goes back to its default buttons.")
                         : v.kind === "sunshine" ? qsTr("Sunshine cannot drop one remote player: their controllers are all freed together, and whoever plays over the network connects again.")
                         : qsTr("Another program made it: the controller services start over and only what is really connected comes back."),
                     actions: [{id: "yes", label: qsTr("Delete"), danger: true}, {id: "cancel", label: qsTr("Cancel")}], choice: 1},
                    (id) => { if (id === "yes") controllers.removeVirtual(v.path) })
        } else if (r.kind === "saved") {
            const m = r.data
            win.ask({title: qsTr("Delete the saved buttons?"), subtitle: m.name, icon: "settings",
                     text: qsTr("The controller goes back to its default buttons. You can set them up again at any time."),
                     actions: [{id: "yes", label: qsTr("Delete"), danger: true}, {id: "cancel", label: qsTr("Cancel")}], choice: 1},
                    (id) => { if (id === "yes") controllers.forgetMapping(m.key) })
        } else if (r.kind === "restart" && !controllers.restarting) {
            win.ask({title: qsTr("Delete all virtual controllers and reconnect?"), icon: "refresh",
                     text: qsTr("Every virtual controller is removed and made again only for the controllers connected now. Saved buttons are kept. Whoever plays over the network connects again."),
                     warning: qsTr("Disconnected and connected again, a controller is created again."),
                     actions: [{id: "yes", label: qsTr("Delete all and reconnect"), danger: true}, {id: "cancel", label: qsTr("Cancel")}], choice: 1},
                    (id) => { if (id === "yes") controllers.restartAll() })
        }
    }

    // what the assistant asks for each part
    function prompt(t) {
        switch (t) {
        case "a": return qsTr("Press A - the bottom face button")
        case "b": return qsTr("Press B - the right face button")
        case "x": return qsTr("Press X - the left face button")
        case "y": return qsTr("Press Y - the top face button")
        case "dpup": return qsTr("Press UP on the d-pad")
        case "dpdown": return qsTr("Press DOWN on the d-pad")
        case "dpleft": return qsTr("Press LEFT on the d-pad")
        case "dpright": return qsTr("Press RIGHT on the d-pad")
        case "lb": return qsTr("Press the left shoulder button (LB / L1)")
        case "rb": return qsTr("Press the right shoulder button (RB / R1)")
        case "lt": return qsTr("Pull the left trigger (LT / L2)")
        case "rt": return qsTr("Pull the right trigger (RT / R2)")
        case "back": return qsTr("Press Select / Back / Share")
        case "start": return qsTr("Press Start / Menu / Options")
        case "guide": return qsTr("Press the Home / Guide / PS button")
        case "ls": return qsTr("Click the left stick (L3)")
        case "rs": return qsTr("Click the right stick (R3)")
        case "lx": return qsTr("Push the left stick to the RIGHT")
        case "ly": return qsTr("Push the left stick DOWN")
        case "rx": return qsTr("Push the right stick to the RIGHT")
        case "ry": return qsTr("Push the right stick DOWN")
        }
        return ""
    }
    function partName(t) {
        const n = {a: "A", b: "B", x: "X", y: "Y", lb: "LB", rb: "RB", lt: "LT", rt: "RT", back: "Select",
                   start: "Start", guide: "Home", ls: "L3", rs: "R3", dpup: "▲", dpdown: "▼", dpleft: "◀",
                   dpright: "▶", lx: qsTr("left stick"), ly: qsTr("left stick"), rx: qsTr("right stick"), ry: qsTr("right stick")}
        return n[t] || t
    }

    // ---- list ----
    ListView {
        id: list
        visible: controllers.mode === ""
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(20); bottomMargin: Theme.px(20) }
        spacing: Theme.px(12)
        clip: true
        focus: controllers.mode === ""
        model: page.rows
        keyNavigationEnabled: true
        highlightMoveDuration: Theme.normal
        delegate: ListRow {
            width: list.width
            icon: modelData.icon
            title: modelData.title
            subtitle: modelData.subtitle
            value: modelData.value
            valueColor: (modelData.kind === "device" && modelData.data.custom) || modelData.active === true ? Theme.ok : Theme.textDim
            opacity: modelData.kind === "header" ? 0.9 : 1
            focus: ListView.isCurrentItem
            onActivated: page.activate(modelData)
            MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = index; page.activate(modelData) } }
        }
        footer: Text {
            width: list.width
            topPadding: Theme.px(24)
            wrapMode: Text.WordWrap
            color: Theme.textDim
            font { family: Theme.font; pixelSize: Theme.fontSmall }
            text: qsTr("A controller with its own buttons is seen by the games as an Xbox 360 controller with your layout: RetroArch, PPSSPP, Moonlight and the other emulators use it with no further setup.")
        }
    }

    // ---- test / assistant / review ----
    FocusScope {
        id: live
        anchors.fill: parent
        visible: controllers.mode !== ""
        focus: controllers.mode !== ""
        onVisibleChanged: if (visible) forceActiveFocus(); else list.forceActiveFocus()
        // keyboard (the controller is being read by the screen itself)
        Keys.onPressed: (e) => {
            if (controllers.mode === "wizard") {
                if (e.key === Qt.Key_Right || e.key === Qt.Key_Tab) { controllers.skip(); e.accepted = true }
                else if (e.key === Qt.Key_Left || e.key === Qt.Key_Backspace) { controllers.previous(); e.accepted = true }
            } else if (controllers.mode === "review" && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) {
                controllers.save(); e.accepted = true
            }
        }

        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: Theme.px(10)
            spacing: Theme.px(14)
            width: parent.width - 2 * Theme.margin

            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                color: Theme.text
                wrapMode: Text.WordWrap
                font { family: Theme.font; pixelSize: Theme.fontHuge * 0.62; weight: Font.Bold }
                text: controllers.mode === "test" ? qsTr("Press any button or move the sticks")
                    : controllers.mode === "review" ? qsTr("Done! Try your buttons")
                    : page.prompt(controllers.target)
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                color: controllers.message.startsWith("used:") ? Theme.warn : Theme.textDim
                font { family: Theme.font; pixelSize: Theme.fontBody }
                text: controllers.mode === "wizard"
                      ? (controllers.message.startsWith("used:")
                         ? qsTr("That is already %1 - press another one").arg(page.partName(controllers.message.slice(5)))
                         : qsTr("Step %1 of %2 · no such button? wait and it is skipped").arg(controllers.step + 1).arg(controllers.steps))
                      : controllers.mode === "review" ? qsTr("A saves these buttons for every game · B discards them")
                      : qsTr("Hold B for 2 seconds to leave")
            }
            // the assistant's countdown / the test's exit hold
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.px(520); height: Theme.px(8); radius: height / 2
                color: Qt.rgba(Theme.text.r, Theme.text.g, Theme.text.b, 0.12)
                visible: controllers.mode !== "review"
                Rectangle {
                    height: parent.height; radius: parent.radius
                    width: parent.width * (controllers.mode === "wizard" ? controllers.remaining : controllers.exitHold)
                    color: controllers.mode === "wizard" ? Theme.accent : Theme.danger
                }
            }
        }

        ControllerDiagram {
            id: diagram
            anchors.centerIn: parent
            anchors.verticalCenterOffset: Theme.px(60)
            width: Math.min(implicitWidth, parent.width - 2 * Theme.margin)
            state: controllers.state
            highlight: controllers.target
            mapped: controllers.mode === "wizard" ? controllers.mapped : []
        }

        // mouse / keyboard actions (the controller itself is under test)
        Row {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(20) }
            spacing: Theme.px(16)
            Repeater {
                model: controllers.mode === "wizard"
                       ? [{id: "prev", text: qsTr("Previous step") + "  ←"}, {id: "skip", text: qsTr("Skip") + "  →"}, {id: "stop", text: qsTr("Cancel") + "  Esc"}]
                       : controllers.mode === "review"
                         ? [{id: "save", text: qsTr("Save") + "  ↵"}, {id: "stop", text: qsTr("Discard") + "  Esc"}]
                         : [{id: "stop", text: qsTr("Leave the test") + "  Esc"}]
                Rectangle {
                    height: Theme.px(52); width: label.implicitWidth + Theme.px(40); radius: height / 2
                    color: mouse.containsMouse ? Theme.surface2 : Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, 0.8)
                    border.color: modelData.id === "save" ? Theme.ok : Theme.border
                    Text {
                        id: label
                        anchors.centerIn: parent
                        text: modelData.text
                        color: Theme.text
                        font { family: Theme.font; pixelSize: Theme.fontSmall; weight: Font.DemiBold }
                    }
                    MouseArea {
                        id: mouse
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: {
                            if (modelData.id === "prev") controllers.previous()
                            else if (modelData.id === "skip") controllers.skip()
                            else if (modelData.id === "save") controllers.save()
                            else controllers.stop()
                        }
                    }
                }
            }
        }
    }
}
