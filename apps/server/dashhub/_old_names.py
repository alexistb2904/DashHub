"""The names the modules had before they were sorted into packages. Extensions already installed import some of them."""
import importlib
import sys
from importlib.machinery import ModuleSpec

MOVED = {'dashhub.paths': 'dashhub.core.paths',
 'dashhub.i18n': 'dashhub.core.i18n',
 'dashhub.storage': 'dashhub.core.storage',
 'dashhub.logic': 'dashhub.core.logic',
 'dashhub.heaps': 'dashhub.core.heaps',
 'dashhub.updates': 'dashhub.core.updates',
 'dashhub.whatsnew': 'dashhub.core.whatsnew',
 'dashhub.feedback': 'dashhub.core.feedback',
 'dashhub.host': 'dashhub.extensions.host',
 'dashhub.market': 'dashhub.extensions.market',
 'dashhub.reads': 'dashhub.extensions.reads',
 'dashhub.usage': 'dashhub.extensions.usage',
 'dashhub.manager': 'dashhub.toolkit.manager',
 'dashhub.mqtt': 'dashhub.toolkit.mqtt',
 'dashhub.musicapp': 'dashhub.toolkit.musicapp',
 'dashhub.setup_page': 'dashhub.toolkit.setup_page',
 'dashhub.shots': 'dashhub.toolkit.shots',
 'dashhub.surface': 'dashhub.toolkit.surface',
 'dashhub.virtualcam': 'dashhub.toolkit.virtualcam',
 'dashhub.deck': 'dashhub.dashboard.deck',
 'dashhub.tiles': 'dashhub.dashboard.tiles',
 'dashhub.profiles': 'dashhub.dashboard.profiles',
 'dashhub.themes': 'dashhub.dashboard.themes',
 'dashhub.starters': 'dashhub.dashboard.starters',
 'dashhub.catalogue': 'dashhub.dashboard.catalogue',
 'dashhub.widget_code': 'dashhub.dashboard.widget_code',
 'dashhub.automations': 'dashhub.automation.automations',
 'dashhub.hotkeys': 'dashhub.automation.hotkeys',
 'dashhub.recorder': 'dashhub.automation.recorder',
 'dashhub.photos': 'dashhub.media.photos',
 'dashhub.videos': 'dashhub.media.videos',
 'dashhub.fonts': 'dashhub.media.fonts',
 'dashhub.audio': 'dashhub.media.audio',
 'dashhub.audio_capture': 'dashhub.media.audio_capture',
 'dashhub.player': 'dashhub.media.player',
 'dashhub.link_server': 'dashhub.hosting.link_server',
 'dashhub.link_client': 'dashhub.hosting.link_client',
 'dashhub.mirror': 'dashhub.hosting.mirror',
 'dashhub.relay': 'dashhub.hosting.relay',
 'dashhub.permissions': 'dashhub.hosting.permissions',
 'dashhub.pki': 'dashhub.hosting.pki',
 'dashhub.admin_auth': 'dashhub.hosting.admin_auth',
 'dashhub.devices': 'dashhub.displays.devices',
 'dashhub.screens': 'dashhub.displays.screens',
 'dashhub.cast': 'dashhub.displays.cast',
 'dashhub.display_failover': 'dashhub.displays.display_failover',
 'dashhub.legacy': 'dashhub.displays.old_tablets',
 'dashhub.android': 'dashhub.mobile.android',
 'dashhub.companion': 'dashhub.mobile.companion',
 'dashhub.phones': 'dashhub.mobile.phones',
 'dashhub.beacon': 'dashhub.mobile.beacon',
 'dashhub.bluetooth': 'dashhub.mobile.bluetooth',
 'dashhub.tunnel': 'dashhub.mobile.tunnel',
 'dashhub.hotspot': 'dashhub.mobile.hotspot',
 'dashhub.streamdeck': 'dashhub.stream_deck.streamdeck',
 'dashhub.keyart': 'dashhub.stream_deck.keyart',
 'dashhub.keypanel': 'dashhub.stream_deck.keypanel',
 'dashhub.keytheme': 'dashhub.stream_deck.keytheme',
 'dashhub.vision': 'dashhub.screen_vision.service',
 'dashhub.vision_aspect': 'dashhub.screen_vision.aspect',
 'dashhub.vision_display': 'dashhub.screen_vision.display',
 'dashhub.vision_packs': 'dashhub.screen_vision.packs',
 'dashhub.vision_picker': 'dashhub.screen_vision.picker',
 'dashhub.vision_profiles': 'dashhub.screen_vision.profiles',
 'dashhub.vision_studio': 'dashhub.screen_vision.studio',
 'dashhub.vision_worker': 'dashhub.screen_vision.worker',
 'dashhub.assistant': 'dashhub.ai.assistant',
 'dashhub.chatgpt': 'dashhub.ai.chatgpt',
 'dashhub.codex_app': 'dashhub.ai.codex_app',
 'dashhub.deck_tools': 'dashhub.ai.deck_tools',
 'dashhub.html_guide': 'dashhub.ai.html_guide',
 'dashhub.dictation': 'dashhub.ai.dictation',
 'dashhub.activity_native': 'dashhub.platform.activity_native',
 'dashhub.appearance': 'dashhub.platform.appearance',
 'dashhub.apps': 'dashhub.platform.apps',
 'dashhub.appwatch': 'dashhub.platform.appwatch',
 'dashhub.capture': 'dashhub.platform.capture',
 'dashhub.desktop': 'dashhub.platform.desktop',
 'dashhub.elevate': 'dashhub.platform.elevate',
 'dashhub.focus': 'dashhub.platform.focus',
 'dashhub.interfaces': 'dashhub.platform.interfaces',
 'dashhub.overlay': 'dashhub.platform.overlay',
 'dashhub.power': 'dashhub.platform.power',
 'dashhub.xdg': 'dashhub.platform.xdg',
 'dashhub.windows': 'dashhub.platform.windows',
 'dashhub.linux': 'dashhub.platform.linux',
 'dashhub.macos': 'dashhub.platform.macos',
 'dashhub.pc': 'dashhub.platform.pc',
 'dashhub.dbus': 'dashhub.platform.linux.dbus',
 'dashhub.pulse': 'dashhub.platform.linux.pulse'}


def current(name):
    """The name a module has now. A moved package brings along what is in it."""
    head = name
    while head:
        if head in MOVED:
            return MOVED[head] + name[len(head):]
        head = head.rpartition(".")[0]
    return name


class OldNames:
    """Gives the module itself, never a second copy: the settings, the caches and the locks in it stay shared."""

    @staticmethod
    def find_spec(name, path=None, target=None):
        return ModuleSpec(name, OldNames) if name.startswith("dashhub.") and current(name) != name else None

    @staticmethod
    def create_module(spec):
        return None

    @staticmethod
    def exec_module(module):
        sys.modules[module.__name__] = importlib.import_module(current(module.__name__))


sys.meta_path.insert(0, OldNames)
