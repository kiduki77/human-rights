# Check pack: ui

Active when a changed or declared path matches `check_packs.ui_paths` in `config.yaml`. Each item is a way a
user interface change breaks for a real user. At L3 every item needs a test that names it, or an N/A reason, in
`test-plan.json`.

- UI-1 Empty state: with no data (no rows, no results, a new account) the screen shows a stated empty state, not a blank area or an error.
- UI-2 Long input: a very long name, a long unbroken string and a long list do not break the layout, overflow its container or hide an action.
- UI-3 Narrow viewport: at a phone width (about 360 px) nothing is cut off, the page does not scroll sideways, and every action can be reached.
- UI-4 Existing layout untouched: a screenshot or DOM check of a neighbouring screen the change should not affect is the same as before.
- UI-5 Error and loading: a failed request shows an error the user can act on, a slow one shows loading, and a second click during loading does not send twice.
- UI-6 Keyboard and focus: the changed controls can be used with the keyboard alone, the focus order is sensible, and focus is not lost after an update.
- UI-7 Text and language: new text comes from the translation files, and the longer of the supported languages still fits.
