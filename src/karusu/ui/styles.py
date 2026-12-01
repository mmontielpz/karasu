"""Workspace styling: quiet surfaces, one thin frame per pane, rose only where focus is."""

WORKSPACE_CSS = """
Screen {
    background: $background;
}
#header {
    height: 1;
    padding: 0 1;
    background: $surface;
    color: $text-muted;
    text-wrap: nowrap;
    text-overflow: ellipsis;
}
#grid {
    layout: grid;
    grid-size: 2 2;
    grid-gutter: 0 1;
    height: 1fr;
}
#grid.dual {
    grid-size: 2 1;
}
#grid.focus {
    grid-size: 1 1;
}
.pane {
    height: 1fr;
    padding: 0 1;
    border: round $border-blurred;
    border-title-color: $text-muted;
}
.pane:focus-within {
    border: round $accent;
    border-title-color: $accent;
    border-title-style: bold;
}
.quiet {
    color: $text-muted;
}
.status {
    height: auto;
    color: $text-muted;
}
Collapsible {
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
}
CollapsibleTitle {
    padding: 0;
    color: $text-muted;
}
Collapsible > Contents {
    height: auto;
    padding: 0 0 0 2;
}
OptionList, OptionList:focus {
    border: none;
    padding: 0;
    background: transparent;
}
Tree {
    background: transparent;
}

/* Planning */
#history {
    height: 1fr;
}
.message {
    height: auto;
    margin: 0 0 1 0;
    padding: 0 1;
}
.message.human {
    background: $surface;
}
.message.agent {
    color: $foreground;
    border-left: outer $border-blurred;
}
.card {
    height: auto;
}
.card Static {
    height: auto;
}
.card-head {
    text-style: bold;
}
.card Collapsible {
    border-top: none;
    background: transparent;
    padding: 0;
}
#planning-activity {
    display: none;
    height: 1fr;
}
#planning-activity Static {
    height: auto;
}
#planning-activity Collapsible, .card Collapsible.details {
    border-top: none;
    background: transparent;
    padding: 0;
}
#pane-execution.planning #planning-activity {
    display: block;
}
#pane-execution.planning > #summary,
#pane-execution.planning > #missions,
#pane-execution.planning > #detail,
#pane-execution.planning > #activity-box,
#pane-execution.planning > #scenario {
    display: none;
}
#records {
    height: auto;
    max-height: 8;
}
#message {
    height: 5;
}
TextArea, Input {
    border: round $border-blurred;
}
TextArea:focus, Input:focus {
    border: round $accent;
}

/* Execution */
#summary {
    height: auto;
}
#raven {
    margin-right: 2;
}
#situation {
    width: 1fr;
    height: auto;
}
#missions {
    height: auto;
    max-height: 4;
    margin-top: 1;
}
#detail {
    height: auto;
    max-height: 45%;
}
#activity-box {
    height: 1fr;
    min-height: 3;
    margin-top: 1;
    background: $surface;
    padding: 0 1;
}
#activity {
    color: $text-muted;
}
#scenario {
    height: 1;
}
#pane-execution.short #detail {
    max-height: 4;
}
#pane-execution.short #missions {
    max-height: 2;
    margin-top: 0;
}
#pane-execution.short #activity-box {
    margin-top: 0;
}

/* Workspace and environment */
#identity {
    height: auto;
    margin-bottom: 1;
}
#facts {
    height: auto;
    max-height: 55%;
}
#files {
    height: 1fr;
    min-height: 4;
}
#diagnostics-box {
    height: 1fr;
}
#terminal {
    height: auto;
    border: dashed $border-blurred;
    border-title-color: $text-muted;
    padding: 0 1;
}
#terminal.short {
    height: 1;
    border: none;
    padding: 0;
}

/* Dialogs */
ModalScreen {
    align: center middle;
    background: $background 80%;
}
#dialog {
    width: 90%;
    max-width: 90;
    height: auto;
    max-height: 90%;
    padding: 1 2;
    background: $surface;
    border: round $accent;
}
#dialog-title {
    text-style: bold;
    margin-bottom: 1;
}
#dialog-body {
    height: auto;
    max-height: 1fr;
}
/* A gate shows exactly what is decided, however long; its buttons stay on screen. */
GateDialog #dialog-body {
    max-height: 45vh;
}
ReviewDialog #dialog {
    width: 96%;
    max-width: 100;
    height: 100%;
    max-height: 100%;
    padding: 0 1;
}
ReviewDialog #dialog-body {
    height: 1fr;
    max-height: 1fr;
}
ReviewDialog #dialog-body Static {
    height: auto;
}
ReviewDialog #review-text {
    margin-top: 1;
}
ReviewDialog #dialog-title, ReviewDialog #dialog-error {
    height: 1;
    margin: 0;
}
ReviewDialog Checkbox {
    margin: 1 1 0 1;
}
#dialog TextArea {
    height: 5;
}
#dialog TextArea.short {
    height: 3;
}
#dialog SelectionList {
    height: auto;
    max-height: 8;
}
/* An unchecked box is empty: the mark itself, not its color, shows the choice. */
SelectionList > .selection-list--button,
SelectionList > .selection-list--button-highlighted,
RadioButton > .toggle--button,
RadioSet:focus > RadioButton > .toggle--button {
    color: $panel;
    background: $panel;
}
SelectionList > .selection-list--button-selected,
SelectionList > .selection-list--button-selected-highlighted,
RadioButton.-on > .toggle--button,
RadioSet:focus > RadioButton.-on > .toggle--button {
    color: $accent;
    background: $panel;
    text-style: bold;
}
#dialog-error {
    color: $error;
    height: auto;
}
#dialog-buttons {
    height: auto;
    align-horizontal: right;
    margin-top: 1;
}
#dialog-buttons Button {
    margin-left: 2;
}
"""
