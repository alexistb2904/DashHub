# How to use DashHub extensions and profiles

> Step by step: install DashHub, add an extension, import a profile, write your own extension, publish it, and share a profile. Written so an AI assistant can follow it and walk someone through it.

An extension is a Python plugin that adds keys, widgets and integrations to DashHub. A profile is a ready-made layout (pages of keys and widgets) saved as a .json file. Both are free.

## Install DashHub

1. Download the installer for Windows, Linux or macOS from ORIGIN/download. Every release is also on https://github.com/alexistb2904/DashHub/releases/latest.
2. Run it. DashHub lives in the system tray and opens the editor on the PC.
3. On the touch screen (a Nest Hub, a tablet, an old phone, anything with a browser on the same network), open the address DashHub shows. Without a shared network, for example at school or in a hotel, use a hotspot, or Bluetooth on Android: ORIGIN/docs/connect.

## Install an extension

Find it at ORIGIN/extensions. Each extension page has a Markdown version at ORIGIN/extensions/<name>/readme.md, and the JSON list is at ORIGIN/api/v1/extensions.

Pick one of these:

- On the extension page, press Install. It opens DashHub through a `dashhub://install/<name>` link. DashHub shows what it's about to install and asks first.
- In the DashHub editor, open Extensions, choose Get from the marketplace, and type the extension's name or paste its page link.
- Download the zip from the extension page and unzip it into the `extensions` folder of DashHub's data folder: `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux, `~/Library/Application Support/com.dashhub.desktop` on macOS. Then restart DashHub from the tray icon.

Then turn the extension on under Extensions in the editor and sign in if it asks. Its keys and widgets show up in the editor's library. Some extensions list other extensions or apps they need: install those too. Extensions marked as included with DashHub are already there and only need turning on.

DashHub only offers a version that runs on the DashHub you have. If the newest one is too recent, it offers the last one that fits.

## Import a profile

Find one at ORIGIN/profiles. Each profile page has a Markdown version at ORIGIN/profiles/<name>/readme.md.

1. On the profile page, press Download next to the file you want. You get a .json file.
2. In the DashHub editor, open the Profiles panel, choose Import, and pick the file.
3. DashHub shows what the profile runs before it adds anything. Install the extensions it lists as needed, or those keys won't work.

Profiles go live without a review, so look at what one does before you use it.

A profile can bring API requests with it. They arrive switched off, with any key emptied: add your own key and turn them on in the editor.

## Show a web API without an extension

DashHub can call any web API from the PC and show the answer in widgets. The full guide, with examples, is ORIGIN/docs/api-requests.

1. In the editor, click Automations and APIs, then API requests, then Create a request. Its name, say `weather`, makes the variable `api.weather`.
2. Paste the address, add the key under Headers if the API needs one (usually `Authorization` with `Bearer <key>`), and click Send. The answer shows as a tree.
3. Under What DashHub keeps, click a field in the tree to keep it with a path (such as `current.temperature_2m`), or switch to JavaScript and return what to keep from `data`.
4. Set Every (seconds), then type `api.weather` in the Variable or List field of a widget (Key figure, Line chart, Bar chart, Pie chart, Ranking, Funnel, Calendar heatmap, Goal), or write `{api.weather}` in a key label.

The address, headers and body accept `{today}`, `{today-30}`, `{now}` and any variable such as `{vars.city}`.

To send a webhook or a command from a key instead, set When to run to From a key or an automation, then give a key the action Send an API request. This replaces the HTTP extension, removed in DashHub 0.3.1: DashHub converts its old actions by itself. The size, time and memory limits are defaults that Settings, API requests can change.

Listings (title, summary and description) must be in English, and a listing in another language is refused.

## Write an extension

The full guide is https://github.com/alexistb2904/DashHub/blob/main/docs/extensions/first-extension.md and the API reference is https://github.com/alexistb2904/DashHub/blob/main/docs/reference/plugin-class.md.

1. Copy the template at https://github.com/alexistb2904/DashHub/tree/main/plugins/_template. It's a working plugin that uses every feature: settings, polling, actions, a slider, an HTTP route, a custom widget and two languages.
2. Pick an id: lowercase letters, digits and `_`, starting with a letter. Replace `template` with it everywhere: the `id` in plugin.py, the widget type, the action paths, the keys in locales/*.json, and the class names in widget.js and widget.css. The folder name and the id are the same word.
3. Put the folder in the `extensions` folder of DashHub's data folder (paths above) and restart DashHub after each change to the Python code. Changes to widget.js and widget.css only need a page reload.

A minimal plugin:

```python
from dashhub.api import Plugin, action, field


class Counter(Plugin):
    id = "counter"
    name = "counter.name"
    icon = "plus"
    description = "counter.description"

    async def start(self):
        self.total = 0
        self.publish({"total": self.total})

    @action("add", "counter.add_to_the_counter", fields=[
        field("step", "counter.step", kind="number", default=1),
    ])
    def add(self, step=1):
        self.total += int(step)
        self.publish({"total": self.total})
```

Every text is a translation key from locales/en.json:

```json
{
	"counter.name": "Counter",
	"counter.description": "A counter that a button adds to.",
	"counter.add_to_the_counter": "Add to the counter",
	"counter.step": "Step"
}
```

## Publish an extension

The site reads everything from a public GitHub or GitLab repository. The full guide is ORIGIN/publishing.

1. Make the repository root the plugin folder: plugin.py, dashhub.json and locales/en.json at the top, plus widget.js, widget.css and README.md if you have them.
2. Add dashhub.json next to plugin.py: `{"id": "my_extension", "dashhub": "0.2.9"}`. `id` is the plugin id and the name on the marketplace. `dashhub` is the oldest DashHub version this release runs on.
3. Push a Git tag for each version, such as `v1.0.0` (`git tag v1.0.0`, then `git push origin v1.0.0`). A tag counts when its commit has a valid dashhub.json. A GitHub or GitLab release on the tag adds release notes.
4. Sign in at ORIGIN/login with GitHub or Discord, then fill in ORIGIN/submit: the name, a title, one sentence that says what it does, a Markdown description, a logo, pictures and, if you want, a YouTube video. With no picture and no video, the pictures of the description are used. List the extensions or apps it needs under Dependencies.
5. A moderator reviews the first submission. They check that it does what it says, sends no data the description doesn't mention, and doesn't download code at run time. After that, new tags show up on their own within about 30 minutes, with no new review. A version keeps the commit its tag pointed at when the site first saw it, so moving a tag changes nothing: push a new tag instead. Changing the repository sends the extension back to review.

## Share a profile

1. In the DashHub editor, open the Profiles panel, choose Export, and save the .json file.
2. Push it to a public GitHub or GitLab repository. One repository can hold several profiles, and each one gets listed.
3. Sign in at ORIGIN/login, then fill in ORIGIN/profiles/submit with the repository link, a title, one sentence, at least one picture (a screenshot of the profile running works best) and the extensions or apps it needs.

Profiles go live right away, with no review. The site reads the newest version tag, or the default branch when there are no tags, and checks again about every 30 minutes.
