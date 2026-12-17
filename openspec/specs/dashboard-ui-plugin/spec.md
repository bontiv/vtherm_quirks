# dashboard-ui-plugin Specification

## Purpose
Declare to vtherm_dashboard, and serve, the UI module of this integration without making the dashboard a requirement: the integration must behave as before when the dashboard or the built module is absent.

## Requirements

### Requirement: Identity of the plugin
The UI plugin SHALL have the identifier `vtherm_quirks`, the same in the Python declaration and in the module. Every contribution identifier of the module SHALL start with `vtherm_quirks.`. The module SHALL be served from the static path `/vtherm_quirks_static`.

#### Scenario: Same identifier on both sides
- **WHEN** the Python declaration and the definition registered by the module are compared
- **THEN** both use `vtherm_quirks`

#### Scenario: Contribution identifiers
- **WHEN** the module registers its contributions
- **THEN** each identifier starts with `vtherm_quirks.`

### Requirement: Declaration to the dashboard
When `vtherm_dashboard` is loaded and the built module exists, the integration SHALL serve the folder `www/` and declare the plugin with the URL of the module including a version query (the version of the manifest), `dashboard_version` `>=0.4,<1.0`, `requires` `core` and `load_after` `core_tpi`.

#### Scenario: Dashboard and module present
- **WHEN** the integration is set up, `vtherm_dashboard` is loaded and `www/vtherm-quirks.js` exists
- **THEN** the plugin is registered once with the versioned URL and the constraint `>=0.4,<1.0`

#### Scenario: New version
- **WHEN** the integration is updated to another version
- **THEN** the URL carries the new version, so that the browser loads the new file

#### Scenario: Set up twice
- **WHEN** the service entry is set up again (a reload)
- **THEN** the plugin stays registered once and the static path is registered once

#### Scenario: No quirk entry
- **WHEN** only the service entry exists
- **THEN** the plugin is registered

### Requirement: No effect without the dashboard
When `vtherm_dashboard` is not loaded, the integration SHALL register no static path and no plugin and SHALL log nothing above debug level. `vtherm_dashboard` SHALL NOT be in `dependencies` of the manifest; it SHALL be in `after_dependencies`, with `http`.

#### Scenario: Dashboard absent
- **WHEN** the integration is set up and `vtherm_dashboard` is not loaded
- **THEN** no static path is registered, no plugin is registered, and no warning or error is logged

#### Scenario: Manifest
- **WHEN** the manifest is read
- **THEN** `dependencies` does not contain `vtherm_dashboard` and `after_dependencies` contains `versatile_thermostat`, `http` and `vtherm_dashboard`

### Requirement: No effect without the built module
When `www/vtherm-quirks.js` does not exist (a checkout that was not built, an installation from a source archive), the integration SHALL register no static path and no plugin, SHALL set up and work as before, and SHALL log nothing above debug level.

#### Scenario: Module not built
- **WHEN** the integration is set up with the dashboard loaded and no `www/` folder
- **THEN** nothing is registered, the quirks work, and the log has no warning or error about the module

### Requirement: Tied to the service entry
The declaration SHALL be made when the service entry "Dashboard integration" is set up and SHALL be withdrawn when that entry is unloaded or removed. The set up, unload or removal of a quirk entry SHALL NOT change it.

#### Scenario: Unload and reload of the service
- **WHEN** the service entry is unloaded and set up again
- **THEN** the plugin is withdrawn at the unload and registered again at the setup

#### Scenario: Quirk entry removed
- **WHEN** a quirk entry is unloaded or removed while the service entry is loaded
- **THEN** the declaration stays

#### Scenario: Service removed
- **WHEN** the service entry is removed in Home Assistant
- **THEN** the plugin is no longer declared

### Requirement: Module registers and does nothing else
The module SHALL define its elements, then register the definition with the SDK, with an English translation catalog (French and German may be partial). In this change it SHALL add no contribution.

#### Scenario: Registration accepted by the fake dashboard
- **WHEN** the module is loaded in the fake dashboard of the SDK
- **THEN** the registration raises no error and `issues()` is empty

#### Scenario: No contribution yet
- **WHEN** the resolved contributions of `thermostat_config` are read
- **THEN** none belongs to `vtherm_quirks`
