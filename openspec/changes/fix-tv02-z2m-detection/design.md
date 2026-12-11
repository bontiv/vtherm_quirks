# Design

## Context

`TuyaTv02Quirk._is_zha()` reads the `preset_modes` attribute of the climate and returns True when it holds `none` (`ZHA_MANUAL`) or
`schedule` (`ZHA_SCHEDULE`). `_manual()` and `_schedule()` pick the preset names from it, and the base class `TuyaPresetQuirk` enforces
them. See proposal.md - Why for the effect of the `none` that the MQTT climate of Home Assistant adds.

Preset names, as the quirk already declares them:

| Integration  | Manual   | Schedule   | Other                         |
|--------------|----------|------------|-------------------------------|
| Zigbee2MQTT  | `manual` | `auto`     | `holiday` (+ `none` from HA)  |
| ZHA          | `none`   | `schedule` | `holiday`, `frost protect`    |

## Goals / Non-Goals

**Goals:**
- Pick the right preset names for a Zigbee2MQTT valve whose list holds `none`.
- Keep the ZHA behaviour as it is.

**Non-Goals:**
- Changing how the device is matched (`match_device`) or any other quirk.
- Detecting the integration for quirks that have no ZHA branch.

## Decisions

### Zigbee2MQTT presets win over the ZHA ones
`_is_zha()` returns False when `manual` or `auto` is in the list, and only then applies the current test (`none` or `schedule`). This is
the fix suggested in the issue. `manual` and `auto` are not expected in a ZHA list: the ZHA presets of the TV02 are `none`, `schedule`,
`holiday` and `frost protect`, and the ZHA climate presets as known (`none`, `away`, `schedule`, `comfort`, `eco`, `boost`, `complex`,
`temporary manual`, `frost protect`) hold neither. Not verified: the `zha` package is not installed in the dev container, so this
list was not read from its sources.

Alternative considered: read the platform of the climate in the entity registry (`mqtt` or `zha`), as `_zigbee_roles.is_z2m` does for
the device. It does not depend on preset names, but it adds a registry lookup to a method called on every state change, and it would
still need the preset names to be right. Rejected for this bug fix: the preset test is enough, local, and matches the issue.

### An empty or unknown list stays Zigbee2MQTT
With no `manual`, `auto`, `none` nor `schedule` (no state yet, empty list), the quirk keeps its current default, the Zigbee2MQTT names.

### No change to the other Tuya quirks
`TuyaPresetQuirk` has no integration detection. `moes_trv601` uses fixed Zigbee2MQTT names and only compares the current preset to the
wanted one, so an extra `none` in the list has no effect.

## Risks / Trade-offs

- [Before its first MQTT message, the MQTT climate shows the preset `none`] → Under Zigbee2MQTT the quirk now sends `manual` for it,
  which is the right preset; Zigbee2MQTT publishes the real preset right after, so it costs at most one correction.
- [A future integration or converter puts `manual` or `auto` in a ZHA list] → The ZHA test in `tests/quirks/test_tuya_tv02.py` keeps
  the current ZHA list, so such a change would be seen when the list in the tests is updated.

## Migration Plan

None: no option, storage or entity changes. A repair `preset_keeps_changing` raised before the fix goes away after the restart that
loads the new version.
