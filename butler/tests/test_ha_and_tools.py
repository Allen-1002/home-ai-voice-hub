import json

from butler.tools import Toolbox


async def test_devices_filtered(ha):
    ids = {d.entity_id for d in await ha.devices()}
    assert "light.study_main" in ids
    assert "light.hidden" not in ids        # excluded in config
    assert "lock.front_door" not in ids     # blocked by policy
    assert "switch.nas" not in ids          # domain not included


async def test_prompt_list_hides_nothing_sensitive(ha):
    text = ha.prompt_device_list(await ha.devices())
    assert "书房主灯" in text and "lock" not in text


async def test_get_state_filters_attributes(ha):
    st = await ha.get_state("light.study_main")
    assert st["attributes"] == {"brightness": 100}


async def test_control_light(ha, fake_ha, policy, memory):
    tb = Toolbox(ha, policy, memory)
    res = await tb.execute("control_device", json.dumps({"entity_id": "light.study_main", "action": "turn_on", "brightness_pct": 40, "temperature": 99}))
    assert res["ok"] and res["result"]["state"] == "on"
    assert fake_ha.calls == [("light", "turn_on", {"entity_id": "light.study_main", "brightness_pct": 40})]


async def test_confirm_flow(ha, fake_ha, policy, memory):
    tb = Toolbox(ha, policy, memory)
    res = await tb.execute("control_device", {"entity_id": "scene.leave_home", "action": "turn_on"})
    assert res["need_confirmation"] and not fake_ha.calls
    res2 = await tb.execute("confirm_action", {"confirmation_id": res["confirmation_id"]})
    assert res2["ok"] and fake_ha.calls[0][:2] == ("scene", "turn_on")
    res3 = await tb.execute("confirm_action", {"confirmation_id": res["confirmation_id"]})
    assert not res3["ok"]


async def test_blocked_and_hidden(ha, fake_ha, policy, memory):
    tb = Toolbox(ha, policy, memory)
    assert not (await tb.execute("control_device", {"entity_id": "lock.front_door", "action": "unlock"}))["ok"]
    assert not (await tb.execute("control_device", {"entity_id": "switch.nas", "action": "turn_off"}))["ok"]
    assert not fake_ha.calls


async def test_bad_input(ha, policy, memory):
    tb = Toolbox(ha, policy, memory)
    assert not (await tb.execute("control_device", "{not json"))["ok"]
    assert not (await tb.execute("nope", {}))["ok"]
    assert not (await tb.execute("control_device", {"action": "turn_on"}))["ok"]


async def test_memory_tools(policy, memory):
    tb = Toolbox(None, policy, memory)
    assert {t["name"] for t in tb.definitions} == {"remember", "forget", "get_current_time"}
    r = await tb.execute("remember", {"fact": "习惯空调 26 度"})
    assert memory.list_facts() == [(r["fact_id"], "习惯空调 26 度")]
    assert (await tb.execute("forget", {"fact_id": r["fact_id"]}))["ok"]
    assert memory.list_facts() == []
    assert not (await tb.execute("list_devices", {}))["ok"]   # no HA -> tool not offered
