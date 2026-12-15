# Spec Delta

## Purpose

Guarantee that an instance of the integration always exists, through one singleton service entry, so that the websocket commands and the UI plugin exist even when no quirk is configured, and bring existing installations to that state with a repair.

## ADDED Requirements

### Requirement: Singleton service entry
The integration SHALL have at most one service entry, with the fixed unique id equal to the domain, the title "Dashboard integration" and no thermostat target. It SHALL hold no quirk. The quirk entries, one per Versatile Thermostat, SHALL stay as they are.

#### Scenario: Creation
- **WHEN** the service entry is created
- **THEN** its unique id is `vtherm_quirks` and it has no `target_vtherm_unique_id` and no `quirks`

#### Scenario: Second service entry
- **WHEN** a second service entry is requested while one exists
- **THEN** the flow aborts with `already_configured`

### Requirement: First step of the config flow decides
The first step of the config flow SHALL create the service when the service entry does not exist, and SHALL start the quirk steps when it exists. The service step SHALL be a confirmation with no field.

#### Scenario: First flow
- **WHEN** a user adds the integration and no service entry exists
- **THEN** a confirmation is shown, and confirming creates the service entry and no quirk entry

#### Scenario: Later flow
- **WHEN** the service entry exists and the user adds the integration again
- **THEN** the first step lists the thermostats, and the steps `quirk`, `entities` and `options` follow as before

#### Scenario: Quirk steps unchanged
- **WHEN** the service entry exists
- **THEN** the steps, fields, placeholders, aborts and results of the quirk flow are those of version 0.4.0-beta1

### Requirement: The service hosts the commands and the UI plugin
The websocket commands and the UI plugin SHALL exist while the service entry is loaded and SHALL NOT depend on any quirk entry. When the service entry is unloaded or removed, the UI plugin SHALL be withdrawn and every command SHALL answer the error `service_unavailable`.

#### Scenario: No quirk
- **WHEN** only the service entry exists
- **THEN** the commands answer and a thermostat reads as without quirks

#### Scenario: Service removed
- **WHEN** the service entry is removed in Home Assistant
- **THEN** the commands answer `service_unavailable` and the UI plugin is no longer declared

### Requirement: Not removable from the dashboard
No websocket command and no flow of the quirks SHALL remove, change or list the service entry. Deleting the last quirk of a thermostat SHALL remove the entry of that thermostat only.

#### Scenario: Delete the last quirk of the last thermostat
- **WHEN** the only quirk entry loses its last quirk
- **THEN** that entry is removed and the service entry stays loaded

#### Scenario: List
- **WHEN** the command `list` runs
- **THEN** the service entry is not in the answer

### Requirement: Service entry has no options
The options flow of the service entry SHALL abort with a reason that says that quirks are edited in the dashboard.

#### Scenario: Configure button
- **WHEN** the user opens the options of the service entry
- **THEN** the flow aborts with `service_no_options`

### Requirement: Repair when the service is missing
At startup, and each time an entry of the domain is removed or set up, the integration SHALL create a fixable repair `dashboard_service_missing` when at least one quirk entry exists and the service entry does not, and SHALL delete it otherwise.

#### Scenario: Updated installation
- **WHEN** Home Assistant starts with quirk entries and no service entry
- **THEN** the repair `dashboard_service_missing` exists and the quirk entries are set up as before

#### Scenario: Fresh installation
- **WHEN** no entry of the domain exists
- **THEN** no repair exists

#### Scenario: Service removed
- **WHEN** the service entry is removed while quirk entries exist
- **THEN** the repair is created

#### Scenario: Last quirk entry removed without service
- **WHEN** the repair exists and the last quirk entry is removed
- **THEN** the repair is deleted

### Requirement: The fix creates the service
Fixing the repair SHALL show a confirmation, then run the config flow of the integration so that the service entry is created, and the repair SHALL disappear by itself once the service entry is loaded. When the entry cannot be created, the fix SHALL abort with a reason and the repair SHALL stay.

#### Scenario: Fix
- **WHEN** the user confirms the fix
- **THEN** the service entry is created and loaded, and the repair is gone

#### Scenario: Fix cancelled
- **WHEN** the user closes the fix without confirming
- **THEN** no entry is created and the repair stays

#### Scenario: Created elsewhere
- **WHEN** the user adds the integration by the normal flow while the repair exists
- **THEN** the service is created and the repair is gone

### Requirement: Texts in three languages
The service step, the repair (title, description, fix confirmation and abort) and the new abort reasons SHALL have texts in English, French and German.

#### Scenario: Translation files
- **WHEN** the three translation files are compared
- **THEN** each has every key added by this change

### Requirement: No migration of quirk entries
The update SHALL NOT change, rewrite or remove any existing quirk entry, and the quirks SHALL keep running before and after the service is created.

#### Scenario: Update then fix
- **WHEN** an installation with two quirk entries is updated and the repair is fixed
- **THEN** the two quirk entries have the same data and the same quirks run
