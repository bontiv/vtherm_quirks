# dashboard-quirk-editing Specification

## Purpose
Let an administrator create, change and delete the quirk of an underlying from the dashboard, with a form drawn from the option descriptors of the server and validated by the server.

## Requirements

### Requirement: Generic form from descriptors
The form SHALL draw one control per option descriptor: a switch for `boolean`, a number control with the minimum, maximum, step and unit for `number`, a choice list for `select`. It SHALL show the label and the description of the descriptor, and the default as the starting value. It SHALL contain no text or rule that is specific to one quirk.

#### Scenario: Number field
- **WHEN** the descriptor of `min_setpoint` is drawn
- **THEN** a number control with its bounds, step and unit and the label of the server is shown

#### Scenario: Slider mode kept
- **WHEN** the descriptor of a number has the mode `slider`
- **THEN** the control is a slider with the bounds and step of the descriptor, and a number with the mode `box` is drawn as a number box

#### Scenario: Select field
- **WHEN** the descriptor of `temperature_source` is drawn
- **THEN** a choice list with the labels of the choices is shown

#### Scenario: Unsupported field
- **WHEN** a descriptor has the type `unsupported` and the quirk is edited
- **THEN** the form shows that this option cannot be edited here and the update sends its stored value back unchanged, not the default

#### Scenario: Quirk without option
- **WHEN** a quirk has no option
- **THEN** the form shows only the entities, and a note that the quirk has no option

### Requirement: Create a quirk
The create form SHALL offer the compatible quirks of the underlying with the detected one preselected, then the entity roles prefilled by the discovery, then the options at their defaults. Saving SHALL send one create command.

#### Scenario: Detected quirk
- **WHEN** the form opens for an underlying whose device matches `sonoff_trv_zbt`
- **THEN** that quirk is selected and its entities are prefilled

#### Scenario: Change of quirk
- **WHEN** the user selects another quirk
- **THEN** the entity roles and the options of that quirk replace the previous ones

#### Scenario: Required entity missing
- **WHEN** a required role is empty
- **THEN** the save control is disabled and the role is marked as required

#### Scenario: Saved
- **WHEN** the user saves a valid form
- **THEN** one create command is sent and, on success, the card shows the new quirk

### Requirement: Edit a quirk
The edit form SHALL start with the stored entities and options, SHALL send only one update command carrying the revision that was read, and SHALL keep the save control disabled while nothing differs from the stored values.

#### Scenario: No change
- **WHEN** the form is opened and nothing is changed
- **THEN** the save control is disabled

#### Scenario: Option changed
- **WHEN** the user changes an option and saves
- **THEN** one update command is sent with the new value and the revision

#### Scenario: Discard
- **WHEN** the user cancels
- **THEN** no command is sent and the stored values are shown

### Requirement: Server errors are shown at the field
When the server answers `saved` false with field errors, the form SHALL show each error under its field and keep what the user typed. When the answer is `stale_revision` or `already_configured`, the section SHALL read the thermostat again and tell the user that the configuration changed elsewhere.

#### Scenario: Out of range value
- **WHEN** the server refuses an option
- **THEN** the message appears under that option and the other fields keep their values

#### Scenario: Changed elsewhere
- **WHEN** the answer is `stale_revision`
- **THEN** the section reloads, shows a notice and the unsaved values are not silently overwritten

#### Scenario: Connection failure
- **WHEN** the command fails because the connection is lost
- **THEN** an error is shown, the form stays open and the typed values are kept

### Requirement: Delete with confirmation
Deleting a quirk SHALL need a confirmation that names the quirk and the underlying, and says that the thermostat restarts its quirks and that the device keeps the last values written to it. Nothing SHALL be sent before the confirmation.

#### Scenario: Confirmed
- **WHEN** the user confirms
- **THEN** one delete command is sent with the revision, and the card shows the underlying without a quirk

#### Scenario: Cancelled
- **WHEN** the user cancels the confirmation
- **THEN** no command is sent

#### Scenario: Last quirk
- **WHEN** the last quirk of the thermostat is deleted
- **THEN** the section shows the thermostat without quirks and the add action

### Requirement: Saving resets the counters
Before a create, an update or a delete is sent, the form SHALL tell the user that saving restarts the quirks of this thermostat and resets their counters.

#### Scenario: Notice
- **WHEN** the save control is shown
- **THEN** the notice about the restart is shown next to it

### Requirement: The thermostat draft is not touched
The section SHALL NOT read, change or save the draft of the configuration of the thermostat, and its writes SHALL NOT mark the draft as changed.

#### Scenario: Unsaved thermostat changes
- **WHEN** the user has unsaved changes in another section and saves a quirk
- **THEN** the unsaved changes stay unsaved and no thermostat setting is written

### Requirement: Server texts are shown as text
Every text that comes from the server or from the user (labels, descriptions, alert texts, thermostat names, entity ids) SHALL be drawn as text and never interpreted as HTML. The sources SHALL NOT use `unsafeHTML`, `innerHTML` or `insertAdjacentHTML`.

#### Scenario: Hostile name
- **WHEN** a thermostat name or an alert text is `<img src=x onerror=alert(1)>`
- **THEN** it is shown literally and the element has no `img` child

#### Scenario: Scan of the sources
- **WHEN** the sources of `ui/src` are scanned
- **THEN** none uses `unsafeHTML`, `innerHTML` or `insertAdjacentHTML`

### Requirement: Texts and language
Every text of the section SHALL come from the translation catalog (English complete, French and German at least for the titles, the actions and the notices), and the texts that come from the server (labels, descriptions, alerts) SHALL be asked in the language of `hass` and asked again when it changes.

#### Scenario: Language change
- **WHEN** the user changes the language and the dashboard gives a new `hass`
- **THEN** the descriptors are read again with the new language and the labels are shown in it, with no `language` property given by the dashboard

#### Scenario: Missing French key
- **WHEN** a French key is missing
- **THEN** the English text is shown

### Requirement: Keyboard and screen readers
Every control SHALL be reachable by keyboard, have an accessible name, and the confirmation SHALL take the focus and give it back when it closes. A field error SHALL be linked to its control.

#### Scenario: Confirmation focus
- **WHEN** the confirmation opens and closes
- **THEN** the focus moves into it and returns to the delete control
