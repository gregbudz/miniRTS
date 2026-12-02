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
STUCK_THRESHOLD_TICKS = 3 * FPS
UNIT_PHASE_THRESHOLD_TICKS = FPS

SCALE_X = WORLD_WIDTH / 900.0
SCALE_Y = WORLD_HEIGHT / 870.0

FACTIONS = (
    {"name": "Northwest", "race": "humans", "color": (220, 70, 70),  "start": (110, 120)},
    {"name": "Northeast", "race": "orcs",   "color": (70, 120, 230), "start": (735, 105)},
    {"name": "Southwest", "race": "humans", "color": (70, 190, 90),  "start": (110, 810)},
    {"name": "Southeast", "race": "orcs",   "color": (220, 180, 60), "start": (815, 785)},
)

DARK_GREEN = (34, 139, 34)
WOOD_DARK = (92, 53, 21)
WOOD_LIGHT = (139, 90, 43)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GOLD = (255, 215, 0)
SELECTION_GREEN = (0, 255, 0)
INVALID_RED = (255, 50, 50)
PHASE_CYAN = (0, 220, 255)
MANA_BLUE = (65, 145, 255)

UNITS_DIR = "Units"
STRUCTURES_DIR = "Structures"
ICONS_DIR = "Icons"
EFFECTS_DIR = "Effects"

# ==========================================
# ECONOMY, CAPACITIES & TECH TREE
# ==========================================
STARTING_RESOURCES = {'wood': 50000, 'gold': 50000}

BASE_WORKER_CAPACITY = 3
BASE_POPULATION_CAPACITY = 10
HOUSE_POPULATION_CAPACITY = 10

WORKER_MAX_CARRY = 10
WOOD_GATHER_TICKS = 10 * FPS
GOLD_GATHER_TICKS = 1 *FPS

UNIT_SUPPLY_COST = {
    'worker':  2,
    'melee':   4,
    'range':   4,
    'knight':  8,
    'wizard':  8,
    'balista': 15,
}

GOLD_MINE_SIZE = 135
GOLD_MINE_CAPACITY = 15000
WOOD_NODE_WIDTH = 31
WOOD_NODE_HEIGHT = 62
WOOD_NODE_CAPACITY = 50
BUILDING_INFLUENCE_RADIUS = 500

TOWNHALL_UPGRADE_COST = {'wood': 500, 'gold': 2500}
TOWER_UPGRADE_COST = {'wood': 200, 'gold': 500}

TIER2_BUILDINGS = {'stables', 'mechanics', 'wizard_tower'}

BUILDING_COSTS = {
    'house':        {'wood': 20,  'gold': 50},
    'barracks':     {'wood': 50, 'gold': 250},
    'blacksmith':   {'wood': 250, 'gold': 500},
    'tower':        {'wood': 50,  'gold': 250},
    'stables':      {'wood': 250, 'gold': 1000},
    'mechanics':    {'wood': 400, 'gold': 1500},
    'wizard_tower': {'wood': 250, 'gold': 1000},
}

BUILDING_BUILD_TIMES = {
    'house':        6 * FPS,
    'tower':        6 * FPS,
    'tower2':       8 * FPS,
    'barracks':     10 * FPS,
    'blacksmith':   10 * FPS,
    'stables':      10 * FPS,
    'mechanics':    10 * FPS,
    'wizard_tower': 10 * FPS,
    'citadel2':     12 * FPS,
}

# Blacksmith Research Upgrades
RESEARCH_COSTS = {
    'melee_1': {'wood': 50, 'gold': 1500},
    'melee_2': {'wood': 200, 'gold': 3000},
    'range_1': {'wood': 50, 'gold': 1500},
    'range_2': {'wood': 200, 'gold': 3000},
}

RESEARCH_TIMES = {
    'melee_1': 12 * FPS,
    'melee_2': 15 * FPS,
    'range_1': 12 * FPS,
    'range_2': 15 * FPS,
}

UNIT_COSTS = {
    'worker':  {'wood': 5, 'gold': 100},
    'melee':   {'wood': 25, 'gold': 250},
    'range':   {'wood': 50, 'gold': 200},
    'knight':  {'wood': 100, 'gold': 500},
    'balista': {'wood': 200, 'gold': 1000},
    'wizard':  {'wood': 50, 'gold': 750},
}

# Unit training duration in ticks (shortened for testing)
UNIT_TRAIN_TIMES = {
    'worker':  3 * FPS,
    'melee':   4 * FPS,
    'range':   4 * FPS,
    'knight':  6 * FPS,
    'balista': 7 * FPS,
    'wizard':  6 * FPS,
}

# ==========================================
# COMBAT & SPELL CONSTANTS
# ==========================================
MELEE_AGGRO_RANGE = 160

SPELL_COOLDOWN_TICKS = 15 * FPS
SPELL_MANA_COST = 50
DEATH_COIL_TOTAL_DAMAGE = 200
DEATH_COIL_DURATION_TICKS = 5 * FPS
DEATH_COIL_RANGE = 210
POLYMORPH_RANGE = 210
POLYMORPH_DURATION_TICKS = 5 * FPS

