// SPDX-License-Identifier: GPL-3.0-or-later
// A storage device was connected. Nothing happens unless the user says so:
//   ask          -> "look for games on it?"  (search / create console folders / not now)
//   folders      -> one folder per console created on the device (+ README)
//   scan         -> looking (read-only)
//   choose       -> N games, X GB: organise them into the device's console folders
//                   (recommended), review that plan, play from the device as they are,
//                   or copy into the internal memory
//   review       -> every game of the plan, from -> to; A ticks / unticks
//   organizing   -> n of N, the current game (real progress)
//   organized    -> done; Undo puts everything back; the library is already updated
//   undoing / undone
//   work         -> filing / copying (progress)
//   done         -> result per console; what cannot be played and why
//   confirmTrash -> damaged games: move them to the device's own trash?
//   trashing / trashed
// Controller: Left/Right (and Up/Down) choose, A confirms, B = no / cancel.
import QtQuick
import ".."

FocusScope {
    id: prompt
    property var queue: []
    property var current: null        // {path, name, size, writable, folderRoot, missingFolders}
    property string step: "ask"
    property var scan: ({})
    property var result: ({})
    property var folders: ({})
    property int trashed: 0
    property string trashError: ""
    property int choice: 0
    property int percent: -1
    property string mode: "link"
    property bool suspended: false
    property var organize: ({})       // the plan: {plan, entries, toMove, offered, organised, problems, ...}
    property var picks: ({})          // review: entry id -> ticked
    property int reviewIndex: 0
    property bool reviewOnButtons: false
    property int orgDone: 0
    property int orgTotal: 0
    property string orgTitle: ""
    property var organized: ({})
    readonly property bool shown: current !== null && !suspended
    readonly property bool canCreateFolders: current !== null && current.writable === true
                                             && (current.missingFolders || 0) > 0
    readonly property bool canOrganize: current !== null && current.writable === true
                                        && (organize.offered || 0) > 0
    readonly property var reviewEntries: organize.entries || []
    readonly property int pickedCount: reviewEntries.filter(e => picks[e.id]).length
    visible: shown

    readonly property var actions: {
        switch (step) {
        case "ask":
            if (((current && current.interrupted) || []).length > 0) return ["resume", "search", "skip"]
            return canCreateFolders ? ["search", "folders", "skip"] : ["search", "skip"]
        case "folders": return folders.error ? ["ok"] : ["search", "ok"]
        case "choose": return canOrganize ? ["organize", "review", "link", "copy", "cancel"]
                                          : ["copy", "link", "cancel"]
        case "review": return ["organizeSel", "back"]
        case "organized": return !organized.error && (organized.done || 0) > 0 ? ["ok", "undo"] : ["ok"]
        case "undone": return ["ok"]
        case "done": return !result.error && (result.damaged || 0) > 0 && current && current.writable
                            ? ["ok", "trash"] : ["ok"]
        case "confirmTrash": return ["trashYes", "trashNo"]
        case "trashed": return ["ok"]
        }
        return []
    }
    function label(a) {
        switch (a) {
        case "search": return qsTr("Look for games")
        case "folders": return qsTr("Create console folders")
        case "skip": return qsTr("Not now")
        case "copy": return qsTr("Copy to internal memory")
        case "link": return qsTr("Play from the device")
        case "cancel": return qsTr("Cancel")
        case "ok": return qsTr("OK")
        case "trash": return qsTr("Remove damaged files")
        case "trashYes": return qsTr("Move to the device's trash")
        case "trashNo": return qsTr("Keep them")
        case "organize": return qsTr("Organise automatically")
        case "review": return qsTr("Review the games found")
        case "organizeSel": return qsTr("Organise %1 game(s)").arg(pickedCount)
        case "back": return qsTr("Back")
        case "undo": return qsTr("Undo the organisation")
        case "resume": return qsTr("Finish the interrupted organisation")
        }
        return a
    }
    // copy is unavailable without enough free space
    function enabledButton(i) {
        return !(actions[i] === "copy" && !scan.canCopy) && !(actions[i] === "organizeSel" && pickedCount === 0)
               && !(actions[i] === "organize" && (organize.toMove || 0) === 0)
    }
    // B / Esc: the last choice of a question, OK on a result
    function backAction() {
        const a = actions
        if (a.includes("back")) return a.indexOf("back")
        return a.includes("ok") ? a.indexOf("ok") : a.length - 1
    }

    function enqueue(vol) {
        queue = queue.concat([vol])
        if (current === null) next()
    }
    function drop(path) {
        queue = queue.filter(v => v.path !== path)
        if (current && current.path === path && ["ask", "choose", "review", "folders", "confirmTrash",
                                                  "organized", "undone"].includes(step)) next()
    }
    function next() {
        current = queue.length ? queue[0] : null
        queue = queue.slice(1)
        step = "ask"; choice = 0; percent = -1
        organize = ({}); organized = ({}); picks = ({}); orgDone = 0; orgTotal = 0; orgTitle = ""
        if (current) sounds.move()
    }
    function startScan() { step = "scan"; choice = 0; media.scanVolume(current.path) }
    function startOrganize(plan, ids) {
        step = "organizing"; choice = 0; orgDone = 0; orgTotal = ids.length; orgTitle = ""
        media.organizeVolume(current.path, plan, ids)
    }
    function openReview() {
        const p = {}
        for (const e of reviewEntries) p[e.id] = e.selected
        picks = p; reviewIndex = 0; reviewOnButtons = false; choice = 0; step = "review"
    }
    function togglePick(i) {
        const e = reviewEntries[i]
        if (!e) return
        const p = Object.assign({}, picks); p[e.id] = !p[e.id]; picks = p
        sounds.select()
    }
    function press(i) {
        if (i < 0 || i >= actions.length) return
        if (!enabledButton(i)) { sounds.back(); return }
        sounds.select()
        switch (actions[i]) {
        case "search": startScan(); break
        case "folders": media.createFolders(current.path); break
        case "resume": startOrganize(current.interrupted[0], []); break
        case "organize":
            startOrganize(organize.plan, reviewEntries.filter(e => e.selected).map(e => e.id)); break
        case "review": openReview(); break
        case "organizeSel": startOrganize(organize.plan, reviewEntries.filter(e => picks[e.id]).map(e => e.id)); break
        case "back": step = "choose"; choice = 1; break
        case "undo": step = "undoing"; media.undoOrganize(current.path, organized.plan); break
        case "skip": case "cancel": case "ok": case "trashNo":
            if (step === "confirmTrash") { step = "done"; choice = 0 } else next()
            break
        case "copy": case "link":
            mode = actions[i]
            step = "work"; percent = -1
            media.importVolume(current.path, mode)
            break
        case "trash": step = "confirmTrash"; choice = 1; break     // "keep" preselected
        case "trashYes": step = "trashing"; media.trashDamaged(current.path); break
        }
    }
    function move(d) {
        const n = actions.length
        if (n < 2) return
        let c = choice
        for (let k = 0; k < n; k++) { c = (c + d + n) % n; if (enabledButton(c)) break }
        choice = c; sounds.move()
    }

    Connections {
        target: media
        function onVolumeAdded(vol) { prompt.enqueue(vol) }
        function onVolumeRemoved(path) { prompt.drop(path) }
        function onFoldersCreated(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.folders = res
            if (!res.error) prompt.current = Object.assign({}, prompt.current, {missingFolders: 0})
            prompt.step = "folders"; prompt.choice = res.error ? 0 : 1
        }
        function onScanFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.scan = res
            prompt.organize = res.organize || ({})
            if (res.error || !res.total) { prompt.result = res; prompt.step = "done"; prompt.choice = 0; return }
            prompt.step = "choose"
            // organising is the recommended answer; never a destructive one first
            prompt.choice = prompt.canOrganize && (prompt.organize.toMove || 0) > 0 ? 0
                          : prompt.canOrganize ? 2 : (res.canCopy ? 0 : 1)
        }
        function onImportProgress(path, pct) { if (prompt.current && path === prompt.current.path) prompt.percent = pct }
        function onOrganizeProgress(path, done, total, title) {
            if (!prompt.current || path !== prompt.current.path) return
            prompt.orgDone = done; prompt.orgTotal = total; prompt.orgTitle = title
        }
        function onOrganizeFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.organized = res; prompt.step = "organized"; prompt.choice = 0
            prompt.current = Object.assign({}, prompt.current, {interrupted: []})
        }
        function onUndoFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.organized = Object.assign({}, prompt.organized, {undone: res.undone, kept: res.kept,
                                                                     undoError: res.error})
            prompt.step = "undone"; prompt.choice = 0
        }
        function onLibraryPruned(n) {
            toast.show("info", qsTr("Storage device removed: %1 game(s) left the library").arg(n))
        }
        function onImportFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.result = res; prompt.step = "done"; prompt.choice = 0
        }
        function onTrashFinished(res) {
            if (!prompt.current || res.path !== prompt.current.path) return
            prompt.trashed = res.trashed; prompt.trashError = res.error
            prompt.step = "trashed"; prompt.choice = 0
        }
    }

    Keys.onPressed: (e) => {
        if (step === "review" && !reviewOnButtons) {
            // the list: Up/Down walk it, A ticks; Down past the end reaches the buttons
            const n = reviewEntries.length
            if (e.key === Qt.Key_Up) { reviewIndex = Math.max(0, reviewIndex - 1); sounds.move() }
            else if (e.key === Qt.Key_Down) {
                if (reviewIndex >= n - 1) { reviewOnButtons = true; choice = 0 } else reviewIndex++
                sounds.move()
            }
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) togglePick(reviewIndex)
            else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) press(backAction())
            e.accepted = true
            return
        }
        if (step === "review" && e.key === Qt.Key_Up) { reviewOnButtons = false; sounds.move(); e.accepted = true; return }
        if (actions.length > 0) {
            const cols = actions.length > 3 ? 2 : actions.length
            // in the two-column grid Up/Down change row; in a single row they act like Left/Right
            const rowStep = cols > 1 && actions.length > 3 ? 2 : 1
            if (e.key === Qt.Key_Left) move(-1)
            else if (e.key === Qt.Key_Right) move(1)
            else if (e.key === Qt.Key_Up) { if (rowStep === 1 || choice - rowStep >= 0) move(-rowStep) }
            else if (e.key === Qt.Key_Down) { if (rowStep === 1 || choice + rowStep < actions.length) move(rowStep) }
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) press(choice)
            else if (e.key === Qt.Key_Escape || e.key === Qt.Key_Backspace) press(backAction())
        }
        e.accepted = true               // modal: nothing behind it reacts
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
                Icon { name: "folder"; size: Theme.px(64); color: Theme.accent }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.px(4)
                    Text {
                        text: prompt.step === "done" || prompt.step === "trashed" ? qsTr("Done")
                              : prompt.step === "organized" || prompt.step === "undone" ? qsTr("Done")
                              : prompt.step === "organizing" || prompt.step === "undoing" ? qsTr("Organising your games")
                              : prompt.step === "review" ? qsTr("Review the games found")
                              : prompt.step === "choose" && prompt.canOrganize ? qsTr("We found your games!")
                              : prompt.step === "choose" ? qsTr("Games found")
                              : prompt.step === "folders" ? qsTr("Console folders")
                              : prompt.step === "confirmTrash" || prompt.step === "trashing" ? qsTr("Damaged files")
                              : qsTr("Storage device connected")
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
                visible: prompt.step === "ask"
                width: parent.width; wrapMode: Text.WordWrap
                text: ((prompt.current && prompt.current.interrupted) || []).length > 0
                      ? qsTr("An organisation of this device was interrupted (it was removed, or the power went off). Your files are safe; finish it now?")
                      : qsTr("Look for games anywhere on this device? Big ForlinxOS can identify them and organise them into each console's folder. No file is changed without your permission.")
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: prompt.step === "ask" && prompt.canCreateFolders
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("Tip: create one folder per console in %1 on this device (a README lists the formats of each). A game in its console's folder is always found.")
                      .arg(prompt.current ? prompt.current.folderRoot : "")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }

            // ---- folders / damaged files ----
            Text {
                visible: ["folders", "confirmTrash", "trashed"].includes(prompt.step)
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.step === "folders"
                      ? (prompt.folders.error ? "⚠  " + prompt.folders.error
                         : qsTr("%1 folder(s) created in %2 on the device. Put each game in its console's folder (on a computer, for example) and look for games again.")
                           .arg(prompt.folders.created).arg(prompt.folders.root))
                      : prompt.step === "confirmTrash"
                      ? qsTr("Move %1 damaged game(s) to the device's trash? As they are, they cannot run. On a computer they can still be restored; empty the trash there to free the space.")
                        .arg(prompt.result.damaged || 0)
                      : (prompt.trashError ? "⚠  " + prompt.trashError
                         : qsTr("Moved to the device's trash: %1 file(s).").arg(prompt.trashed))
                color: (prompt.step === "folders" && prompt.folders.error) || (prompt.step === "trashed" && prompt.trashError)
                       ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontBody
            }

            // ---- scan / work ----
            Column {
                visible: prompt.step === "scan" || prompt.step === "work" || prompt.step === "trashing"
                width: parent.width
                spacing: Theme.px(16)
                Row {
                    spacing: Theme.px(18)
                    Rectangle {
                        width: Theme.px(36); height: width; radius: width / 2
                        color: "transparent"; border.width: Theme.px(5); border.color: Theme.accent
                        Rectangle { width: Theme.px(12); height: width; radius: width / 2; color: Theme.surface
                                    anchors { top: parent.top; horizontalCenter: parent.horizontalCenter } }
                        RotationAnimation on rotation {
                            running: prompt.visible && ["scan", "work", "trashing"].includes(prompt.step)
                            from: 0; to: 360; duration: 900; loops: Animation.Infinite
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: prompt.step === "scan" ? qsTr("Looking for games… this can take a while on large drives.")
                              : prompt.step === "trashing" ? qsTr("Moving to the device's trash…")
                              : prompt.mode === "copy"
                                ? (prompt.percent >= 0 ? qsTr("Copying games to the internal memory… %1%").arg(prompt.percent)
                                                       : qsTr("Copying games to the internal memory…"))
                                : qsTr("Adding the games to your library…")
                        color: Theme.text; font.pixelSize: Theme.fontBody
                    }
                }
                Rectangle {                      // copy progress bar
                    visible: prompt.step === "work" && prompt.mode === "copy"
                    width: parent.width; height: Theme.px(14); radius: height / 2
                    color: Theme.surface2
                    Rectangle {
                        width: parent.width * Math.max(0, prompt.percent) / 100; height: parent.height
                        radius: parent.radius; color: Theme.accent
                        Behavior on width { NumberAnimation { duration: Theme.fast } }
                    }
                }
                Text {
                    visible: prompt.step === "work" && prompt.mode === "copy"
                    text: qsTr("Keep the device connected until the copy ends.")
                    color: Theme.textDim; font.pixelSize: Theme.fontSmall
                }
            }

            // ---- choose ----
            Row {                                // the four numbers that matter
                visible: prompt.step === "choose" && prompt.canOrganize
                spacing: Theme.px(18)
                Repeater {
                    model: [
                        {n: prompt.scan.total || 0, label: qsTr("identified")},
                        {n: prompt.organize.toMove || 0, label: qsTr("to organise")},
                        {n: prompt.organize.organised || 0, label: qsTr("already organised")},
                        {n: prompt.organize.problems || 0, label: qsTr("with problems")}
                    ]
                    Rectangle {
                        id: stat
                        required property var modelData
                        width: Theme.px(240); height: Theme.px(128); radius: Theme.radiusSmall
                        color: Theme.surface2
                        Column {
                            anchors.centerIn: parent
                            spacing: Theme.px(2)
                            Text { anchors.horizontalCenter: parent.horizontalCenter
                                   text: stat.modelData.n; color: Theme.text
                                   font.pixelSize: Theme.fontTitle; font.bold: true }
                            Text { anchors.horizontalCenter: parent.horizontalCenter
                                   text: stat.modelData.label; color: Theme.textDim
                                   font.pixelSize: Theme.fontSmall }
                        }
                    }
                }
            }
            Text {
                visible: prompt.step === "choose" && prompt.canOrganize
                width: parent.width; wrapMode: Text.WordWrap
                text: (prompt.organize.toMove || 0) > 0
                      ? qsTr("Organise them into each console's folder in %1 on this device? Nothing is deleted, and you can undo it. Games whose identification is not certain stay where they are unless you tick them in the review.")
                        .arg(prompt.organize.root || "Jogos")
                      : qsTr("Your games are already organised. Games whose identification is not certain can be ticked in the review.")
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: prompt.step === "choose" && !prompt.canOrganize
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("%1 game(s), %2. Copy them into the internal memory (they stay when the device is removed), or play them from the device (they leave the library when it is removed)?")
                      .arg(prompt.scan.total || 0).arg(prompt.scan.sizeText || "")
                color: Theme.text; font.pixelSize: Theme.fontBody
            }
            Text {
                visible: prompt.step === "choose" && !prompt.canOrganize
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.scan.canCopy ? qsTr("Free in the internal memory: %1").arg(prompt.scan.freeText || "")
                      : qsTr("Not enough free space to copy (%1 free). They can be played from the device.").arg(prompt.scan.freeText || "")
                color: prompt.scan.canCopy ? Theme.textDim : Theme.warn
                font.pixelSize: Theme.fontSmall
            }
            Text {                               // per console, compact: the review has the detail
                visible: prompt.step === "choose" && prompt.canOrganize && (prompt.scan.platforms || []).length > 0
                width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                text: (prompt.scan.platforms || []).map(p => p.name + " " + p.count).join("  ·  ")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
            Flow {                               // what was found, per console
                visible: (prompt.step === "choose" && !prompt.canOrganize) || (prompt.step === "done" && !prompt.result.error)
                width: parent.width
                spacing: Theme.px(12)
                Repeater {
                    model: (prompt.step === "done" ? prompt.result.platforms : prompt.scan.platforms) || []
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

            // ---- review ----
            ListView {
                id: reviewList
                visible: prompt.step === "review"
                width: parent.width
                height: visible ? Math.min(Theme.px(560), contentHeight) : 0
                clip: true
                model: prompt.reviewEntries
                currentIndex: prompt.reviewIndex
                highlightMoveDuration: Theme.fast
                spacing: Theme.px(6)
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    readonly property bool on: !prompt.reviewOnButtons && prompt.reviewIndex === index
                    readonly property bool ticked: prompt.picks[modelData.id] === true
                    width: reviewList.width; height: Theme.px(92); radius: Theme.radiusSmall
                    color: on ? Theme.surface2 : "transparent"
                    border.color: on ? Theme.accent : "transparent"; border.width: Theme.px(3)
                    Row {
                        anchors { fill: parent; leftMargin: Theme.px(18); rightMargin: Theme.px(18) }
                        spacing: Theme.px(18)
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: row.ticked ? "☑" : "☐"
                            color: row.ticked ? Theme.accent : Theme.textDim
                            font.pixelSize: Theme.fontTitle
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - Theme.px(80)
                            Text {
                                width: parent.width; elide: Text.ElideRight
                                text: row.modelData.title + "  ·  " + row.modelData.platform
                                      + (row.modelData.action === "pack" ? "  ·  " + qsTr("pack into a .zip (a new file)") : "")
                                      + (row.modelData.confidence === "medium" ? "  ·  " + qsTr("not certain") : "")
                                color: Theme.text; font.pixelSize: Theme.fontBody; font.bold: true
                            }
                            Text {
                                width: parent.width; elide: Text.ElideMiddle
                                text: row.modelData.from + "  →  " + row.modelData.to
                                color: Theme.textDim; font.pixelSize: Theme.fontSmall
                            }
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: { prompt.reviewOnButtons = false; prompt.reviewIndex = row.index; prompt.togglePick(row.index) }
                    }
                }
            }
            Text {
                visible: prompt.step === "review"
                text: qsTr("A: tick or untick  ·  Down past the list: buttons  ·  B: back")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }

            // ---- organizing ----
            Column {
                visible: prompt.step === "organizing" || prompt.step === "undoing"
                width: parent.width
                spacing: Theme.px(14)
                Text {
                    text: prompt.step === "undoing" ? qsTr("Putting the games back where they were…")
                          : prompt.orgTotal > 0 ? qsTr("%1 of %2 games").arg(Math.min(prompt.orgDone + 1, prompt.orgTotal)).arg(prompt.orgTotal)
                          : qsTr("Organising your games…")
                    color: Theme.text; font.pixelSize: Theme.fontLarge; font.bold: true
                }
                Rectangle {
                    visible: prompt.step === "organizing" && prompt.orgTotal > 0
                    width: parent.width; height: Theme.px(14); radius: height / 2; color: Theme.surface2
                    Rectangle {
                        width: parent.width * Math.min(1, prompt.orgDone / Math.max(1, prompt.orgTotal)); height: parent.height
                        radius: parent.radius; color: Theme.accent
                        Behavior on width { NumberAnimation { duration: Theme.fast } }
                    }
                }
                Text {
                    visible: prompt.step === "organizing" && prompt.orgTitle !== ""
                    width: parent.width; elide: Text.ElideRight
                    text: prompt.orgTitle; color: Theme.textDim; font.pixelSize: Theme.fontBody
                }
                Text {
                    text: qsTr("Keep the device connected. If it is removed, the organisation continues the next time it is connected.")
                    width: parent.width; wrapMode: Text.WordWrap
                    color: Theme.textDim; font.pixelSize: Theme.fontSmall
                }
            }

            // ---- organized / undone ----
            Text {
                visible: prompt.step === "organized" || prompt.step === "undone"
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.step === "undone"
                      ? (prompt.organized.undoError ? "⚠  " + prompt.organized.undoError
                         : qsTr("%1 game(s) are back where they were.").arg(prompt.organized.undone || 0))
                      : prompt.organized.error ? "⚠  " + prompt.organized.error
                      : qsTr("%1 game(s) organised.").arg(prompt.organized.done || 0)
                color: prompt.organized.error || prompt.organized.undoError ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontLarge; font.bold: true
            }
            Text {
                readonly property var lib: prompt.organized.library || ({})
                readonly property var lines: [
                    (lib.total || 0) > 0 && prompt.step === "organized"
                        ? qsTr("Your library now has %1 game(s) from this device.").arg(lib.total) : "",
                    (prompt.organized.skipped || 0) > 0
                        ? qsTr("%1 left where they were: they changed after the search.").arg(prompt.organized.skipped) : "",
                    (prompt.organized.failed || 0) > 0
                        ? qsTr("%1 could not be moved; their files were not touched.").arg(prompt.organized.failed) : "",
                    prompt.step === "undone" && (prompt.organized.kept || 0) > 0
                        ? qsTr("%1 stayed in the console folders: they changed after the organisation.").arg(prompt.organized.kept) : ""
                ].filter(t => t !== "")
                visible: (prompt.step === "organized" || prompt.step === "undone") && lines.length > 0
                width: parent.width; wrapMode: Text.WordWrap
                text: lines.join("\n")
                color: Theme.textDim; font.pixelSize: Theme.fontBody
            }

            // ---- done ----
            Text {
                visible: prompt.step === "done"
                width: parent.width; wrapMode: Text.WordWrap
                text: prompt.result.error ? "⚠  " + prompt.result.error
                    : (prompt.result.total > 0
                       ? (prompt.result.mode === "copy" ? qsTr("Games copied to the internal memory: %1").arg(prompt.result.total)
                                                        : qsTr("Games added to your library: %1").arg(prompt.result.total))
                       : qsTr("No games were found on this device."))
                color: prompt.result.error ? Theme.danger : Theme.text
                font.pixelSize: Theme.fontLarge; font.bold: true
            }
            Column {                             // recognised but not playable
                readonly property var list: (prompt.step === "choose" ? prompt.scan.unsupported
                                             : prompt.step === "done" || prompt.step === "confirmTrash"
                                               ? prompt.result.unsupported : []) || []
                visible: list.length > 0
                width: parent.width
                spacing: Theme.px(6)
                Text {
                    text: qsTr("Found, but they cannot be played here (not added): %1").arg(parent.list.length)
                    color: Theme.warn; font.pixelSize: Theme.fontBody; font.bold: true
                }
                readonly property int shown: prompt.step === "choose" ? 3 : 5
                Repeater {
                    model: parent.list.slice(0, parent.shown)
                    Text {
                        required property var modelData
                        width: parent.width; elide: Text.ElideRight
                        text: (modelData.damaged ? "⚠  " : "•  ") + modelData.title + " — " + modelData.reason
                        color: modelData.damaged ? Theme.warn : Theme.textDim; font.pixelSize: Theme.fontSmall
                    }
                }
                Text {
                    visible: parent.list.length > parent.shown
                    text: qsTr("… and %1 more").arg(parent.list.length - parent.shown)
                    color: Theme.textDim; font.pixelSize: Theme.fontSmall
                }
            }
            Text {
                readonly property var missing: (prompt.step === "done" ? prompt.result.missingParents
                                                : prompt.step === "choose" ? prompt.scan.missingParents : []) || []
                visible: missing.length > 0
                width: parent.width; wrapMode: Text.WordWrap
                text: qsTr("Some games are variants and also need their main set: %1").arg(missing.map(n => n + ".zip").join(", "))
                color: Theme.warn; font.pixelSize: Theme.fontSmall
            }

            // ---- buttons ----
            Grid {
                id: buttonRow
                visible: prompt.actions.length > 0
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.px(20)
                // more than three answers: two columns, read left to right, top to bottom
                columns: prompt.actions.length > 3 ? 2 : prompt.actions.length
                // equal widths that always fit inside the card
                readonly property real slot: Math.min(Theme.px(prompt.actions.length > 3 ? 620 : 420),
                    (body.width - spacing * (columns - 1)) / Math.max(1, columns))
                Repeater {
                    model: prompt.actions
                    Rectangle {
                        required property string modelData
                        required property int index
                        readonly property bool on: prompt.choice === index
                                                   && (prompt.step !== "review" || prompt.reviewOnButtons)
                        readonly property bool usable: prompt.enabledButton(index)
                        width: buttonRow.slot; height: prompt.actions.length > 3 ? Theme.px(72) : Theme.px(84)
                        radius: Theme.radiusSmall
                        color: on ? Theme.accent : Theme.surface2
                        border.color: on ? Theme.accent : Theme.border
                        opacity: usable ? 1 : 0.4
                        scale: on ? 1.05 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.fast } }
                        Text {
                            id: label
                            anchors { fill: parent; leftMargin: Theme.px(16); rightMargin: Theme.px(16) }
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            fontSizeMode: Text.HorizontalFit
                            minimumPixelSize: Theme.fontSmall
                            text: prompt.label(parent.modelData)
                            color: parent.on ? Theme.bg : Theme.text
                            font.pixelSize: Theme.fontLarge; font.bold: true
                        }
                        MouseArea { anchors.fill: parent; onClicked: { prompt.choice = parent.index; prompt.press(parent.index) } }
                    }
                }
            }
            Text {
                visible: prompt.actions.length > 1
                anchors.right: parent.right
                text: qsTr("A: confirm  ·  B: cancel")
                color: Theme.textDim; font.pixelSize: Theme.fontSmall
            }
        }
    }
}
