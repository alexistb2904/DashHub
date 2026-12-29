from . import android, assistant, companion, desktop, direct, editor, events, extensions, feeds, legacy, login, network, onboarding, preferences, push, screen, streamdeck, videos, vision, vision_profiles, hosting

TABLES = [part.routes for part in (events, screen, feeds, preferences, android, assistant, companion, desktop, direct, legacy, extensions, network, onboarding, editor, push, streamdeck, videos, vision, vision_profiles, login, hosting)]