# ==========================================
# UNIT & BUILDING STATS
# ==========================================
UNIT_STATS = {
    # type:      hp,  speed, dmg, range, cooldown, radius, color,           sprite_folder
    'worker':  (200,  2.5,   5,   25,    45,       15,     (220, 220, 220), {"humans": "Peasant", "orcs": "Peon"}),
    'melee':   (400, 2.5,   15,  35,    35,       18,     (50, 120, 230),  {"humans": "Footman", "orcs": "Grunt"}),
    'range':   (300,  2.8,   15,  185,   45,       18,     (50, 190, 90),   {"humans": "Archer",  "orcs": "Troll"}),
    'knight':  (500, 3.8,   20,  40,    32,       22,     (160, 70, 220),  {"humans": "Knight",  "orcs": "DeathKnight"}),
    'balista': (600, 1.5,   30,  260,   75,       24,     (180, 130, 70),  {"humans": "Balista", "orcs": "Catapult"}),
    'wizard':  (350,  2.5,   25,  185,   50,       18,     (110, 180, 255), {"humans": "Mage",    "orcs": "Ogre"}),
}

BUILDING_STATS = {
    # type:          hp,   size, color,           sprite_file, display_name
    'citadel':      (2000, 230,  (160, 25, 35),   {"humans": "Structures/HumanStructures/Townhall1.png",   "orcs": "Structures/OrcStructures/Townhall1.png"},   "Townhall"),
    'citadel2':     (3000, 230,  (190, 45, 45),   {"humans": "Structures/HumanStructures/Townhall2.png",   "orcs": "Structures/OrcStructures/Townhall2.png"},   "Townhall 2"),
    'house':        (250,  60,   (150, 100, 60),  {"humans": "Structures/HumanStructures/House.png",       "orcs": "Structures/OrcStructures/House.png"},       "House"),
    'barracks':     (450,  150,  (180, 50, 50),   {"humans": "Structures/HumanStructures/Barracks.png",    "orcs": "Structures/OrcStructures/Barracks.png"},    "Barracks"),
    'blacksmith':   (400,  140,  (95, 95, 105),   {"humans": "Structures/HumanStructures/Blacksmith.png",  "orcs": "Structures/OrcStructures/Blacksmith.png"},  "Blacksmith"),
    'tower':        (350,  65,   (110, 110, 120), {"humans": "Structures/HumanStructures/Tower1.png",      "orcs": "Structures/OrcStructures/Tower1.png"},      "Guard Tower"),
    'tower2':       (600,  65,   (140, 140, 155), {"humans": "Structures/HumanStructures/Tower2.png",      "orcs": "Structures/OrcStructures/Tower2.png"},      "Guard Tower 2"),
    'stables':      (500,  150,  (130, 85, 45),   {"humans": "Structures/HumanStructures/Stables.png",     "orcs": "Structures/OrcStructures/Stables.png"},     "Stables"),
    'mechanics':    (450,  150,  (140, 110, 60),  {"humans": "Structures/HumanStructures/Mechanics.png",   "orcs": "Structures/OrcStructures/Mechanics.png"},   "Mechanics"),
    'wizard_tower': (400,  150,  (80, 90, 180),   {"humans": "Structures/HumanStructures/MageTower.png",   "orcs": "Structures/OrcStructures/MageTower.png"}, "Wizard Tower"),
}

# ==========================================
# MAP RESOURCES (WOOD & GOLD)
# ==========================================
def _build_forest_cluster(start_x, start_y, rows, cols, dx=30, dy=34):
    """Generates a dense Warcraft-style forest patch (in base 1920x1080 space)."""
    trees = []
    for r in range(rows):
        row_offset = 14 if (r % 2 == 1) else 0
        for c in range(cols):
            if (r in (0, rows - 1)) and (c in (0, cols - 1)) and rows >= 3 and cols >= 4:
                continue
            tx = int((start_x + c * dx + row_offset) / SCALE_X)
            ty = int((start_y + r * dy) / SCALE_Y)
            trees.append(('wood', tx, ty))
    return trees


RESOURCE_LAYOUT = [
    ('gold', 260, 100),
    ('gold', 360, 750),
    ('gold', 650, 300),
    ('gold', 650, 650),

    *_build_forest_cluster(640, 310, rows=4, cols=6), 
    *_build_forest_cluster(530, 1020, rows=4, cols=6), 
    *_build_forest_cluster(960, 380, rows=3, cols=5),
    *_build_forest_cluster(960, 1000, rows=3, cols=5),
    *_build_forest_cluster(1360, 300, rows=4, cols=6),
    *_build_forest_cluster(1280, 1010, rows=4, cols=6),
    *_build_forest_cluster(1350, 1700, rows=4, cols=6),
    *_build_forest_cluster(1800, 1000, rows=4, cols=6),
    *_build_forest_cluster(450, 1450, rows=4, cols=6),
    *_build_forest_cluster(800, 700, rows=4, cols=6),
]