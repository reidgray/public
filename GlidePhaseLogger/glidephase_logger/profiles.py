"""Independent severity, detail, destination and durability defaults."""
PROFILES = {
    "DEVELOPMENT": ("DEBUG", "VERBOSE", "BOTH"),
    "STANDARD": ("INFO", "STANDARD", "STDERR"),
    "PRODUCTION": ("CRITICAL", "MINIMAL", "BOTH"),
}
