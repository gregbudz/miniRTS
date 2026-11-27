import pygame

from config import (
    BUILDING_COSTS,
    BUILDING_STATS,
    GOLD,
    INVALID_RED,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SELECTION_GREEN,
    SIDE_PANEL_WIDTH,
    TOP_BAR_HEIGHT,
    WHITE,
    WOOD_DARK,
    WOOD_LIGHT,
    WORLD_WIDTH,
    WORLD_HEIGHT,
)
from entities import Building, Unit


def get_action_slots(selected_units, selected_building):
    slots = [None] * 9
    if selected_building:
        if selected_building.b_type == 'house':
            slots[0] = ("Train Worker", "[W] 20W 10G", "train_worker")
        elif selected_building.b_type == 'barracks':
            slots[0] = ("Train Melee",  "[Q] 20W 10S 20G", "train_melee")
            slots[1] = ("Train Range",  "[E] 40W 30G",     "train_range")
            slots[2] = ("Train Healer", "[R] 30W 60G",     "train_healer")
            slots[3] = ("Train Knight", "[T] 20W 40S 80G", "train_knight")
    elif selected_units:
        has_worker = any(u.u_type == 'worker' for u in selected_units)
        slots[0] = ("Stop", "[S]", "cmd_stop")
        if has_worker:
            slots[3] = ("Build House", "[1] 50W 20S",      "build_house")
            slots[4] = ("Barracks",    "[2] 100W 80S 30G", "build_barracks")
            slots[5] = ("Def. Tower",  "[3] 40W 100S 20G", "build_tower")
    else:
        slots[0] = ("Build House", "[1] 50W 20S",      "build_house")
        slots[1] = ("Barracks",    "[2] 100W 80S 30G", "build_barracks")
        slots[2] = ("Def. Tower",  "[3] 40W 100S 20G", "build_tower")
    return slots


def get_grid_slot_rect(idx):
    grid_start_x = 18
    grid_start_y = 560
    slot_size = 58
    gap = 6
    row = idx // 3
    col = idx % 3
    bx = grid_start_x + col * (slot_size + gap)
    by = grid_start_y + row * (slot_size + gap)
    return pygame.Rect(bx, by, slot_size, slot_size)


