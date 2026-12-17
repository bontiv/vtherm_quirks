# quirk-options-descriptors Specification

## Purpose
Describe the entity roles and the options of each quirk as plain JSON, built from the quirk code, so that a generic browser form can be drawn and no quirk is described twice.

## Requirements

### Requirement: One descriptor from the quirk schema
`vtherm_quirks/describe` SHALL return, for one quirk or for all the quirks compatible with a thermostat, a descriptor built from `entity_roles()` and `options_schema()` of the quirk. A quirk without option has an empty option list.

#### Scenario: Quirk with options
- **WHEN** the descriptor of `sonoff_trv_zbt` is asked
- **THEN** it lists its six option fields (`temperature_source`, `delta`, `pulse_delay`, `hot_step`, `pre_open`, `slam_delay`) in the order of the schema, and its entity roles with their domains and whether they are required

#### Scenario: Quirk without option
- **WHEN** the descriptor of a quirk with an empty schema is asked
- **THEN** its option list is empty

### Requirement: Field types
Each option SHALL be described by its key, its type (`boolean`, `number` or `select`), its default and whether it is required. A `number` SHALL carry its minimum, maximum, step, unit and display mode (`slider` or `box`, as the schema declares it). A `select` SHALL carry its choices as value and label pairs.

#### Scenario: Number with bounds
- **WHEN** the option `min_setpoint` of `honeywell_evohome` is described
- **THEN** the field is a `number` with the minimum, maximum, step and unit of the schema

#### Scenario: Select
- **WHEN** the option `temperature_source` is described
- **THEN** the field is a `select` with the values `local` and `remote`, each with its label

#### Scenario: Display mode kept
- **WHEN** the options `delta` of `sonoff_trv_zbt` and `min_setpoint` of `honeywell_evohome` are described
- **THEN** the first has the mode `slider` and the second the mode `box`

#### Scenario: Boolean
- **WHEN** a `BooleanSelector` option is described
- **THEN** the field is a `boolean` with its default

### Requirement: Unsupported selector is visible
A selector that is not boolean, number or select SHALL be described with the type `unsupported` instead of being dropped, and the test suite SHALL fail when a registered quirk has such a field.

#### Scenario: New quirk with a text option
- **WHEN** a quirk declares an option with another selector
- **THEN** the descriptor marks it `unsupported` and the registry test fails until the serializer or the form handles it

### Requirement: Built from the public API of the schema
The descriptor SHALL be built only from the keys, the defaults and the selectors of the schema, through the public serialization of each selector, so that it does not need a library that Home Assistant may not provide.

#### Scenario: Import on the supported Home Assistant
- **WHEN** the module of the descriptors is imported on Home Assistant 2026.9 or later
- **THEN** it imports without any optional serialization library

### Requirement: Labels from the translation files
The label and the description of each option, of each entity role, of each select choice and of each quirk SHALL be read from `translations/<language>.json` (`config.step.options`, `config.step.entities`, `selector.<translation_key>.options`, `selector.quirk.options`) in the language of the request, falling back to English for a missing key, and then to the key itself.

#### Scenario: French
- **WHEN** the descriptor of a quirk is asked with the language `fr`
- **THEN** the labels and descriptions are those of `fr.json`

#### Scenario: Missing translation
- **WHEN** a key is absent from the requested language and present in English
- **THEN** the English text is returned

#### Scenario: Unknown language
- **WHEN** the language is well formed and has no translation file
- **THEN** the English texts are returned

#### Scenario: Invalid language
- **WHEN** the language does not match the pattern of a language tag (for example `../en` or `fr;x`)
- **THEN** the request is refused as invalid, no translation is read and no descriptor is returned

### Requirement: Same defaults and bounds as the flow
The descriptor SHALL give the defaults and the bounds that `resolve_options` applies, so that a form drawn from it and the config flow accept the same values.

#### Scenario: Round trip
- **WHEN** the defaults of every descriptor are sent back as the options of their quirk
- **THEN** `resolve_options` accepts them and returns the same values
