# ==========================================
# CONFIGURATION & DIMENSIONS
# ==========================================
SCREEN_WIDTH = 1024
SCREEN_HEIGHT = 768
TOP_BAR_HEIGHT = 35
SIDE_PANEL_WIDTH = 220

WORLD_WIDTH = 2500
WORLD_HEIGHT = 2000
FPS = 60
STUCK_THRESHOLD_TICKS = 3 * FPS  # Fallback phase if completely boxed in
UNIT_PHASE_THRESHOLD_TICKS = FPS

# Scale factor to map the (900x870) sketch coordinates onto (2500x2000)
SCALE_X = WORLD_WIDTH / 900.0
SCALE_Y = WORLD_HEIGHT / 870.0

FACTIONS = (
    {"name": "Northwest", "color": (220, 70, 70), "start": (110, 120)},
    {"name": "Northeast", "color": (70, 120, 230), "start": (735, 105)},
    {"name": "Southwest", "color": (70, 190, 90), "start": (110, 810)},
    {"name": "Southeast", "color": (220, 180, 60), "start": (815, 785)},
)

# Colors (RGB)
DARK_GREEN = (34, 139, 34)
WOOD_DARK = (92, 53, 21)
WOOD_LIGHT = (139, 90, 43)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GOLD = (255, 215, 0)
SELECTION_GREEN = (0, 255, 0)
INVALID_RED = (255, 50, 50)
PHASE_CYAN = (0, 220, 255)

BUILDING_COSTS = {
    'house':    {'wood': 50,  'stone': 20,  'gold': 0},
    'barracks': {'wood': 100, 'stone': 80,  'gold': 30},
    'tower':    {'wood': 40,  'stone': 100, 'gold': 20},
}

UNIT_COSTS = {
    'worker': {'wood': 20, 'stone': 0,  'gold': 10},
    'melee':  {'wood': 20, 'stone': 10, 'gold': 20},
    'range':  {'wood': 40, 'stone': 0,  'gold': 30},
    'healer': {'wood': 30, 'stone': 0,  'gold': 60},
    'knight': {'wood': 20, 'stone': 40, 'gold': 80},
}

BASE_WORKER_CAPACITY = 3
HOUSE_WORKER_CAPACITY = 5
BARRACKS_UNIT_CAPACITY = 5

UNIT_STATS = {
    # type:     hp,  speed, dmg,  range, cooldown, radius, color,           sprite_folder,  prefix
    'worker': (50,  3.2,   3,    25,    45,       18,     (220, 220, 220), "Peasant",      "peasant"),
    'melee':  (120, 2.6,   14,   35,    35,       20,     (50, 120, 230),  "Footman",      "Footman"),
    'range':  (70,  2.6,   10,   180,   45,       18,     (50, 190, 90),   "Archer",       "Archer"),
    'healer': (60,  2.5,   -12,  140,   50,       18,     (245, 240, 110), "Mage",         "Mage"),
    'knight': (220, 3.6,   22,   40,    30,       24,     (160, 70, 220),  "Knightr",      "Knight"),
}

BUILDING_STATS = {
    # type:      hp,   size, color,           sprite_file,                     display_name
    'citadel':  (1200, 110,  (160, 25, 35),   "Units/Structures/townhall.png", "Citadel"),
    'house':    (250,  60,   (150, 100, 60),  "Units/Structures/house.png",    "House"),
    'barracks': (450,  70,   (180, 50, 50),   "Units/Structures/barracks.png", "Barracks"),
    'tower':    (350,  65,   (110, 110, 120), "Units/Structures/tower.png",    "Defense Tower"),
}

BUILDING_INFLUENCE_RADIUS = 400

RESOURCE_LAYOUT = [
    # --- WOOD ---
    ('wood', 240, 115), ('wood', 265, 175), ('wood', 635, 75),
    ('wood', 145, 345), ('wood', 240, 425), ('wood', 135, 605),
    ('wood', 315, 630), ('wood', 535, 690), ('wood', 625, 735),
    # --- STONE ---
    ('stone', 375, 70),  ('stone', 125, 190), ('stone', 735, 235),
    ('stone', 645, 365), ('stone', 245, 770), ('stone', 710, 620),
    # --- GOLD ---
    ('gold', 250, 245), ('gold', 485, 130), ('gold', 475, 290),
    ('gold', 415, 410), ('gold', 245, 565), ('gold', 475, 490),
    ('gold', 625, 540)
]
