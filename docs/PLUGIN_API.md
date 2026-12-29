# Plugin API reference

- [The Plugin class](reference/plugin-class.md): every attribute, method and helper of the Python class an extension inherits from.
- [field()](reference/fields.md): every kind of form field an extension can ask the editor to draw.
- [Actions, controls and presets](reference/actions-controls-presets.md): the decorators that declare actions and sliders, and the ready-made buttons.
- [Storage](reference/storage.md): keep keys, values and SQL tables that outlive a restart.
- [Sound](reference/sound.md): play a sound on the PC or on the screens.
- [Local Vision](reference/vision.md): read values from the screen, in an extension or in an automation.
- [Widget declarations and API](reference/widget-api.md): declare a widget in Python and draw it with window.DashHub in JavaScript.
- [Shared widget code](reference/shared-code.md): the media player and the streaming widgets that several extensions share.
- [Icons](reference/icons.md): the names of the icons an extension can use, and how to add one.
- [Addresses DashHub serves for an extension](extensions/http-routes.md#addresses-dashhub-serves-for-an-extension): the HTTP addresses an extension or a script can call.
- [`plugin-api-breaks.json`](plugin-api-breaks.json): the DashHub versions that broke this API, each with a one-line summary.

For a walkthrough, start with [Write your first extension](extensions/first-extension.md). For an AI agent, give it [the extension reference for AI agents](ai/extension.md).
