import os
import pygame

from config import (
    BUILDING_COSTS,
    BUILDING_STATS,
    GOLD,
    ICONS_DIR,
    MANA_BLUE,
    RESEARCH_COSTS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SELECTION_GREEN,
    SIDE_PANEL_WIDTH,
    TOP_BAR_HEIGHT,
    TOWER_UPGRADE_COST,
    TOWNHALL_UPGRADE_COST,
    WHITE,
    WOOD_DARK,
    WOOD_LIGHT,
    WORLD_WIDTH,
    WORLD_HEIGHT,
)
from entities import Building, ResourceNode, Unit

ICON_CACHE = {}

ACTION_ICON_FILES = {
    # Buildings
    "build_house":        {"humans": "House.png",       "orcs": "House.png"},
    "build_barracks":     {"humans": "Barracks.png",    "orcs": "Barracks.png"},
    "build_blacksmith":   {"humans": "Blacksmith.png",  "orcs": "Blacksmith.png"},
    "build_tower":        {"humans": "Tower1.png",      "orcs": "Tower1.png"},
    "build_stables":      {"humans": "Stables.png",     "orcs": "Stables.png"},
    "build_mechanics":    {"humans": "Mechanics.png",   "orcs": "Mechanics.png"},
    "build_wizard_tower": {"humans": "MageTower.png",   "orcs": "WizardTower.png"},
    "upgrade_townhall":   {"humans": "Townhall2.png",   "orcs": "Townhall2.png"},
    "upgrade_tower":      {"humans": "Tower2.png",      "orcs": "Tower2.png"},
    # Blacksmith Research
    "research_melee_1":   {"humans": "Sword1.png",      "orcs": "Sword1.png"},
    "research_melee_2":   {"humans": "Sword2.png",      "orcs": "Sword2.png"},
    "research_range_1":   {"humans": "Arrow1.png",      "orcs": "Arrow1.png"},
    "research_range_2":   {"humans": "Arrow2.png",      "orcs": "Arrow2.png"},
    # Units
    "train_worker":       {"humans": "Peasant.png",     "orcs": "Peon.png"},
    "train_melee":        {"humans": "Footman.png",     "orcs": "Grunt.png"},
    "train_range":        {"humans": "Archer.png",      "orcs": "Troll.png"},
    "train_knight":       {"humans": "Knight.png",      "orcs": "DeathKnight.png"},
    "train_balista":      {"humans": "Balista.png",     "orcs": "Catapult.png"},
    "train_wizard":       {"humans": "Mage.png",        "orcs": "Ogre.png"},
    # Commands
    "cmd_stop":           {"humans": "Stop.png",        "orcs": "Stop.png"},
    "cmd_guard":          {"humans": "Guard.png",       "orcs": "Guard.png"},
    "cmd_go_mine":        {"humans": "GoMine.png",      "orcs": "GoMine.png"},
    "cmd_go_cut":         {"humans": "GoCut.png",       "orcs": "GoCut.png"},
    # Spells
    "spell_polymorph":    {"humans": "MageAbility.png", "orcs": "MageAbility.png"},
    "spell_death_coil":   {"humans": "DKAbility.png",   "orcs": "DKAbility.png"},
}

ACTION_DESCRIPTIONS = {
    "build_house":        "Increases population capacity (+10).",
    "build_barracks":     "Trains melee and ranged infantry.",
    "build_blacksmith":   "Researches weapon and ranged upgrades.",
    "build_tower":        "Defensive tower that shoots bolts at enemies.",
    "build_stables":      "Trains heavy mounted cavalry.",
    "build_mechanics":    "Constructs long-range siege machines.",
    "build_wizard_tower": "Trains magical spellcasters.",
    "upgrade_townhall":   "Upgrades Townhall to Tier 2 (unlocks Tier 2 buildings & upgrades).",
    "upgrade_tower":      "Requires Townhall 2. Upgrades Guard Tower to Level 2.",
    "research_melee_1":   "Increases melee & cavalry damage by +20%.",
    "research_melee_2":   "Requires Townhall 2. Increases melee & cavalry damage by an additional +30%.",
    "research_range_1":   "Increases ranged damage by +20%, attack speed by +15%.",
    "research_range_2":   "Requires Townhall 2. Increases ranged damage by +30%, attack speed by +20%.",
    "train_worker":       "Gathers Gold/Wood & constructs buildings (Cost: 2 Pop).",
    "train_melee":        "Durable close-combat warrior (Cost: 4 Pop).",
    "train_range":        "Ranged attacker effective from a distance (Cost: 4 Pop).",
    "train_knight":       "Fast, heavily armored mounted fighter (Cost: 8 Pop).",
    "train_balista":      "Long-range siege artillery (Cost: 15 Pop).",
    "train_wizard":       "Powerful caster with magical attacks (Cost: 8 Pop).",
    "cmd_stop":           "Stops current action.",
    "cmd_guard":          "Patrols between current position and clicked point.",
    "cmd_go_mine":        "Sends worker to gather Gold.",
    "cmd_go_cut":         "Sends worker to chop Wood.",
    "spell_polymorph":    "Auto-casts every 15s (50 Mana): turns enemy into a Sheep for 5s.",
    "spell_death_coil":   "Auto-casts every 15s (50 Mana): deals 200 damage over 5s.",
}


