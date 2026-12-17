# quirk-config-api Specification

## Purpose
Let an administrator read and change, from a browser, the quirks configured for one Versatile Thermostat, through websocket commands that apply the same rules as the Home Assistant config flow.

## Requirements

### Requirement: Administrators only
Every websocket command of the integration SHALL be refused for a user who is not an administrator, before any read or write.

#### Scenario: Non-administrator
- **WHEN** a user who is not an administrator sends any command `vtherm_quirks/...`
- **THEN** the answer is the error `unauthorized` and no configuration is read or changed

#### Scenario: Administrator
- **WHEN** an administrator sends `vtherm_quirks/thermostat` for an existing thermostat
- **THEN** the command is accepted

### Requirement: Commands exist while the service entry is loaded
The commands SHALL be registered once, when the service entry is set up, and SHALL answer for any Versatile Thermostat entry, whether or not a quirk entry targets it. While the service entry is not loaded, every command SHALL answer the error `service_unavailable` and change nothing.

#### Scenario: Thermostat without quirks entry
- **WHEN** an administrator reads a thermostat that has no quirk entry
- **THEN** the answer says that no entry exists and lists no quirk

#### Scenario: Setup twice
- **WHEN** the service entry is set up again after a reload
- **THEN** each command is registered once and answers once

#### Scenario: Service not loaded
- **WHEN** the service entry is removed and an administrator sends a command
- **THEN** the error is `service_unavailable`

### Requirement: Read the quirks of a thermostat
`vtherm_quirks/thermostat` SHALL return, for one Versatile Thermostat entry id: its name, its type, whether it is eligible (at least one compatible quirk), the id of the entry of the integration or null, the revision, and for each underlying of the thermostat the configured quirk (id, title, entities, options with defaults filled) or none.

#### Scenario: Thermostat with one quirk
- **WHEN** the entry of a thermostat with two underlyings holds a quirk for the first one
- **THEN** the answer lists both underlyings, the first with its quirk, entities and resolved options, the second without a quirk

#### Scenario: Unknown thermostat
- **WHEN** the id is not the entry of a Versatile Thermostat, or is its central configuration
- **THEN** the error is `thermostat_not_found`

### Requirement: List the thermostats that have quirks
`vtherm_quirks/list` SHALL return one line for each quirk entry of the integration, never the service entry: the thermostat id, its name, the entry id and the number of quirks.

#### Scenario: Two entries
- **WHEN** two thermostats have an entry
- **THEN** the answer has two lines with their thermostat ids and quirk counts

### Requirement: Candidates for an underlying
`vtherm_quirks/candidates` SHALL return, for one thermostat, each underlying with the quirks compatible with the thermostat, the quirk detected from the device of the underlying (or none) and, for each compatible quirk, the entities found by the discovery of its roles.

#### Scenario: Detected quirk
- **WHEN** the device of an underlying matches the quirk `sonoff_trv_zbt`
- **THEN** that quirk is marked as detected and its roles carry the entities found on the device

#### Scenario: No compatible quirk
- **WHEN** the thermostat is over a switch
- **THEN** the answer has no candidate and `eligible` is false

### Requirement: Create a quirk
`vtherm_quirks/create` SHALL add the quirk of an underlying that has none, after the validation of the quirk configuration, and SHALL create the entry of the integration for the thermostat when none exists.

#### Scenario: First quirk of a thermostat
- **WHEN** an administrator creates a valid quirk for a thermostat without entry
- **THEN** an entry targeting the thermostat exists with that quirk, and the answer returns the new state with `saved` true

#### Scenario: Second quirk on an existing entry
- **WHEN** a valid quirk is created for another underlying of a thermostat that has an entry
- **THEN** the entry holds both quirks and the first one is unchanged

#### Scenario: Underlying already configured
- **WHEN** the underlying already has a quirk
- **THEN** the error is `already_configured` and nothing is written

#### Scenario: Two creates at once
- **WHEN** two creates for two underlyings of a thermostat without entry arrive together
- **THEN** both succeed and the entry holds both quirks

### Requirement: Update a quirk
`vtherm_quirks/update` SHALL replace the entities and the options of the quirk of an underlying, keeping its quirk id, and SHALL refuse a request made from an older revision.

#### Scenario: Change an option
- **WHEN** an administrator updates an option with a valid value and the current revision
- **THEN** the stored options hold the new value and the answer returns the new revision

#### Scenario: Stale revision
- **WHEN** the entry changed since the revision that the request carries
- **THEN** the error is `stale_revision`, nothing is written, and the error does not hide the current state

#### Scenario: Nothing to update
- **WHEN** the underlying has no quirk
- **THEN** the error is `quirk_not_configured`

### Requirement: Delete a quirk
`vtherm_quirks/delete` SHALL remove the quirk of an underlying. When it was the last quirk of the entry, the entry itself SHALL be removed.

#### Scenario: Delete one of two quirks
- **WHEN** an entry holds two quirks and one is deleted
- **THEN** the entry stays with the other quirk

#### Scenario: Delete the last quirk
- **WHEN** the only quirk of an entry is deleted
- **THEN** the entry no longer exists and the thermostat reads as without entry

### Requirement: Refused writes give field errors
A create or an update that fails the validation SHALL write nothing and SHALL answer with `saved` false and an `errors` map from a field (an option key or `entities.<role>`) to a code.

#### Scenario: Option out of range
- **WHEN** an option of a quirk is above its maximum
- **THEN** nothing is written, `saved` is false and `errors` names that option

#### Scenario: Several faulty fields
- **WHEN** one option and one entity are invalid in the same request
- **THEN** `errors` holds both

### Requirement: Closed input
The commands SHALL refuse a field that they do not define, and SHALL accept as input only identifiers (thermostat, underlying, quirk, role), entity ids, option values and the revision. Option values SHALL only be stored after they passed the validation of the quirk.

#### Scenario: Unknown field
- **WHEN** a command carries a field that it does not define
- **THEN** the request is refused as invalid and nothing is written

#### Scenario: Invalid language
- **WHEN** a command carries a `language` that is not a language tag (for example `../../x`)
- **THEN** it is refused as invalid before any lookup and nothing is read or written

#### Scenario: Unknown option key
- **WHEN** an update carries an option that the quirk does not define
- **THEN** it is refused and not stored

### Requirement: State and alerts
`vtherm_quirks/status` SHALL return, for one thermostat, the state of each of its quirks (running, not started, not configured because a required entity is missing, ignored because unknown or incompatible) and the alerts currently reported for it, each with its key, its severity and its title and description translated in the language of the request.

#### Scenario: Running quirk with an alert
- **WHEN** a quirk reports the issue `entity_disabled`
- **THEN** the status lists that alert with the title and the description of the language asked, placeholders filled

#### Scenario: Two readers at once
- **WHEN** two status requests for the same thermostat arrive together (two browser tabs)
- **THEN** both are answered with the same state and neither waits for the other

#### Scenario: Thermostat not started
- **WHEN** the thermostat has no manager of the integration yet
- **THEN** the state of the quirks is `not_started` and only the alerts of the entry (unknown or incompatible quirk) are listed
