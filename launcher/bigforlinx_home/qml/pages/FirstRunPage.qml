// SPDX-License-Identifier: GPL-3.0-or-later
// First-run wizard: welcome -> administrator password -> device name -> done.
// Shown over everything while firstRun.pending. The password step cannot be
// skipped: until it is set, nothing can administer the device.
import QtQuick
import ".."
import "../components"

FocusScope {
    id: wizard
    property int step: 0
    readonly property var stepNames: [qsTr("Welcome"), qsTr("Password"), qsTr("Device name"), qsTr("Ready")]
    property string finishError: ""

    function go(n) {
        sounds.select()
        step = n
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.bg2 }
            GradientStop { position: 1; color: Theme.bg }
        }
    }
    Image {
        anchors.fill: parent
        source: "../wallpaper.jpg"
        sourceSize: Qt.size(width, height)
        fillMode: Image.PreserveAspectCrop
        opacity: 0.45
        asynchronous: true
    }

    // ---- progress ---------------------------------------------------------------
    Row {
        id: progress
        anchors { top: parent.top; topMargin: Theme.px(36); horizontalCenter: parent.horizontalCenter }
        spacing: Theme.px(16)
        Repeater {
            model: wizard.stepNames
            Row {
                required property string modelData
                required property int index
                spacing: Theme.px(10)
                Rectangle {
                    width: Theme.px(36); height: width; radius: width / 2
                    color: index < wizard.step ? Theme.ok : (index === wizard.step ? Theme.accent : Theme.surface2)
                    Text {
                        anchors.centerIn: parent
                        text: index < wizard.step ? "✓" : (index + 1)
                        color: index <= wizard.step ? Theme.bg : Theme.textDim
                        font.pixelSize: Theme.fontSmall; font.bold: true
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: modelData
                    color: index === wizard.step ? Theme.text : Theme.textDim
                    font.pixelSize: Theme.fontSmall
                    font.bold: index === wizard.step
                }
                Rectangle {
                    visible: index < wizard.stepNames.length - 1
                    anchors.verticalCenter: parent.verticalCenter
                    width: Theme.px(40); height: Theme.px(2); color: Theme.border
                }
            }
        }
    }

    // ---- steps --------------------------------------------------------------------
    Loader {
        id: content
        anchors { top: progress.bottom; topMargin: Theme.px(28); bottom: hintBar.top
                  left: parent.left; right: parent.right; leftMargin: Theme.margin; rightMargin: Theme.margin }
        focus: true
        sourceComponent: [welcome, password, device, ready][wizard.step]
        onLoaded: item.forceActiveFocus()
    }

    Component {
        id: welcome
        FocusScope {
            Keys.onReturnPressed: wizard.go(1)
            Keys.onEnterPressed: wizard.go(1)
            Keys.onMenuPressed: wizard.go(1)
            Column {
                anchors.centerIn: parent
                spacing: Theme.px(28)
                Image {
                    anchors.horizontalCenter: parent.horizontalCenter
                    source: "../icons/logo.png"
                    sourceSize: Qt.size(Theme.px(180), Theme.px(180))
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Welcome to Big ForlinxOS")
                    color: Theme.text; font.pixelSize: Theme.fontHuge; font.bold: true
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Theme.px(1100)
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: qsTr("Games, streaming from your PC, media and a full desktop. Two quick steps and it is ready: an administrator password and a name for this device.")
                    color: Theme.textDim; font.pixelSize: Theme.fontLarge
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Use the controller or a keyboard. Press A or Enter to start.")
                    color: Theme.accent; font.pixelSize: Theme.fontBody
                }
            }
        }
    }

    Component {
        id: password
        FocusScope {
        Column {
            anchors.fill: parent
            spacing: Theme.px(18)
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Create the administrator password")
                color: Theme.text; font.pixelSize: Theme.fontTitle; font.bold: true
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.px(1100)
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: qsTr("Asked to install software, updates and change system settings. At least %1 characters.").arg(firstRun.minLength)
                color: Theme.textDim; font.pixelSize: Theme.fontBody
            }
            EntryForm {
                id: pwForm
                focus: true
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.px(1300)
                fields: [{label: qsTr("Password"), secret: true},
                         {label: qsTr("Confirm the password"), secret: true}]
                okLabel: qsTr("Save")
                onSubmitted: (v) => {
                    const err = firstRun.setPassword(v[0], v[1])
                    if (err) { pwForm.error = err; sounds.back() }
                    else wizard.go(2)
                }
            }
        }
        }
    }

    Component {
        id: device
        FocusScope {
        Column {
            anchors.fill: parent
            spacing: Theme.px(18)
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Name this device")
                color: Theme.text; font.pixelSize: Theme.fontTitle; font.bold: true
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.px(1100)
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: qsTr("It identifies it on your network (Remote Play, file sharing, SSH). Lowercase letters, digits and hyphens.")
                color: Theme.textDim; font.pixelSize: Theme.fontBody
            }
            EntryForm {
                id: nameForm
                focus: true
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.px(1300)
                allowSpace: false
                lowercase: true
                charFilter: /^[a-z0-9-]$/
                fields: [{label: qsTr("Device name"), text: firstRun.hostname}]
                okLabel: qsTr("Save")
                onSubmitted: (v) => {
                    const err = firstRun.setHostname(v[0])
                    if (err) { nameForm.error = err; sounds.back() }
                    else wizard.go(3)
                }
            }
        }
        }
    }

    Component {
        id: ready
        FocusScope {
            function done() {
                const err = firstRun.finish()
                if (err) { wizard.finishError = err; sounds.back() }
            }
            Keys.onReturnPressed: done()
            Keys.onEnterPressed: done()
            Keys.onMenuPressed: done()
            Column {
                anchors.centerIn: parent
                spacing: Theme.px(26)
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("All set!")
                    color: Theme.text; font.pixelSize: Theme.fontHuge; font.bold: true
                }
                Repeater {
                    model: [qsTr("Menu (≡) opens power, desktop mode and settings."),
                            qsTr("In a game, hold START for 3 seconds (or SELECT + START, or the guide button, for 1 second) to return here."),
                            qsTr("Change the password later in Settings › Administrator password.")]
                    Text {
                        required property string modelData
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "•  " + modelData
                        color: Theme.textDim; font.pixelSize: Theme.fontBody
                    }
                }
                Text {
                    visible: wizard.finishError !== ""
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "⚠  " + wizard.finishError
                    color: Theme.danger; font.pixelSize: Theme.fontBody
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Press A or Enter to start using it.")
                    color: Theme.accent; font.pixelSize: Theme.fontBody
                }
            }
        }
    }

    HintBar {
        id: hintBar
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        hints: wizard.step === 1 || wizard.step === 2
               ? [{btn: "A", text: qsTr("Type")}, {btn: "B", text: qsTr("Erase")}, {btn: "Y", text: qsTr("Shift")},
                  {btn: "X", text: qsTr("Space")}, {btn: "LB/RB", text: qsTr("Field")}, {btn: "MENU", text: qsTr("OK")}]
               : [{btn: "A", text: qsTr("Continue")}]
    }
}
