import math
import os
import random

import pygame

from config import (
    BLACK,
    BASE_POPULATION_CAPACITY,
    BASE_WORKER_CAPACITY,
    BUILDING_BUILD_TIMES,
    BUILDING_COSTS,
    BUILDING_INFLUENCE_RADIUS,
    BUILDING_STATS,
    DEATH_COIL_DURATION_TICKS,
    DEATH_COIL_RANGE,
    DEATH_COIL_TOTAL_DAMAGE,
    EFFECTS_DIR,
    FACTIONS,
    FPS,
    GOLD,
    GOLD_GATHER_TICKS,
    GOLD_MINE_CAPACITY,
    GOLD_MINE_SIZE,
    HOUSE_POPULATION_CAPACITY,
    MANA_BLUE,
    MELEE_AGGRO_RANGE,
    PHASE_CYAN,
    POLYMORPH_DURATION_TICKS,
    POLYMORPH_RANGE,
    RESEARCH_COSTS,
    RESEARCH_TIMES,
    RESOURCE_LAYOUT,
    SCALE_X,
    SCALE_Y,
    SPELL_COOLDOWN_TICKS,
    SPELL_MANA_COST,
    STARTING_RESOURCES,
    STRUCTURES_DIR,
    STUCK_THRESHOLD_TICKS,
    TIER2_BUILDINGS,
    TOWER_UPGRADE_COST,
    TOWNHALL_UPGRADE_COST,
    UNIT_PHASE_THRESHOLD_TICKS,
    UNIT_COSTS,
    UNIT_STATS,
    UNIT_SUPPLY_COST,
    UNIT_TRAIN_TIMES,
    UNITS_DIR,
    WHITE,
    WOOD_GATHER_TICKS,
    WOOD_NODE_CAPACITY,
    WOOD_NODE_HEIGHT,
    WOOD_NODE_WIDTH,
    WORKER_MAX_CARRY,
)
from terrain import Pathfinder, TerrainGrid

SPRITE_CACHE = {}

DIRECTION_NAMES = {
    "down": "Down",
    "downright": "DownRight",
    "right": "Right",
    "upright": "UpRight",
    "up": "Up",
    "upleft": "UpLeft",
    "left": "Left",
    "downleft": "DownLeft",
}

DIAGONAL_DIRS = ("upleft", "downleft", "downright", "upright")

# Cardinal -> 50/50 diagonal fall direction pairs
DEATH_CARDINAL_CHOICES = {
    "up": ("downleft", "downright"),
    "right": ("upleft", "downleft"),
    "down": ("upleft", "upright"),
    "left": ("upright", "downright"),
}

# Custom visual sprite sizing overrides per unit folder
UNIT_SPRITE_SIZE_OVERRIDES = {
    "Ogre": 68,
    "Archer": 56,
    "Knight": 72,
    "DeathKnight": 72,
    "Sheep": 36,
}

# Units that trigger larger BloodHit3 & BloodHit4 splash frames
HEAVY_BLOOD_UNITS = {"Knight", "DeathKnight", "Ogre"}


def resolve_race_value(spec, race, default=""):
    if isinstance(spec, dict):
        return spec.get(race) or next(iter(spec.values()), default)
    return spec if spec is not None else default


def _to_build_sprite_path(path):
    if not path:
        return None
    root, ext = os.path.splitext(path)
    return f"{root}Build{ext}"


def _find_asset_path(*candidates):
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def _load_scaled_image(path, target_w, target_h=None, fixed_scale=None):
    if not path or not os.path.exists(path):
        return None
    try:
        img = pygame.image.load(path).convert_alpha()
        if fixed_scale is not None:
            size = (max(1, int(img.get_width() * fixed_scale)), max(1, int(img.get_height() * fixed_scale)))
        elif target_h is None:
            scale = min(target_w / max(1, img.get_width()), target_w / max(1, img.get_height()))
            size = (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale)))
        else:
            size = (max(1, int(target_w)), max(1, int(target_h)))
        return pygame.transform.smoothscale(img, size)
    except Exception:
        return None


def _compute_folder_uniform_scale(folder, target_size):
    folder_path = os.path.join(UNITS_DIR, folder)
    if not os.path.isdir(folder_path):
        return None
    max_dim = 0
    for fname in os.listdir(folder_path):
        if not fname.lower().endswith(".png"):
            continue
        if fname.lower() == f"{folder.lower()}.png":
            continue
        if any(fname.startswith(p) for p in ("Arrow", "Bolt", "Spear", "Axe", "Fireball", "Magic", "Orb")):
            continue
        fpath = os.path.join(folder_path, fname)
        try:
            img = pygame.image.load(fpath)
            max_dim = max(max_dim, img.get_width(), img.get_height())
        except Exception:
            continue
    if max_dim <= 0:
        return None
    return target_size / max_dim


def load_action_frames(folder, direction_key, action, target_size, max_frames=12, fixed_scale=None):
    direction_name = DIRECTION_NAMES[direction_key]
    folder_path = os.path.join(UNITS_DIR, folder)
    frames = []
    for i in range(1, max_frames + 1):
        candidates = [
            os.path.join(folder_path, f"{direction_name}{action}{i}.png"),
            os.path.join(folder_path, f"{direction_name}{action}_{i}.png"),
            os.path.join(folder_path, f"{action}{direction_name}{i}.png"),
            os.path.join(folder_path, f"{folder.lower()}_{action.lower()}_{direction_key}{i}.png"),
            os.path.join(folder_path, f"{folder}_{direction_name}{action}{i}.png"),
        ]
        if action == "Move":
            candidates.extend([
                os.path.join(folder_path, f"{direction_name}Walk{i}.png"),
                os.path.join(folder_path, f"{folder.lower()}_{direction_key}{i}.png"),
                os.path.join(folder_path, f"{folder}_{direction_name}{i}.png"),
            ])
        for filename in candidates:
            img = _load_scaled_image(filename, target_size, fixed_scale=fixed_scale)
            if img is not None:
                frames.append(img)
                break

    if not frames and action == "Move":
        single_img = _load_scaled_image(os.path.join(folder_path, f"{direction_name}.png"), target_size, fixed_scale=fixed_scale)
        if single_img is not None:
            frames.append(single_img)

    return frames


def load_undirected_death_frames(folder, target_size, max_frames=12, fixed_scale=None):
    folder_path = os.path.join(UNITS_DIR, folder)
    frames = []
    single_death = _load_scaled_image(os.path.join(folder_path, "Death.png"), target_size, fixed_scale=fixed_scale)
    if single_death is not None:
        return [single_death]

    for i in range(1, max_frames + 1):
        candidates = [
            os.path.join(folder_path, f"Death{i}.png"),
            os.path.join(folder_path, f"Death_{i}.png"),
            os.path.join(folder_path, f"death{i}.png"),
        ]
        for filename in candidates:
            img = _load_scaled_image(filename, target_size, fixed_scale=fixed_scale)
            if img is not None:
                frames.append(img)
                break
    return frames


def get_hit_effect_frames(prefix="BloodHit", target_size=18, frame_indices=(1, 2), max_clamp=36):
    clamped_size = max(12, min(max_clamp, int(target_size)))
    idx_tuple = tuple(frame_indices)
    cache_key = f"hit_effect_{prefix}_{clamped_size}_{idx_tuple}"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    effects_dirs = [
        EFFECTS_DIR,
        os.path.join(EFFECTS_DIR, prefix),
        "effects",
    ]
    frames = []
    for eff_dir in effects_dirs:
        if not os.path.isdir(eff_dir):
            continue
        for i in idx_tuple:
            candidates = [
                os.path.join(eff_dir, f"{prefix}{i}.png"),
                os.path.join(eff_dir, f"{prefix}_{i}.png"),
                os.path.join(eff_dir, f"{prefix.lower()}{i}.png"),
            ]
            for path in candidates:
                img = _load_scaled_image(path, clamped_size)
                if img is not None:
                    frames.append(img)
                    break
        if frames:
            break

    SPRITE_CACHE[cache_key] = frames
    return frames


def get_building_damage_effect_frames(kind="smoke", target_size=34):
    """Loads Smoke1-4 or Fire1-6 from Effects folder for damaged buildings."""
    clamped_size = max(20, min(64, int(target_size)))
    cache_key = f"bldg_dmg_{kind}_{clamped_size}"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    if kind == "fire":
        frames = get_hit_effect_frames("Fire", target_size=clamped_size, frame_indices=(1, 2, 3, 4, 5, 6), max_clamp=64)
    else:
        frames = get_hit_effect_frames("Smoke", target_size=clamped_size, frame_indices=(1, 2, 3, 4), max_clamp=64)

    SPRITE_CACHE[cache_key] = frames
    return frames


def get_projectile_assets(folder, color, prefixes=("Arrow", "Bolt", "Spear", "Fireball", "Magic", "Orb")):
    cache_key = f"proj_assets_{folder}_{prefixes}"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    folder_path = os.path.join(UNITS_DIR, folder)
    dir_sprites = {}
    for d_key, d_name in DIRECTION_NAMES.items():
        for prefix in prefixes:
            img = _load_scaled_image(os.path.join(folder_path, f"{prefix}{d_name}.png"), 22)
            if img is not None:
                dir_sprites[d_key] = img
                break

    anim_frames = []
    for prefix in ("AxeUp", "Axe", "Bolt", "Fireball", "Magic", "Orb", "Projectile"):
        for i in range(1, 8):
            img = _load_scaled_image(os.path.join(folder_path, f"{prefix}{i}.png"), 24)
            if img is not None:
                anim_frames.append(img)
        if anim_frames:
            break

    if not dir_sprites and not anim_frames and folder in ("Mage", "Ogre"):
        effect_prefix = f"{folder}Hit"
        anim_frames = list(get_hit_effect_frames(effect_prefix, target_size=22, frame_indices=(1, 2, 3, 4, 5)))

    fallback = None
    if not dir_sprites and not anim_frames:
        surf = pygame.Surface((18, 6), pygame.SRCALPHA)
        pygame.draw.line(surf, color, (1, 3), (14, 3), 3)
        pygame.draw.polygon(surf, WHITE, [(13, 0), (18, 3), (13, 6)])
        fallback = surf

    assets = {
        "directional": dir_sprites,
        "animated": anim_frames,
        "fallback": fallback,
    }
    SPRITE_CACHE[cache_key] = assets
    return assets


