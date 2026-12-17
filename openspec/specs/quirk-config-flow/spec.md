# quirk-config-flow Specification

## Purpose
Keep one validation and one write path for the quirk configuration, whether it comes from the Home Assistant config flow, the options flow, the `import` step or a websocket command, and state the minimum version of `vtherm_api`.

## Requirements

### Requirement: One validation for every source
A quirk configuration SHALL be accepted only when its thermostat, underlying, quirk, entities and options pass the same checks, whether it comes from the config flow, the options flow, the `import` step or a websocket command. The checks are the compatibility of the quirk, the entity ids (format `cv.entity_id`, accepted domain, required roles) and `resolve_options`.

#### Scenario: Entity of the wrong domain
- **WHEN** a role that accepts `number` entities receives a `sensor` entity id
- **THEN** the configuration is refused with an error on that role

#### Scenario: Required role missing
- **WHEN** a required role is empty
- **THEN** the configuration is refused with an error on that role

#### Scenario: Malformed entity id
- **WHEN** a role receives a value that is not an entity id
- **THEN** the configuration is refused with an error on that role

#### Scenario: Incompatible quirk
- **WHEN** a quirk that needs direct valve control is given for a thermostat without it
- **THEN** the configuration is refused as `quirk_not_compatible`

#### Scenario: Same rule in the flow
- **WHEN** the same invalid values are given through the options flow
- **THEN** the flow shows the same refusal

### Requirement: Import step
The config flow SHALL have a step `import`. With the data `service` true it SHALL create the service entry with no form. With the thermostat id and the quirks it SHALL validate them, set the unique id to the thermostat id, and create the quirk entry, and it SHALL abort with `service_missing` when the service entry does not exist and with `already_configured` when an entry exists for the thermostat. Any other data SHALL abort with `invalid_import`.

#### Scenario: Import of the service
- **WHEN** the step receives `service` true and no service entry exists
- **THEN** the service entry is created without a form

#### Scenario: Import without service
- **WHEN** the step receives a thermostat and no service entry exists
- **THEN** the flow aborts with `service_missing`

#### Scenario: Import for a new thermostat
- **WHEN** the step receives a valid configuration for a thermostat without entry
- **THEN** an entry is created with `target_vtherm_unique_id` and the quirks in the stored structure

#### Scenario: Entry exists
- **WHEN** an entry targets the thermostat already
- **THEN** the flow aborts with `already_configured`

#### Scenario: Invalid data
- **WHEN** the data fails the validation
- **THEN** the flow aborts with a reason and no entry is created

### Requirement: Stored structure unchanged
Every write SHALL keep the stored structure of the entry (`target_vtherm_unique_id`, `quirks` by underlying, each with `quirk`, `entities` and `options`). An entry written by an older version SHALL be read without migration, and an entry written by a service SHALL be read by the manager without change.

#### Scenario: Entry from version 0.4.0-beta1
- **WHEN** an entry created before this change is read by the services
- **THEN** its quirks are listed and can be updated

#### Scenario: Existing flows
- **WHEN** the service entry exists and the user flow and the options flow run as before
- **THEN** their quirk steps, fields and results are unchanged, and the existing tests pass with no other edit than starting from a state that has the service entry

#### Scenario: Service entry among the entries
- **WHEN** the code reads the entries of the domain
- **THEN** the service entry is never read as a quirk entry (no target thermostat, no quirks, not counted as another loaded quirk entry)

### Requirement: Writes of one thermostat are serialized
Writes for the same thermostat (from the options flow or from a command), including the creation of its first quirk when no entry exists, SHALL be done one at a time. A write carrying a revision that is not the current one SHALL be refused. The revision and the detection of a change SHALL compare the resolved configuration, so that equal values written differently (`1` and `1.0`) are the same.

#### Scenario: Two updates at once
- **WHEN** two updates of the same entry arrive together
- **THEN** they are applied one after the other, and the second is refused as `stale_revision` if it carried the first revision

#### Scenario: Two creates at once without entry
- **WHEN** two creates for two underlyings of a thermostat without entry arrive together
- **THEN** both succeed, the first creates the entry and the second adds its underlying to it

#### Scenario: Create on a configured underlying
- **WHEN** two creates for the same underlying arrive together
- **THEN** the first succeeds and the second is refused as `already_configured`

#### Scenario: Equal value written differently
- **WHEN** an update carries `1` for an option stored as `1.0`
- **THEN** `changed` is false and the thermostat is not reloaded

### Requirement: The options flow applies only what it changed
The options flow SHALL write, for each underlying, only a decision that differs from the quirks that the entry held when the flow started: a new or changed quirk, the choice `none` (which deletes the quirk of that underlying), and an underlying that is no longer in the thermostat (which is deleted). A decision equal to the snapshot SHALL NOT be written. When every decision is `none`, the flow SHALL abort with `no_quirk_selected` and write nothing.

#### Scenario: Options flow finishes after a UI write
- **WHEN** the options flow was opened before a UI write to another underlying and finishes after it
- **THEN** its result does not erase the quirk that the UI wrote in the meantime

#### Scenario: Choose none
- **WHEN** the user chooses `none` for an underlying that has a quirk and keeps another quirk
- **THEN** the quirk of that underlying is deleted and the other stays

#### Scenario: Underlying removed from the thermostat
- **WHEN** the entry holds a quirk for an underlying that the thermostat no longer lists, and the flow finishes
- **THEN** that quirk is deleted

#### Scenario: Everything none
- **WHEN** every underlying is set to `none`
- **THEN** the flow aborts with `no_quirk_selected` and the entry is unchanged

#### Scenario: Entry removed while the flow is open
- **WHEN** the UI deletes the last quirk (the entry is removed) while the options flow is open, and the flow finishes
- **THEN** nothing is written, no error is raised and the flow aborts with `entry_removed`

### Requirement: A write reloads the thermostat
When the data of the entry changes, only the targeted Versatile Thermostat SHALL be reloaded so that it rebuilds its quirk instances, which resets their counters. A write that leaves the data unchanged SHALL NOT reload it. Removing an entry SHALL release the thermostat as today.

#### Scenario: Option changed
- **WHEN** an option is updated
- **THEN** the thermostat is reloaded once and the running quirk uses the new value

#### Scenario: Same data
- **WHEN** an update carries the stored values
- **THEN** the answer says `changed` false and no reload is scheduled

#### Scenario: Quirk deleted while running
- **WHEN** the quirk of a running thermostat is deleted
- **THEN** the thermostat is reloaded and the quirk instance is stopped, with its background tasks cancelled

### Requirement: Minimum versions
The integration SHALL require `vtherm_api` 0.13.1 or later in its manifest and its test requirements, and every text of the repository that states the minimum SHALL say 0.13.1. It SHALL require Home Assistant 2026.9 or later in `hacs.json` and in the READMEs.

#### Scenario: Manifest
- **WHEN** the manifest is read
- **THEN** `requirements` holds `vtherm_api>=0.13.1`

#### Scenario: Home Assistant minimum
- **WHEN** `hacs.json` and the READMEs are read
- **THEN** `homeassistant` is `2026.9.0` and the READMEs say Home Assistant 2026.9 or later

#### Scenario: Texts
- **WHEN** the READMEs, CONTRIBUTING.md, the repair `hooks_unavailable` in the three languages, the comment of the CI and the CHANGELOG are searched for the minimum
- **THEN** none says 0.10.0 as the required version
