from . import editor, extensions, network, onboarding, preferences, push, vision, vision_profiles

TABLES = [part.routes for part in (preferences, extensions, network, onboarding, editor, push, vision, vision_profiles)]
