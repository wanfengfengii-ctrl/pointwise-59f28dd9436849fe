import json
import tempfile
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from tests import ShowRig, load_sample


class ManualClock:
    def __init__(self, tick=0):
        self.tick = tick

    def __call__(self):
        return self.tick

    def advance(self, ticks=1):
        if type(ticks) is not int or ticks < 0:
            raise ValueError("the fixture clock only advances by whole ticks")
        self.tick += ticks
        return self.tick


def sample_visible(frame, *, session_id, capture_id, sample_tick, window_id=None):
    report = {"session_id": session_id, "capture_id": capture_id,
              "text": frame["text"], "sample_tick": sample_tick}
    if "mark" in frame:
        report["mark"] = frame["mark"]
    if window_id is not None:
        report["window_id"] = window_id
    return report


def take_sample(call, clock, *, session_id, capture_id, window_id=None):
    tick = clock()
    status, frame = call("screen_frame", {"session_id": session_id})
    if status != 200:
        raise RuntimeError(f"cannot sample screen ({status}): {frame}")
    if clock() != tick:
        raise RuntimeError("the fixture clock changed during sampling")
    return sample_visible(frame, session_id=session_id, capture_id=capture_id,
                          sample_tick=tick, window_id=window_id)


def baseline_scenario(call, clock):
    def ok(operation, **data):
        status, result = call(operation, data)
        if status != 200:
            raise AssertionError((operation, status, result))
        return result

    edition = ok("publish", **load_sample())
    proof = ok("proof_preview", edition_id=edition["edition_id"], preset_guide="甲")
    session = "screenshot-rehearsal"
    ok("open", session_id=session, proof_id=proof["proof_id"])
    captures = []
    for no in (10, 20):
        render = ok("render_cue", session_id=session, station="main", cue_no=no,
                    request_id=f"r{no}")
        shown = ok("show_cue", session_id=session, render_id=render["render_id"],
                   request_id=f"s{no}")
        # V1 display projection used in this rehearsal has only the subtitle.
        frame = {"text": shown["text"]}
        captures.append(sample_visible(frame, session_id=session, capture_id="photo",
                                       sample_tick=clock()))
    clock.advance(4)
    closed = ok("close", session_id=session, request_id="handoff")
    manifest = ok("read_close", **closed)
    originals = [(line["request_id"], line["sequence"], line["text"])
                 for line in manifest["lines"]]
    expected = [("s10", 1, "请跟我走"), ("s20", 2, "请跟我走")]
    if captures[0] != captures[1] or originals != expected or "capture" in manifest:
        raise AssertionError((captures, manifest))
    return {"samples": captures, "displayed": originals, "reported_at": clock()}


def mark_mode_scenario(call, clock):
    def ok(operation, **data):
        status, result = call(operation, data)
        if status != 200:
            raise AssertionError((operation, status, result))
        return result

    edition = ok("publish", **load_sample())
    proof = ok("proof_preview", edition_id=edition["edition_id"], preset_guide="甲")
    session = "screenshot-checked"
    opened = ok("open", session_id=session, proof_id=proof["proof_id"], capture=True)
    if opened.get("capture_mode") != "mark":
        raise AssertionError(opened)
    first_render = ok("render_cue", session_id=session, station="main", cue_no=10, request_id="r10")
    ok("show_cue", session_id=session, render_id=first_render["render_id"], request_id="s10")
    # 校对员在 s10 仍可见时取景，帧上带角标。
    framed = take_sample(
        call, clock, session_id=session, capture_id="only-photo",
    )
    if set(framed) != {"session_id", "capture_id", "text", "sample_tick", "mark"}:
        raise AssertionError(framed)
    # 乙已出画后才离线上传；同文的第二实显角标不同。
    second_render = ok("render_cue", session_id=session, station="main", cue_no=20, request_id="r20")
    ok("show_cue", session_id=session, render_id=second_render["render_id"], request_id="s20")
    later_frame = ok("screen_frame", session_id=session)
    if later_frame["mark"] == framed["mark"]:
        raise AssertionError((framed, later_frame))
    receipt = ok("capture_check", **framed)
    if (receipt["show_id"], receipt["sequence"]) != ("s10", 1):
        raise AssertionError(receipt)
    # 同号同参复领原首执；每场只收一张，换号再报被拒。
    if ok("capture_check", **framed) != receipt:
        raise AssertionError("capture replay changed the receipt")
    status, rejected = call("capture_check", {**framed, "capture_id": "second-photo"})
    if (status, rejected) != (409, {"error": "request_conflict"}):
        raise AssertionError((status, rejected))
    manifest = ok("read_close", **ok("close", session_id=session, request_id="handoff"))
    if [line["request_id"] for line in manifest["lines"]] != ["s10", "s20"]:
        raise AssertionError(manifest)
    if manifest["capture"] != [receipt]:
        raise AssertionError(manifest)
    return {
        "mode": opened["capture_mode"],
        "frame": framed,
        "receipt": {key: receipt[key] for key in ("capture_id", "show_id", "sequence", "text")},
        "later_mark": later_frame["mark"],
    }


def main():
    clock = ManualClock(5)
    with tempfile.TemporaryDirectory(prefix="festival-capture-") as root:
        rig = ShowRig(Path(root) / "show.sqlite3")
        try:
            rig.start("all")
            server, _ = rig.listeners["all"]
            server.clock = clock
            opener = build_opener(ProxyHandler({}))
            with opener.open(f"http://127.0.0.1:{server.server_port}/healthz", timeout=5) as ready:
                if json.load(ready) != {"ready": True}:
                    raise AssertionError("readiness did not report a ready service")
            invoke = lambda op, data: rig.call(op, data, role="all")
            result = {
                "plain_session": baseline_scenario(invoke, clock),
                "capture_session": mark_mode_scenario(invoke, clock),
            }
        finally:
            rig.close()
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
