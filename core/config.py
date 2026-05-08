import os

ADGUARD_BASE      = os.environ.get("ADGUARD_URL", "http://host.docker.internal:3000/control")
ADGUARD_DASHBOARD = ADGUARD_BASE.removesuffix("/control")
ADGUARD_USERNAME  = os.environ.get("ADGUARD_USERNAME", "admin")
ADGUARD_PASSWORD  = os.environ.get("ADGUARD_PASSWORD", "")
RETURN_URL        = os.environ.get("RETURN_URL", "")
BG_IMAGE          = os.environ.get("BG_IMAGE", "")
BG_MODE           = "image" if BG_IMAGE else os.environ.get("BG_MODE", "starfield").lower()
SKY_PRESET        = os.environ.get("SKY_PRESET", "summer_triangle").lower()

SKY_PRESETS = {
    "summer_triangle": {"ra": 19.27, "dec": 15.86},
    "orion":           {"ra":  5.60, "dec":  0.00},
    "scorpius":        {"ra": 17.00, "dec": -30.0},
    "southern_cross":  {"ra": 12.47, "dec": -60.0},
}
