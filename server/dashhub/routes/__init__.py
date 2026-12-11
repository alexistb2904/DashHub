from . import android, companion, editor, extensions, network, onboarding, preferences, push, vision, vision_profiles

TABLES = [part.routes for part in (preferences, android, companion, extensions, network, onboarding, editor, push, vision, vision_profiles)]
