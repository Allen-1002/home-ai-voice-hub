import os

import pytest

from app.ha.mapper import DeviceMapper, MappingError


@pytest.fixture
def mapper(tmp_path):
    devices = tmp_path / "devices.yaml"
    devices.write_text(
        """
rooms:
  study:
    name: 书房
    lights:
      main: light.study_main
      desk: light.study_desk
    sensors:
      motion: binary_sensor.study_motion
      temperature: sensor.study_temperature
  bedroom:
    name: 卧室
    lights:
      main: light.bedroom_main
      night: light.bedroom_night
    climate:
      ac: climate.bedroom_ac
  living_room:
    name: 客厅
    lights:
      main: light.living_room_main
    sensors:
      motion: binary_sensor.living_room_motion
      temperature: sensor.living_room_temperature
""",
        encoding="utf-8",
    )
    scenes = tmp_path / "scenes.yaml"
    scenes.write_text(
        """
scenes:
  sleep_mode:
    name: 睡眠模式
    ha_entity: scene.sleep_mode
    risk: low
  leave_home:
    name: 离家模式
    ha_entity: scene.leave_home
    risk: medium

scripts:
  check_home_status:
    name: 检查家庭状态
    ha_entity: script.check_home_status
    risk: low
""",
        encoding="utf-8",
    )
    return DeviceMapper(devices_path=devices, scenes_path=scenes)


def test_load_study_main_light(mapper):
    assert mapper.get_light_entity("study", "main") == "light.study_main"


def test_load_study_desk_light(mapper):
    assert mapper.get_light_entity("study", "desk") == "light.study_desk"


def test_load_bedroom_ac(mapper):
    assert mapper.get_climate_entity("bedroom", "ac") == "climate.bedroom_ac"


def test_load_living_room_motion(mapper):
    assert mapper.get_sensor_entity("living_room", "motion") == "binary_sensor.living_room_motion"


def test_unknown_room(mapper):
    with pytest.raises(MappingError):
        mapper.get_room("unknown_room")


def test_unknown_light(mapper):
    with pytest.raises(MappingError):
        mapper.get_light_entity("study", "unknown")


def test_unknown_scene(mapper):
    with pytest.raises(MappingError):
        mapper.get_scene_entity("unknown_scene")


def test_list_rooms_does_not_expose_secrets(mapper):
    rooms = mapper.list_rooms()
    assert "study" in rooms
    assert "bedroom" in rooms
    assert "living_room" in rooms
    assert all("token" not in room.lower() for room in rooms)


def test_mapper_uses_settings_config_path(monkeypatch, tmp_path):
    devices = tmp_path / "local_devices.yaml"
    devices.write_text(
        "rooms:\n  study:\n    name: 书房\n    lights:\n      main: light.from_settings\n    sensors: {}\n",
        encoding="utf-8",
    )
    scenes = tmp_path / "local_scenes.yaml"
    scenes.write_text("scenes: {}\nscripts: {}\n", encoding="utf-8")

    monkeypatch.setenv("DEVICES_CONFIG_PATH", str(devices))
    monkeypatch.setenv("SCENES_CONFIG_PATH", str(scenes))

    from app.config import get_settings

    get_settings.cache_clear()
    mapper = DeviceMapper()
    assert mapper.get_light_entity("study", "main") == "light.from_settings"
    get_settings.cache_clear()
