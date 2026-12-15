"""JSON description of the entity roles and the options of the quirks.

Built from ``entity_roles()`` and ``options_schema()`` of each quirk, through
the public ``serialize()`` of each selector (no serialization library: Home
Assistant 2026.9 and later do not provide ``voluptuous_serialize``). Labels
come from ``translations/<language>.json``: language, then English, then the key.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN
from .quirks import BaseQuirk

LANGUAGE_PATTERN = r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$"
_PREFIX = f"component.{DOMAIN}"


async def async_get_texts(hass: HomeAssistant, language: str | None) -> dict[str, str]:
    """Translations of the integration: English, overridden by the language asked.

    ``language`` has been checked against ``LANGUAGE_PATTERN`` by the caller;
    it is only given to Home Assistant, never used as a file name here.
    """
    language = language or hass.config.language
    texts: dict[str, str] = {}
    for lang in dict.fromkeys(["en", language]):
        for category in ("config", "selector"):
            texts.update(await async_get_translations(hass, lang, category, [DOMAIN]))
    return texts


def _selector_field(selector: Any) -> dict[str, Any]:
    """Type and parameters of a selector, from its public serialization."""
    (kind, config), = selector.serialize()["selector"].items()
    config = config or {}
    if kind == "boolean":
        return {"type": "boolean"}
    if kind == "number":
        return {
            "type": "number",
            "min": config.get("min"),
            "max": config.get("max"),
            "step": config.get("step"),
            "unit": config.get("unit_of_measurement"),
            "mode": config.get("mode"),
        }
    if kind == "select":
        return {
            "type": "select",
            "choices": [{"value": opt["value"] if isinstance(opt, Mapping) else opt, "label": None} for opt in config.get("options", [])],
            "translation_key": config.get("translation_key"),
        }
    return {"type": "unsupported"}


def describe_options(quirk: type[BaseQuirk], texts: Mapping[str, str]) -> list[dict[str, Any]]:
    """The option fields of a quirk, in the order of its schema."""
    fields = []
    for marker, selector in quirk.options_schema().schema.items():
        key = str(marker)
        field = _selector_field(selector)
        default = marker.default() if marker.default is not vol.UNDEFINED else vol.UNDEFINED
        translation_key = field.pop("translation_key", None)
        for choice in field.get("choices", []):
            choice["label"] = texts.get(f"{_PREFIX}.selector.{translation_key}.options.{choice['value']}", str(choice["value"]))
        fields.append(
            {
                "key": key,
                "required": isinstance(marker, vol.Required),
                "default": None if default is vol.UNDEFINED else default,
                **field,
                "label": texts.get(f"{_PREFIX}.config.step.options.data.{key}", key),
                "description": texts.get(f"{_PREFIX}.config.step.options.data_description.{key}", ""),
            }
        )
    return fields


def describe_quirk(quirk: type[BaseQuirk], texts: Mapping[str, str]) -> dict[str, Any]:
    """The descriptor of a quirk: entity roles and options with their labels."""
    return {
        "quirk": quirk.quirk_id,
        "title": texts.get(f"{_PREFIX}.selector.quirk.options.{quirk.quirk_id}", quirk.title),
        "component": None,
        "entities": [
            {
                "key": role.key,
                "domains": list(role.domains),
                "required": role.required,
                "label": texts.get(f"{_PREFIX}.config.step.entities.data.{role.key}", role.key),
                "description": texts.get(f"{_PREFIX}.config.step.entities.data_description.{role.key}", ""),
            }
            for role in quirk.entity_roles()
        ],
        "options": describe_options(quirk, texts),
    }


async def async_describe(hass: HomeAssistant, quirks: Iterable[type[BaseQuirk]], language: str | None) -> list[dict[str, Any]]:
    """Descriptors of some quirks, with the texts of a language."""
    texts = await async_get_texts(hass, language)
    return [describe_quirk(quirk, texts) for quirk in quirks]
