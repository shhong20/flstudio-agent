"""Select a loaded FL generator and optionally audition a single draft part."""
import time

from agent import Plan

SELECT = "fl_arrange_select_channel"
WRITE = "fl_write_piano_roll_notes"


def key(name):
    if not isinstance(name, str) or not name.strip() or len(name) > 256:
        raise ValueError("Expected an instrument name")
    return name.strip().casefold()


async def inspect_target(run, name, channel=None):
    """Resolve a rack label, then verify the generator independently of that label."""
    wanted = key(name)
    state = await run([("fl_get_project_state", {}), ("fl_get_channel_state", {})])
    project = state["fl_get_project_state"]
    rack = state["fl_get_channel_state"]
    if (not project.get("project_token") or project.get("project_loading") is not False
            or project.get("recording") is not False or project.get("playing") is not False
            or type(project.get("pattern_number")) is not int or project["pattern_number"] < 1):
        raise ValueError("Stop playback/recording and wait for a stable FL project and pattern")
    rows = rack["channels"]
    if (not rows or len(rows) != project.get("channel_count") or len(rows) != rack.get("total")
            or any(type(row.get("i")) is not int for row in rows)
            or {row["i"] for row in rows} != set(range(len(rows)))):
        raise ValueError("Incomplete Channel Rack. Load the instrument and check fl_get_project")
    if channel is None:
        matches = [row for row in rows if not row.get("trunc") and
                   isinstance(row.get("name"), str) and row["name"].strip().casefold() == wanted]
    else:
        matches = [row for row in rows if row["i"] == channel]
    if len(matches) != 1:
        raise ValueError("Need one exact rack match. Check fl_get_project and specify channel i")
    row = matches[0]
    idx = row["i"]
    data = await run([("fl_plugin_preset", {"track": idx, "slot": -1, "op": "info"})])
    plugin = data["fl_plugin_preset"]
    if (plugin.get("track") != idx or plugin.get("slot") != -1 or
            key(plugin.get("plugin_name")) != wanted):
        raise ValueError("Generator mismatch. Check the actual loaded instrument, not just its label")
    return dict(project=project, rack=rack, channel=idx, label=row["name"],
                instrument=plugin["plugin_name"], muted=row.get("mute"), volume=row.get("vol_norm"))


async def apply_target(run, target, notes, play, expires):
    """One confirmed operation. Never retry, roll back or infer note insertion from a hotkey."""
    idx = target["channel"]

    async def unchanged():
        if time.time() >= expires:
            return False
        current = await inspect_target(run, target["instrument"], idx)
        return current == target and time.time() < expires

    if not await unchanged():
        raise ValueError("FL state changed or preview expired")
    report = dict(channel=idx, selected=False, notes_triggered=False, notes_verified=False,
                  playback_started=False)
    stage = "select"
    try:
        reply = (await run([(SELECT, {"channel": idx})]))[SELECT]
        if (reply.get("ok") is not True or type(reply.get("selected")) is not int
                or type(reply.get("channel")) is not int or reply["channel"] != idx
                or reply["selected"] != idx or reply.get("name") != target["label"]):
            return dict(report, stopped_at=stage, reason="selection_unconfirmed")
        report.update(selected=True, piano_roll_retargeted=reply.get("piano_roll_retargeted") is True)
        if not notes:
            return report
        if not report["piano_roll_retargeted"]:
            return dict(report, stopped_at="target", reason="open_piano_roll_and_preview_again")
        stage = "before_notes"
        if not await unchanged():
            return dict(report, stopped_at=stage, reason="state_changed_or_expired")
        stage = "append"
        result = (await run(Plan(notes=notes).calls()))[WRITE]
        report["notes_triggered"] = result.get("triggered") is True
        if (not report["notes_triggered"] or result.get("ok") is not True
                or result.get("focused") is not True or result.get("mode") != "append"
                or result.get("count") != len(notes)
                or (result.get("piano_roll_ensured") or {}).get("ok") is not True):
            return dict(report, stopped_at=stage, reason="inspect_piano_roll_before_retrying")
        if not play:
            return report
        stage = "before_play"
        if not await unchanged():
            return dict(report, stopped_at=stage, reason="state_changed_or_expired")
        stage = "play"
        started = (await run([("fl_play", {})]))["fl_play"]
        if started.get("playing") is not True:
            return dict(report, stopped_at=stage, reason="playback_unconfirmed")
        stage = "playback_readback"
        transport = (await run([("fl_get_play_state", {})]))["fl_get_play_state"]
        if transport.get("playing") is not True or transport.get("recording") is not False:
            return dict(report, stopped_at=stage, reason="playback_unconfirmed")
        report["playback_started"] = True
        stage = "master_meter"
        meter = (await run([("fl_get_track_level", {"track": 0})]))["fl_get_track_level"]
        report["master_peak_db"] = meter.get("peak_db")
        return report
    except Exception:
        return dict(report, stopped_at=stage, reason="bridge_or_state_error_check_FL_before_retrying")