def draw_ui(surface, font, small_font, state, camera, selected_units, selected_building, build_mode):
    pygame.draw.rect(surface, (20, 20, 20), (0, 0, SCREEN_WIDTH, TOP_BAR_HEIGHT))
    pygame.draw.line(surface, WOOD_LIGHT, (0, TOP_BAR_HEIGHT), (SCREEN_WIDTH, TOP_BAR_HEIGHT), 2)

    res_str = (
        f"F{state.active_faction + 1} {state.factions[state.active_faction]['name']}  "
        f"Wood: {state.resources['wood']}      "
        f"Stone: {state.resources['stone']}      "
        f"Gold: {state.resources['gold']}      "
        f"Workers: {state.get_worker_count()}/{state.get_worker_capacity()}      "
        f"Military: {state.get_military_count()}/{state.get_military_capacity()}      "
        f"Units: {state.get_worker_count() + state.get_military_count()}"
    )
    surface.blit(font.render(res_str, True, GOLD), (15, 8))
    surface.blit(small_font.render("F1-F4: Switch faction", True, WHITE), (15, 194))

    if build_mode:
        building_name = BUILDING_STATS[build_mode][4]
        cost = BUILDING_COSTS[build_mode]
        cost_parts = []
        if cost["wood"]:
            cost_parts.append(f"{cost['wood']} Wood")
        if cost["stone"]:
            cost_parts.append(f"{cost['stone']} Stone")
        if cost["gold"]:
            cost_parts.append(f"{cost['gold']} Gold")
        build_surf = small_font.render(
            f"{building_name}: {' + '.join(cost_parts)}",
            True,
            GOLD,
        )
        surface.blit(build_surf, (SCREEN_WIDTH - build_surf.get_width() - 15, 11))
    elif selected_building:
        if selected_building.b_type == 'house':
            cost_surf = small_font.render("Worker: 20W 10G", True, GOLD)
        elif selected_building.b_type == 'barracks':
            cost_surf = small_font.render(
                "Military: Melee 20W10S20G | Range 40W30G | Healer 30W60G | Knight 20W40S80G",
                True,
                GOLD,
            )
        else:
            cost_surf = None
        if cost_surf:
            surface.blit(cost_surf, (SIDE_PANEL_WIDTH + 430, 8))
    pygame.draw.rect(surface, WOOD_DARK, (0, TOP_BAR_HEIGHT, SIDE_PANEL_WIDTH, SCREEN_HEIGHT - TOP_BAR_HEIGHT))
    pygame.draw.line(surface, WOOD_LIGHT, (SIDE_PANEL_WIDTH, TOP_BAR_HEIGHT), (SIDE_PANEL_WIDTH, SCREEN_HEIGHT), 4)

    minimap_rect = pygame.Rect(15, 50, 190, 140)
    surface.blit(state.terrain.minimap_surface, minimap_rect.topleft)
    pygame.draw.rect(surface, WOOD_LIGHT, minimap_rect, 2)

    for n in state.nodes:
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

    view_w = int(((SCREEN_WIDTH - SIDE_PANEL_WIDTH) / WORLD_WIDTH) * minimap_rect.width)
    view_h = int(((SCREEN_HEIGHT - TOP_BAR_HEIGHT) / WORLD_HEIGHT) * minimap_rect.height)
    view_x = minimap_rect.x + int((camera.x / WORLD_WIDTH) * minimap_rect.width)
    view_y = minimap_rect.y + int((camera.y / WORLD_HEIGHT) * minimap_rect.height)
    pygame.draw.rect(surface, WHITE, (view_x, view_y, view_w, view_h), 1)

    primary_sel = selected_building if selected_building else (selected_units[0] if selected_units else None)
    if primary_sel:
        portrait_rect = pygame.Rect(15, 210, 64, 64)
        pygame.draw.rect(surface, (0, 0, 0), portrait_rect)
        pygame.draw.rect(surface, WOOD_LIGHT, portrait_rect, 2)

        if isinstance(primary_sel, Unit):
            icon = pygame.transform.scale(primary_sel.animations["down"][0], (52, 52))
            surface.blit(icon, (21, 216))
            title = f"{primary_sel.name}" if len(selected_units) == 1 else f"{len(selected_units)} Units Selected"
            surface.blit(font.render(title, True, WHITE), (86, 212))
            surface.blit(small_font.render(f"HP: {primary_sel.hp}/{primary_sel.max_hp}", True, SELECTION_GREEN), (86, 235))
            status_txt = "Phasing (Unstuck)" if primary_sel.ignore_buildings or primary_sel.ignore_units else primary_sel.state.capitalize()
            surface.blit(small_font.render(f"State: {status_txt}", True, (200, 200, 200)), (86, 254))
        elif isinstance(primary_sel, Building):
            icon = pygame.transform.scale(primary_sel.image, (56, 56))
            surface.blit(icon, (19, 214))
            surface.blit(font.render(primary_sel.name, True, WHITE), (86, 212))
            surface.blit(small_font.render(f"HP: {primary_sel.hp}/{primary_sel.max_hp}", True, SELECTION_GREEN), (86, 235))
            if primary_sel.b_type == 'house':
                surface.blit(small_font.render("Adds +5 worker capacity", True, (200, 200, 200)), (86, 254))
                surface.blit(small_font.render(
                    f"Workers: {state.get_worker_count()}/{state.get_worker_capacity()}",
                    True, (200, 200, 200)
                ), (86, 270))
            elif primary_sel.b_type == 'barracks':
                surface.blit(small_font.render("Adds +5 military capacity", True, (200, 200, 200)), (86, 254))
                surface.blit(small_font.render(
                    f"Military: {state.get_military_count()}/{state.get_military_capacity()}",
                    True, (200, 200, 200)
                ), (86, 270))

    slots = get_action_slots(selected_units, selected_building)
    for idx in range(9):
        slot_rect = get_grid_slot_rect(idx)
        pygame.draw.rect(surface, (18, 18, 18), slot_rect)
        pygame.draw.rect(surface, WOOD_LIGHT, slot_rect, 2)

        if slots[idx]:
            label, cost_hint, _ = slots[idx]
            words = label.split(" ")
            for w_i, word in enumerate(words):
                txt_s = small_font.render(word, True, WHITE)
                surface.blit(txt_s, (slot_rect.centerx - txt_s.get_width() // 2, slot_rect.y + 8 + w_i * 14))


__all__ = ['get_action_slots', 'get_grid_slot_rect', 'draw_ui']
