# Design

## Context

`SonoffTrvzbQuirk` writes `closing = 100 - opening` after each valve command (`closing_for`, slam close and restore of the closing degree). The TRV therefore ends at the same position whether it is idle or heating, and its internal sensor does not matter. `sonoff_trv_zbt` is different: it uses the setting and requires it off.

## Decisions

1. **New issue key `sync_device_internal_temp_unneeded`**, WARNING, raised in `check_configuration` when `entry_infos["sync_device_internal_temp"]` (`VT_CONF_SYNC_DEVICE_INTERNAL_TEMP`) is truthy, like `sonoff_trv_zbt`. The existing key is not reused because its text is wrong for the TRVZB. A warning, not an error: nothing is broken, only traffic is wasted.
2. **No write to `temperature_sensor_select`.** The quirk does not manage the sensor and adding that role would not change the valve position.
3. **Text** in en, fr and de says: unnecessary here, closing degree = 100 - opening, turn the synchronization off.

## Risks

- A user without direct valve control would see the warning wrongly. The quirk only applies to direct valve control (`SCOPE_OVER_CLIMATE_VALVE`), so it does not apply there.