def get_action_icon(action_id, is_orcs=False, size=(52, 52)):
    race_key = "orcs" if is_orcs else "humans"
    folder = "Orcs" if is_orcs else "Humans"
    file_map = ACTION_ICON_FILES.get(action_id)
    if not file_map:
        return None
    filename = file_map.get(race_key)
    if not filename:
        return None

    cache_key = (folder, filename, size)
    if cache_key in ICON_CACHE:
        return ICON_CACHE[cache_key]

    path = os.path.join(ICONS_DIR, folder, filename)
    if not os.path.exists(path):
        ICON_CACHE[cache_key] = None
        return None

    try:
        img = pygame.image.load(path).convert_alpha()
        scaled = pygame.transform.smoothscale(img, size)
        ICON_CACHE[cache_key] = scaled
        return scaled
    except Exception:
        ICON_CACHE[cache_key] = None
        return None


def get_action_slots(selected_units, selected_building, has_townhall2=False, active_faction=0, upgrades=None, active_research=None):
    slots = [None] * 9
    upgrades = upgrades or {"melee": 0, "range": 0}
    if selected_building:
        if selected_building.faction_id != active_faction or selected_building.is_under_construction:
            return slots
        b_type = selected_building.b_type
        is_orcs = selected_building.faction_id == 1
        if b_type == 'citadel':
            slots[0] = ("Train Peon" if is_orcs else "Train Peasant", "[W] 5W 100G (2P)", "train_worker")
            slots[1] = (
                "Upgrade TH2",
                f"[U] {TOWNHALL_UPGRADE_COST['wood']}W {TOWNHALL_UPGRADE_COST['gold']}G",
                "upgrade_townhall",
            )
        elif b_type == 'citadel2':
            slots[0] = ("Train Peon" if is_orcs else "Train Peasant", "[W] 5W 100G (2P)", "train_worker")
        elif b_type == 'tower':
            cost_str = f"[U] {TOWER_UPGRADE_COST['wood']}W {TOWER_UPGRADE_COST['gold']}G"
            if not has_townhall2:
                cost_str += " (Req TH2)"
            slots[0] = ("Upgrade Tower 2", cost_str, "upgrade_tower")
        elif b_type == 'barracks':
            slots[0] = ("Train Grunt" if is_orcs else "Train Footman", "[Q] 25W 250G (4P)", "train_melee")
            slots[1] = ("Train Troll" if is_orcs else "Train Archer", "[E] 50W 200G (4P)", "train_range")
        elif b_type == 'blacksmith':
            m_lvl = upgrades.get("melee", 0)
            r_lvl = upgrades.get("range", 0)
            if m_lvl == 0:
                c = RESEARCH_COSTS['melee_1']
                lbl = "Weapons Lvl 1" if is_orcs else "Swords Lvl 1"
                slots[0] = (lbl, f"[Q] {c['wood']}W {c['gold']}G (+20% DMG)", "research_melee_1")
            elif m_lvl == 1:
                c = RESEARCH_COSTS['melee_2']
                lbl = "Weapons Lvl 2" if is_orcs else "Swords Lvl 2"
                req = "" if has_townhall2 else " (Req TH2)"
                slots[0] = (lbl, f"[Q] {c['wood']}W {c['gold']}G (+30% DMG){req}", "research_melee_2")

            if r_lvl == 0:
                c = RESEARCH_COSTS['range_1']
                lbl = "Ranged Weapons 1" if is_orcs else "Arrows Lvl 1"
                slots[1] = (lbl, f"[E] {c['wood']}W {c['gold']}G (+20% DMG, +15% SPD)", "research_range_1")
            elif r_lvl == 1:
                c = RESEARCH_COSTS['range_2']
                lbl = "Ranged Weapons 2" if is_orcs else "Arrows Lvl 2"
                req = "" if has_townhall2 else " (Req TH2)"
                slots[1] = (lbl, f"[E] {c['wood']}W {c['gold']}G (+30% DMG, +20% SPD){req}", "research_range_2")
        elif b_type == 'stables':
            slots[0] = ("Train D.Knight" if is_orcs else "Train Knight", "[Q] 100W 500G (8P)", "train_knight")
        elif b_type == 'mechanics':
            slots[0] = ("Train Catapult" if is_orcs else "Train Balista", "[Q] 200W 1000G (15P)", "train_balista")
        elif b_type == 'wizard_tower':
            slots[0] = ("Train Ogre" if is_orcs else "Train Mage", "[Q] 50W 750G (8P)", "train_wizard")
    elif selected_units:
        friendly_units = [u for u in selected_units if u.faction_id == active_faction and not getattr(u, "is_polymorphed", False)]
        if not friendly_units:
            return slots
        primary = friendly_units[0]
        has_worker = any(u.u_type == 'worker' for u in friendly_units)
        slots[0] = ("Stop", "[S]", "cmd_stop")
        if has_worker:
            slots[1] = ("Go Mine", "[M]", "cmd_go_mine")
            slots[2] = ("Go Cut",  "[C]", "cmd_go_cut")
        else:
            slots[1] = ("Guard", "[G]", "cmd_guard")
            if getattr(primary, "folder_name", "") == "Mage":
                cd_left = max(0.0, (15 * 60 - getattr(primary, "spell_timer", 0)) / 60.0)
                status = "Ready (50M)" if cd_left <= 0 else f"CD {cd_left:.0f}s (50M)"
                slots[2] = ("Polymorph", status, "spell_polymorph")
            elif getattr(primary, "folder_name", "") == "DeathKnight":
                cd_left = max(0.0, (15 * 60 - getattr(primary, "spell_timer", 0)) / 60.0)
                status = "Ready (50M)" if cd_left <= 0 else f"CD {cd_left:.0f}s (50M)"
                slots[2] = ("Death Coil", status, "spell_death_coil")
    else:
        slots[0] = ("House",      "[1] 20W 50G",   "build_house")

        slots[1] = ("Barracks",   "[2] 50W 250G",  "build_barracks")
        slots[2] = ("Blacksmith", "[3] 250W 500G",  "build_blacksmith")
        slots[3] = ("Tower",     "[4] 50W 250G",   "build_tower")
        if has_townhall2:
            slots[4] = ("Altar" if is_orcs else "Stables", "[5] 250W 1000G", "build_stables")
            slots[5] = ("Mechanics",  "[6] 400W 1500G", "build_mechanics")
            slots[6] = ("Ogre Den" if is_orcs else "Wiz. Tower", "[6] 250W 1000G", "build_wizard_tower")
    return slots


