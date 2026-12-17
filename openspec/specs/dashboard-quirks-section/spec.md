# dashboard-quirks-section Specification

## Purpose
Add to the configuration of a thermostat in vtherm_dashboard a section that lists the quirks of its underlyings, only for the thermostats that can use quirks.

## Requirements

### Requirement: Section contribution
The module SHALL contribute one section to `thermostat_config` with the identifier `vtherm_quirks.tab.main`, a translated title, placed right after `core_tpi.tab.main`, drawing its own save actions (`save_actions` `component`).

#### Scenario: Placement
- **WHEN** the plugin is registered in the fake dashboard after the native plugins
- **THEN** `vtherm_quirks.tab.main` follows `core_tpi.tab.main` in the resolved sections

#### Scenario: Own save actions
- **WHEN** the contribution is read
- **THEN** its `save_actions` is `component`, so the dashboard draws no save card under it

### Requirement: Visible for over_climate and over_valve only
The section SHALL be visible for a saved thermostat of type `over_climate` or `over_valve` and for no other type. It SHALL be hidden when the thermostat id is empty or is `new` (the creation page). The type is the one of the draft shown by the dashboard; the server answers for the saved type.

#### Scenario: Over climate
- **WHEN** the visibility is evaluated for an `over_climate` thermostat
- **THEN** the section is visible

#### Scenario: Over valve
- **WHEN** the visibility is evaluated for an `over_valve` thermostat
- **THEN** the section is visible

#### Scenario: New thermostat
- **WHEN** the visibility is evaluated on the creation page, where the thermostat id is `new`, for an `over_climate` type taken from the unsaved draft
- **THEN** the section is not visible

#### Scenario: No thermostat id
- **WHEN** the thermostat id is empty or undefined
- **THEN** the section is not visible

#### Scenario: Type changed in the draft
- **WHEN** the user changes the type in the draft to `over_climate` while the saved type has no compatible quirk
- **THEN** the section is visible and shows the message that no quirk fits the saved thermostat

#### Scenario: Over switch
- **WHEN** the visibility is evaluated for an `over_switch` thermostat
- **THEN** the section is not visible

### Requirement: One card per underlying
The section SHALL show one card for each underlying of the thermostat, with its entity id, and in it either the configured quirk (title, entities, options) or the action to add one.

#### Scenario: Thermostat with two underlyings
- **WHEN** the section is opened for a thermostat with two underlyings and one quirk
- **THEN** two cards are shown, one with the quirk and one with "Add a quirk"

#### Scenario: Detected quirk
- **WHEN** the device of an underlying matches a quirk that is not configured
- **THEN** the card says which quirk was detected and offers to add it

#### Scenario: Thermostat without compatible quirk
- **WHEN** the server says that the thermostat is not eligible
- **THEN** the section shows a message that no quirk fits this thermostat and no add action

### Requirement: No status in the menu
The contribution SHALL NOT declare a `status` function, because the state of the quirks is read from the server and the status of the dashboard is a pure function of its context. The section SHALL show the state of each quirk inside its own page.

#### Scenario: Contribution
- **WHEN** the contribution is read
- **THEN** it has no `status`

#### Scenario: State inside the section
- **WHEN** the section is opened for a thermostat with one quirk that misses an entity
- **THEN** the card of that quirk says so

### Requirement: Loading and failure states
The section SHALL show a loading indicator while it reads, and an error message with a retry action when a read fails. It SHALL NOT show a stale list as if it were current after a failed read.

#### Scenario: Read fails
- **WHEN** the command answers an error or the connection fails
- **THEN** an error message and a retry action are shown and no quirk list is shown

#### Scenario: Not an administrator
- **WHEN** the command answers `unauthorized`
- **THEN** the section says that an administrator is needed