def get_tower2_projectile_assets():
    cache_key = "proj_assets_tower2_ball"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    ball_path = os.path.join(EFFECTS_DIR, "TowerBall.png")
    img = _load_scaled_image(ball_path, 20)
    anim_frames = [img] if img is not None else []

    fallback = None
    if not anim_frames:
        surf = pygame.Surface((14, 14), pygame.SRCALPHA)
        pygame.draw.circle(surf, (255, 140, 40), (7, 7), 6)
        pygame.draw.circle(surf, (255, 240, 150), (7, 7), 3)
        fallback = surf

    assets = {
        "directional": {},
        "animated": anim_frames,
        "fallback": fallback,
    }
    SPRITE_CACHE[cache_key] = assets
    return assets


def get_sheep_animations():
    cache_key = "sheep_animations_full"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    target_size = UNIT_SPRITE_SIZE_OVERRIDES.get("Sheep", 36)
    anims = {"move": {}, "attack": {}, "death": {}}
    for d in DIRECTION_NAMES:
        frames = load_action_frames("Sheep", d, "Move", target_size, max_frames=4)
        if not frames:
            dummy = pygame.Surface((28, 28), pygame.SRCALPHA)
            pygame.draw.circle(dummy, (245, 245, 245), (14, 14), 11)
            pygame.draw.circle(dummy, BLACK, (14, 14), 11, 2)
            frames = [dummy]
        anims["move"][d] = frames
        anims["attack"][d] = frames

    death_frames = load_undirected_death_frames("Sheep", target_size, max_frames=4)
    if not death_frames:
        dummy_d = pygame.Surface((28, 28), pygame.SRCALPHA)
        pygame.draw.circle(dummy_d, (180, 60, 60), (14, 14), 10)
        death_frames = [dummy_d]
    for d in DIRECTION_NAMES:
        anims["death"][d] = death_frames

    SPRITE_CACHE[cache_key] = anims
    return anims


