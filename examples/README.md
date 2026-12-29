# Examples

Small, working examples of every way to add something to DashHub. A test loads all of them, so they follow the current version.

| You want to | Start from |
| --- | --- |
| Add an action and a value | [extensions/hello_counter](extensions/hello_counter) |
| Draw your own widget, with a setting | [extensions/live_widget](extensions/live_widget) |
| Read a web service every few minutes | [extensions/web_poll](extensions/web_poll) |
| Connect a music player | [extensions/simple_player](extensions/simple_player) |
| Read numbers drawn on the screen (experimental) | [extensions/vision_hud](extensions/vision_hud) |
| Send values from a script or Home Assistant | [webhooks](webhooks) |
| Write a widget in HTML, without an extension | [custom-html/gauge.html](custom-html/gauge.html) |
| Share colours and a shape | [themes/night-harbour.json](themes/night-harbour.json) |
| Share a page with a sequence | [profiles/evening.json](profiles/evening.json) |
| Run something at a time or on a condition | [profiles/automation.json](profiles/automation.json) |
| Show a value from an API, without code | [profiles/api-request.json](profiles/api-request.json) |
| Let your own program work on the deck | [mcp](mcp) |

## Try them

- **Extension**: copy its folder, under the same name, into `extensions` in the DashHub data folder, then restart DashHub. From a source checkout, copy it into `plugins/` instead. The data folder is:
    - Windows: `%APPDATA%\com.dashhub.desktop`
    - Linux: `~/.local/share/com.dashhub.desktop`
    - macOS: `~/Library/Application Support/com.dashhub.desktop`
- **Webhook**: turn on **Webhooks** in **Editor > Extensions**, then run a script with the address of DashHub, such as `python push.py http://127.0.0.1:<port>`. The port is under **Editor > Settings > Devices > Network settings**.
- **Custom HTML**: add a **Custom HTML** widget and paste the file.
- **Theme**: use **Import a theme** in **Editor > Extensions > Store > Themes**.
- **Profile**: import the file in the editor's profiles. An imported API request stays off until you approve it.
- **MCP**: turn on **AI assistants (MCP)** in **Editor > Extensions**, which shows the address to use.

For an extension with every part, copy [plugins/_template](../plugins/_template).
