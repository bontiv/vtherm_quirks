# dashboard-quirks-appearance Specification

## Purpose
Make the Quirks section of the configuration of a thermostat in vtherm_dashboard look like the native tabs: the same components of Home Assistant, the same card, menu and confirmations, and readable values.

## Requirements

### Requirement: The section is one card with a title
The section SHALL draw its content inside one Home Assistant card whose header is the translated title of the section. The underlyings are blocks inside that card, separated by a divider. When the card component is not defined, a plain block with the same border, radius and background is drawn with the title as a heading.

#### Scenario: Card with title
- **WHEN** the section shows a thermostat with two underlyings
- **THEN** there is exactly one card, its header is the title of the section, and both underlyings are inside it

#### Scenario: Card not defined
- **WHEN** the card component of Home Assistant is not defined
- **THEN** the section draws a plain block with the title as a heading and the same content

#### Scenario: Loading and error inside the card
- **WHEN** the section is loading or the read failed
- **THEN** the loading text or the error is shown inside the card, under its title

### Requirement: Actions are Home Assistant buttons
Every action of the section SHALL be a Home Assistant button: add, edit, delete, save, cancel, retry and the actions of the delete confirmation. The main action of a group SHALL be filled and the others plain. When the button component is not defined, a plain button that uses the theme variables SHALL be drawn. Each control keeps its accessible name and its disabled state.

#### Scenario: Buttons of a card
- **WHEN** a card with a quirk is shown and Home Assistant defines its button
- **THEN** Edit and Delete are Home Assistant buttons and no plain HTML button is drawn

#### Scenario: Primary action of the form
- **WHEN** the edit form is shown
- **THEN** Save is a filled button and Cancel is a plain button

#### Scenario: Disabled while saving
- **WHEN** a write is running
- **THEN** every action of the section is disabled

#### Scenario: Button not defined
- **WHEN** the button component of Home Assistant is not defined
- **THEN** each action is a plain button with the same text, the same class and the theme colors

### Requirement: Notices and alerts are Home Assistant alerts
The restart notice, the stale notice, the result notices, the read and write errors and the alerts of the status SHALL be Home Assistant alerts. The alert type SHALL follow the severity: `error` and `critical` give an error, `warning` gives a warning, and every other severity gives an info. The severity is also given as text, not only as a color. When the alert component is not defined, a plain block with the same text is drawn.

#### Scenario: Warning alert
- **WHEN** the status has an alert with the severity `warning` for an underlying
- **THEN** its card shows a Home Assistant alert of type warning with the title and the description of the alert

#### Scenario: Restart notice
- **WHEN** the edit form is shown
- **THEN** the notice about the restart is a Home Assistant alert of type info, placed above the actions

#### Scenario: Write error
- **WHEN** a save fails with a message
- **THEN** the message is a Home Assistant alert of type error

### Requirement: Delete confirmation in a dialog
The delete confirmation SHALL be a Home Assistant dialog with the title, the text, a plain Cancel action and a Delete action marked as destructive. Escape and a click outside the dialog SHALL cancel it. When the dialog component is not defined, the confirmation SHALL be drawn inside the card with the same texts and actions.

#### Scenario: Dialog opens
- **WHEN** the user presses Delete on a card and Home Assistant defines its dialog
- **THEN** a dialog opens with the name of the quirk and of the underlying, and the focus is on Cancel

#### Scenario: Dialog dismissed
- **WHEN** the user presses Escape or clicks outside the dialog
- **THEN** no command is sent and the focus goes back to the Delete control

#### Scenario: Dialog not defined
- **WHEN** the dialog component of Home Assistant is not defined
- **THEN** the confirmation is drawn inside the card and the user can confirm or cancel the same way

### Requirement: Layout of the edit form
The edit form SHALL stay inside the block of its underlying, with the name of the underlying as the block's title. Its fields SHALL be spaced like the fields of the native tabs, so a helper text never touches the next label. Its actions SHALL be in a bar at the bottom of the block: Cancel on the left, Save on the right.

#### Scenario: Form opened
- **WHEN** the user opens the form of one underlying
- **THEN** the form is inside the block of that underlying, and the other underlyings keep their blocks

#### Scenario: Action bar
- **WHEN** the form is shown
- **THEN** Cancel and Save are in one bar under the restart notice, with Cancel before Save

### Requirement: Menu entry in the general settings group
The menu entry of the section SHALL belong to the general settings group that the dashboard core shares, so it does not split that group and no second heading appears. The entry SHALL have no icon, like the native entries of that group.

#### Scenario: One heading
- **WHEN** the menu of an over_climate thermostat is shown with the section after TPI
- **THEN** the general settings heading appears once, and Quirks is listed under it between TPI and the regulation by valve

#### Scenario: No icon
- **WHEN** the contribution is read
- **THEN** it has the core settings group and no icon

### Requirement: Readable values in the summary
The read-only summary of a quirk SHALL show each option as its user would read it:
- the label of the choice for a select;
- a translated Yes or No for a boolean;
- the value with its unit for a number with a unit.

A value without a descriptor, or of an unsupported field, SHALL be shown as stored. Values are drawn as text.

#### Scenario: Select option
- **WHEN** a stored option has the value `local` and its descriptor has a choice `local` labelled "Local"
- **THEN** the summary shows "Local"

#### Scenario: Boolean option
- **WHEN** a stored boolean option is `false` and the language is French
- **THEN** the summary shows "Non"

#### Scenario: Number with unit
- **WHEN** a stored number option is `10` and its descriptor has the unit `%`
- **THEN** the summary shows "10 %"

#### Scenario: Unknown option
- **WHEN** a stored option has no descriptor
- **THEN** the summary shows its key and its stored value as text

### Requirement: Theme colors only
The styles of the section SHALL take every color from the variables of the theme and of the dashboard, with no color literal, so the section stays readable in a light theme, a dark theme and a custom theme.

#### Scenario: Scan of the styles
- **WHEN** the sources of `ui/src` are scanned
- **THEN** no style contains a hexadecimal, `rgb(`, `rgba(`, `hsl(` or named color literal

#### Scenario: Dark theme
- **WHEN** the section is shown with the dark theme of Home Assistant
- **THEN** the card, the texts, the buttons and the alerts use the dark colors of the theme