def get_grid_slot_rect(idx, screen_h=None):
    h = pygame.display.get_surface().get_height() if (screen_h is None and pygame.display.get_surface()) else (screen_h or SCREEN_HEIGHT)
    grid_start_x = 18
    slot_size = 58
    gap = 6
    grid_start_y = max(320, h - (3 * slot_size + 2 * gap + 18))
    row = idx // 3
    col = idx % 3
    bx = grid_start_x + col * (slot_size + gap)
    by = grid_start_y + row * (slot_size + gap)
    return pygame.Rect(bx, by, slot_size, slot_size)


def _get_unit_portrait_frame(unit):
    if getattr(unit, "is_polymorphed", False):
        frames = unit.sheep_animations.get("move", {}).get("down")
        if frames:
            return frames[0]
    anims = unit.animations
    if isinstance(anims, dict):
        move_map = anims.get("move")
        if isinstance(move_map, dict):
            frames = move_map.get("down") or next(iter(move_map.values()), None)
            if frames:
                return frames[0]
        frames = anims.get("down")
        if frames:
            return frames[0]
    surf = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.circle(surf, unit.color, (16, 16), 12)
    return surf


def _draw_slot_tooltip(surface, font, small_font, label, cost_hint, desc, mouse_pos):
    scr_w, _ = surface.get_size()
    title_surf = font.render(f"{label}  ({cost_hint})", True, GOLD)
    desc_surf = small_font.render(desc, True, WHITE)
    box_w = max(title_surf.get_width(), desc_surf.get_width()) + 18
    box_h = title_surf.get_height() + desc_surf.get_height() + 14

    tx = min(scr_w - box_w - 8, max(8, mouse_pos[0] + 12))
    ty = max(TOP_BAR_HEIGHT + 6, mouse_pos[1] - box_h - 8)
    box = pygame.Rect(tx, ty, box_w, box_h)

    pygame.draw.rect(surface, (22, 18, 14), box, border_radius=5)
    pygame.draw.rect(surface, GOLD, box, 2, border_radius=5)
    surface.blit(title_surf, (box.x + 9, box.y + 5))
    surface.blit(desc_surf, (box.x + 9, box.y + 7 + title_surf.get_height()))


