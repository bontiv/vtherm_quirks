# Spec Delta

## Purpose

Keep one validation and one write path for the quirk configuration, whether it comes from the Home Assistant config flow, the options flow, the `import` step or a websocket command, and state the minimum version of `vtherm_api`.

## ADDED Requirements

### Requirement: One validation for every source
A quirk configuration SHALL be accepted only when: the thermostat is a Versatile Thermostat entry that is not its central configuration; the underlying belongs to the thermostat; the quirk is compatible with the thermostat; each entity key is a role of the quirk, has an entity id of an accepted domain, and every required role is filled; and the options pass `resolve_options` of the quirk. The config flow, the options flow, the `import` step and the websocket commands SHALL apply this validation.

#### Scenario: Entity of the wrong domain
- **WHEN** a role that accepts `number` entities receives a `sensor` entity id
- **THEN** the configuration is refused with an error on that role

#### Scenario: Required role missing
- **WHEN** a required role is empty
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

### Requirement: Writes of one entry are serialized
Writes to the same entry (from the options flow or from a command) SHALL be done one at a time. A write carrying a revision that is not the current one SHALL be refused.

#### Scenario: Two updates at once
- **WHEN** two updates of the same entry arrive together
- **THEN** they are applied one after the other, and the second is refused as `stale_revision` if it carried the first revision

#### Scenario: Options flow finishes after a UI write
- **WHEN** the options flow was opened before a UI write and finishes after it
- **THEN** its result does not erase the quirks that the UI wrote in the meantime for other underlyings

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

### Requirement: Minimum vtherm_api version
The integration SHALL require `vtherm_api` 0.13.1 or later in its manifest and its test requirements, and every text of the repository that states the minimum SHALL say 0.13.1.

#### Scenario: Manifest
- **WHEN** the manifest is read
- **THEN** `requirements` holds `vtherm_api>=0.13.1`

#### Scenario: Texts
- **WHEN** the READMEs, CONTRIBUTING.md, the repair `hooks_unavailable` in the three languages, the comment of the CI and the CHANGELOG are searched for the minimum
- **THEN** none says 0.10.0 as the required version
