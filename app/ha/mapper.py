from pathlib import Path
from typing import Any, Optional, Union

import yaml

from app.config import get_settings
from app.core.errors import AppError


class MappingError(AppError):
    """Raised when a device or scene mapping cannot be resolved."""


def load_yaml_file(path: Union[str, Path]) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


class DeviceMapper:
    def __init__(
        self,
        devices_path: Optional[Union[str, Path]] = None,
        scenes_path: Optional[Union[str, Path]] = None,
    ):
        base_dir = Path(__file__).resolve().parent.parent.parent
        settings = get_settings()
        self.devices_path = Path(devices_path or settings.DEVICES_CONFIG_PATH or base_dir / "config" / "devices.yaml")
        self.scenes_path = Path(scenes_path or settings.SCENES_CONFIG_PATH or base_dir / "config" / "scenes.yaml")
        self._devices = load_yaml_file(self.devices_path)
        self._scenes = load_yaml_file(self.scenes_path)

    def get_room(self, room_id: str) -> dict[str, Any]:
        rooms = self._devices.get("rooms", {})
        if room_id not in rooms:
            raise MappingError(f"Room '{room_id}' not found")
        return rooms[room_id]

    def _get_device(self, room_id: str, category: str, name: str) -> str:
        room = self.get_room(room_id)
        category_map = room.get(category, {})
        if name not in category_map:
            raise MappingError(f"{category.capitalize()} '{name}' not found in room '{room_id}'")
        return category_map[name]

    def get_light_entity(self, room_id: str, light: str = "main") -> str:
        return self._get_device(room_id, "lights", light)

    def get_sensor_entity(self, room_id: str, sensor: str) -> str:
        return self._get_device(room_id, "sensors", sensor)

    def get_climate_entity(self, room_id: str, climate: str = "ac") -> str:
        return self._get_device(room_id, "climate", climate)

    def get_scene_entity(self, scene_id: str) -> str:
        scenes = self._scenes.get("scenes", {})
        if scene_id not in scenes:
            raise MappingError(f"Scene '{scene_id}' not found")
        return scenes[scene_id]["ha_entity"]

    def get_script_entity(self, script_id: str) -> str:
        scripts = self._scenes.get("scripts", {})
        if script_id not in scripts:
            raise MappingError(f"Script '{script_id}' not found")
        return scripts[script_id]["ha_entity"]

    def list_rooms(self) -> list[str]:
        return list(self._devices.get("rooms", {}).keys())

    def list_room_devices(self, room_id: str) -> dict[str, list[str]]:
        room = self.get_room(room_id)
        return {category: list(entities.keys()) for category, entities in room.items() if category != "name"}