def draw_ui(surface, font, small_font, state, camera, selected_units, selected_building, build_mode, selected_node=None):
    scr_w, scr_h = surface.get_size()

    pygame.draw.rect(surface, (20, 20, 20), (0, 0, scr_w, TOP_BAR_HEIGHT))
    pygame.draw.line(surface, WOOD_LIGHT, (0, TOP_BAR_HEIGHT), (scr_w, TOP_BAR_HEIGHT), 2)

    res_str = (
        f"F{state.active_faction + 1} {state.factions[state.active_faction]['name']}  "
        f"Wood: {state.resources['wood']}    "
        f"Gold: {state.resources['gold']}    "
        f"Pop: {state.get_population_used()}/{state.get_population_capacity()}"
    )
    surface.blit(font.render(res_str, True, GOLD), (15, 8))
    surface.blit(small_font.render("F1-F2: Switch side", True, WHITE), (15, 194))

    has_th2 = state.has_townhall2()
    upgrades = state.get_faction_upgrades()
    active_res = state.get_active_research()

    if build_mode:
        building_name = BUILDING_STATS[build_mode][4]
        cost = BUILDING_COSTS[build_mode]
        cost_parts = []
        if cost["wood"]:
            cost_parts.append(f"{cost['wood']} Wood")
        if cost["gold"]:
            cost_parts.append(f"{cost['gold']} Gold")
        build_surf = small_font.render(
            f"{building_name}: {' + '.join(cost_parts)}",
            True,
            GOLD,
        )
        surface.blit(build_surf, (scr_w - build_surf.get_width() - 15, 11))
    elif selected_building and selected_building.faction_id == state.active_faction:
        b_type = selected_building.b_type
        is_orcs = selected_building.faction_id == 1
        if selected_building.is_under_construction:
            hint_txt = f"Under Construction: {selected_building.build_percent}% (Worker building)"
        elif b_type == 'citadel':
            w_hint = "Peon: 20W 10G [W]" if is_orcs else "Peasant: 20W 10G [W]"
            hint_txt = f"{w_hint} | Upgrade to Townhall2: {TOWNHALL_UPGRADE_COST['wood']}W {TOWNHALL_UPGRADE_COST['gold']}G [U]"
        elif b_type == 'citadel2':
            w_hint = "Peon: 20W 10G [W]" if is_orcs else "Peasant: 20W 10G [W]"
            hint_txt = f"{w_hint} | Tier 2 Unlocked: Stables, Mechanics, Wizard Tower, Tower 2"
        elif b_type == 'tower':
            req = "" if has_th2 else " (Requires Townhall 2)"
            hint_txt = f"Upgrade to Tower 2: {TOWER_UPGRADE_COST['wood']}W {TOWER_UPGRADE_COST['gold']}G [U]{req}"
        elif b_type == 'tower2':
            hint_txt = "Guard Tower 2: Shoots fireballs with enhanced range & damage"
        elif b_type == 'house':
            hint_txt = "House: Provides +10 Population Capacity"
        elif b_type == 'barracks':
            hint_txt = "Grunt: 25W 25G [Q] | Troll: 40W 30G [E]" if is_orcs else "Footman: 25W 25G [Q] | Archer: 40W 30G [E]"
        elif b_type == 'blacksmith':
            if active_res:
                pct = int((active_res["progress"] / max(1, active_res["total"])) * 100)
                hint_txt = f"Researching {active_res['key']}... ({pct}%)"
            else:
                m_lbl = "Weapons" if is_orcs else "Swords"
                r_lbl = "Ranged" if is_orcs else "Arrows"
                hint_txt = f"{m_lbl} Lvl {upgrades['melee']}/2 [Q] | {r_lbl} Lvl {upgrades['range']}/2 [E]"
        elif b_type == 'stables':
            hint_txt = "Death Knight: 45W 90G [Q]" if is_orcs else "Knight: 45W 90G [Q]"
        elif b_type == 'mechanics':
            hint_txt = "Catapult: 90W 80G [Q]" if is_orcs else "Balista: 90W 80G [Q]"
        elif b_type == 'wizard_tower':
            hint_txt = "Ogre: 50W 85G [Q]" if is_orcs else "Mage: 50W 85G [Q]"
        else:
            hint_txt = None
        if hint_txt:
            cost_surf = small_font.render(hint_txt, True, GOLD)
            surface.blit(cost_surf, (scr_w - cost_surf.get_width() - 15, 11))

    pygame.draw.rect(surface, WOOD_DARK, (0, TOP_BAR_HEIGHT, SIDE_PANEL_WIDTH, scr_h - TOP_BAR_HEIGHT))
    pygame.draw.line(surface, WOOD_LIGHT, (SIDE_PANEL_WIDTH, TOP_BAR_HEIGHT), (SIDE_PANEL_WIDTH, scr_h), 4)

    minimap_rect = pygame.Rect(15, 50, 190, 140)
    surface.blit(state.terrain.minimap_surface, minimap_rect.topleft)
    pygame.draw.rect(surface, WOOD_LIGHT, minimap_rect, 2)

    for n in state.nodes:
        if getattr(n, "depleted", False):
            continue
        mx = minimap_rect.x + int((n.x / WORLD_WIDTH) * minimap_rect.width)
        my = minimap_rect.y + int((n.y / WORLD_HEIGHT) * minimap_rect.height)
        pygame.draw.circle(surface, n.color, (mx, my), 2)

    for b in state.buildings:
        mx = minimap_rect.x + int((b.x / WORLD_WIDTH) * minimap_rect.width)
        my = minimap_rect.y + int((b.y / WORLD_HEIGHT) * minimap_rect.height)
        pygame.draw.rect(surface, state.factions[b.faction_id]["color"], (mx - 3, my - 3, 6, 6))

    for u in state.units:
        mx = minimap_rect.x + int((u.x / WORLD_WIDTH) * minimap_rect.width)
        my = minimap_rect.y + int((u.y / WORLD_HEIGHT) * minimap_rect.height)
        pygame.draw.circle(surface, state.factions[u.faction_id]["color"], (mx, my), 2)

    view_w = int(((scr_w - SIDE_PANEL_WIDTH) / WORLD_WIDTH) * minimap_rect.width)
    view_h = int(((scr_h - TOP_BAR_HEIGHT) / WORLD_HEIGHT) * minimap_rect.height)
    view_x = minimap_rect.x + int((camera.x / WORLD_WIDTH) * minimap_rect.width)
    view_y = minimap_rect.y + int((camera.y / WORLD_HEIGHT) * minimap_rect.height)
    pygame.draw.rect(surface, WHITE, (view_x, view_y, view_w, view_h), 1)

    primary_sel = (
        selected_building
        if selected_building
        else (selected_node if selected_node else (selected_units[0] if selected_units else None))
    )
    if primary_sel:
        is_neutral = isinstance(primary_sel, ResourceNode)
        is_enemy = (not is_neutral) and (primary_sel.faction_id != state.active_faction)
        portrait_rect = pygame.Rect(15, 210, 64, 64)
        pygame.draw.rect(surface, (0, 0, 0), portrait_rect)
        border_col = GOLD if is_neutral else ((255, 50, 50) if is_enemy else WOOD_LIGHT)
        pygame.draw.rect(surface, border_col, portrait_rect, 2)

        if isinstance(primary_sel, ResourceNode):
            icon = pygame.transform.scale(primary_sel.image, (56, 56))
            surface.blit(icon, (19, 214))
            surface.blit(font.render(primary_sel.name, True, WHITE), (86, 212))
            surface.blit(small_font.render(f"Gold: {primary_sel.amount}/{primary_sel.max_amount}", True, GOLD), (86, 235))
        elif isinstance(primary_sel, Unit):
            icon = pygame.transform.scale(_get_unit_portrait_frame(primary_sel), (52, 52))
            surface.blit(icon, (21, 216))
            if getattr(primary_sel, "is_polymorphed", False):
                title = "Sheep (Polymorphed)"
            else:
                title = f"{primary_sel.name}" if len(selected_units) == 1 else f"{len(selected_units)} Units Selected"
            surface.blit(font.render(title, True, WHITE), (86, 212))
            surface.blit(small_font.render(f"HP: {int(primary_sel.hp)}/{primary_sel.max_hp}", True, SELECTION_GREEN), (86, 235))
            if is_enemy:
                surface.blit(small_font.render(f"Enemy ({state.factions[primary_sel.faction_id]['name']})", True, (255, 90, 90)), (86, 254))
            else:
                if getattr(primary_sel, "has_mana", False) and not getattr(primary_sel, "is_polymorphed", False):
                    surface.blit(
                        small_font.render(f"Mana: {int(primary_sel.mana)}/{primary_sel.max_mana}", True, MANA_BLUE),
                        (86, 253),
                    )
                    status_y = 271
                else:
                    status_y = 254
                if getattr(primary_sel, "is_polymorphed", False):
                    status_txt = f"Sheep ({primary_sel.polymorph_timer / 60:.1f}s)"
                elif getattr(primary_sel, "guard_points", None) is not None:
                    status_txt = "Guarding"
                elif primary_sel.ignore_buildings or primary_sel.ignore_units:
                    status_txt = "Phasing (Unstuck)"
                else:
                    status_txt = primary_sel.state.capitalize()
                surface.blit(small_font.render(f"State: {status_txt}", True, (200, 200, 200)), (86, status_y))
                if len(selected_units) == 1 and primary_sel.damage > 0 and not getattr(primary_sel, "is_polymorphed", False):
                    surface.blit(small_font.render(f"DMG: {primary_sel.damage}", True, GOLD), (15, 282))
        elif isinstance(primary_sel, Building):
            icon = pygame.transform.scale(primary_sel.image, (56, 56))
            surface.blit(icon, (19, 214))
            surface.blit(font.render(primary_sel.name, True, WHITE), (86, 212))
            surface.blit(small_font.render(f"HP: {primary_sel.hp}/{primary_sel.max_hp}", True, SELECTION_GREEN), (86, 235))
            if is_enemy:
                surface.blit(small_font.render(f"Enemy ({state.factions[primary_sel.faction_id]['name']})", True, (255, 90, 90)), (86, 254))
            elif primary_sel.is_under_construction:
                surface.blit(small_font.render(f"Building: {primary_sel.build_percent}%", True, GOLD), (86, 254))
                surface.blit(small_font.render("Waiting for worker", True, (200, 200, 200)), (86, 270))
            elif getattr(primary_sel, "train_queue", None):
                q_len = len(primary_sel.train_queue)
                surface.blit(small_font.render(f"Training: {primary_sel.train_percent}% (Q:{q_len})", True, MANA_BLUE), (86, 254))
                surface.blit(small_font.render(f"Unit: {primary_sel.train_queue[0]}", True, (200, 200, 200)), (86, 270))
            elif primary_sel.b_type == 'citadel':
                surface.blit(small_font.render("Trains Workers", True, (200, 200, 200)), (86, 254))
            elif primary_sel.b_type == 'citadel2':
                surface.blit(small_font.render("Tier 2 Active", True, SELECTION_GREEN), (86, 254))
            elif primary_sel.b_type == 'tower':
                surface.blit(small_font.render("Defense Tower (Lvl 1)", True, (200, 200, 200)), (86, 254))
                if has_th2:
                    surface.blit(small_font.render("Ready for Tower 2", True, SELECTION_GREEN), (86, 270))
                else:
                    surface.blit(small_font.render("Upgrade needs TH2", True, (255, 160, 90)), (86, 270))
            elif primary_sel.b_type == 'tower2':
                surface.blit(small_font.render("Defense Tower (Lvl 2)", True, SELECTION_GREEN), (86, 254))
            elif primary_sel.b_type == 'blacksmith':
                if active_res:
                    pct = int((active_res["progress"] / max(1, active_res["total"])) * 100)
                    surface.blit(small_font.render(f"Researching: {pct}%", True, GOLD), (86, 254))
                    surface.blit(small_font.render(f"{active_res['key']}", True, (200, 200, 200)), (86, 270))
                else:
                    surface.blit(small_font.render(f"Melee Upg: Lvl {upgrades['melee']}/2", True, SELECTION_GREEN), (86, 254))
                    surface.blit(small_font.render(f"Range Upg: Lvl {upgrades['range']}/2", True, SELECTION_GREEN), (86, 270))
            elif primary_sel.b_type == 'house':
                surface.blit(small_font.render("Adds +10 population", True, (200, 200, 200)), (86, 254))
                surface.blit(small_font.render(
                    f"Pop: {state.get_population_used()}/{state.get_population_capacity()}",
                    True, (200, 200, 200)
                ), (86, 270))
            elif primary_sel.b_type in ('barracks', 'stables', 'mechanics', 'wizard_tower'):
                surface.blit(small_font.render("Military Production", True, (200, 200, 200)), (86, 254))
                surface.blit(small_font.render(
                    f"Pop: {state.get_population_used()}/{state.get_population_capacity()}",
                    True, (200, 200, 200)
                ), (86, 270))

    is_orcs = state.active_faction == 1
    mouse_pos = pygame.mouse.get_pos()
    hovered_slot = None

    slots = get_action_slots(
        selected_units,
        selected_building,
        has_townhall2=has_th2,
        active_faction=state.active_faction,
        upgrades=upgrades,
        active_research=active_res,
    )
    for idx in range(9):
        slot_rect = get_grid_slot_rect(idx, scr_h)
        pygame.draw.rect(surface, (18, 18, 18), slot_rect)

        if slots[idx]:
            label, cost_hint, action_id = slots[idx]
            icon_img = get_action_icon(action_id, is_orcs=is_orcs, size=(slot_rect.width - 6, slot_rect.height - 6))
            if icon_img is not None:
                surface.blit(icon_img, (slot_rect.x + 3, slot_rect.y + 3))
            else:
                words = label.split(" ")
                for w_i, word in enumerate(words):
                    txt_s = small_font.render(word, True, WHITE)
                    surface.blit(txt_s, (slot_rect.centerx - txt_s.get_width() // 2, slot_rect.y + 6 + w_i * 13))
                hint_s = small_font.render(cost_hint, True, GOLD)
                if hint_s.get_width() <= slot_rect.width - 4:
                    surface.blit(hint_s, (slot_rect.centerx - hint_s.get_width() // 2, slot_rect.bottom - 16))

            is_locked = (
                (action_id == "upgrade_tower" and not has_th2)
                or (action_id in ("research_melee_2", "research_range_2") and not has_th2)
                or (action_id.startswith("research_") and active_res is not None)
                or (action_id == "upgrade_townhall" and selected_building is not None and bool(selected_building.train_queue))
            )
            if is_locked:
                dim = pygame.Surface((slot_rect.width - 6, slot_rect.height - 6), pygame.SRCALPHA)
                dim.fill((0, 0, 0, 140))
                surface.blit(dim, (slot_rect.x + 3, slot_rect.y + 3))

            if slot_rect.collidepoint(mouse_pos):
                hovered_slot = (label, cost_hint, action_id)
                pygame.draw.rect(surface, GOLD, slot_rect, 2)
            else:
                pygame.draw.rect(surface, WOOD_LIGHT, slot_rect, 2)
        else:
            pygame.draw.rect(surface, WOOD_LIGHT, slot_rect, 2)

    if hovered_slot is not None:
        h_label, h_cost, h_action = hovered_slot
        desc = ACTION_DESCRIPTIONS.get(h_action, "")
        _draw_slot_tooltip(surface, font, small_font, h_label, h_cost, desc, mouse_pos)


__all__ = ['get_action_slots', 'get_grid_slot_rect', 'draw_ui']