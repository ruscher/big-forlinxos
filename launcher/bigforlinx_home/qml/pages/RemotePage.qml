// SPDX-License-Identifier: GPL-3.0-or-later
// Big Remote Play hub: play the games of a PC (Moonlight, decoded by the
// RK3576 video engine), private networks to play from anywhere (Tailscale,
// ZeroTier - Big Remote Play's backend), the phone app, stream quality, and
// the honest state of sharing this console.
//
// Sections are pills (LB/RB, or Up from the list); the list on the left holds
// the actions, the panel on the right the details and QR codes. Every state
// shown comes from the system (remoteplay / home); nothing is simulated.
import QtQuick
import QtQuick.Layouts
import ".."
import "../components"

FocusScope {
    id: page
    property string pageTitle: qsTr("Remote Play")
    property var hints: row === "pills"
        ? [{btn: "LB/RB", text: qsTr("Section")}, {btn: "A", text: qsTr("Open")}, {btn: "B", text: qsTr("Back")}]
        : [{btn: "A", text: qsTr("Select")}, {btn: "LB/RB", text: qsTr("Section")}, {btn: "B", text: qsTr("Back")}]
    focus: true

    readonly property var sections: [
        {id: "pc", name: qsTr("Play from a PC")},
        {id: "net", name: qsTr("Private network")},
        {id: "phone", name: qsTr("Phone")},
        {id: "quality", name: qsTr("Quality")},
        {id: "share", name: qsTr("Share this console")}
    ]
    property int section: 0
    property string row: "list"
    readonly property string sid: sections[section].id

    Component.onCompleted: {
        home.refreshHosts()
        remoteplay.refresh()
        share.refresh()
        const mem = win.nav.remote
        if (mem !== undefined) section = mem
        list.forceActiveFocus()
    }
    Component.onDestruction: win.nav.remote = section

    // a privileged step stopped for the password: ask it with the TV keyboard
    Connections {
        target: remoteplay
        function onChanged() {
            if (remoteplay.needsPassword && win.page === page)
                win.open("RemoteEntryPage", {mode: "password"})
        }
    }

    function setSection(i) {
        if (i < 0 || i >= sections.length || i === section) return
        section = i
        sounds.move()
        list.currentIndex = 0
    }
    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_PageUp) { setSection(section - 1); e.accepted = true }
        else if (e.key === Qt.Key_PageDown) { setSection(section + 1); e.accepted = true }
        else if (row === "pills") {
            if (e.key === Qt.Key_Left) setSection(section - 1)
            else if (e.key === Qt.Key_Right) setSection(section + 1)
            else if (e.key === Qt.Key_Down || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                row = "list"; list.forceActiveFocus()
            } else return
            e.accepted = true
        }
    }

    // ---- data for each section ---------------------------------------------------
    readonly property var profileNames: ({
        economy: qsTr("Economy"), balanced: qsTr("Balanced"), recommended: qsTr("Recommended"),
        high: qsTr("High quality"), ultra: qsTr("Ultra"), cinema: qsTr("Cinema")
    })
    function profileIndex() {
        for (let i = 0; i < home.streamProfiles.length; i++)
            if (home.streamProfiles[i].id === settings.streamProfile) return i
        return 2
    }
    function cycleProfile(step) {
        const n = home.streamProfiles.length
        settings.set("streamProfile", home.streamProfiles[(profileIndex() + step + n) % n].id)
    }
    function describe(p) {
        return (p.h >= 2160 ? "4K" : p.h + "p") + " · " + p.fps + " FPS · " + (p.kbps / 1000) + " Mbps"
    }
    readonly property var ts: remoteplay.tailscale
    readonly property var zt: remoteplay.zerotier
    function tsState() {
        switch (ts.state) {
        case "missing": return qsTr("Not installed")
        case "off": return qsTr("Off")
        case "connected": return qsTr("Connected")
        case "needs_authentication": return qsTr("Waiting for sign-in")
        case "needs_authorization": return qsTr("Waiting for approval")
        case "connecting": return qsTr("Connecting…")
        case "disconnected": return qsTr("Paused")
        default: return qsTr("On")
        }
    }

    readonly property var rows: {
        // re-evaluated whenever the sources change
        home.hosts; ts; zt; remoteplay.busy; settings.streamProfile
        const r = []
        switch (sid) {
        case "pc":
            for (const h of home.hosts) {
                if (!h.paired) {
                    r.push({icon: "remote", title: h.name, subtitle: h.address + " · " + qsTr("Not paired"), act: "pair"})
                    continue
                }
                const apps = h.apps && h.apps.length ? h.apps : ["Desktop"]
                for (const a of apps)
                    r.push({icon: a === "Desktop" ? "desktop" : "games", title: a === "Desktop" ? qsTr("%1 — desktop").arg(h.name) : a,
                            subtitle: h.name + " · " + h.address, act: "stream", host: h.address, app: a})
            }
            r.push({icon: "refresh", title: home.appAvailable("remoteplay") ? qsTr("Pair a computer with Big Remote Play") : qsTr("Pair a computer with Moonlight"),
                    subtitle: qsTr("Find PCs on your network, enter the PIN on the PC"), act: "pair"})
            r.push({icon: "ethernet", title: qsTr("Add a computer by address"),
                    subtitle: qsTr("IPv4, IPv6 or name, and the port: for PCs the search does not find"), act: "add-host"})
            r.push({icon: "play", title: qsTr("Open Moonlight"), subtitle: qsTr("Full Moonlight interface: apps, settings, statistics"), act: "moonlight"})
            break
        case "net":
            if (!remoteplay.available) {
                r.push({icon: "info", title: qsTr("Big Remote Play is not installed"), subtitle: qsTr("Package: big-remote-play"), act: ""})
                break
            }
            r.push({icon: "wifi", title: "Tailscale", value: page.tsState(),
                    subtitle: ts.state === "connected" ? (ts.address + (ts.network ? " · " + ts.network : ""))
                            : qsTr("Play from anywhere: sign in with a QR code on your phone"),
                    act: ts.state === "connected" ? "ts-pause" : (ts.state === "missing" ? "" : "ts-connect")})
            if (ts.running)
                r.push({icon: "power", title: qsTr("Turn Tailscale off"), subtitle: qsTr("The service stops; it no longer starts with the console"), act: "ts-off"})
            r.push({icon: "ethernet", title: "ZeroTier", value: zt.state === "missing" ? qsTr("Not installed") : (zt.running ? qsTr("On") : qsTr("Off")),
                    subtitle: zt.running ? (zt.node ? qsTr("This console: %1").arg(zt.node) : "") : qsTr("Join a friend's network with its network ID"),
                    act: zt.state === "missing" ? "" : (zt.running ? "zt-off" : "zt-on")})
            if (zt.running && zt.needsAccess)
                r.push({icon: "lock", title: qsTr("Let the console manage ZeroTier"), subtitle: qsTr("Asks the administrator password once"), act: "zt-allow"})
            if (zt.state !== "missing")
                r.push({icon: "search", title: qsTr("Join a ZeroTier network"), subtitle: qsTr("Type the 16-character network ID"), act: "zt-join"})
            for (const n of (zt.networks || []))
                r.push({icon: "ethernet", title: n.name || n.id, value: qsTr("Leave"),
                        subtitle: (n.ready ? qsTr("Connected") : (n.waiting ? qsTr("Waiting for the administrator's approval") : n.status))
                                  + (n.addresses.length ? " · " + n.addresses[0] : ""), act: "zt-leave", id: n.id})
            r.push({icon: "refresh", title: qsTr("Check again"), subtitle: "", act: "refresh"})
            break
        case "phone":
            r.push({icon: "pad", title: qsTr("Big Remote Play Controller (Android)"), subtitle: qsTr("Touch controls, keyboard and mouse for the games of your PC"), act: "qr-apk"})
            r.push({icon: "remote", title: qsTr("Moonlight (Android, iPhone, PC)"), subtitle: qsTr("The official streaming client"), act: "qr-moonlight"})
            break
        case "quality":
            r.push({icon: "chart", title: page.profileNames[settings.streamProfile] || settings.streamProfile,
                    subtitle: page.describe(home.streamProfiles[page.profileIndex()]) + " · HEVC", value: "◀ ▶", act: "profile"})
            break
        case "share":
            if (!share.available) {
                r.push({icon: "info", title: qsTr("Sunshine is not installed"), subtitle: qsTr("See why on the right"), act: ""})
                break
            }
            r.push({icon: "remote", title: qsTr("Share this console"), value: share.running ? qsTr("On") : qsTr("Off"),
                    subtitle: share.running ? qsTr("Other devices can see this TV with Moonlight") : qsTr("Turn on to see this TV on a phone or PC"),
                    act: "share-toggle"})
            if (share.running) {
                for (const p of share.pending)
                    r.push({icon: "pad", title: qsTr("Type the PIN of %1").arg(p.name), subtitle: p.address, act: "pin", device: p.name, address: p.address})
                for (const ip of share.addresses)
                    r.push({icon: "ethernet", title: ip, subtitle: ip.startsWith("100.") ? qsTr("Address on the private network (away from home)") : qsTr("Address on the home network"), act: ""})
                r.push({icon: "pad", title: qsTr("Type a PIN"), subtitle: qsTr("If the prompt did not open by itself"), act: "pin"})
                r.push({icon: "power", title: qsTr("End the stream"), subtitle: qsTr("If a device says this console is busy"), act: "share-close"})
            }
            break
        }
        return r
    }
    property var focusedRow: list.currentIndex >= 0 && list.currentIndex < rows.length ? rows[list.currentIndex] : ({})

    function activate(r) {
        switch (r.act) {
        case "stream": home.streamApp(r.host, r.app); break
        case "pair": home.openApp(home.appAvailable("remoteplay") ? "remoteplay" : "moonlight"); break
        case "moonlight": home.openApp("moonlight"); break
        case "add-host": win.open("RemoteEntryPage", {mode: "host"}); break
        case "ts-connect": remoteplay.tailscaleConnect(); break
        case "ts-pause": remoteplay.tailscalePause(); break
        case "ts-off": remoteplay.tailscaleService(false); break
        case "zt-on": remoteplay.zerotierService(true); break
        case "zt-off": remoteplay.zerotierService(false); break
        case "zt-allow": remoteplay.zerotierAllow(); break
        case "zt-join": win.open("RemoteEntryPage", {mode: "zerotier"}); break
        case "zt-leave": remoteplay.zerotierLeave(r.id); break
        case "refresh": remoteplay.refresh(); home.refreshHosts(); break
        case "profile": page.cycleProfile(1); break
        case "share-toggle": share.setSharing(!share.running); break
        case "share-close": share.closeSession(); break
        case "pin": win.open("RemoteEntryPage", {mode: "pin", device: r.device || "", address: r.address || ""}); break
        }
    }

    // ---- section pills ---------------------------------------------------------------
    ListView {
        id: pills
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: Theme.margin; rightMargin: Theme.margin }
        height: Theme.px(64)
        orientation: ListView.Horizontal
        spacing: Theme.px(12)
        interactive: false
        model: page.sections
        currentIndex: page.section
        highlightMoveDuration: Theme.mCarousel
        highlightResizeDuration: Theme.mCarousel
        highlight: Rectangle {
            radius: height / 2
            color: page.row === "pills" ? Theme.text : Qt.rgba(Theme.text.r, Theme.text.g, Theme.text.b, 0.14)
            Behavior on color { ColorAnimation { duration: Theme.mFocus } }
        }
        delegate: Item {
            width: pillText.implicitWidth + Theme.px(48)
            height: pills.height
            Text {
                id: pillText
                anchors.centerIn: parent
                text: modelData.name
                color: parent.ListView.isCurrentItem && page.row === "pills" ? Theme.bg : Theme.text
                font { family: Theme.font; pixelSize: Theme.fontBody; weight: parent.ListView.isCurrentItem ? Font.Bold : Font.Medium }
            }
            MouseArea { anchors.fill: parent; onClicked: page.setSection(index) }
        }
    }

    RowLayout {
        anchors { left: parent.left; right: parent.right; top: pills.bottom; bottom: parent.bottom
                  leftMargin: Theme.margin; rightMargin: Theme.margin; topMargin: Theme.px(24) }
        spacing: Theme.px(40)

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.px(12)
            clip: true
            model: page.rows
            keyNavigationEnabled: true
            focus: true
            highlightMoveDuration: Theme.mFocus
            onActiveFocusChanged: if (activeFocus) page.row = "list"
            Keys.onUpPressed: (e) => {
                if (currentIndex === 0) { page.row = "pills"; page.forceActiveFocus(); sounds.move() }
                else decrementCurrentIndex()
            }
            delegate: ListRow {
                width: list.width
                focus: ListView.isCurrentItem
                icon: modelData.icon
                title: modelData.title
                subtitle: modelData.subtitle || ""
                value: modelData.value || ""
                chevron: !!modelData.act && !modelData.value
                opacity: modelData.act || index === list.currentIndex ? 1 : 0.7
                onActivated: page.activate(modelData)
                onStepLeft: if (modelData.act === "profile") page.cycleProfile(-1)
                onStepRight: if (modelData.act === "profile") page.cycleProfile(1)
            }
        }

        // ---- details / QR -------------------------------------------------------------
        Rectangle {
            id: panel
            Layout.preferredWidth: Theme.px(700)
            Layout.fillHeight: true
            radius: Theme.radius
            color: Qt.rgba(Theme.surface.r, Theme.surface.g, Theme.surface.b, Theme.cardOpacity)
            border.color: Theme.border

            // which QR (if any) the panel shows: a sign-in link waiting, or a public download page
            readonly property string qrUrl: {
                if (page.sid === "net" && remoteplay.tailscale.authUrl) return remoteplay.tailscale.authUrl
                if (page.sid === "phone")
                    return page.focusedRow.act === "qr-moonlight" ? "https://moonlight-stream.org"
                                                                  : "https://github.com/ruscher/big-remote-play/releases"
                return ""
            }
            Column {
                anchors { fill: parent; margins: Theme.px(32) }
                spacing: Theme.px(18)
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Theme.text
                    font { family: Theme.font; pixelSize: Theme.fontLarge; weight: Font.Bold }
                    text: {
                        if (remoteplay.busy || (page.sid === "share" && share.busy)) return qsTr("Working…")
                        switch (page.sid) {
                        case "pc": return qsTr("Your PC's games on this TV")
                        case "net": return remoteplay.tailscale.authUrl ? qsTr("Sign in on your phone") : qsTr("Play from anywhere")
                        case "phone": return qsTr("Scan with the phone's camera")
                        case "quality": return qsTr("Tips for the best stream")
                        case "share": return share.running ? qsTr("Connect from another device") : qsTr("See this TV on another screen")
                        }
                        return ""
                    }
                }
                // the QR code itself: plain black on white, large, no effect over it
                Rectangle {
                    visible: panel.qrUrl !== ""
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(parent.width, Theme.px(400)); height: width
                    color: "#ffffff"
                    Image {
                        anchors.fill: parent
                        source: remoteplay.qrImage(panel.qrUrl)
                        sourceSize: Qt.size(width, height)
                        smooth: false
                        fillMode: Image.PreserveAspectFit
                    }
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Theme.textDim
                    font { family: Theme.font; pixelSize: Theme.fontSmall }
                    text: {
                        switch (page.sid) {
                        case "pc": return qsTr("Paired computers and the games they share (as Moonlight last saw them) are listed on the left. The video is decoded by the RK3576 video engine (HEVC/H.264), not by the CPU. Hold START for 3 s (or SELECT + START, or HOME, for 1 s) to leave the stream.")
                        case "net":
                            if (remoteplay.tailscale.authUrl)
                                return qsTr("Open the camera, scan the code and sign in to Tailscale on the official page. This console notices by itself when you finish. Nothing is typed here.")
                            return qsTr("A private network (Tailscale or ZeroTier) links this console and your PC wherever they are, without opening router ports. Use the same network on the PC, with Big Remote Play or Sunshine.")
                                   + (remoteplay.tailscale.peers && remoteplay.tailscale.peers.length
                                      ? "\n\n" + qsTr("On your Tailscale network:") + "\n" + remoteplay.tailscale.peers.map(p => (p.online ? "● " : "○ ") + p.name + "  " + p.address).join("\n") : "")
                        case "phone":
                            return page.focusedRow.act === "qr-moonlight"
                                ? qsTr("moonlight-stream.org — official downloads for every platform.")
                                : qsTr("Official Big Remote Play releases page: download the Big Remote Play Controller APK there. Check that the page is github.com/ruscher/big-remote-play before installing.")
                        case "quality": return qsTr("Use Ethernet on both ends: Wi-Fi adds latency and jitter.") + "\n" + qsTr("If the picture stutters, choose a lower profile.") + "\n" + qsTr("Left / right on the profile to change it.")
                        case "share":
                            if (!share.available)
                                return qsTr("Sharing needs Sunshine, the streaming server. Install the sunshine package from the Big ForlinxOS repository.")
                            return (share.running
                                    ? qsTr("In Moonlight (phone or PC), add this console with one of the addresses on the left; away from home use the private-network address (Tailscale). Choose it: Moonlight shows a 4-digit PIN and this TV asks for it by itself.")
                                    : qsTr("Moonlight on a phone or PC shows this TV and plays it with the controller connected there."))
                                   + "\n\n" + qsTr("The RK3576 video encoder has no driver in this Linux kernel yet, so the picture is encoded by the processor: choose 720p (or lower) and 30–60 FPS in Moonlight. Sharing stops when you turn it off or leave the launcher.")
                        }
                        return ""
                    }
                }
            }
        }
    }
}
