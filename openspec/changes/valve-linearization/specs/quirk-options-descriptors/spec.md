# Spec Delta

## MODIFIED Requirements

### Requirement: One descriptor from the quirk schema
`vtherm_quirks/describe` SHALL return, for one quirk or for all the quirks compatible with a thermostat, a descriptor built from `entity_roles()` and `options_schema()` of the quirk. A quirk without option has an empty option list.

#### Scenario: Quirk with options
- **WHEN** the descriptor of `sonoff_trv_zbt` is asked
- **THEN** it lists its eleven option fields (`temperature_source`, `delta`, `pulse_delay`, `hot_step`, `pre_open`, `slam_delay`, `valve_curve`, `min_valve`, `knee_valve`, `max_valve`, `close_below_demand`) in the order of the schema, and its entity roles with their domains and whether they are required

#### Scenario: Quirk without option
- **WHEN** the descriptor of a quirk with an empty schema is asked
- **THEN** its option list is empty

#### Scenario: Option without default
- **WHEN** the option `min_valve` is described
- **THEN** the field is a `number` that is not required and has no default
