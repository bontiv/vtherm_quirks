# dashboard-quirk-alerts Specification

## Purpose
Show in the dashboard the state of each quirk and the alerts it reports, kept current while the section is visible, so that a user sees whether a saved change works.

## Requirements

### Requirement: State of each quirk
Each quirk card SHALL show the state given by the server: running, not started, not configured (a required entity is missing) or ignored (unknown or incompatible), with a text and not by color alone.

#### Scenario: Running
- **WHEN** the status says `running`
- **THEN** the card shows "Running"

#### Scenario: Ignored
- **WHEN** the status says `ignored`
- **THEN** the card shows that the quirk is ignored and why

### Requirement: Alerts in the card
The alerts of the status SHALL be shown in the card of their underlying, with the severity, the title and the description given by the server in the language of the user. An alert without an underlying SHALL be shown at the top of the section.

#### Scenario: Entity disabled
- **WHEN** the status has the alert `entity_disabled` for an underlying
- **THEN** the card shows its title and description and a warning severity

#### Scenario: Hostile placeholder
- **WHEN** an alert description contains the name of a thermostat that holds HTML
- **THEN** it is shown as text

#### Scenario: No alert
- **WHEN** the status has no alert
- **THEN** no alert area is shown

### Requirement: Refresh while visible
While the section is visible, it SHALL read the status again at a fixed interval, and SHALL stop when it is hidden or removed. After a write it SHALL read the status again soon, until the state reflects the restart or a limit is reached.

#### Scenario: Interval
- **WHEN** the section stays visible
- **THEN** the status is read again every interval, with one request at a time

#### Scenario: Hidden
- **WHEN** the section is removed from the page
- **THEN** no further status request is sent

#### Scenario: After a save
- **WHEN** a quirk was just saved
- **THEN** the status is read again within a few seconds and the card shows the new state

### Requirement: A failing refresh does not erase the screen
When a refresh fails, the section SHALL keep the last list, mark it as not current, and try again at the next interval.

#### Scenario: One failed refresh
- **WHEN** one status request fails
- **THEN** the last state stays and a "not up to date" notice is shown until a request succeeds
