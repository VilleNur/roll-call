.pragma library

// How often the widget can check, in hours. 0 = only when asked.
const INTERVALS = [
    { hours: 0, text: "Only when I ask" }, { hours: 5 / 60, text: "Every 5 minutes" }, { hours: 0.25, text: "Every 15 minutes" }, { hours: 0.5, text: "Every 30 minutes" },
    { hours: 1, text: "Every hour" }, { hours: 3, text: "Every 3 hours" },
    { hours: 6, text: "Every 6 hours" }, { hours: 12, text: "Every 12 hours" }, { hours: 24, text: "Once a day" },
    { hours: 168, text: "Once a week" }
]

// The saved number of hours may be rounded.
function intervalIndex(hours) { return INTERVALS.findIndex(i => Math.abs(i.hours - hours) < 0.01) }

function quoted(arg) { return "'" + String(arg).replace(/'/g, "'\\''") + "'" }

// Of several widgets, the one that wants to check most often decides.
function shortest(hours) {
    const wanted = hours.filter(h => h > 0)
    return wanted.length ? Math.min(...wanted) : 0
}

// Times in seconds. After a failed try it waits a while, so a computer without a network isn't kept busy.
function due(now, checked, tried, hours) {
    if (hours <= 0 || (tried <= now && now - tried < 200)) return false
    // The timer comes every 5 minutes. Half of that is taken off, or a check would just miss its turn and wait for the next.
    return checked > now + 60 || now - checked >= hours * 3600 - 150
}

function rowsIn(rows, states) { return rows.filter(r => states.indexOf(r.state) >= 0) }

function plural(n, one, many) { return n + " " + (n === 1 ? one : many) }

function ago(seconds) {
    if (seconds < 60) return "just now"
    if (seconds < 3600) return Math.floor(seconds / 60) + " min ago"
    if (seconds < 86400) return Math.floor(seconds / 3600) + " h ago"
    return plural(Math.floor(seconds / 86400), "day", "days") + " ago"
}

function checkedText(now, checked, offline) {
    if (!checked) return offline ? "No network" : "Not checked yet"
    return (offline ? "No network, checked " : "Checked ") + ago(Math.max(0, now - checked))
}

function size(bytes) {
    if (!bytes) return ""
    return bytes < 1e6 ? Math.max(1, Math.round(bytes / 1e3)) + " kB" : bytes < 1e9 ? Math.round(bytes / 1e6) + " MB" : (bytes / 1e9).toFixed(1) + " GB"
}

// In English like the other texts, whatever language the computer writes its dates in.
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
function day(seconds) { const d = new Date(seconds * 1000); return d.getDate() + " " + MONTHS[d.getMonth()] + " " + d.getFullYear() }

function versions(from, to) { return from && to && from !== to ? from + " → " + to : to || from || "" }

// The line under an app's name.
function summary(row, now) {
    if (row.state === "fresh") return row.installed
    const parts = [versions(row.installed, row.latest)]
    if (row.state === "waiting") {
        if (row.size) parts.push(size(row.size))
        const t = Date.parse(row.published)
        if (t) parts.push("released " + ago(Math.max(0, now - t / 1000)))
        if (row.running) parts.push("running now")
        if (row.status === "manual") parts.push("updated by hand")
    } else if (row.state === "paused") parts.push("paused until " + day(row.until))
    else if (row.state === "skipped") parts.push("this version is skipped")
    else if (row.state === "held") parts.push("held back in Upkeep")
    return parts.filter(p => p).join(" · ")
}

// The title over the list, and the first line of the tooltip when nothing waits.
function heading(rows, errors, checked, byItself) {
    const n = rowsIn(rows, ["waiting"]).length
    if (n) return "Waiting (" + n + ")"
    if (!checked) return byItself ? "The first check starts soon" : "Press Check now to begin"
    if (!rows.length) return errors.length ? "The check didn't work" : "No apps to check yet"
    return !errors.length && rows.every(r => r.state === "fresh") ? "All apps are up to date" : "No updates waiting"
}

function restartText(widgets) {
    return widgets.length === 1 ? widgets[0].name + " was updated. Restart Plasma to use the new version."
        : widgets.length + " widgets were updated. Restart Plasma to use the new versions."
}

function hover(rows, errors, now, checked, offline, restart) {
    const names = rowsIn(rows, ["waiting"]).map(r => r.name + " " + r.latest)
    const lines = names.slice(0, 6)
    if (names.length > 6) lines.push("and " + (names.length - 6) + " more")
    if (!lines.length && checked) lines.push(heading(rows, errors, checked))
    const failing = rowsIn(rows, ["failing"]).length
    if (failing) lines.push(plural(failing, "app needs", "apps need") + " a look")
    if (restart.length) lines.push(restartText(restart))
    lines.push(checkedText(now, checked, offline))
    return lines.join("\n")
}

const RESULTS = { updated: "", failed: "failed", rolled_back: "didn't start, so the old version was put back", stopped: "stopped", restored: "went back", skipped: "skipped" }

function historyLine(a) {
    const said = a.result in RESULTS ? RESULTS[a.result] : a.result
    return [versions(a.from, a.to), said, a.detail].filter(p => p).join(" · ")
}

// "Today", "Yesterday" or the date, over the first entry of each day.
function dayTitle(seconds, now) {
    const start = t => { const d = new Date(t * 1000); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() }
    const days = Math.round((start(now) - start(seconds)) / 86400000)
    return days === 0 ? "Today" : days === 1 ? "Yesterday" : day(seconds)
}

function withDays(entries, now) {
    let last = ""
    return entries.map(a => {
        const title = dayTitle(a.at, now), shown = title === last ? "" : title
        last = title
        return Object.assign({}, a, { dayTitle: shown })
    })
}
