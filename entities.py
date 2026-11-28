import math
import os

import pygame

from config import (
    BARRACKS_UNIT_CAPACITY,
    BLACK,
    BASE_WORKER_CAPACITY,
    BUILDING_COSTS,
    BUILDING_INFLUENCE_RADIUS,
    BUILDING_STATS,
    FACTIONS,
    GOLD,
    HOUSE_WORKER_CAPACITY,
    PHASE_CYAN,
    RESOURCE_LAYOUT,
    SCALE_X,
    SCALE_Y,
    STUCK_THRESHOLD_TICKS,
    UNIT_PHASE_THRESHOLD_TICKS,
    UNIT_COSTS,
    UNIT_STATS,
    WHITE,
    WORLD_WIDTH,
    WORLD_HEIGHT,
)
from fast_pathfinder import FastPathfinder
from terrain import TerrainGrid

SPRITE_CACHE = {}

TARGET_SCAN_INTERVAL = 8  # po kolika ticích hledá jednotka bez cíle nový cíl

# Hodnota jednotek a budov = součet jejich ceny. Slouží k ocenění bojových událostí.
DEFENSE_ZONE_RADIUS = 450   # kolem vlastní citadely: boj tady je z pohledu majitele obrana
CITADEL_VALUE = 600.0       # citadela nemá cenu v configu, odhad hodnoty
UNIT_VALUE = {k: float(sum(v.values())) for k, v in UNIT_COSTS.items()}
BUILDING_VALUE = {k: float(sum(v.values())) for k, v in BUILDING_COSTS.items()}
BUILDING_VALUE['citadel'] = CITADEL_VALUE


