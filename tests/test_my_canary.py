from lab.canary import StickyRouter


def test_existing_sessions_stay_sticky_during_ramp():
    router = StickyRouter()
    router.set_percent(5)
    sessions = [f"ticket-{i}" for i in range(500)]
    original = {sid: router.assign(sid) for sid in sessions}
    assert set(original.values()) == {"stable", "canary"}
    for percent in (25, 50, 100, 0):
        router.set_percent(percent)
        assert {sid: router.assign(sid) for sid in sessions} == original


def test_abort_drains_existing_canaries_and_routes_new_sessions_to_stable():
    router = StickyRouter()
    router.set_percent(100)
    for sid in ("z", "a"):
        assert router.assign(sid) == "canary"
    assert router.abort() == ["a", "z"]
    assert router.canary_percent == 0
    router.set_percent(100)
    assert router.assign("new") == "stable"
    assert router.assign("a") == "canary"
    router.end_session("a")
    assert router.abort() == ["z"]
    assert router.assign("a") == "stable"


def test_new_session_uses_strict_bucket_boundary_and_can_be_reassigned_after_close():
    router = StickyRouter()
    sid = "boundary-ticket"
    router.set_percent(router.bucket(sid))
    assert router.assign(sid) == "stable"
    router.set_percent(router.bucket(sid) + 1)
    assert router.assign(sid) == "stable"
    router.end_session(sid)
    assert router.assign(sid) == "canary"