def get_unit_animations(u_type, radius, color, folder_override=None):
    folder = folder_override or UNIT_STATS[u_type][7]
    cache_key = f"{u_type}_{folder}_full"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    default_size = 34 if u_type == 'worker' else radius * 2 + 14
    target_size = UNIT_SPRITE_SIZE_OVERRIDES.get(folder, default_size)
    fixed_scale = _compute_folder_uniform_scale(folder, target_size) if folder == "Archer" else None
    anims = {"move": {}, "attack": {}, "death": {}, "gold": {}, "wood": {}}

    worker_size_overrides = {
        "Peasant": {
            ("attack", "default"): 41,
            ("gold", "default"): 46,
            ("wood", "default"): 46,
        },
        "Peon": {
            ("attack", "default"): 36,
            ("gold", "down"): 38,
        },
    }
    folder_overrides = worker_size_overrides.get(folder, {})

    for d in DIRECTION_NAMES:
        move_frames = load_action_frames(folder, d, "Move", target_size, max_frames=6, fixed_scale=fixed_scale)
        if not move_frames:
            size = radius * 2 + 4
            dummy = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(dummy, (*color, 230), (size // 2, size // 2), radius)
            pygame.draw.circle(dummy, BLACK, (size // 2, size // 2), radius, 2)
            move_frames = [dummy]
        anims["move"][d] = move_frames

        attack_size = folder_overrides.get(("attack", d), folder_overrides.get(("attack", "default"), target_size))
        attack_frames = load_action_frames(folder, d, "Attack", attack_size, max_frames=6, fixed_scale=fixed_scale)
        anims["attack"][d] = attack_frames if attack_frames else move_frames

        anims["death"][d] = load_action_frames(folder, d, "Death", target_size, max_frames=12, fixed_scale=fixed_scale)

        if u_type == 'worker':
            gold_size = folder_overrides.get(("gold", d), folder_overrides.get(("gold", "default"), target_size))
            wood_size = folder_overrides.get(("wood", d), folder_overrides.get(("wood", "default"), target_size))

            gold_frames = load_action_frames(folder, d, "Gold", gold_size, max_frames=6, fixed_scale=fixed_scale)
            wood_frames = load_action_frames(folder, d, "Wood", wood_size, max_frames=6, fixed_scale=fixed_scale)
            anims["gold"][d] = gold_frames if gold_frames else move_frames
            anims["wood"][d] = wood_frames if wood_frames else move_frames

    if not any(anims["death"].values()):
        generic_death = load_undirected_death_frames(folder, target_size, max_frames=12, fixed_scale=fixed_scale)
        if generic_death:
            for d in DIRECTION_NAMES:
                anims["death"][d] = generic_death

    SPRITE_CACHE[cache_key] = anims
    return anims


def get_structure_sprite(key, width, height, color, filename, fallback_filename=None, is_build=False):
    cache_key = f"struct_{key}_{width}x{height}"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    candidates = [filename, fallback_filename]
    if is_build and filename:
        struct_dir = os.path.dirname(filename)
        candidates.append(os.path.join(struct_dir, "Build.png"))
        candidates.append(os.path.join(STRUCTURES_DIR, "Build.png"))

    for candidate in candidates:
        img = _load_scaled_image(candidate, width, height)
        if img is not None:
            SPRITE_CACHE[cache_key] = img
            return img

    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(surf, color, (0, 0, width, height), border_radius=8)
    if is_build:
        pygame.draw.line(surf, GOLD, (4, 4), (width - 4, height - 4), 3)
        pygame.draw.line(surf, GOLD, (width - 4, 4), (4, height - 4), 3)
    pygame.draw.rect(surf, BLACK, (0, 0, width, height), 3, border_radius=8)
    SPRITE_CACHE[cache_key] = surf
    return surf


def get_chopped_tree_sprite(width=WOOD_NODE_WIDTH, height=WOOD_NODE_HEIGHT):
    """Builds a 31x62 sprite with Grass on the top half (31x31) and TreeDown on the bottom half (31x31)."""
    cache_key = f"chopped_tree_{width}x{height}"
    if cache_key in SPRITE_CACHE:
        return SPRITE_CACHE[cache_key]

    top_h = height // 2
    bottom_h = height - top_h
    surf = pygame.Surface((width, height), pygame.SRCALPHA)

    grass_path = _find_asset_path(
        os.path.join(STRUCTURES_DIR, "Grass.png"),
        os.path.join(EFFECTS_DIR, "Grass.png"),
        "Grass.png",
    )
    treedown_path = _find_asset_path(
        os.path.join(STRUCTURES_DIR, "TreeDown.png"),
        os.path.join(EFFECTS_DIR, "TreeDown.png"),
        "TreeDown.png",
    )

    # Top half -> Grass (31x31)
    grass_img = _load_scaled_image(grass_path, width, top_h)
    if grass_img is not None:
        surf.blit(grass_img, (0, 0))
    else:
        surf.fill((48, 120, 48), (0, 0, width, top_h))

    # Bottom half -> TreeDown (31x31)
    treedown_img = _load_scaled_image(treedown_path, width, bottom_h)
    if treedown_img is not None:
        surf.blit(treedown_img, (0, top_h))
    else:
        pygame.draw.ellipse(surf, (110, 72, 34), (4, top_h + 6, width - 8, max(8, bottom_h - 12)))

    SPRITE_CACHE[cache_key] = surf
    return surf


class HitEffect:
    def __init__(self, x, y, prefix="BloodHit", target_size=18, frame_indices=(1, 2), frame_delay=4, follow_target=None):
        self.x = float(x)
        self.y = float(y)
        self.follow_target = follow_target
        self.frames = get_hit_effect_frames(prefix=prefix, target_size=target_size, frame_indices=frame_indices)
        self.frame_idx = 0
        self.timer = 0
        self.frame_delay = frame_delay
        self.max_fallback_ticks = 8
        self.done = False

    def update(self):
        if self.follow_target is not None:
            self.x = float(self.follow_target.x)
            self.y = float(self.follow_target.y)
        self.timer += 1
        if self.frames:
            if self.timer >= self.frame_delay:
                self.timer = 0
                self.frame_idx += 1
                if self.frame_idx >= len(self.frames):
                    self.done = True
        elif self.timer >= self.max_fallback_ticks:
            self.done = True

    def draw(self, surface, camera):
        sx, sy = camera.apply(self.x, self.y)
        if self.frames:
            img = self.frames[min(self.frame_idx, len(self.frames) - 1)]
            surface.blit(img, (int(sx - img.get_width() / 2), int(sy - img.get_height() / 2)))
        else:
            r = max(3, 7 - self.timer)
            pygame.draw.circle(surface, (190, 25, 25), (int(sx), int(sy)), r)


class Projectile:
    def __init__(self, x, y, target, damage, faction_id, assets, speed=9.5, hit_effect_prefix="BloodHit", spell_type=None):
        self.x = float(x)
        self.y = float(y)
        self.target = target
        self.goal_x = float(target.x)
        self.goal_y = float(target.y)
        self.damage = damage
        self.faction_id = faction_id
        self.assets = assets
        self.speed = speed
        self.hit_effect_prefix = hit_effect_prefix
        self.spell_type = spell_type
        self.dir_key = "right"
        self.angle_deg = 0.0
        self.anim_idx = 0
        self.anim_timer = 0
        self.done = False
        self._update_heading()

    def _update_heading(self):
        if self.target is not None and getattr(self.target, "hp", 0) > 0:
            self.goal_x = float(self.target.x)
            self.goal_y = float(self.target.y)
        dx = self.goal_x - self.x
        dy = self.goal_y - self.y
        if math.hypot(dx, dy) > 0:
            ang_rad = math.atan2(dy, dx)
            self.angle_deg = -math.degrees(ang_rad)
            deg_360 = math.degrees(ang_rad)
            if deg_360 < 0:
                deg_360 += 360
            dir_index = int((deg_360 + 22.5) // 45) % 8
            dir_list = ["right", "downright", "down", "downleft", "left", "upleft", "up", "upright"]
            self.dir_key = dir_list[dir_index]

    def step(self, game_state):
        self._update_heading()
        self.anim_timer += 1
        if self.anim_timer >= 3:
            self.anim_timer = 0
            self.anim_idx += 1

        dx = self.goal_x - self.x
        dy = self.goal_y - self.y
        dist = math.hypot(dx, dy)
        hit_radius = getattr(self.target, "radius", 14) + 6

        if dist <= max(self.speed, hit_radius):
            if self.target is not None and getattr(self.target, "hp", 0) > 0:
                if self.spell_type == "death_coil":
                    if isinstance(self.target, Unit):
                        self.target.apply_death_coil(DEATH_COIL_TOTAL_DAMAGE, DEATH_COIL_DURATION_TICKS)
                    else:
                        game_state.apply_damage(
                            self.target,
                            DEATH_COIL_TOTAL_DAMAGE,
                            hit_effect_prefix="DeathKnightHit",
                            force_effect=True,
                            attacker_faction_id=self.faction_id,
                        )
                    game_state.effects.append(
                        HitEffect(
                            self.target.x,
                            self.target.y,
                            prefix="DeathKnightHit",
                            target_size=28,
                            frame_indices=(1, 2, 3, 4, 5),
                            frame_delay=5,
                            follow_target=self.target,
                        )
                    )
                else:
                    game_state.apply_damage(
                        self.target,
                        self.damage,
                        hit_effect_prefix=self.hit_effect_prefix,
                        force_effect=(self.spell_type is not None),
                        attacker_faction_id=self.faction_id,
                    )
            self.done = True
            return

        self.x += (dx / dist) * self.speed
        self.y += (dy / dist) * self.speed

    def draw(self, surface, camera):
        sx, sy = camera.apply(self.x, self.y)
        dir_sprites = self.assets.get("directional") or {}
        anim_frames = self.assets.get("animated") or []
        fallback = self.assets.get("fallback")

        if dir_sprites:
            img = dir_sprites.get(self.dir_key) or next(iter(dir_sprites.values()))
        elif anim_frames:
            img = anim_frames[self.anim_idx % len(anim_frames)]
        elif fallback is not None:
            img = pygame.transform.rotate(fallback, self.angle_deg)
        else:
            return

        surface.blit(img, (int(sx - img.get_width() / 2), int(sy - img.get_height() / 2)))


class ResourceNode:
    def __init__(self, x, y, r_type, amount=None):
        self.x = float(x)
        self.y = float(y)
        self.r_type = r_type
        self.depleted = False
        if r_type == 'gold':
            self.amount = GOLD_MINE_CAPACITY if amount is None else amount
            self.max_amount = self.amount
            self.width = GOLD_MINE_SIZE
            self.height = GOLD_MINE_SIZE
            self.radius = GOLD_MINE_SIZE // 2
            self.collision_radius = int(GOLD_MINE_SIZE * 0.52)
            self.blocks_movement = True
            self.name = "Gold Mine"
            sprite_file = _find_asset_path(
                os.path.join(STRUCTURES_DIR, "mine.png"),
                os.path.join(EFFECTS_DIR, "mine.png"),
            )
            self.image = get_structure_sprite("gold", self.width, self.height, self.color, sprite_file)
        else:
            self.amount = WOOD_NODE_CAPACITY if amount is None else amount
            self.max_amount = self.amount
            self.width = WOOD_NODE_WIDTH
            self.height = WOOD_NODE_HEIGHT
            self.radius = WOOD_NODE_WIDTH // 2
            self.collision_radius = 15
            self.blocks_movement = True
            self.name = "Tree"
            sprite_file = _find_asset_path(
                os.path.join(STRUCTURES_DIR, "Tree.png"),
                os.path.join(EFFECTS_DIR, "Tree.png"),
                "Tree.png",
            )
            self.image = get_structure_sprite("wood_tree", self.width, self.height, self.color, sprite_file)

    def mark_depleted(self):
        if self.depleted:
            return
        self.depleted = True
        self.amount = 0
        self.blocks_movement = False
        if self.r_type == 'wood':
            self.image = get_chopped_tree_sprite(self.width, self.height)

    @property
    def color(self):
        if self.r_type == 'wood':
            return (34, 150, 45)
        return (240, 195, 25)

    def draw(self, surface, camera, small_font):
        sx, sy = camera.apply(self.x, self.y)
        surface.blit(self.image, (int(sx - self.width / 2), int(sy - self.height / 2)))


class Building:
    MAX_TRAIN_QUEUE = 5

    def __init__(self, x, y, b_type, faction_id=0, under_construction=False):
        self.x = float(x)
        self.y = float(y)
        self.faction_id = faction_id
        self.cooldown = 0
        self.attack_target = None
        self.is_under_construction = False
        self.build_progress = 0
        self.build_total = BUILDING_BUILD_TIMES.get(b_type, 60 * FPS)
        self.train_queue = []
        self.train_progress = 0
        self.train_total = 0
        self.projectile_assets = None
        self.damage_anim_timer = random.randint(0, 7)
        self.damage_anim_frame = random.randint(0, 5)
        self.smoke_frames = []
        self.fire_frames = []
        self.set_building_type(b_type, preserve_hp_ratio=False, under_construction=under_construction)

    def _refresh_sprite(self):
        _, _, _, sprite_spec, _ = BUILDING_STATS[self.b_type]
        race = FACTIONS[self.faction_id].get("race", "humans")
        filename = resolve_race_value(sprite_spec, race, "")
        fallback_filename = sprite_spec.get("humans") if isinstance(sprite_spec, dict) else None
        if self.is_under_construction:
            filename = _to_build_sprite_path(filename)
            fallback_filename = _to_build_sprite_path(fallback_filename)
        mode_tag = "build" if self.is_under_construction else "done"
        cache_key = f"{self.b_type}_{race}_{mode_tag}" if isinstance(sprite_spec, dict) else f"{self.b_type}_{mode_tag}"
        self.image = get_structure_sprite(
            cache_key,
            self.width,
            self.height,
            self.color,
            filename,
            fallback_filename=fallback_filename,
            is_build=self.is_under_construction,
        )

    def set_building_type(self, b_type, preserve_hp_ratio=True, under_construction=False):
        hp_ratio = (self.hp / self.max_hp) if preserve_hp_ratio and getattr(self, "max_hp", 0) > 0 else 1.0
        self.b_type = b_type
        self.max_hp, size, self.color, _, self.name = BUILDING_STATS[b_type]
        self.width = size
        self.height = size
        self.radius = size // 2
        self.collision_radius = int(size * 0.52)

        eff_size = max(24, min(48, int(size * 0.36)))
        self.smoke_frames = get_building_damage_effect_frames("smoke", target_size=eff_size)
        self.fire_frames = get_building_damage_effect_frames("fire", target_size=eff_size)

        if b_type == 'tower':
            self.attack_range = 250
            self.damage = 10
            self.attack_cooldown = 60
            self.projectile_assets = get_projectile_assets("Balista", (220, 180, 90))
        elif b_type == 'tower2':
            self.attack_range = 310
            self.damage = 18
            self.attack_cooldown = 48
            self.projectile_assets = get_tower2_projectile_assets()
        else:
            self.attack_range = 0
            self.damage = 0
            self.attack_cooldown = 0
            self.projectile_assets = None

        self.is_under_construction = under_construction
        self.build_total = BUILDING_BUILD_TIMES.get(b_type, 60 * FPS)
        if under_construction:
            self.build_progress = 0
            self.hp = max(1, int(self.max_hp * 0.1))
        else:
            self.build_progress = self.build_total
            self.hp = max(1, int(self.max_hp * hp_ratio)) if preserve_hp_ratio else self.max_hp

        self._refresh_sprite()

    def advance_construction(self, ticks=1):
        if not self.is_under_construction:
            return True
        prev_progress = self.build_progress
        self.build_progress = min(self.build_total, self.build_progress + ticks)
        delta_hp = int((self.build_progress - prev_progress) / max(1, self.build_total) * (self.max_hp * 0.9))
        self.hp = min(self.max_hp, self.hp + max(1, delta_hp))

        if self.build_progress >= self.build_total:
            self.is_under_construction = False
            self.hp = self.max_hp
            self._refresh_sprite()
            return True
        return False

    @property
    def build_percent(self):
        if not self.is_under_construction or self.build_total <= 0:
            return 100
        return min(100, int((self.build_progress / self.build_total) * 100))

    def enqueue_unit(self, u_type):
        if len(self.train_queue) >= self.MAX_TRAIN_QUEUE:
            return False
        self.train_queue.append(u_type)
        if len(self.train_queue) == 1:
            self.train_progress = 0
            self.train_total = UNIT_TRAIN_TIMES.get(u_type, 4 * FPS)
        return True

    def update_training(self):
        if self.is_under_construction or not self.train_queue:
            return None
        if self.train_total <= 0:
            self.train_total = UNIT_TRAIN_TIMES.get(self.train_queue[0], 4 * FPS)
        self.train_progress += 1
        if self.train_progress >= self.train_total:
            finished_unit = self.train_queue.pop(0)
            self.train_progress = 0
            self.train_total = UNIT_TRAIN_TIMES.get(self.train_queue[0], 4 * FPS) if self.train_queue else 0
            return finished_unit
        return None

    @property
    def train_percent(self):
        if not self.train_queue or self.train_total <= 0:
            return 0
        return min(100, int((self.train_progress / self.train_total) * 100))

    def update_damage_effect(self):
        if self.is_under_construction or self.hp <= 0 or self.max_hp <= 0:
            return
        if self.hp / self.max_hp >= 0.75:
            return
        self.damage_anim_timer += 1
        if self.damage_anim_timer >= 8:
            self.damage_anim_timer = 0
            self.damage_anim_frame += 1

    def _draw_damage_effects(self, surface, sx, sy):
        if self.is_under_construction or self.hp <= 0 or self.max_hp <= 0:
            return
        hp_ratio = self.hp / self.max_hp
        if hp_ratio >= 0.75:
            return

        if hp_ratio < 0.25:
            # Fire1-6 when HP < 25%
            if self.fire_frames:
                idx = self.damage_anim_frame % len(self.fire_frames)
                img = self.fire_frames[idx]
                if self.width >= 110:
                    offsets = [(-self.width * 0.22, -self.height * 0.14), (self.width * 0.20, self.height * 0.08)]
                else:
                    offsets = [(0, -self.height * 0.12)]
                for i, (ox, oy) in enumerate(offsets):
                    frame_img = self.fire_frames[(idx + i * 2) % len(self.fire_frames)]
                    surface.blit(
                        frame_img,
                        (int(sx + ox - frame_img.get_width() / 2), int(sy + oy - frame_img.get_height() / 2)),
                    )
            else:
                pygame.draw.circle(surface, (255, 110, 20), (int(sx), int(sy - self.height * 0.12)), 12)
        else:
            # Smoke1-4 when 25% <= HP < 75%
            if self.smoke_frames:
                idx = self.damage_anim_frame % len(self.smoke_frames)
                img = self.smoke_frames[idx]
                surface.blit(
                    img,
                    (int(sx - img.get_width() / 2), int(sy - self.height * 0.24 - img.get_height() / 2)),
                )
            else:
                pygame.draw.circle(surface, (95, 95, 95), (int(sx), int(sy - self.height * 0.24)), 10)

    def draw(self, surface, camera, small_font):
        sx, sy = camera.apply(self.x, self.y)
        surface.blit(self.image, (int(sx - self.width / 2), int(sy - self.height / 2)))
        self._draw_damage_effects(surface, sx, sy)

        if self.b_type in ('tower', 'tower2') and not self.is_under_construction:
            pygame.draw.circle(surface, (90, 90, 90), (int(sx), int(sy)), self.attack_range, 1)

        if self.is_under_construction:
            bar_w = max(54, int(self.width * 0.8))
            bar_h = 7
            bx = int(sx - bar_w / 2)
            by = int(sy - self.height / 2 - 12)
            pygame.draw.rect(surface, (20, 20, 20), (bx - 1, by - 1, bar_w + 2, bar_h + 2))
            fill_w = int(bar_w * (self.build_progress / max(1, self.build_total)))
            pygame.draw.rect(surface, GOLD, (bx, by, fill_w, bar_h))
        elif self.train_queue:
            bar_w = max(54, int(self.width * 0.8))
            bar_h = 7
            bx = int(sx - bar_w / 2)
            by = int(sy - self.height / 2 - 12)
            pygame.draw.rect(surface, (20, 20, 20), (bx - 1, by - 1, bar_w + 2, bar_h + 2))
            fill_w = int(bar_w * (self.train_progress / max(1, self.train_total)))
            pygame.draw.rect(surface, MANA_BLUE, (bx, by, fill_w, bar_h))


class Unit:
    CORPSE_STAGE_TICKS = 60 * FPS  # 1 minute per corpse/decay stage

    def __init__(self, x, y, u_type, faction_id=0):
        self.x = float(x)
        self.y = float(y)
        self.u_type = u_type
        self.faction_id = faction_id
        stats = UNIT_STATS[u_type]
        self.max_hp, self.speed, self.base_damage, self.attack_range, self.base_max_cd, self.radius, self.color = stats[:7]
        self.damage = self.base_damage
        self.max_cd = self.base_max_cd
        self.hp = self.max_hp
        self.cooldown = 0

        race = FACTIONS[faction_id].get("race", "humans")
        folder_spec = stats[7]
        folder_override = resolve_race_value(folder_spec, race, None) if isinstance(folder_spec, dict) else None
        folder_name = folder_override or folder_spec
        self.folder_name = folder_name
        if u_type == 'worker':
            self.name = "Peon (Worker)" if race == "orcs" else "Peasant (Worker)"
        else:
            self.name = folder_override or u_type.capitalize()

        self.has_mana = folder_name in ("Mage", "DeathKnight")
        self.max_mana = 100 if self.has_mana else 0
        self.mana = float(self.max_mana)
        self.mana_regen_per_tick = 4.0 / FPS if self.has_mana else 0.0
        self.spell_timer = SPELL_COOLDOWN_TICKS // 2 if self.has_mana else 0
        self.spell_name = (
            "Polymorph" if folder_name == "Mage"
            else ("Death Coil" if folder_name == "DeathKnight" else None)
        )

        self.polymorph_timer = 0
        self.sheep_wander_timer = 0
        self.sheep_dir_angle = random.uniform(0, math.tau)
        self.sheep_animations = get_sheep_animations()

        self.dot_remaining_ticks = 0
        self.dot_damage_per_tick = 0.0
        self.dot_accum = 0.0

        self.tx = float(x)
        self.ty = float(y)
        self.path = []
        self.path_goal = None
        self.target_entity = None
        self.target_building = None
        self.attack_target = None
        self.state = 'idle'
        self.is_moving = False

        self.guard_points = None
        self.guard_index = 1

        self.attack_anim_timer = 0
        self.attack_anim_frame = 0
        self.attack_anim_frame_timer = 0
        self.dying = False
        self.death_dir = "downleft"
        self.death_frame = 0
        self.death_timer = 0
        self.death_done = False

        self.stuck_timer = 0
        self.anchor_x = float(x)
        self.anchor_y = float(y)
        self.ignore_buildings = False
        self.ignore_units = False

        self.carry_type = None
        self.carry_amount = 0
        self.max_carry = WORKER_MAX_CARRY
        self.gather_timer = 0
        self.last_node = None

        self.current_dir = "down"
        self.anim_frame = 0
        self.anim_timer = 0
        self.frames_per_animation = 5
        self.animations = get_unit_animations(u_type, self.radius, self.color, folder_override=folder_override)
        self.projectile_assets = (
            get_projectile_assets(folder_name, self.color)
            if u_type in ('range', 'balista', 'wizard')
            else None
        )
        self.spell_projectile_assets = (
            get_projectile_assets("DeathKnight", (95, 220, 120), prefixes=("Bolt", "Magic", "Orb"))
            if folder_name == "DeathKnight"
            else None
        )
        if u_type == 'wizard':
            self.hit_effect_prefix = f"{folder_name}Hit"
        else:
            self.hit_effect_prefix = "BloodHit"

    @property
    def is_polymorphed(self):
        return self.polymorph_timer > 0

    def apply_polymorph(self, duration_ticks=POLYMORPH_DURATION_TICKS):
        self.polymorph_timer = duration_ticks
        self.sheep_wander_timer = 0
        self.sheep_dir_angle = random.uniform(0, math.tau)
        self.attack_target = None
        self.target_entity = None
        self.target_building = None
        self.attack_anim_timer = 0
        self.path.clear()
        self.path_goal = None

    def apply_death_coil(self, total_damage=DEATH_COIL_TOTAL_DAMAGE, duration_ticks=DEATH_COIL_DURATION_TICKS):
        self.dot_remaining_ticks = duration_ticks
        self.dot_damage_per_tick = float(total_damage) / max(1, duration_ticks)

    def apply_faction_upgrades(self, melee_lvl, range_lvl):
        if self.u_type in ('melee', 'knight'):
            dmg_mult = 1.0
            if melee_lvl >= 1:
                dmg_mult *= 1.20
            if melee_lvl >= 2:
                dmg_mult *= 1.30
            self.damage = max(1, int(round(self.base_damage * dmg_mult)))
        elif self.u_type == 'range':
            dmg_mult = 1.0
            spd_mult = 1.0
            if range_lvl >= 1:
                dmg_mult *= 1.20
                spd_mult *= 1.15
            if range_lvl >= 2:
                dmg_mult *= 1.30
                spd_mult *= 1.20
            self.damage = max(1, int(round(self.base_damage * dmg_mult)))
            self.max_cd = max(10, int(round(self.base_max_cd / spd_mult)))

    def face_towards(self, tx, ty):
        dx = tx - self.x
        dy = ty - self.y
        if math.hypot(dx, dy) > 0:
            angle = math.degrees(math.atan2(dy, dx))
            if angle < 0:
                angle += 360
            dir_index = int((angle + 22.5) // 45) % 8
            dir_list = ["right", "downright", "down", "downleft", "left", "upleft", "up", "upright"]
            self.current_dir = dir_list[dir_index]

    def stop_orders(self):
        self.state = 'idle'
        self.attack_target = None
        self.target_entity = None
        self.target_building = None
        self.last_node = None
        self.guard_points = None
        self.guard_index = 1
        self.is_moving = False
        self.attack_anim_timer = 0
        self.gather_timer = 0
        self.reset_stuck_tracker()

    def set_guard_patrol(self, ax, ay, bx, by):
        self.guard_points = ((float(ax), float(ay)), (float(bx), float(by)))
        self.guard_index = 1
        self.attack_target = None
        self.target_entity = None
        self.target_building = None
        self.tx = float(bx)
        self.ty = float(by)
        self.state = 'move'

    def _resolve_death_direction(self):
        death_map = self.sheep_animations["death"] if self.is_polymorphed else self.animations["death"]
        if death_map.get(self.current_dir):
            return self.current_dir

        if self.current_dir in DEATH_CARDINAL_CHOICES:
            first, second = DEATH_CARDINAL_CHOICES[self.current_dir]
            chosen = random.choice((first, second))
            if death_map.get(chosen):
                return chosen
            other = second if chosen == first else first
            if death_map.get(other):
                return other

        available = [d for d in DIAGONAL_DIRS if death_map.get(d)]
        if available:
            return random.choice(available)
        return self.current_dir

    def start_death(self):
        if self.dying:
            return
        self.dying = True
        self.died_as_sheep = self.is_polymorphed
        self.death_dir = self._resolve_death_direction()
        self.death_frame = 0
        self.death_timer = 0
        self.state = 'dead'
        self.is_moving = False
        self.attack_target = None
        self.target_entity = None
        self.target_building = None
        self.last_node = None
        self.guard_points = None
        self.path.clear()
        anim_src = self.sheep_animations if self.died_as_sheep else self.animations
        if not anim_src["death"].get(self.death_dir):
            self.death_done = True

    def update_death(self):
        if not self.dying or self.death_done:
            return
        if getattr(self, "died_as_sheep", False):
            self.death_timer += 1
            if self.death_timer >= self.CORPSE_STAGE_TICKS:
                self.death_done = True
            return

        frames = self.animations["death"].get(self.death_dir)
        if not frames:
            self.death_done = True
            return

        self.death_timer += 1
        last_idx = len(frames) - 1

        if self.folder_name in ("Balista", "Catapult", "DeathKnight"):
            frame_delay = 5 if self.folder_name in ("Balista", "Catapult") else 11
            if self.death_timer >= frame_delay:
                self.death_timer = 0
                self.death_frame += 1
                if self.death_frame >= len(frames):
                    self.death_done = True
            return

        if self.folder_name == "Mage":
            if self.death_frame < last_idx:
                if self.death_timer >= 9:
                    self.death_timer = 0
                    self.death_frame += 1
            elif self.death_timer >= self.CORPSE_STAGE_TICKS:
                self.death_done = True
            return

        corpse_start_idx = min(2, last_idx)
        if self.death_frame < corpse_start_idx:
            if self.death_timer >= 11:
                self.death_timer = 0
                self.death_frame += 1
        else:
            if self.death_timer >= self.CORPSE_STAGE_TICKS:
                self.death_timer = 0
                self.death_frame += 1
                if self.death_frame >= len(frames):
                    self.death_done = True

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
        if self.anim_timer >= 11:
            if self.is_polymorphed:
                frame_count = max(1, len(self.sheep_animations["move"][self.current_dir]))
            elif self.u_type == 'worker' and self.carry_amount > 0 and self.carry_type in ("gold", "wood"):
                frame_count = max(1, len(self.animations[self.carry_type][self.current_dir]))
            else:
                frame_count = max(1, len(self.animations["move"][self.current_dir]))
            self.anim_frame = (self.anim_frame + 1) % frame_count
            self.anim_timer = 0

    def draw(self, surface, camera):
        sx, sy = camera.apply(self.x, self.y)

        if self.dying:
            anim_src = self.sheep_animations if getattr(self, "died_as_sheep", False) else self.animations
            death_frames = anim_src["death"].get(self.death_dir)
            if death_frames:
                img = death_frames[min(self.death_frame, len(death_frames) - 1)]
                surface.blit(img, (int(sx - img.get_width() / 2), int(sy - img.get_height() / 2)))
            return

        if self.is_polymorphed:
            frames = self.sheep_animations["move"][self.current_dir]
            idx = self.anim_frame % len(frames)
        elif self.attack_anim_timer > 0:
            frames = self.animations["attack"][self.current_dir]
            idx = min(len(frames) - 1, self.attack_anim_frame)
        elif self.u_type == 'worker' and self.carry_amount > 0 and self.carry_type in ("gold", "wood"):
            frames = self.animations[self.carry_type][self.current_dir]
            idx = self.anim_frame % len(frames)
        else:
            frames = self.animations["move"][self.current_dir]
            idx = self.anim_frame % len(frames)

        current_image = frames[idx]
        img_w = current_image.get_width()
        img_h = current_image.get_height()

        if self.ignore_buildings or self.ignore_units:
            pygame.draw.circle(surface, PHASE_CYAN, (int(sx), int(sy)), self.radius + 2, 2)

        surface.blit(current_image, (int(sx - img_w / 2), int(sy - img_h / 2)))

        if 0 < self.hp < self.max_hp:
            bar_w = max(20, self.radius * 2)
            bar_h = 4
            bx = int(sx - bar_w / 2)
            by = int(sy - img_h / 2 - 8)
            pygame.draw.rect(surface, (45, 10, 10), (bx, by, bar_w, bar_h))
            fill_w = int(bar_w * max(0.0, self.hp / self.max_hp))
            pygame.draw.rect(surface, (220, 45, 45), (bx, by, fill_w, bar_h))

        if self.has_mana and self.max_mana > 0 and not self.is_polymorphed:
            bar_w = max(20, self.radius * 2)
            bar_h = 3
            bx = int(sx - bar_w / 2)
            by = int(sy - img_h / 2 - 3)
            pygame.draw.rect(surface, (15, 25, 55), (bx, by, bar_w, bar_h))
            fill_w = int(bar_w * max(0.0, min(1.0, self.mana / self.max_mana)))
            pygame.draw.rect(surface, MANA_BLUE, (bx, by, fill_w, bar_h))


class GameState:
    BUILDING_CLEARANCE_RADIUS = 22

    def __init__(self, terrain: TerrainGrid, initial_faction=1):
        self.terrain = terrain
        self.pathfinder = Pathfinder(terrain, nav_cell_size=20)
        self.active_faction = 0
        self.factions = [
            {
                "name": faction["name"],
                "color": faction["color"],
                "resources": dict(STARTING_RESOURCES),
                "citadel": None,
                "upgrades": {"melee": 0, "range": 0},
                "active_research": None,
                "eliminated": False,
            }
            for faction in FACTIONS
        ]
        self.buildings = []
        self.units = []
        self.dying_units = []
        self.projectiles = []
        self.effects = []
        self.nodes = []

        for faction_id, faction in enumerate(FACTIONS):
            start_x, start_y = faction["start"]
            cx, cy = int(start_x * SCALE_X), int(start_y * SCALE_Y)
            citadel = Building(cx, cy, 'citadel', faction_id, under_construction=False)
            self.factions[faction_id]["citadel"] = citadel
            self.buildings.append(citadel)

        self.select_faction(initial_faction)

        for r_type, rx, ry in RESOURCE_LAYOUT:
            wx, wy = int(rx * SCALE_X), int(ry * SCALE_Y)
            node = ResourceNode(wx, wy, r_type)
            wx, wy = self._find_valid_spawn(wx, wy, node.collision_radius)
            if not self.terrain.is_circle_walkable(wx, wy, node.collision_radius):
                raise RuntimeError(f"Unable to place {r_type} resource near ({rx}, {ry})")
            node.x, node.y = wx, wy
            self.nodes.append(node)

        self._rebuild_nav_grid()

        for faction_id in range(len(self.factions)):
            citadel = self.factions[faction_id]["citadel"]
            for i in range(BASE_WORKER_CAPACITY):
                ux, uy = self._find_valid_spawn(
                    citadel.x + 165 + i * 42,
                    citadel.y + 165,
                    UNIT_STATS['worker'][5],
                )
                self.units.append(Unit(ux, uy, 'worker', faction_id))

    def _blocking_structures(self):
        blocking_nodes = [
            n for n in self.nodes
            if getattr(n, "blocks_movement", False) and not getattr(n, "depleted", False) and n.amount > 0
        ]
        return self.buildings + blocking_nodes

    def _rebuild_nav_grid(self):
        self.pathfinder.rebuild_dynamic_grid(self._blocking_structures())

    def _is_tree_claimed_by_other(self, node, worker):
        """Returns True if another active worker is already assigned to chop or return from this tree."""
        if node is None or node.r_type != 'wood':
            return False
        for other in self.units:
            if (
                other is worker
                or other.dying
                or other.hp <= 0
                or other.u_type != 'worker'
                or other.is_polymorphed
            ):
                continue
            if other.state == 'gather' and other.target_entity is node:
                return True
            if other.state == 'return' and other.last_node is node:
                return True
        return False

    def _get_tree_stand_point(self, node, worker):
        """Returns a valid, walkable stand position on the outer perimeter of the tree."""
        if node is None:
            return None
        w_radius = worker.radius if worker is not None else UNIT_STATS['worker'][5]
        stand_dist = node.collision_radius + w_radius + 8

        base_ang = math.atan2(worker.y - node.y, worker.x - node.x) if worker is not None else 0.0
        for step in range(12):
            ang = base_ang + step * (math.tau / 12)
            sx = node.x + math.cos(ang) * stand_dist
            sy = node.y + math.sin(ang) * stand_dist
            if self._is_unit_pos_valid(sx, sy, w_radius):
                return (sx, sy)
        return None

    def _is_tree_accessible(self, node, worker=None):
        """Returns True if the tree is on the accessible outer edge (not surrounded by other trees)."""
        if node is None or getattr(node, "depleted", False) or node.amount <= 0:
            return False
        if node.r_type != 'wood':
            return True
        return self._get_tree_stand_point(node, worker) is not None

    def _find_nearest_available_node(self, x, y, r_type, worker=None, max_search_dist=420):
        candidates = [
            n for n in self.nodes
            if n.r_type == r_type
            and not getattr(n, "depleted", False)
            and n.amount > 0
            and not (r_type == 'wood' and self._is_tree_claimed_by_other(n, worker))
            and not (r_type == 'wood' and not self._is_tree_accessible(n, worker))
        ]
        if not candidates:
            return None
        nearest = min(candidates, key=lambda n: math.hypot(n.x - x, n.y - y))
        if math.hypot(nearest.x - x, nearest.y - y) <= max_search_dist:
            return nearest
        return None

    def assign_workers_to_resource(self, workers, target_node):
        """Assigns workers to gather resources, giving each worker its own accessible outer tree."""
        if target_node is None or getattr(target_node, "depleted", False) or target_node.amount <= 0:
            return

        valid_workers = [
            u for u in workers
            if u.faction_id == self.active_faction and u.u_type == 'worker' and not u.dying and u.hp > 0 and not u.is_polymorphed
        ]
        if not valid_workers:
            return

        if target_node.r_type != 'wood':
            for u in valid_workers:
                u.attack_target = None
                u.guard_points = None
                u.target_building = None
                u.target_entity = target_node
                u.last_node = target_node
                u.state = 'gather'
                u.gather_timer = 0
                u.reset_stuck_tracker()
            return

        ordered_workers = sorted(valid_workers, key=lambda u: math.hypot(u.x - target_node.x, u.y - target_node.y))
        for idx, u in enumerate(ordered_workers):
            chosen_tree = None
            if (
                idx == 0
                and not self._is_tree_claimed_by_other(target_node, u)
                and self._is_tree_accessible(target_node, u)
            ):
                chosen_tree = target_node
            else:
                chosen_tree = self._find_nearest_available_node(
                    target_node.x, target_node.y, 'wood', worker=u, max_search_dist=520
                )
                if chosen_tree is None:
                    chosen_tree = self._find_nearest_available_node(
                        u.x, u.y, 'wood', worker=u, max_search_dist=650
                    )

            u.attack_target = None
            u.guard_points = None
            u.target_building = None
            u.gather_timer = 0
            u.reset_stuck_tracker()
            if chosen_tree is not None:
                u.target_entity = chosen_tree
                u.last_node = chosen_tree
                u.state = 'gather'
            else:
                u.target_entity = None
                u.last_node = None
                u.state = 'idle'

    @property
    def resources(self):
        return self.factions[self.active_faction]["resources"]

    def select_faction(self, faction_id):
        if not 0 <= faction_id < len(self.factions):
            raise ValueError(f"Unknown faction: {faction_id}")
        self.active_faction = faction_id
        self.citadel = self.factions[faction_id]["citadel"]

    def has_townhall2(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        return any(
            b.faction_id == faction_id
            and b.b_type == 'citadel2'
            and not b.is_under_construction
            and b.hp > 0
            for b in self.buildings
        )

    def is_building_unlocked(self, b_type, faction_id=None):
        if b_type in TIER2_BUILDINGS:
            return self.has_townhall2(faction_id)
        return True

    def get_faction_upgrades(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        return self.factions[faction_id]["upgrades"]

    def get_active_research(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        return self.factions[faction_id]["active_research"]

    def start_blacksmith_research(self, branch, level, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        faction = self.factions[faction_id]
        if faction["active_research"] is not None:
            return False
        current_lvl = faction["upgrades"].get(branch, 0)
        if level != current_lvl + 1 or level not in (1, 2):
            return False
        if level == 2 and not self.has_townhall2(faction_id):
            return False

        key = f"{branch}_{level}"
        cost = RESEARCH_COSTS.get(key)
        if not cost or not all(faction["resources"][k] >= v for k, v in cost.items()):
            return False

        for k, v in cost.items():
            faction["resources"][k] -= v

        faction["active_research"] = {
            "key": key,
            "branch": branch,
            "level": level,
            "progress": 0,
            "total": RESEARCH_TIMES[key],
        }
        return True

    def _update_research(self):
        for faction_id, faction in enumerate(self.factions):
            res = faction["active_research"]
            if res is None:
                continue
            has_bs = any(
                b.faction_id == faction_id
                and b.b_type == 'blacksmith'
                and not b.is_under_construction
                and b.hp > 0
                for b in self.buildings
            )
            if not has_bs:
                continue
            res["progress"] += 1
            if res["progress"] >= res["total"]:
                branch = res["branch"]
                level = res["level"]
                faction["upgrades"][branch] = level
                faction["active_research"] = None
                m_lvl = faction["upgrades"]["melee"]
                r_lvl = faction["upgrades"]["range"]
                for u in self.units:
                    if u.faction_id == faction_id:
                        u.apply_faction_upgrades(m_lvl, r_lvl)

    def _find_worker_for_building(self, faction_id, x, y):
        workers = [
            u for u in self.units
            if u.faction_id == faction_id and u.u_type == 'worker' and not u.dying and u.hp > 0 and not u.is_polymorphed
        ]
        if not workers:
            return None
        idle_workers = [w for w in workers if w.state == 'idle']
        pool = idle_workers if idle_workers else workers
        return min(pool, key=lambda w: math.hypot(w.x - x, w.y - y))

    def _dispatch_nearest_worker_to_build(self, building):
        worker = self._find_worker_for_building(building.faction_id, building.x, building.y)
        if worker is not None:
            self.assign_unit_build(worker, building)
        return worker

    def assign_unit_build(self, unit, building):
        if unit.is_polymorphed:
            return
        unit.attack_target = None
        unit.target_entity = None
        unit.last_node = None
        unit.guard_points = None
        unit.target_building = building
        unit.state = 'build'
        unit.reset_stuck_tracker()

    def upgrade_townhall(self, building):
        if (
            building is None
            or building.faction_id != self.active_faction
            or building.b_type != 'citadel'
            or building.is_under_construction
            or building.train_queue
            or not self.can_afford(TOWNHALL_UPGRADE_COST)
        ):
            return False

        self.pay(TOWNHALL_UPGRADE_COST)
        building.set_building_type('citadel2', preserve_hp_ratio=True, under_construction=True)
        self._rebuild_nav_grid()
        self._dispatch_nearest_worker_to_build(building)
        return True

    def upgrade_tower(self, building):
        if (
            building is None
            or building.faction_id != self.active_faction
            or building.b_type != 'tower'
            or building.is_under_construction
            or not self.has_townhall2(self.active_faction)
            or not self.can_afford(TOWER_UPGRADE_COST)
        ):
            return False

        self.pay(TOWER_UPGRADE_COST)
        building.set_building_type('tower2', preserve_hp_ratio=True, under_construction=True)
        self._rebuild_nav_grid()
        self._dispatch_nearest_worker_to_build(building)
        return True

    def _find_valid_spawn(self, x, y, radius):
        if self._is_unit_pos_valid(x, y, radius):
            return x, y
        for dist in range(15, 360, 15):
            for angle_deg in range(0, 360, 30):
                rad = math.radians(angle_deg)
                nx = x + math.cos(rad) * dist
                ny = y + math.sin(rad) * dist
                if self._is_unit_pos_valid(nx, ny, radius):
                    return nx, ny
        return x, y

    def _overlaps_any_building(self, x, y, radius):
        return any(
            math.hypot(x - s.x, y - s.y) < s.collision_radius + radius
            for s in self._blocking_structures()
        )

    def _overlaps_any_unit(self, unit):
        return any(
            other is not unit
            and not other.dying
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

    def get_population_capacity(self, faction_id=None):
        faction_id = self.active_faction if faction_id is None else faction_id
        houses = sum(
            1 for b in self.buildings
            if b.faction_id == faction_id and b.b_type == 'house' and not b.is_under_construction
        )
        return BASE_POPULATION_CAPACITY + houses * HOUSE_POPULATION_CAPACITY

    def get_population_used(self, faction_id=None, include_queued=True):
        faction_id = self.active_faction if faction_id is None else faction_id
        used = sum(
            UNIT_SUPPLY_COST.get(u.u_type, 2)
            for u in self.units
            if u.faction_id == faction_id and not u.dying and u.hp > 0
        )
        if include_queued:
            for b in self.buildings:
                if b.faction_id == faction_id and b.hp > 0:
                    used += sum(UNIT_SUPPLY_COST.get(u_type, 2) for u_type in b.train_queue)
        return used

    def can_place_building(self, b_type, x, y):
        if not self.is_building_unlocked(b_type):
            return False

        size = BUILDING_STATS[b_type][1]
        new_radius = int(size * 0.52)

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
            if math.hypot(b.x - x, b.y - y) < b.collision_radius + new_radius + self.BUILDING_CLEARANCE_RADIUS:
                return False

        for n in self.nodes:
            if getattr(n, "depleted", False):
                continue
            n_rad = n.collision_radius if getattr(n, "blocks_movement", False) else n.radius
            clearance = self.BUILDING_CLEARANCE_RADIUS if getattr(n, "blocks_movement", False) else 10
            if math.hypot(n.x - x, n.y - y) < n_rad + new_radius + clearance:
                return False

        for u in self.units:
            if not u.dying and math.hypot(u.x - x, u.y - y) < new_radius + u.radius + 4:
                return False

        return True

    def build_structure(self, b_type, x, y):
        if b_type not in BUILDING_STATS or b_type not in BUILDING_COSTS:
            return False
        if not self.is_building_unlocked(b_type):
            return False
        if not self.can_afford(BUILDING_COSTS[b_type]):
            return False
        if not self.can_place_building(b_type, x, y):
            return False

        self.pay(BUILDING_COSTS[b_type])
        new_building = Building(x, y, b_type, self.active_faction, under_construction=True)
        self.buildings.append(new_building)
        self._rebuild_nav_grid()
        for u in self.units:
            u.path.clear()
            u.path_goal = None
        self._dispatch_nearest_worker_to_build(new_building)
        return True

    def _find_building_spawn_pos(self, building, u_radius):
        for ring in range(0, 5):
            dist = building.collision_radius + u_radius + 14 + ring * 22
            for angle_deg in range(0, 360, 20):
                rad = math.radians(angle_deg)
                ux = building.x + math.cos(rad) * dist
                uy = building.y + math.sin(rad) * dist
                if self._is_unit_pos_valid(ux, uy, u_radius):
                    return (ux, uy)
        return self._find_valid_spawn(building.x, building.y + building.collision_radius + u_radius + 14, u_radius)

    def train_unit(self, u_type, building):
        if (
            building is None
            or building.is_under_construction
            or u_type not in UNIT_COSTS
            or building.faction_id != self.active_faction
            or len(building.train_queue) >= building.MAX_TRAIN_QUEUE
            or not self.can_afford(UNIT_COSTS[u_type])
        ):
            return False

        allowed_buildings = {
            'worker':  ('citadel', 'citadel2'),
            'melee':   ('barracks',),
            'range':   ('barracks',),
            'knight':  ('stables',),
            'balista': ('mechanics',),
            'wizard':  ('wizard_tower',),
        }
        if building.b_type not in allowed_buildings.get(u_type, ()):
            return False

        supply_needed = UNIT_SUPPLY_COST.get(u_type, 2)
        if self.get_population_used(include_queued=True) + supply_needed > self.get_population_capacity():
            return False

        self.pay(UNIT_COSTS[u_type])
        building.enqueue_unit(u_type)
        return True

    def assign_unit_move(self, unit, dest_x, dest_y, keep_guard=False):
        if unit.is_polymorphed:
            return
        if not keep_guard:
            unit.guard_points = None
        unit.target_building = None
        unit.target_entity = None
        unit.last_node = None
        dest_x, dest_y = self._find_valid_spawn(dest_x, dest_y, unit.radius)
        unit.reset_stuck_tracker()
        unit.tx = dest_x
        unit.ty = dest_y
        unit.state = 'move'
        unit.path = self.pathfinder.find_path(unit.x, unit.y, dest_x, dest_y)
        unit.path_goal = (dest_x, dest_y)

    def assign_unit_guard(self, unit, dest_x, dest_y):
        if unit.is_polymorphed:
            return
        start_x, start_y = self._find_valid_spawn(unit.x, unit.y, unit.radius)
        goal_x, goal_y = self._find_valid_spawn(dest_x, dest_y, unit.radius)
        unit.set_guard_patrol(start_x, start_y, goal_x, goal_y)
        self.assign_unit_move(unit, goal_x, goal_y, keep_guard=True)

    def _follow_path_to(self, unit, goal_x, goal_y):
        if not unit.path or unit.path_goal is None or math.hypot(unit.path_goal[0] - goal_x, unit.path_goal[1] - goal_y) > 25:
            unit.path = self.pathfinder.find_path(unit.x, unit.y, goal_x, goal_y)
            unit.path_goal = (goal_x, goal_y)

        while len(unit.path) > 1 and math.hypot(unit.path[0][0] - unit.x, unit.path[0][1] - unit.y) <= unit.speed + 8:
            unit.path.pop(0)

        wx, wy = unit.path[0] if unit.path else (goal_x, goal_y)
        self._steer_step(unit, wx, wy)

    def _distance_to_target(self, attacker, target):
        if isinstance(target, Building):
            closest_x = max(target.x - target.width / 2, min(attacker.x, target.x + target.width / 2))
            closest_y = max(target.y - target.height / 2, min(attacker.y, target.y + target.height / 2))
            return math.hypot(attacker.x - closest_x, attacker.y - closest_y)
        return math.hypot(target.x - attacker.x, target.y - attacker.y)

    def _is_target_in_attack_range(self, attacker, target):
        distance = self._distance_to_target(attacker, target)
        if isinstance(target, Building):
            return distance <= attacker.attack_range + attacker.radius
        return distance <= attacker.attack_range + (attacker.radius + target.radius) / 2

    def _find_aggro_target(self, attacker, aggro_range, include_buildings=True):
        targets = [u for u in self.units if not u.dying] + (self.buildings if include_buildings else [])
        in_aggro = [
            t for t in targets
            if t.hp > 0
            and t.faction_id != attacker.faction_id
            and self._distance_to_target(attacker, t) <= aggro_range + (attacker.radius + getattr(t, "radius", 0)) / 2
        ]
        return min(
            in_aggro,
            key=lambda t: self._distance_to_target(attacker, t),
            default=None,
        )

    def _attack_target_in_range(self, attacker, include_buildings=True):
        targets = [u for u in self.units if not u.dying] + (self.buildings if include_buildings else [])
        target = attacker.attack_target

        if target is not None:
            if target in targets and target.hp > 0 and target.faction_id != attacker.faction_id:
                if self._is_target_in_attack_range(attacker, target):
                    return target
            return None

        in_range = [
            t for t in targets
            if t.hp > 0
            and t.faction_id != attacker.faction_id
            and self._is_target_in_attack_range(attacker, t)
        ]
        return min(
            in_range,
            key=lambda t: self._distance_to_target(attacker, t),
            default=None,
        )

    def _eliminate_faction(self, faction_id, winner_faction_id):
        faction = self.factions[faction_id]
        if faction["eliminated"]:
            return

        faction["eliminated"] = True
        faction["active_research"] = None

        if (
            winner_faction_id is not None
            and 0 <= winner_faction_id < len(self.factions)
            and winner_faction_id != faction_id
        ):
            winner = self.factions[winner_faction_id]
            for resource, amount in faction["resources"].items():
                winner["resources"][resource] = winner["resources"].get(resource, 0) + amount
                faction["resources"][resource] = 0

        self.buildings[:] = [b for b in self.buildings if b.faction_id != faction_id]
        self.units[:] = [u for u in self.units if u.faction_id != faction_id]
        self.dying_units[:] = [u for u in self.dying_units if u.faction_id != faction_id]
        self.projectiles[:] = [p for p in self.projectiles if p.faction_id != faction_id]
        self._rebuild_nav_grid()

    def apply_damage(
        self,
        target,
        damage,
        hit_effect_prefix="BloodHit",
        force_effect=False,
        show_effect=True,
        attacker_faction_id=None,
    ):
        if target is None or target.hp <= 0:
            return
        if isinstance(target, Building) and target.is_under_construction:
            damage = int(damage * 2)
        target.hp = max(0, target.hp - damage)
        if (
            isinstance(target, Building)
            and target.hp <= 0
            and target.b_type in ("citadel", "citadel2")
        ):
            self._eliminate_faction(target.faction_id, attacker_faction_id)
        if isinstance(target, Unit):
            if show_effect and (target.u_type != 'balista' or force_effect):
                if hit_effect_prefix == "BloodHit":
                    if target.folder_name in HEAVY_BLOOD_UNITS and not target.is_polymorphed:
                        frame_indices = (3, 4)
                        splash_size = 26
                    else:
                        frame_indices = (1, 2)
                        splash_size = 20
                else:
                    frame_indices = (1, 2, 3, 4, 5)
                    splash_size = 24
                self.effects.append(
                    HitEffect(
                        target.x,
                        target.y,
                        prefix=hit_effect_prefix,
                        target_size=splash_size,
                        frame_indices=frame_indices,
                    )
                )
            if target.hp <= 0 and not target.dying:
                target.start_death()
                self.dying_units.append(target)

    def _try_auto_cast_spell(self, caster):
        if caster.is_polymorphed or not caster.has_mana or caster.mana < SPELL_MANA_COST:
            return False

        spell_range = DEATH_COIL_RANGE if caster.folder_name == "DeathKnight" else POLYMORPH_RANGE
        enemy_units = [
            u for u in self.units
            if not u.dying
            and u.hp > 0
            and u.faction_id != caster.faction_id
            and not (caster.folder_name == "Mage" and u.is_polymorphed)
            and self._distance_to_target(caster, u) <= spell_range + (caster.radius + u.radius) / 2
        ]
        if not enemy_units:
            return False

        target = min(enemy_units, key=lambda u: self._distance_to_target(caster, u))
        caster.mana = max(0.0, caster.mana - SPELL_MANA_COST)
        caster.spell_timer = 0
        caster.face_towards(target.x, target.y)

        atk_frames = caster.animations["attack"][caster.current_dir]
        caster.attack_anim_frame = 0
        caster.attack_anim_frame_timer = 0
        caster.attack_anim_timer = max(14, len(atk_frames) * 9)

        if caster.folder_name == "DeathKnight":
            assets = caster.spell_projectile_assets or get_projectile_assets("DeathKnight", (95, 220, 120))
            self.projectiles.append(
                Projectile(
                    caster.x,
                    caster.y,
                    target,
                    DEATH_COIL_TOTAL_DAMAGE,
                    caster.faction_id,
                    assets,
                    speed=10.5,
                    hit_effect_prefix="DeathKnightHit",
                    spell_type="death_coil",
                )
            )
            return True

        if caster.folder_name == "Mage":
            target.apply_polymorph(POLYMORPH_DURATION_TICKS)
            self.effects.append(
                HitEffect(
                    target.x,
                    target.y,
                    prefix="MageHit",
                    target_size=26,
                    frame_indices=(1, 2, 3, 4, 5),
                    follow_target=target,
                )
            )
            return True

        return False

    def _perform_unit_attack(self, attacker, target):
        attacker.face_towards(target.x, target.y)
        atk_frames = attacker.animations["attack"][attacker.current_dir]
        ticks_per_atk_frame = 9
        attacker.attack_anim_frame = 0
        attacker.attack_anim_frame_timer = 0
        attacker.attack_anim_timer = max(14, len(atk_frames) * ticks_per_atk_frame)
        attacker.cooldown = max(attacker.max_cd, attacker.attack_anim_timer + 4)
        if attacker.u_type in ('range', 'balista', 'wizard') and attacker.projectile_assets is not None:
            self.projectiles.append(
                Projectile(
                    attacker.x,
                    attacker.y,
                    target,
                    attacker.damage,
                    attacker.faction_id,
                    attacker.projectile_assets,
                    hit_effect_prefix=attacker.hit_effect_prefix,
                )
            )
        else:
            self.apply_damage(
                target,
                attacker.damage,
                hit_effect_prefix=attacker.hit_effect_prefix,
                attacker_faction_id=attacker.faction_id,
            )

    def _update_tower_attacks(self):
        for tower in self.buildings:
            if tower.b_type not in ('tower', 'tower2') or tower.is_under_construction:
                continue

            if tower.cooldown > 0:
                tower.cooldown -= 1

            target = self._attack_target_in_range(tower, include_buildings=False)
            if target and tower.cooldown == 0:
                if tower.projectile_assets is not None:
                    self.projectiles.append(
                        Projectile(
                            tower.x,
                            tower.y,
                            target,
                            tower.damage,
                            tower.faction_id,
                            tower.projectile_assets,
                            speed=11.0 if tower.b_type == 'tower2' else 9.5,
                            hit_effect_prefix="BloodHit",
                        )
                    )
                else:
                    self.apply_damage(
                        target, tower.damage, attacker_faction_id=tower.faction_id
                    )
                tower.cooldown = tower.attack_cooldown

    def _step_sheep_wander(self, unit):
        unit.sheep_wander_timer -= 1
        if unit.sheep_wander_timer <= 0:
            unit.sheep_wander_timer = random.randint(25, 65)
            unit.sheep_dir_angle = random.uniform(0, math.tau)

        sheep_speed = 1.4
        dx = math.cos(unit.sheep_dir_angle) * sheep_speed
        dy = math.sin(unit.sheep_dir_angle) * sheep_speed
        nx = unit.x + dx
        ny = unit.y + dy
        if self._is_unit_pos_valid(nx, ny, unit.radius, ignore_buildings=False):
            unit.x = nx
            unit.y = ny
            unit.is_moving = True
            unit.update_direction_and_anim(dx, dy)
        else:
            unit.sheep_dir_angle = random.uniform(0, math.tau)
            unit.sheep_wander_timer = 15

    def step(self):
        nodes_depleted = False
        buildings_destroyed = False
        prev_building_count = len(self.buildings)
        self.buildings[:] = [b for b in self.buildings if b.hp > 0]
        if len(self.buildings) != prev_building_count:
            buildings_destroyed = True

        for b in self.buildings:
            b.update_damage_effect()

        self._update_research()

        for b in self.buildings:
            finished_u_type = b.update_training()
            if finished_u_type is not None:
                u_radius = UNIT_STATS[finished_u_type][5]
                spawn_pos = self._find_building_spawn_pos(b, u_radius)
                new_unit = Unit(spawn_pos[0], spawn_pos[1], finished_u_type, b.faction_id)
                upgrades = self.get_faction_upgrades(b.faction_id)
                new_unit.apply_faction_upgrades(upgrades["melee"], upgrades["range"])
                self.units.append(new_unit)

        for u in self.units[:]:
            if u not in self.units:
                continue
            if u.dying or u.hp <= 0:
                continue

            u.is_moving = False

            if u.dot_remaining_ticks > 0:
                u.dot_remaining_ticks -= 1
                u.dot_accum += u.dot_damage_per_tick
                if u.dot_accum >= 1.0:
                    dmg_int = int(u.dot_accum)
                    u.dot_accum -= dmg_int
                    self.apply_damage(u, dmg_int, show_effect=False)
                    if u.dying or u.hp <= 0:
                        continue

            if u.polymorph_timer > 0:
                u.polymorph_timer -= 1
                if u.polymorph_timer <= 0:
                    u.polymorph_timer = 0
                    u.state = 'idle'
                    u.reset_stuck_tracker()
                else:
                    self._step_sheep_wander(u)
                    continue

            chasing_target = False
            if u.cooldown > 0:
                u.cooldown -= 1
            if u.has_mana:
                if u.mana < u.max_mana:
                    u.mana = min(float(u.max_mana), u.mana + u.mana_regen_per_tick)
                u.spell_timer += 1
                if u.spell_timer >= SPELL_COOLDOWN_TICKS:
                    self._try_auto_cast_spell(u)

            if u.attack_anim_timer > 0:
                u.attack_anim_timer -= 1
                atk_frames = u.animations["attack"][u.current_dir]
                ticks_per_atk_frame = 9
                u.attack_anim_frame_timer += 1
                if u.attack_anim_frame_timer >= ticks_per_atk_frame:
                    u.attack_anim_frame_timer = 0
                    u.attack_anim_frame = min(len(atk_frames) - 1, u.attack_anim_frame + 1)

            if u.attack_target is not None and (
                getattr(u.attack_target, "hp", 0) <= 0
                or getattr(u.attack_target, "dying", False)
                or u.attack_target not in (self.units + self.buildings)
            ):
                u.attack_target = None
                if u.guard_points is not None:
                    gx, gy = u.guard_points[u.guard_index]
                    self.assign_unit_move(u, gx, gy, keep_guard=True)

            if u.damage > 0:
                target = u.attack_target
                if target is not None:
                    if self._is_target_in_attack_range(u, target):
                        if u.state == 'move':
                            u.state = 'idle'
                            u.path.clear()
                            u.path_goal = None
                        if u.cooldown == 0:
                            self._perform_unit_attack(u, target)
                    else:
                        if u.state != 'move':
                            self.assign_unit_move(u, target.x, target.y, keep_guard=(u.guard_points is not None))
                        chasing_target = True
                        self._follow_path_to(u, target.x, target.y)
                elif u.state == 'idle' or u.guard_points is not None:
                    in_range_target = self._attack_target_in_range(u)
                    if in_range_target:
                        if u.cooldown == 0:
                            self._perform_unit_attack(u, in_range_target)
                    elif u.u_type in ('melee', 'knight'):
                        aggro_target = self._find_aggro_target(u, MELEE_AGGRO_RANGE)
                        if aggro_target is not None:
                            u.attack_target = aggro_target
                            self.assign_unit_move(
                                u,
                                aggro_target.x,
                                aggro_target.y,
                                keep_guard=(u.guard_points is not None),
                            )
                            chasing_target = True
                            self._follow_path_to(u, aggro_target.x, aggro_target.y)

            if u.u_type == 'worker':
                if u.state == 'build':
                    b_site = u.target_building
                    if (
                        b_site is None
                        or b_site not in self.buildings
                        or b_site.hp <= 0
                        or not b_site.is_under_construction
                    ):
                        u.target_building = None
                        u.state = 'idle'
                        u.attack_anim_timer = 0
                        u.reset_stuck_tracker()
                    else:
                        build_dist = b_site.collision_radius + u.radius + 18
                        if math.hypot(b_site.x - u.x, b_site.y - u.y) <= build_dist:
                            u.reset_stuck_tracker()
                            u.face_towards(b_site.x, b_site.y)
                            u.anim_timer += 1
                            if u.anim_timer >= 8:
                                u.anim_timer = 0
                                atk_frames = u.animations["attack"][u.current_dir]
                                u.attack_anim_frame = (u.attack_anim_frame + 1) % max(1, len(atk_frames))
                            u.attack_anim_timer = 4
                            if b_site.advance_construction(1):
                                u.target_building = None
                                u.state = 'idle'
                                u.attack_anim_timer = 0
                                self._rebuild_nav_grid()
                        else:
                            angle_to_unit = math.atan2(u.y - b_site.y, u.x - b_site.x)
                            stand_x = b_site.x + math.cos(angle_to_unit) * (b_site.collision_radius + u.radius + 8)
                            stand_y = b_site.y + math.sin(angle_to_unit) * (b_site.collision_radius + u.radius + 8)
                            self._follow_path_to(u, stand_x, stand_y)

                elif u.state == 'gather' and isinstance(u.target_entity, ResourceNode):
                    node = u.target_entity
                    if (
                        node.amount <= 0
                        or node.depleted
                        or (node.r_type == 'wood' and (self._is_tree_claimed_by_other(node, u) or not self._is_tree_accessible(node, u)))
                    ):
                        next_node = self._find_nearest_available_node(node.x, node.y, node.r_type, worker=u)
                        if next_node is not None:
                            u.target_entity = next_node
                            u.last_node = next_node
                            u.gather_timer = 0
                            u.attack_anim_timer = 0
                            u.reset_stuck_tracker()
                            continue
                        u.target_entity = None
                        u.last_node = None
                        u.state = 'idle'
                        u.attack_anim_timer = 0
                        u.gather_timer = 0
                        u.reset_stuck_tracker()
                        continue
                    interact_dist = (node.collision_radius if node.blocks_movement else node.radius) + u.radius + 16
                    if math.hypot(node.x - u.x, node.y - u.y) <= interact_dist:
                        u.reset_stuck_tracker()
                        u.face_towards(node.x, node.y)

                        if node.r_type == 'wood':
                            u.anim_timer += 1
                            if u.anim_timer >= 7:
                                u.anim_timer = 0
                                atk_frames = u.animations["attack"][u.current_dir]
                                u.attack_anim_frame = (u.attack_anim_frame + 1) % max(1, len(atk_frames))
                            u.attack_anim_timer = 4
                            gather_duration = WOOD_GATHER_TICKS
                        else:
                            gather_duration = GOLD_GATHER_TICKS

                        u.gather_timer += 1
                        if u.gather_timer >= gather_duration:
                            u.gather_timer = 0
                            u.attack_anim_timer = 0
                            grab = min(u.max_carry - u.carry_amount, node.amount)
                            u.carry_type = node.r_type
                            u.carry_amount += grab
                            node.amount -= grab
                            if node.amount <= 0:
                                was_blocking = node.blocks_movement
                                node.mark_depleted()
                                if was_blocking:
                                    nodes_depleted = True
                            u.last_node = node
                            u.state = 'return'
                    else:
                        if node.r_type == 'wood':
                            stand_pt = self._get_tree_stand_point(node, u)
                            if stand_pt is not None:
                                goal_x, goal_y = stand_pt
                            else:
                                u.target_entity = None
                                continue
                        else:
                            angle_to_unit = math.atan2(u.y - node.y, u.x - node.x)
                            approach_dist = (node.collision_radius if node.blocks_movement else node.radius) + u.radius + 8
                            goal_x = node.x + math.cos(angle_to_unit) * approach_dist
                            goal_y = node.y + math.sin(angle_to_unit) * approach_dist
                        self._follow_path_to(u, goal_x, goal_y)

                elif u.state == 'return':
                    citadel = self.factions[u.faction_id]["citadel"]
                    if math.hypot(u.x - citadel.x, u.y - citadel.y) <= citadel.collision_radius + u.radius + 16:
                        u.reset_stuck_tracker()
                        delivered_type = u.carry_type
                        if u.carry_amount > 0:
                            self.factions[u.faction_id]["resources"][u.carry_type] += u.carry_amount
                            u.carry_amount = 0
                        if (
                            u.last_node
                            and u.last_node.amount > 0
                            and not u.last_node.depleted
                            and not (
                                u.last_node.r_type == 'wood'
                                and (self._is_tree_claimed_by_other(u.last_node, u) or not self._is_tree_accessible(u.last_node, u))
                            )
                        ):
                            u.target_entity = u.last_node
                            u.state = 'gather'
                        elif u.last_node or delivered_type:
                            ref_x = u.last_node.x if u.last_node else u.x
                            ref_y = u.last_node.y if u.last_node else u.y
                            ref_type = u.last_node.r_type if u.last_node else delivered_type
                            next_node = self._find_nearest_available_node(ref_x, ref_y, ref_type, worker=u)
                            if next_node is not None:
                                u.last_node = next_node
                                u.target_entity = next_node
                                u.state = 'gather'
                            else:
                                u.last_node = None
                                u.target_entity = None
                                u.state = 'idle'
                        else:
                            u.state = 'idle'
                    else:
                        angle_to_unit = math.atan2(u.y - citadel.y, u.x - citadel.x)
                        drop_x = citadel.x + math.cos(angle_to_unit) * (citadel.collision_radius + u.radius + 10)
                        drop_y = citadel.y + math.sin(angle_to_unit) * (citadel.collision_radius + u.radius + 10)
                        self._follow_path_to(u, drop_x, drop_y)

            if u.state == 'move' and not chasing_target:
                if math.hypot(u.tx - u.x, u.ty - u.y) > u.speed + 6:
                    self._follow_path_to(u, u.tx, u.ty)
                else:
                    if u.guard_points is not None:
                        u.guard_index = 1 - u.guard_index
                        nx, ny = u.guard_points[u.guard_index]
                        self.assign_unit_move(u, nx, ny, keep_guard=True)
                    else:
                        u.state = 'idle'
                        u.reset_stuck_tracker()

            is_building_on_site = (
                u.state == 'build'
                and u.target_building is not None
                and math.hypot(u.target_building.x - u.x, u.target_building.y - u.y)
                <= u.target_building.collision_radius + u.radius + 18
            )

            if u.state in ('move', 'gather', 'return') or (u.state == 'build' and not is_building_on_site):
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

        for proj in self.projectiles[:]:
            if proj not in self.projectiles:
                continue
            proj.step(self)
        self.projectiles[:] = [p for p in self.projectiles if not p.done]

        for eff in self.effects:
            eff.update()
        self.effects[:] = [e for e in self.effects if not e.done]

        for du in self.dying_units:
            du.update_death()
        self.dying_units[:] = [du for du in self.dying_units if not du.death_done]

        self._update_tower_attacks()
        self.units[:] = [u for u in self.units if not u.dying and u.hp > 0]
        self._resolve_physics_collisions()
        self.nodes = [n for n in self.nodes if n.amount > 0 or n.r_type == 'wood']
        if nodes_depleted or buildings_destroyed:
            self._rebuild_nav_grid()

    def _steer_step(self, unit, tx, ty):
        dx = tx - unit.x
        dy = ty - unit.y
        dist = math.hypot(dx, dy)
        if dist <= 0:
            return

        step_dist = min(unit.speed, dist)
        base_angle = math.atan2(dy, dx)
        steer_offsets_deg = [0, 20, -20, 40, -40, 65, -65, 85, -85]
        for offset in steer_offsets_deg:
            ang = base_angle + math.radians(offset)
            nx = unit.x + math.cos(ang) * step_dist
            ny = unit.y + math.sin(ang) * step_dist

            if self._is_unit_pos_valid(nx, ny, unit.radius, ignore_buildings=unit.ignore_buildings):
                unit.x = nx
                unit.y = ny
                unit.is_moving = True
                unit.update_direction_and_anim(math.cos(ang), math.sin(ang))
                return

    def _resolve_physics_collisions(self):
        for i in range(len(self.units)):
            u1 = self.units[i]
            if u1.dying:
                continue
            for j in range(i + 1, len(self.units)):
                u2 = self.units[j]
                if u2.dying:
                    continue
                dx = u2.x - u1.x
                dy = u2.y - u1.y
                dist = math.hypot(dx, dy)
                min_dist = u1.radius + u2.radius
                if not (u1.ignore_units or u2.ignore_units) and 0 < dist < min_dist:
                    overlap = (min_dist - dist) * 0.4
                    nx, ny = dx / dist, dy / dist
                    if self._is_unit_pos_valid(u1.x - nx * overlap, u1.y - ny * overlap, u1.radius, u1.ignore_buildings):
                        u1.x -= nx * overlap
                        u1.y -= ny * overlap
                    if self._is_unit_pos_valid(u2.x + nx * overlap, u2.y + ny * overlap, u2.radius, u2.ignore_buildings):
                        u2.x += nx * overlap
                        u2.y += ny * overlap

        blocking = self._blocking_structures()
        for u in self.units:
            if u.dying or u.ignore_buildings:
                continue
            for b in blocking:
                dx = u.x - b.x
                dy = u.y - b.y
                dist = math.hypot(dx, dy)
                min_dist = b.collision_radius + u.radius
                if dist < min_dist:
                    if dist == 0:
                        dx, dy, dist = 1.0, 0.0, 1.0
                    push = (min_dist - dist) * 0.65
                    nx = u.x + (dx / dist) * push
                    ny = u.y + (dy / dist) * push
                    if self.terrain.is_circle_walkable(nx, ny, u.radius):
                        u.x, u.y = nx, ny


BloodEffect = HitEffect

__all__ = [
    'GameState', 'ResourceNode', 'Building', 'Unit', 'Projectile', 'HitEffect', 'BloodEffect',
    'get_unit_animations', 'get_structure_sprite', 'get_chopped_tree_sprite', 'SPRITE_CACHE'
]