def get_unit_animations(u_type, radius, color):
    if u_type in SPRITE_CACHE:
        return SPRITE_CACHE[u_type]

    folder = UNIT_STATS[u_type][7]
    prefix = UNIT_STATS[u_type][8]
    directions = ["down", "downright", "right", "upright", "up", "upleft", "left", "downleft"]
    anims = {}
    direction_names = {
        "down": "Down",
        "downright": "DownRight",
        "right": "Right",
        "upright": "UpRight",
        "up": "Up",
        "upleft": "UpLeft",
        "left": "Left",
        "downleft": "DownLeft",
    }
    target_size = 34 if u_type == 'worker' else radius * 2 + 12

    for d in directions:
        anims[d] = []
        for i in range(1, 6):
            candidates = []
            if u_type == 'worker':
                candidates.append(f"Units/{folder}/{prefix}_{d}{i}.png")
            else:
                direction_name = direction_names[d]
                candidates.append(f"Units/{folder}/{prefix}{direction_name}{i}.png")

            for filename in candidates:
                if os.path.exists(filename):
                    try:
                        img = pygame.image.load(filename)
                        if pygame.display.get_surface():
                            img = img.convert_alpha()
                        scale = min(target_size / img.get_width(), target_size / img.get_height())
                        size = (
                            max(1, int(img.get_width() * scale)),
                            max(1, int(img.get_height() * scale)),
                        )
                        anims[d].append(pygame.transform.smoothscale(img, size))
                        break
                    except Exception:
                        pass
            else:
                size = radius * 2 + 4
                dummy = pygame.Surface((size, size), pygame.SRCALPHA)
                pygame.draw.circle(dummy, (*color, 230), (size // 2, size // 2), radius)
                pygame.draw.circle(dummy, BLACK, (size // 2, size // 2), radius, 2)
                anims[d].append(dummy)

    SPRITE_CACHE[u_type] = anims
    return anims


def get_structure_sprite(key, width, height, color, filename):
    cache_key = f"struct_{key}"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    if filename and os.path.exists(filename):
        try:
            img = pygame.image.load(filename)
            if pygame.display.get_surface():
                img = img.convert_alpha()
            img = pygame.transform.scale(img, (width, height))
            SPRITE_CACHE[cache_key] = img
            return img
        except Exception:
            pass

    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(surf, color, (0, 0, width, height), border_radius=8)
    pygame.draw.rect(surf, BLACK, (0, 0, width, height), 3, border_radius=8)
    SPRITE_CACHE[cache_key] = surf
    return surf


class ResourceNode:
    def __init__(self, x, y, r_type, amount=600):
        self.x = float(x)
        self.y = float(y)
        self.r_type = r_type
        self.amount = amount
        self.radius = 28
        self.width = 56
        self.height = 56
        self.name = f"{r_type.capitalize()} Node"

        sprite_file = "Units/Structures/mine.png" if r_type == 'gold' else f"Units/Structures/{r_type}.png"
        self.image = get_structure_sprite(r_type, self.width, self.height, self.color, sprite_file)

    @property
    def color(self):
        if self.r_type == 'wood':
            return (34, 150, 45)
        if self.r_type == 'stone':
            return (120, 120, 130)
        return (240, 195, 25)

    def draw(self, surface, camera, small_font):
        sx, sy = camera.apply(self.x, self.y)
        if os.path.exists("Units/Structures/mine.png") and self.r_type == 'gold':
            surface.blit(self.image, (int(sx - self.width / 2), int(sy - self.height / 2)))
        else:
            pygame.draw.circle(surface, self.color, (int(sx), int(sy)), self.radius)
            pygame.draw.circle(surface, BLACK, (int(sx), int(sy)), self.radius, 2)

        lbl = small_font.render(f"{self.amount}", True, WHITE)
        surface.blit(lbl, (int(sx - lbl.get_width() // 2), int(sy - 7)))


class Building:
    def __init__(self, x, y, b_type, faction_id=0):
        self.x = float(x)
        self.y = float(y)
        self.b_type = b_type
        self.faction_id = faction_id
        self.max_hp, size, self.color, filename, self.name = BUILDING_STATS[b_type]
        self.hp = self.max_hp
        self.width = size
        self.height = size
        self.radius = size // 2
        self.cooldown = 0
        self.attack_range = 250 if b_type == 'tower' else 0
        self.damage = 10 if b_type == 'tower' else 0
        self.attack_cooldown = 60 if b_type == 'tower' else 0
        self.attack_target = None
        self.scan_cd = 0
        self.shots = 0  # kolikrát věž vystřelila (kvůli efektivitě budov)
        self.image = get_structure_sprite(b_type, self.width, self.height, self.color, filename)

    def draw(self, surface, camera, small_font):
        sx, sy = camera.apply(self.x, self.y)
        surface.blit(self.image, (int(sx - self.width / 2), int(sy - self.height / 2)))
        faction_color = FACTIONS[self.faction_id]["color"]
        pygame.draw.rect(
            surface,
            faction_color,
            (
                int(sx - self.width / 2 - 2),
                int(sy - self.height / 2 - 2),
                self.width + 4,
                self.height + 4,
            ),
            2,
        )

        if self.b_type == 'tower':
            pygame.draw.circle(surface, (90, 90, 90), (int(sx), int(sy)), self.attack_range, 1)

        lbl = small_font.render(self.name, True, FACTIONS[self.faction_id]["color"])
        surface.blit(lbl, (int(sx - lbl.get_width() // 2), int(sy + self.height // 2 + 2)))


class Unit:
    def __init__(self, x, y, u_type, faction_id=0):
        self.x = float(x)
        self.y = float(y)
        self.u_type = u_type
        self.faction_id = faction_id
        stats = UNIT_STATS[u_type]
        self.max_hp, self.speed, self.damage, self.attack_range, self.max_cd, self.radius, self.color = stats[:7]
        self.hp = self.max_hp
        self.cooldown = 0
        self.name = "Peasant (Worker)" if u_type == 'worker' else u_type.capitalize()

        self.tx = float(x)
        self.ty = float(y)
        self.path = []
        self.path_goal = None
        self.target_entity = None
        self.attack_target = None
        self.scan_cd = 0
        self.state = 'idle'
        self.is_moving = False

        self.stuck_timer = 0
        self.anchor_x = float(x)
        self.anchor_y = float(y)
        self.ignore_buildings = False
        self.ignore_units = False

        self.carry_type = None
        self.carry_amount = 0
        self.max_carry = 10
        self.gather_timer = 0
        self.last_node = None

        self.current_dir = "down"
        self.anim_frame = 0
        self.anim_timer = 0
        self.frames_per_animation = 5
        self.animations = get_unit_animations(u_type, self.radius, self.color)

    def reset_stuck_tracker(self):
        self.stuck_timer = 0
        self.anchor_x = self.x
        self.anchor_y = self.y
        self.ignore_buildings = False
        self.ignore_units = False
        self.path.clear()
        self.path_goal = None

    def update_direction_and_anim(self, dx, dy):
        angle = math.degrees(math.atan2(dy, dx))
        if angle < 0:
            angle += 360

        dir_index = int((angle + 22.5) // 45) % 8
        dir_list = ["right", "downright", "down", "downleft", "left", "upleft", "up", "upright"]
        self.current_dir = dir_list[dir_index]

        self.anim_timer += 1
        if self.anim_timer >= 8:
            self.anim_frame = (self.anim_frame + 1) % self.frames_per_animation
            self.anim_timer = 0

    def draw(self, surface, camera):
        current_image = self.animations[self.current_dir][self.anim_frame]
        img_w = current_image.get_width()
        img_h = current_image.get_height()

        sx, sy = camera.apply(self.x, self.y)

        if self.ignore_buildings or self.ignore_units:
            pygame.draw.circle(surface, PHASE_CYAN, (int(sx), int(sy)), self.radius + 2, 2)

        surface.blit(current_image, (int(sx - img_w / 2), int(sy - img_h / 2)))
        pygame.draw.circle(
            surface,
            FACTIONS[self.faction_id]["color"],
            (int(sx), int(sy)),
            self.radius + 4,
            2,
        )

        if self.carry_amount > 0:
            c_col = (34, 180, 45) if self.carry_type == 'wood' else (160, 160, 170) if self.carry_type == 'stone' else GOLD
            pygame.draw.circle(surface, c_col, (int(sx), int(sy - self.radius - 6)), 5)
            pygame.draw.circle(surface, BLACK, (int(sx), int(sy - self.radius - 6)), 5, 1)


class GameState:
    def __init__(self, terrain: TerrainGrid, headless: bool = False, pathfinder=None):
        self.terrain = terrain
        self.headless = headless  # v tréninku se nepočítají animace a směr pohledu
        # pathfinder lze sdílet mezi zápasy: jeho dynamická mřížka se níže přestaví
        self.pathfinder = pathfinder if pathfinder is not None else FastPathfinder(terrain, nav_cell_size=20)
        self.active_faction = 0
        self.factions = [
            {
                "name": faction["name"],
                "color": faction["color"],
                "resources": {'wood': 200, 'stone': 150, 'gold': 80},
                "citadel": None,
            }
            for faction in FACTIONS
        ]
        self.buildings = []
        self.units = []
        self.nodes = []

        # Statistiky pro fitness funkci AI
        self.tick = 0  # počet odsimulovaných ticků
        n_factions = len(FACTIONS)
        self.stats = {
            key: [0.0] * n_factions
            for key in (
                # ekonomika
                'gathered',            # odevzdané suroviny
                'spent',               # utracené suroviny celkem (jednotky i budovy)
                'spent_buildings',     # z toho utraceno za budovy
                # surové boj. statistiky (pro ladění a výpisy)
                'damage_citadel', 'damage_buildings', 'damage_military', 'damage_workers',
                'kills_military', 'kills_workers', 'lost_military', 'lost_workers',
                # hodnota boje podle místa (ocenění v cenách jednotek/budov)
                'off_inflicted',       # způsobeno mimo vlastní zónu (útok, otevřené pole)
                'off_suffered',        # utrpěno mimo vlastní zónu
                'def_inflicted',       # způsobeno v zóně vlastní citadely (obrana)
                'def_suffered',        # utrpěno v zóně vlastní citadely
                # využití
                'worker_active_ticks', 'worker_idle_ticks',
                'army_ticks', 'combat_ticks',
                'trained_military', 'towers_used',
                'houses_peak', 'barracks_peak', 'towers_peak',
                'house_util_sum', 'house_samples',
            )
        }

        for faction_id, faction in enumerate(FACTIONS):
            start_x, start_y = faction["start"]
            cx, cy = int(start_x * SCALE_X), int(start_y * SCALE_Y)
            citadel = Building(cx, cy, 'citadel', faction_id)
            self.factions[faction_id]["citadel"] = citadel
            self.buildings.append(citadel)

        self.citadel = self.factions[self.active_faction]["citadel"]
        self.pathfinder.rebuild_dynamic_grid(self.buildings)

        for faction_id in range(len(self.factions)):
            citadel = self.factions[faction_id]["citadel"]
            for i in range(BASE_WORKER_CAPACITY):
                ux, uy = self._find_valid_spawn(
                    citadel.x + 85 + i * 40,
                    citadel.y + 85,
                    UNIT_STATS['worker'][5],
                )
                self.units.append(Unit(ux, uy, 'worker', faction_id))

        for r_type, rx, ry in RESOURCE_LAYOUT:
            wx, wy = int(rx * SCALE_X), int(ry * SCALE_Y)
            wx, wy = self._find_valid_spawn(wx, wy, 20)
            self.nodes.append(ResourceNode(wx, wy, r_type))

    @property
    def resources(self):
        return self.factions[self.active_faction]["resources"]

    def select_faction(self, faction_id):
        if not 0 <= faction_id < len(self.factions):
            raise ValueError(f"Unknown faction: {faction_id}")
        self.active_faction = faction_id
        self.citadel = self.factions[faction_id]["citadel"]

    def _find_valid_spawn(self, x, y, radius):
        if self._is_unit_pos_valid(x, y, radius):
            return x, y
        for dist in range(15, 250, 15):
            for angle_deg in range(0, 360, 30):
                rad = math.radians(angle_deg)
                nx = x + math.cos(rad) * dist
                ny = y + math.sin(rad) * dist
                if self._is_unit_pos_valid(nx, ny, radius):
                    return nx, ny
        return x, y

    def _overlaps_any_building(self, x, y, radius):
        limit = radius + 2
        for b in self.buildings:
            half_w = b.width / 2
            half_h = b.height / 2
            # mimo obdélník o víc než limit na jedné ose => vzdálenost určitě >= limit
            if abs(x - b.x) >= half_w + limit or abs(y - b.y) >= half_h + limit:
                continue
            closest_x = max(b.x - half_w, min(x, b.x + half_w))
            closest_y = max(b.y - half_h, min(y, b.y + half_h))
            if math.hypot(x - closest_x, y - closest_y) < radius + 2:
                return True
        return False

    def _overlaps_any_unit(self, unit):
        return any(
            other is not unit
            and math.hypot(other.x - unit.x, other.y - unit.y) < unit.radius + other.radius
            for other in self.units
        )

    def _is_unit_pos_valid(self, x, y, radius, ignore_buildings=False):
        if not self.terrain.is_circle_walkable(x, y, radius):
            return False
        if not ignore_buildings and self._overlaps_any_building(x, y, radius):
            return False
        return True

    def can_afford(self, cost_dict):
        return all(self.resources[k] >= v for k, v in cost_dict.items())

    def pay(self, cost_dict):
        for k, v in cost_dict.items():
            self.resources[k] -= v
        self.stats['spent'][self.active_faction] += sum(cost_dict.values())

    def get_worker_capacity(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        houses = sum(
            1 for b in self.buildings
            if b.faction_id == faction_id and b.b_type == 'house'
        )
        return BASE_WORKER_CAPACITY + houses * HOUSE_WORKER_CAPACITY

    def get_military_capacity(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        barracks = sum(
            1 for b in self.buildings
            if b.faction_id == faction_id and b.b_type == 'barracks'
        )
        return barracks * BARRACKS_UNIT_CAPACITY

    def get_worker_count(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        return sum(
            1 for u in self.units
            if u.faction_id == faction_id and u.u_type == 'worker'
        )

    def get_military_count(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        return sum(
            1 for u in self.units
            if u.faction_id == faction_id and u.u_type != 'worker'
        )

    def can_place_building(self, b_type, x, y):
        size = BUILDING_STATS[b_type][1]
        new_radius = size // 2

        friendly_buildings = [
            building for building in self.buildings
            if building.faction_id == self.active_faction
        ]
        if not friendly_buildings or min(
            math.hypot(building.x - x, building.y - y)
            for building in friendly_buildings
        ) > BUILDING_INFLUENCE_RADIUS:
            return False

        if not self.terrain.is_rect_walkable(x, y, size, size):
            return False

        for b in self.buildings:
            if abs(b.x - x) < (b.width / 2 + size / 2 + 10) and abs(b.y - y) < (b.height / 2 + size / 2 + 10):
                return False

        for n in self.nodes:
            if math.hypot(n.x - x, n.y - y) < n.radius + new_radius + 10:
                return False

        for u in self.units:
            if abs(u.x - x) < (size / 2 + u.radius + 4) and abs(u.y - y) < (size / 2 + u.radius + 4):
                return False

        return True

    def build_structure(self, b_type, x, y):
        from config import BUILDING_COSTS
        if b_type not in BUILDING_STATS or b_type not in BUILDING_COSTS:
            return False
        if not self.can_afford(BUILDING_COSTS[b_type]):
            return False
        if not self.can_place_building(b_type, x, y):
            return False

        self.pay(BUILDING_COSTS[b_type])
        self.stats['spent_buildings'][self.active_faction] += sum(BUILDING_COSTS[b_type].values())
        self.buildings.append(Building(x, y, b_type, self.active_faction))
        self.pathfinder.rebuild_dynamic_grid(self.buildings)
        for u in self.units:
            u.path.clear()
            u.path_goal = None
        return True

    def train_unit(self, u_type, building):
        from config import UNIT_COSTS
        if (
            u_type not in UNIT_COSTS
            or building.faction_id != self.active_faction
            or not self.can_afford(UNIT_COSTS[u_type])
        ):
            return False
        if u_type == 'worker' and building.b_type != 'house':
            return False
        if u_type == 'worker' and self.get_worker_count() >= self.get_worker_capacity():
            return False
        if u_type in ['melee', 'range', 'healer', 'knight'] and building.b_type != 'barracks':
            return False
        if u_type in ['melee', 'range', 'healer', 'knight'] and self.get_military_count() >= self.get_military_capacity():
            return False

        u_radius = UNIT_STATS[u_type][5]
        spawn_pos = None
        for angle_deg in range(0, 360, 20):
            rad = math.radians(angle_deg)
            dist = building.radius + u_radius + 15
            ux = building.x + math.cos(rad) * dist
            uy = building.y + math.sin(rad) * dist
            if self._is_unit_pos_valid(ux, uy, u_radius):
                spawn_pos = (ux, uy)
                break

        if not spawn_pos:
            return False

        self.pay(UNIT_COSTS[u_type])
        if u_type != 'worker':
            self.stats['trained_military'][self.active_faction] += 1
        self.units.append(Unit(spawn_pos[0], spawn_pos[1], u_type, self.active_faction))
        return True

    def assign_unit_move(self, unit, dest_x, dest_y):
        dest_x, dest_y = self._find_valid_spawn(dest_x, dest_y, unit.radius)
        unit.reset_stuck_tracker()
        unit.tx = dest_x
        unit.ty = dest_y
        unit.state = 'move'
        unit.path = self.pathfinder.find_path(unit.x, unit.y, dest_x, dest_y)
        unit.path_goal = (dest_x, dest_y)

    def _follow_path_to(self, unit, goal_x, goal_y):
        if not unit.path or unit.path_goal is None or math.hypot(unit.path_goal[0] - goal_x, unit.path_goal[1] - goal_y) > 25:
            unit.path = self.pathfinder.find_path(unit.x, unit.y, goal_x, goal_y)
            unit.path_goal = (goal_x, goal_y)

        while len(unit.path) > 1 and math.hypot(unit.path[0][0] - unit.x, unit.path[0][1] - unit.y) <= unit.speed + 8:
            unit.path.pop(0)

        wx, wy = unit.path[0] if unit.path else (goal_x, goal_y)
        self._steer_step(unit, wx, wy)

    def _attack_target_in_range(self, attacker, include_buildings=True):
        """Vrátí aktuální cíl v dosahu. Nový cíl hledá jen každých TARGET_SCAN_INTERVAL ticků."""
        target = attacker.attack_target
        if (
            target is not None
            and target.hp > 0
            and target.faction_id != attacker.faction_id
            and (include_buildings or not isinstance(target, Building))
            and self._is_target_in_attack_range(attacker, target)
        ):
            return target

        attacker.attack_target = None
        if attacker.scan_cd > 0:
            attacker.scan_cd -= 1
            return None

        best = None
        best_dist = None
        candidates = self.units
        for group in (self.units, self.buildings if include_buildings else ()):
            for t in group:
                if t.hp <= 0 or t.faction_id == attacker.faction_id:
                    continue
                d = self._distance_to_target(attacker, t)
                if not self._distance_in_attack_range(attacker, t, d):
                    continue
                if best_dist is None or d < best_dist:
                    best, best_dist = t, d

        if best is None:
            attacker.scan_cd = TARGET_SCAN_INTERVAL
        attacker.attack_target = best
        return best

    def _distance_to_target(self, attacker, target):
        if isinstance(target, Building):
            closest_x = max(target.x - target.width / 2, min(attacker.x, target.x + target.width / 2))
            closest_y = max(target.y - target.height / 2, min(attacker.y, target.y + target.height / 2))
            return math.hypot(attacker.x - closest_x, attacker.y - closest_y)
        return math.hypot(target.x - attacker.x, target.y - attacker.y)

    def _distance_in_attack_range(self, attacker, target, distance):
        if isinstance(target, Building):
            return distance <= attacker.attack_range + attacker.radius
        return distance <= attacker.attack_range + (attacker.radius + target.radius) / 2

    def _is_target_in_attack_range(self, attacker, target):
        return self._distance_in_attack_range(attacker, target, self._distance_to_target(attacker, target))

    def _update_tower_attacks(self):
        for tower in self.buildings:
            if tower.b_type != 'tower' or tower.hp <= 0:
                continue

            if tower.cooldown > 0:
                tower.cooldown -= 1

            target = self._attack_target_in_range(tower, include_buildings=False)
            if target and tower.cooldown == 0:
                self._apply_damage(tower, target, tower.damage)
                tower.cooldown = tower.attack_cooldown

    def _in_home_zone(self, faction_id, x, y):
        c = self.factions[faction_id]["citadel"]
        return math.hypot(x - c.x, y - c.y) <= DEFENSE_ZONE_RADIUS

    def _apply_damage(self, attacker, target, amount):
        """Jediné místo, kde se uděluje poškození. Zapisuje statistiky pro fitness.

        Každá událost se oceňuje v cenách (poměrná část ceny jednotky/budovy) a zařadí
        podle místa tak, aby se žádná nepočítala dvakrát:
          - v zóně útočníkovy citadely: útočník se brání (def_inflicted), oběť útočila (off_suffered)
          - v zóně obětí citadely: útočník útočí (off_inflicted), oběť se brání (def_suffered)
          - jinde (otevřené pole): obě strany jako výměna při útoku (off_*)
        """
        dealt = min(amount, target.hp)
        if dealt <= 0:
            return
        target.hp -= dealt

        s = self.stats
        a = attacker.faction_id
        v = target.faction_id

        if isinstance(target, Building):
            value = dealt / target.max_hp * BUILDING_VALUE[target.b_type]
            s['damage_citadel' if target.b_type == 'citadel' else 'damage_buildings'][a] += dealt
        else:
            value = dealt / target.max_hp * UNIT_VALUE[target.u_type]
            is_worker = target.u_type == 'worker'
            s['damage_workers' if is_worker else 'damage_military'][a] += dealt
            if target.hp <= 0:
                s['kills_workers' if is_worker else 'kills_military'][a] += 1
                s['lost_workers' if is_worker else 'lost_military'][v] += 1

        if self._in_home_zone(a, target.x, target.y):
            s['def_inflicted'][a] += value
            s['off_suffered'][v] += value
        elif self._in_home_zone(v, target.x, target.y):
            s['off_inflicted'][a] += value
            s['def_suffered'][v] += value
        else:
            s['off_inflicted'][a] += value
            s['off_suffered'][v] += value

        if isinstance(attacker, Building):  # věž, která aspoň jednou vystřelila, je "použitá"
            if attacker.shots == 0:
                s['towers_used'][a] += 1
            attacker.shots += 1

    def _sample_stats(self):
        """Každých 30 ticků: maxima počtu budov a využití kapacity domů."""
        n = len(self.factions)
        houses = [0] * n
        barracks = [0] * n
        towers = [0] * n
        for b in self.buildings:
            if b.b_type == 'house':
                houses[b.faction_id] += 1
            elif b.b_type == 'barracks':
                barracks[b.faction_id] += 1
            elif b.b_type == 'tower':
                towers[b.faction_id] += 1
        workers = [0] * n
        for u in self.units:
            if u.u_type == 'worker':
                workers[u.faction_id] += 1

        s = self.stats
        for f in range(n):
            s['houses_peak'][f] = max(s['houses_peak'][f], houses[f])
            s['barracks_peak'][f] = max(s['barracks_peak'][f], barracks[f])
            s['towers_peak'][f] = max(s['towers_peak'][f], towers[f])
            if houses[f]:
                used = max(0, workers[f] - BASE_WORKER_CAPACITY)
                s['house_util_sum'][f] += min(1.0, used / (houses[f] * HOUSE_WORKER_CAPACITY))
                s['house_samples'][f] += 1

    def _remove_destroyed_buildings(self):
        alive = [b for b in self.buildings if b.hp > 0]
        if len(alive) == len(self.buildings):
            return
        self.buildings[:] = alive
        self.pathfinder.rebuild_dynamic_grid(self.buildings)
        for u in self.units:
            u.path.clear()
            u.path_goal = None

    def step(self):
        for u in self.units:
            if u.hp <= 0:
                continue

            u.is_moving = False
            if u.cooldown > 0:
                u.cooldown -= 1

            if u.u_type == 'worker':
                key = 'worker_active_ticks' if u.state in ('gather', 'return') else 'worker_idle_ticks'
                self.stats[key][u.faction_id] += 1
            else:
                self.stats['army_ticks'][u.faction_id] += 1

            if u.u_type == 'healer':
                target = u.attack_target
                if (
                    target not in self.units
                    or target.faction_id != u.faction_id
                    or not 0 < target.hp < target.max_hp
                ):
                    injured = [
                        ally for ally in self.units
                        if ally.faction_id == u.faction_id
                        and 0 < ally.hp < ally.max_hp
                        and ally is not u
                    ]
                    target = min(
                        injured,
                        key=lambda ally: math.hypot(ally.x - u.x, ally.y - u.y),
                        default=None,
                    )
                    u.attack_target = target

                if target:
                    dist = math.hypot(target.x - u.x, target.y - u.y)
                    if dist <= u.attack_range:
                        self.stats['combat_ticks'][u.faction_id] += 1  # healer léčí
                        if u.cooldown == 0:
                            # healer má záporný damage: léčí o abs(damage)
                            target.hp = min(target.max_hp, target.hp + abs(u.damage))
                            u.cooldown = u.max_cd
                    elif u.state == 'idle':
                        self._follow_path_to(u, target.x, target.y)
            elif u.damage > 0:
                target = self._attack_target_in_range(u)
                if target and u.u_type != 'worker':
                    self.stats['combat_ticks'][u.faction_id] += 1
                if target and u.cooldown == 0:
                    self._apply_damage(u, target, u.damage)
                    u.cooldown = u.max_cd

            if u.u_type == 'worker':
                if u.state == 'gather' and isinstance(u.target_entity, ResourceNode):
                    node = u.target_entity
                    if node.amount <= 0:
                        u.state = 'idle'
                        u.reset_stuck_tracker()
                        continue
                    if math.hypot(node.x - u.x, node.y - u.y) <= u.radius + node.radius + 14:
                        u.reset_stuck_tracker()
                        u.gather_timer += 1
                        if u.gather_timer >= 35:
                            u.gather_timer = 0
                            grab = min(u.max_carry - u.carry_amount, node.amount)
                            u.carry_type = node.r_type
                            u.carry_amount += grab
                            node.amount -= grab
                            u.last_node = node
                            u.state = 'return'
                    else:
                        self._follow_path_to(u, node.x, node.y)

                elif u.state == 'return':
                    citadel = self.factions[u.faction_id]["citadel"]
                    half_w = citadel.width / 2
                    half_h = citadel.height / 2
                    closest_x = max(citadel.x - half_w, min(u.x, citadel.x + half_w))
                    closest_y = max(citadel.y - half_h, min(u.y, citadel.y + half_h))
                    if math.hypot(u.x - closest_x, u.y - closest_y) <= u.radius + 18:
                        u.reset_stuck_tracker()
                        if u.carry_amount > 0:
                            self.factions[u.faction_id]["resources"][u.carry_type] += u.carry_amount
                            self.stats['gathered'][u.faction_id] += u.carry_amount
                            u.carry_amount = 0
                        if u.last_node and u.last_node.amount > 0:
                            u.target_entity = u.last_node
                            u.state = 'gather'
                        else:
                            u.state = 'idle'
                    else:
                        angle_to_unit = math.atan2(u.y - citadel.y, u.x - citadel.x)
                        drop_x = citadel.x + math.cos(angle_to_unit) * (citadel.radius + u.radius + 12)
                        drop_y = citadel.y + math.sin(angle_to_unit) * (citadel.radius + u.radius + 12)
                        self._follow_path_to(u, drop_x, drop_y)

            if u.state == 'move':
                if math.hypot(u.tx - u.x, u.ty - u.y) > u.speed + 4:
                    self._follow_path_to(u, u.tx, u.ty)
                else:
                    u.state = 'idle'
                    u.reset_stuck_tracker()

            if u.state in ('move', 'gather', 'return'):
                if math.hypot(u.x - u.anchor_x, u.y - u.anchor_y) > 12.0:
                    u.stuck_timer = 0
                    u.anchor_x = u.x
                    u.anchor_y = u.y
                    if u.ignore_buildings and not self._overlaps_any_building(u.x, u.y, u.radius + 4):
                        u.ignore_buildings = False
                    if u.ignore_units and not self._overlaps_any_unit(u):
                        u.ignore_units = False
                else:
                    u.stuck_timer += 1
                    if u.stuck_timer == STUCK_THRESHOLD_TICKS // 2 and u.path_goal:
                        u.path = self.pathfinder.find_path(u.x, u.y, u.path_goal[0], u.path_goal[1])
                    if u.stuck_timer >= UNIT_PHASE_THRESHOLD_TICKS:
                        u.ignore_units = True
                    if u.stuck_timer >= STUCK_THRESHOLD_TICKS:
                        u.ignore_buildings = True
            else:
                if not self._overlaps_any_building(u.x, u.y, u.radius + 2):
                    u.reset_stuck_tracker()

            if not u.is_moving:
                u.anim_frame = 0

        self._update_tower_attacks()
        self.units[:] = [u for u in self.units if u.hp > 0]
        self._remove_destroyed_buildings()
        self._resolve_physics_collisions()
        self.nodes = [n for n in self.nodes if n.amount > 0]

        self.tick += 1
        if self.tick % 30 == 0:
            self._sample_stats()

    def _steer_step(self, unit, tx, ty):
        dx = tx - unit.x
        dy = ty - unit.y
        dist = math.hypot(dx, dy)
        if dist <= 0:
            return

        base_angle = math.atan2(dy, dx)
        steer_offsets_deg = [0, 20, -20, 40, -40, 65, -65, 85, -85]
        for offset in steer_offsets_deg:
            ang = base_angle + math.radians(offset)
            nx = unit.x + math.cos(ang) * unit.speed
            ny = unit.y + math.sin(ang) * unit.speed

            if self._is_unit_pos_valid(nx, ny, unit.radius, ignore_buildings=unit.ignore_buildings):
                unit.x = nx
                unit.y = ny
                unit.is_moving = True
                if not self.headless:
                    unit.update_direction_and_anim(math.cos(ang), math.sin(ang))
                return

    def _resolve_physics_collisions(self):
        for i in range(len(self.units)):
            u1 = self.units[i]
            for j in range(i + 1, len(self.units)):
                u2 = self.units[j]
                dx = u2.x - u1.x
                dy = u2.y - u1.y
                min_dist = u1.radius + u2.radius
                if dx >= min_dist or dx <= -min_dist or dy >= min_dist or dy <= -min_dist:
                    continue  # dist >= |dx| nebo |dy| >= min_dist, překryv nemůže nastat
                dist = math.hypot(dx, dy)
                if not (u1.ignore_units or u2.ignore_units) and 0 < dist < min_dist:
                    overlap = (min_dist - dist) * 0.5
                    nx, ny = dx / dist, dy / dist
                    if self._is_unit_pos_valid(u1.x - nx * overlap, u1.y - ny * overlap, u1.radius, u1.ignore_buildings):
                        u1.x -= nx * overlap
                        u1.y -= ny * overlap
                    if self._is_unit_pos_valid(u2.x + nx * overlap, u2.y + ny * overlap, u2.radius, u2.ignore_buildings):
                        u2.x += nx * overlap
                        u2.y += ny * overlap

        for u in self.units:
            if u.ignore_buildings:
                continue
            limit = u.radius + 2
            for b in self.buildings:
                half_w = b.width / 2
                half_h = b.height / 2
                if abs(u.x - b.x) >= half_w + limit or abs(u.y - b.y) >= half_h + limit:
                    continue
                closest_x = max(b.x - half_w, min(u.x, b.x + half_w))
                closest_y = max(b.y - half_h, min(u.y, b.y + half_h))
                dx = u.x - closest_x
                dy = u.y - closest_y
                dist = math.hypot(dx, dy)
                if dist < u.radius + 2:
                    if dist == 0:
                        dx, dy, dist = 1.0, 0.0, 1.0
                    push = (u.radius + 2) - dist
                    nx = u.x + (dx / dist) * push
                    ny = u.y + (dy / dist) * push
                    if self.terrain.is_circle_walkable(nx, ny, u.radius):
                        u.x, u.y = nx, ny


__all__ = [
    'GameState', 'ResourceNode', 'Building', 'Unit',
    'get_unit_animations', 'get_structure_sprite', 'SPRITE_CACHE'
]