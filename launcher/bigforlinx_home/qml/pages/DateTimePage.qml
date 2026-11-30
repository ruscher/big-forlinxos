// SPDX-License-Identifier: GPL-3.0-or-later
// Settings > Date and time: the clock, internet time (NTP), the time zone,
// setting the clock by hand, 12/24 h. Controller only: A changes / opens,
// Left/Right toggle, B steps back (Main.qml asks handleBack first).
import QtQuick
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: view === "regions" ? qsTr("Time zone")
                              : view === "zones" ? qsTr("Time zone") + " · " + region.replace(/_/g, " ")
                              : view === "manual" ? qsTr("Set the clock")
                              : qsTr("Date and time")
    property var hints: view === "manual"
                        ? [{btn: "◀▶", text: qsTr("Field")}, {btn: "▲▼", text: qsTr("Change")},
                           {btn: "A", text: qsTr("Apply")}, {btn: "B", text: qsTr("Cancel")}]
                        : [{btn: "A", text: qsTr("Change")}, {btn: "B", text: qsTr("Back")}]
    focus: true
    property string view: "main"      // main | regions | zones | manual
    property string region: ""
    property date now: new Date()

    Component.onCompleted: { datetime.watch(true); list.forceActiveFocus() }
    Component.onDestruction: datetime.watch(false)
    Timer { interval: 1000; running: true; repeat: true; onTriggered: page.now = new Date() }

    function pretty(zone) {
        const parts = zone.split("/")
        return parts[parts.length - 1].replace(/_/g, " ") + (parts.length > 1 ? "  ·  " + parts[0] : "")
    }
    function clockText(d) {
        return Qt.formatDate(d, Qt.locale().dateFormat(Locale.ShortFormat)) + "  " +
               Qt.formatTime(d, settings.clock24h ? "HH:mm:ss" : "h:mm:ss AP")
    }

    // The model depends only on the view: a new array makes the ListView reset
    // the controller focus to the first row, so live texts (clock, status, the
    // zone's tick) are bound in the delegate and the main rows never change -
    // the third one is "Sync now" or "Set the clock by hand" by itself.
    readonly property var rows: {
        if (view === "regions")
            return datetime.regions().map(r => ({kind: "region", icon: "language", title: r.replace(/_/g, " "), data: r}))
        if (view === "zones")
            return datetime.zonesIn(region).map(z => ({kind: "zone", icon: "info",
                                                        title: z.split("/").slice(1).join(" / ").replace(/_/g, " "), data: z}))
        return [{kind: "clock", icon: "info"}, {kind: "ntp", icon: "wifi"}, {kind: "action", icon: "refresh"},
                {kind: "tz", icon: "language"}, {kind: "fmt", icon: "info"}]
    }
    function rowTitle(r) {
        switch (r.kind) {
        case "clock": return clockText(page.now)
        case "ntp": return qsTr("Set automatically from the internet")
        case "action": return !datetime.ntp ? qsTr("Set the clock by hand")
                             : datetime.synchronized ? qsTr("Synchronised") : qsTr("Waiting for the time servers")
        case "tz": return qsTr("Time zone")
        case "fmt": return qsTr("Clock format")
        }
        return r.title
    }
    function rowSubtitle(r) {
        switch (r.kind) {
        case "clock": return pretty(datetime.timezone)
        case "ntp": return qsTr("Time servers: NTP.br and pool.ntp.org")
        case "action": return !datetime.ntp ? ""
                             : datetime.synchronized && datetime.server ? qsTr("Server: %1").arg(datetime.server)
                             : qsTr("Needs the internet. The board keeps the time in its own clock meanwhile.")
        }
        return r.subtitle || ""
    }
    function rowValue(r) {
        switch (r.kind) {
        case "ntp": return datetime.ntp ? qsTr("On") : qsTr("Off")
        case "action": return datetime.ntp ? qsTr("Sync now") : qsTr("Change")
        case "region": return datetime.timezone.startsWith(r.data + "/") ? "✓" : ""
        case "zone": return r.data === datetime.timezone ? "✓" : ""
        case "tz": return pretty(datetime.timezone)
        case "fmt": return settings.clock24h ? "24h" : "12h"
        }
        return r.value || ""
    }

    function activate(r) {
        switch (r.kind) {
        case "ntp": datetime.setNtp(!datetime.ntp); break
        case "action": if (datetime.ntp) datetime.syncNow(); else openManual(); break
        case "tz": view = "regions"; list.currentIndex = Math.max(0, datetime.regions().indexOf(datetime.timezone.split("/")[0])); break
        case "region": region = r.data; view = "zones"
            list.currentIndex = Math.max(0, datetime.zonesIn(region).indexOf(datetime.timezone)); break
        case "zone": datetime.setTimezone(r.data); view = "main"; list.currentIndex = 0; break
        case "fmt": settings.set("clock24h", !settings.clock24h); break
        }
    }
    function handleBack() {
        if (view === "zones") { view = "regions"; return true }
        if (view === "regions" || view === "manual") { view = "main"; list.currentIndex = 0; list.forceActiveFocus(); return true }
        return false
    }

    // -- setting the clock by hand: day / month / year / hour / minute ---------------------
    property var fields: [1, 1, 2026, 0, 0]
    property int field: 0
    function openManual() {
        const d = new Date()
        fields = [d.getDate(), d.getMonth() + 1, d.getFullYear(), d.getHours(), d.getMinutes()]
        field = 0; view = "manual"; editor.forceActiveFocus()
    }
    function daysIn(month, year) { return new Date(year, month, 0).getDate() }
    function bump(d) {
        const f = fields.slice()
        const lim = [[1, daysIn(f[1], f[2])], [1, 12], [2000, 2099], [0, 23], [0, 59]][field]
        f[field] = f[field] + d > lim[1] ? lim[0] : f[field] + d < lim[0] ? lim[1] : f[field] + d
        f[0] = Math.min(f[0], daysIn(f[1], f[2]))
        fields = f
    }
    function two(n) { return (n < 10 ? "0" : "") + n }
    function applyManual() {
        const f = fields
        datetime.setDateTime(f[2] + "-" + two(f[1]) + "-" + two(f[0]) + " " + two(f[3]) + ":" + two(f[4]))
        view = "main"; list.currentIndex = 0; list.forceActiveFocus()
    }

    ListView {
        id: list
        visible: page.view !== "manual"
        anchors { fill: parent; leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(10) }
        spacing: Theme.px(12)
        clip: true
        model: page.rows
        keyNavigationEnabled: true
        highlightMoveDuration: Theme.fast
        delegate: ListRow {
            required property var modelData
            width: Math.min(list.width, Theme.px(1100))
            focus: ListView.isCurrentItem
            icon: modelData.icon
            title: page.rowTitle(modelData)
            subtitle: page.rowSubtitle(modelData)
            value: page.rowValue(modelData)
            onActivated: page.activate(modelData)
            onStepLeft: if (modelData.kind === "ntp" || modelData.kind === "fmt") page.activate(modelData)
            onStepRight: if (modelData.kind === "ntp" || modelData.kind === "fmt") page.activate(modelData)
        }
    }

    FocusScope {
        id: editor
        visible: page.view === "manual"
        anchors.fill: parent
        Keys.onPressed: (e) => {
            if (e.key === Qt.Key_Left) { page.field = (page.field + 4) % 5; sounds.move() }
            else if (e.key === Qt.Key_Right) { page.field = (page.field + 1) % 5; sounds.move() }
            else if (e.key === Qt.Key_Up) { page.bump(1); sounds.move() }
            else if (e.key === Qt.Key_Down) { page.bump(-1); sounds.move() }
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { sounds.select(); page.applyManual() }
            else return
            e.accepted = true
        }
        Column {
            anchors.centerIn: parent
            spacing: Theme.px(30)
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(18)
                Repeater {
                    model: 5
                    Rectangle {
                        required property int index
                        readonly property bool on: page.field === index
                        width: index === 2 ? Theme.px(220) : Theme.px(150); height: Theme.px(150)
                        radius: Theme.radiusSmall
                        color: on ? Theme.accent : Theme.surface2
                        border.color: on ? Theme.accent : Theme.border
                        Text {
                            anchors.centerIn: parent
                            text: parent.index === 2 ? page.fields[2] : page.two(page.fields[parent.index])
                            color: parent.on ? Theme.bg : Theme.text
                            font.pixelSize: Theme.fontTitle * 1.4; font.bold: true
                        }
                        Text {
                            anchors { top: parent.bottom; topMargin: Theme.px(8); horizontalCenter: parent.horizontalCenter }
                            text: [qsTr("day"), qsTr("month"), qsTr("year"), qsTr("hour"), qsTr("minute")][parent.index]
                            color: Theme.textDim; font.pixelSize: Theme.fontSmall
                        }
                    }
                }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                topPadding: Theme.px(30)
                text: qsTr("A: apply  ·  B: cancel")
                color: Theme.textDim; font.pixelSize: Theme.fontBody
            }
        }
    }
}
