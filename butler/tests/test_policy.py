def test_light_allowed(policy):
    assert policy.evaluate("light.study_main", "turn_on", {"brightness_pct": 40}).outcome == "allow"


def test_lock_denied(policy):
    assert policy.evaluate("lock.front_door", "unlock", {}).outcome == "deny"
    assert not policy.is_visible("lock.front_door")


def test_unknown_action_denied(policy):
    d = policy.evaluate("light.study_main", "explode", {})
    assert d.outcome == "deny" and "turn_on" in d.reason


def test_sensor_read_only(policy):
    assert policy.evaluate("sensor.study_temp", "turn_on", {}).outcome == "deny"


def test_climate_ranges(policy):
    assert policy.evaluate("climate.ac", "set_temperature", {"temperature": 26}).outcome == "allow"
    assert policy.evaluate("climate.ac", "set_temperature", {"temperature": 16}).outcome == "confirm"
    assert policy.evaluate("climate.ac", "set_temperature", {"temperature": 40}).outcome == "deny"
    assert policy.evaluate("climate.ac", "set_temperature", {}).outcome == "deny"


def test_confirm_domain_and_scene(policy):
    assert policy.evaluate("cover.study_curtain", "open_cover", {}).outcome == "confirm"
    assert policy.evaluate("scene.leave_home", "turn_on", {}).outcome == "confirm"
    assert policy.evaluate("scene.movie", "turn_on", {}).outcome == "allow"


def test_filter_params(policy):
    assert policy.filter_params("light", "turn_on", {"brightness_pct": 30, "temperature": 20, "rgb_color": None}) == {"brightness_pct": 30}


def test_pending_roundtrip(policy):
    cid = policy.create_pending("cover.x", "open_cover", {}, "open")
    assert policy.pop_pending(cid).entity_id == "cover.x"
    assert policy.pop_pending(cid) is None
