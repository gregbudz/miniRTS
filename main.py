import math
import pygame

from config import (
    BUILDING_COSTS,
    BUILDING_STATS,
    FPS,
    GOLD,
    INVALID_RED,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SELECTION_GREEN,
    SIDE_PANEL_WIDTH,
    TOP_BAR_HEIGHT,
    WHITE,
    WORLD_HEIGHT,
    WORLD_WIDTH,
)
from entities import Building, GameState, ResourceNode, Unit
from terrain import Camera, TerrainGrid
from ui import draw_ui, get_action_slots, get_grid_slot_rect


def find_entity_at(state, wx, wy):
    for u in reversed(state.units):
        if math.hypot(u.x - wx, u.y - wy) <= u.radius + 6:
            return u
    for b in reversed(state.buildings):
        if abs(b.x - wx) <= b.width / 2 and abs(b.y - wy) <= b.height / 2:
            return b
    for n in reversed(state.nodes):
        if math.hypot(n.x - wx, n.y - wy) <= n.radius + 6:
            return n
    return None


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Warcraft 2D")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("arial", 15, bold=True)
    small_font = pygame.font.SysFont("arial", 13, bold=True)

    terrain = TerrainGrid(WORLD_WIDTH, WORLD_HEIGHT)
    state = GameState(terrain)
    camera = Camera(WORLD_WIDTH, WORLD_HEIGHT)

    selected_units = []
    selected_building = None
    selected_node = None
    build_mode = None
    guard_mode = False
    drag_start = None
    drag_end = None

    minimap_rect = pygame.Rect(15, 50, 190, 140)

    def center_camera_on(wx, wy):
        view_w = SCREEN_WIDTH - SIDE_PANEL_WIDTH
        view_h = SCREEN_HEIGHT - TOP_BAR_HEIGHT
        camera.x = max(0, min(wx - view_w / 2, WORLD_WIDTH - view_w))
        camera.y = max(0, min(wy - view_h / 2, WORLD_HEIGHT - view_h))

    center_camera_on(state.citadel.x, state.citadel.y)

    def send_workers_to_nearest_resource(r_type):
        matching_nodes = [n for n in state.nodes if n.r_type == r_type and n.amount > 0]
        if not matching_nodes:
            return
        for u in selected_units:
            if u.faction_id == state.active_faction and u.u_type == 'worker' and not u.is_polymorphed:
                nearest = min(matching_nodes, key=lambda n: math.hypot(n.x - u.x, n.y - u.y))
                u.attack_target = None
                u.guard_points = None
                u.target_building = None
                u.target_entity = nearest
                u.state = 'gather'
                u.reset_stuck_tracker()

    def execute_action(action_id):
        nonlocal build_mode, guard_mode
        if not action_id:
            return

        if action_id.startswith("build_"):
            b_type = action_id.replace("build_", "", 1)
            if state.is_building_unlocked(b_type) and state.can_afford(BUILDING_COSTS[b_type]):
                guard_mode = False
                build_mode = None if build_mode == b_type else b_type

        elif action_id == "upgrade_townhall":
            if selected_building and selected_building.faction_id == state.active_faction:
                state.upgrade_townhall(selected_building)

        elif action_id == "upgrade_tower":
            if selected_building and selected_building.faction_id == state.active_faction:
                state.upgrade_tower(selected_building)

        elif action_id.startswith("research_"):
            if selected_building and selected_building.faction_id == state.active_faction and selected_building.b_type == 'blacksmith':
                parts = action_id.split("_")  # research, melee/range, 1/2
                if len(parts) == 3:
                    state.start_blacksmith_research(parts[1], int(parts[2]))

        elif action_id.startswith("train_"):
            u_type = action_id.replace("train_", "", 1)
            if selected_building and selected_building.faction_id == state.active_faction:
                state.train_unit(u_type, selected_building)

        elif action_id == "cmd_stop":
            guard_mode = False
            for u in selected_units:
                if u.faction_id == state.active_faction and not u.is_polymorphed:
                    u.stop_orders()

        elif action_id == "cmd_guard":
            if any(u.faction_id == state.active_faction and not u.is_polymorphed for u in selected_units):
                build_mode = None
                guard_mode = not guard_mode

        elif action_id == "cmd_go_mine":
            send_workers_to_nearest_resource('gold')

        elif action_id == "cmd_go_cut":
            send_workers_to_nearest_resource('wood')

    running = True
    while running:
        mouse_pos = pygame.mouse.get_pos()
        keys = pygame.key.get_pressed()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    build_mode = None
                    guard_mode = False
                    selected_units.clear()
                    selected_building = None
                    selected_node = None

                elif event.key == pygame.K_F1:
                    state.select_faction(0)
                    selected_units.clear()
                    selected_building = None
                    selected_node = None
                    build_mode = None
                    guard_mode = False
                    center_camera_on(state.citadel.x, state.citadel.y)

                elif event.key == pygame.K_F2:
                    state.select_faction(1)
                    selected_units.clear()
                    selected_building = None
                    selected_node = None
                    build_mode = None
                    guard_mode = False
                    center_camera_on(state.citadel.x, state.citadel.y)

                elif event.key == pygame.K_s:
                    execute_action("cmd_stop")

                elif event.key == pygame.K_g:
                    if any(u.faction_id == state.active_faction and u.u_type != 'worker' and not u.is_polymorphed for u in selected_units):
                        execute_action("cmd_guard")

                elif event.key == pygame.K_m:
                    if any(u.faction_id == state.active_faction and u.u_type == 'worker' and not u.is_polymorphed for u in selected_units):
                        execute_action("cmd_go_mine")

                elif event.key == pygame.K_c:
                    if any(u.faction_id == state.active_faction and u.u_type == 'worker' and not u.is_polymorphed for u in selected_units):
                        execute_action("cmd_go_cut")

                elif event.key == pygame.K_u and selected_building:
                    if selected_building.b_type == 'citadel':
                        execute_action("upgrade_townhall")
                    elif selected_building.b_type == 'tower':
                        execute_action("upgrade_tower")

                elif event.key == pygame.K_w and selected_building:
                    execute_action("train_worker")

                elif event.key == pygame.K_q and selected_building:
                    if selected_building.b_type == 'blacksmith':
                        next_m = state.get_faction_upgrades()["melee"] + 1
                        if next_m in (1, 2):
                            execute_action(f"research_melee_{next_m}")
                    else:
                        train_q = {
                            'barracks': 'train_melee',
                            'stables': 'train_knight',
                            'mechanics': 'train_balista',
                            'wizard_tower': 'train_wizard',
                        }
                        if selected_building.b_type in train_q:
                            execute_action(train_q[selected_building.b_type])

                elif event.key == pygame.K_e and selected_building:
                    if selected_building.b_type == 'barracks':
                        execute_action("train_range")
                    elif selected_building.b_type == 'blacksmith':
                        next_r = state.get_faction_upgrades()["range"] + 1
                        if next_r in (1, 2):
                            execute_action(f"research_range_{next_r}")

                elif event.key in (
                    pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4,
                    pygame.K_5, pygame.K_6, pygame.K_7
                ):
                    num_map = {
                        pygame.K_1: "build_house",
                        pygame.K_2: "build_barracks",
                        pygame.K_3: "build_blacksmith",
                        pygame.K_4: "build_tower",
                        pygame.K_5: "build_stables",
                        pygame.K_6: "build_mechanics",
                        pygame.K_7: "build_wizard_tower",
                    }
                    if not selected_building and not selected_units:
                        execute_action(num_map[event.key])

            elif event.type == pygame.MOUSEBUTTONDOWN:
                mx, my = event.pos

                # 1. Minimap click
                if minimap_rect.collidepoint(mx, my):
                    if event.button == 1:
                        rel_x = (mx - minimap_rect.x) / minimap_rect.width
                        rel_y = (my - minimap_rect.y) / minimap_rect.height
                        center_camera_on(rel_x * WORLD_WIDTH, rel_y * WORLD_HEIGHT)
                    continue

                # 2. Left sidebar 3x3 grid click
                if mx < SIDE_PANEL_WIDTH:
                    if event.button == 1:
                        slots = get_action_slots(
                            selected_units,
                            selected_building,
                            has_townhall2=state.has_townhall2(),
                            active_faction=state.active_faction,
                            upgrades=state.get_faction_upgrades(),
                            active_research=state.get_active_research(),
                        )
                        for idx in range(9):
                            if slots[idx] and get_grid_slot_rect(idx).collidepoint(mx, my):
                                execute_action(slots[idx][2])
                                break
                    continue

                # 3. Viewport click
                if my >= TOP_BAR_HEIGHT:
                    wx, wy = camera.screen_to_world(mx, my)

                    if event.button == 1:
                        if build_mode:
                            if state.build_structure(build_mode, wx, wy):
                                if not (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]):
                                    build_mode = None
                        elif guard_mode:
                            for u in selected_units:
                                if u.faction_id == state.active_faction and not u.is_polymorphed:
                                    state.assign_unit_guard(u, wx, wy)
                            guard_mode = False
                        else:
                            drag_start = (mx, my)
                            drag_end = (mx, my)

                    elif event.button == 3:
                        if build_mode or guard_mode:
                            build_mode = None
                            guard_mode = False
                        elif selected_units:
                            target = find_entity_at(state, wx, wy)
                            if isinstance(target, ResourceNode):
                                state.assign_workers_to_resource(selected_units, target)
                                non_workers = [
                                    u for u in selected_units
                                    if u.faction_id == state.active_faction and u.u_type != 'worker' and not u.is_polymorphed
                                ]
                                for i, u in enumerate(non_workers):
                                    offset_x = ((i % 3) - 1) * 26
                                    offset_y = ((i // 3) - 1) * 26
                                    state.assign_unit_move(u, wx + offset_x, wy + offset_y)
                            else:
                                for i, u in enumerate(selected_units):
                                    if u.faction_id != state.active_faction or u.is_polymorphed:
                                        continue
                                    u.attack_target = None
                                    u.guard_points = None
                                    u.target_building = None
                                    if (
                                        isinstance(target, Building)
                                        and target.faction_id == u.faction_id
                                        and target.is_under_construction
                                        and u.u_type == 'worker'
                                    ):
                                        state.assign_unit_build(u, target)
                                    elif (
                                        isinstance(target, (Unit, Building))
                                        and target.faction_id != u.faction_id
                                        and u.damage > 0
                                    ):
                                        u.attack_target = target
                                        state.assign_unit_move(u, target.x, target.y)
                                    else:
                                        offset_x = ((i % 3) - 1) * 26
                                        offset_y = ((i // 3) - 1) * 26
                                        state.assign_unit_move(u, wx + offset_x, wy + offset_y)

            elif event.type == pygame.MOUSEMOTION:
                if drag_start:
                    drag_end = event.pos

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 and drag_start:
                    x1, y1 = drag_start
                    x2, y2 = event.pos
                    drag_start = None
                    drag_end = None

                    if math.hypot(x2 - x1, y2 - y1) < 8:
                        wx, wy = camera.screen_to_world(x2, y2)
                        clicked = find_entity_at(state, wx, wy)
                        if isinstance(clicked, Unit):
                            selected_units = [clicked]
                            selected_building = None
                            selected_node = None
                            build_mode = None
                            guard_mode = False
                        elif isinstance(clicked, Building):
                            selected_building = clicked
                            selected_units.clear()
                            selected_node = None
                            build_mode = None
                            guard_mode = False
                        elif isinstance(clicked, ResourceNode) and clicked.r_type == 'gold':
                            selected_node = clicked
                            selected_units.clear()
                            selected_building = None
                            build_mode = None
                            guard_mode = False
                        else:
                            selected_units.clear()
                            selected_building = None
                            selected_node = None
                    else:
                        wx1, wy1 = camera.screen_to_world(min(x1, x2), min(y1, y2))
                        wx2, wy2 = camera.screen_to_world(max(x1, x2), max(y1, y2))
                        picked = [
                            u for u in state.units
                            if u.faction_id == state.active_faction and wx1 <= u.x <= wx2 and wy1 <= u.y <= wy2
                        ]
                        if not picked:
                            picked = [
                                u for u in state.units
                                if wx1 <= u.x <= wx2 and wy1 <= u.y <= wy2
                            ]
                        if picked:
                            selected_units = picked
                            selected_building = None
                            selected_node = None
                            build_mode = None
                            guard_mode = False

        camera.update()
        state.step()

        selected_units = [u for u in selected_units if u in state.units]
        if selected_building not in state.buildings:
            selected_building = None
        if selected_node not in state.nodes:
            selected_node = None
        if not any(u.faction_id == state.active_faction and not u.is_polymorphed for u in selected_units):
            guard_mode = False

        # --- RENDER ---
        screen.fill((20, 20, 20))
        view_w = SCREEN_WIDTH - SIDE_PANEL_WIDTH
        view_h = SCREEN_HEIGHT - TOP_BAR_HEIGHT
        view_rect = pygame.Rect(int(camera.x), int(camera.y), view_w, view_h)
        screen.blit(terrain.map_surface, (SIDE_PANEL_WIDTH, TOP_BAR_HEIGHT), view_rect)

        for n in state.nodes:
            n.draw(screen, camera, small_font)

        for b in state.buildings:
            b.draw(screen, camera, small_font)

        for du in state.dying_units:
            du.draw(screen, camera)

        for u in state.units:
            u.draw(screen, camera)

        for proj in state.projectiles:
            proj.draw(screen, camera)

        for eff in state.effects:
            eff.draw(screen, camera)

        # Selection rings + Guard patrol route line
        if selected_building:
            sx, sy = camera.apply(selected_building.x, selected_building.y)
            sel_col = SELECTION_GREEN if selected_building.faction_id == state.active_faction else INVALID_RED
            r = pygame.Rect(
                int(sx - selected_building.width / 2 - 4),
                int(sy - selected_building.height / 2 - 4),
                selected_building.width + 8,
                selected_building.height + 8,
            )
            pygame.draw.rect(screen, sel_col, r, 2)

        if selected_node:
            sx, sy = camera.apply(selected_node.x, selected_node.y)
            r = pygame.Rect(
                int(sx - selected_node.width / 2 - 4),
                int(sy - selected_node.height / 2 - 4),
                selected_node.width + 8,
                selected_node.height + 8,
            )
            pygame.draw.rect(screen, GOLD, r, 2)

        for u in selected_units:
            sx, sy = camera.apply(u.x, u.y)
            sel_col = SELECTION_GREEN if u.faction_id == state.active_faction else INVALID_RED
            pygame.draw.circle(screen, sel_col, (int(sx), int(sy)), u.radius + 5, 2)
            if getattr(u, "guard_points", None) is not None and not u.is_polymorphed:
                ax, ay = camera.apply(*u.guard_points[0])
                bx, by = camera.apply(*u.guard_points[1])
                pygame.draw.line(screen, (90, 210, 255), (int(ax), int(ay)), (int(bx), int(by)), 1)
                pygame.draw.circle(screen, (90, 210, 255), (int(ax), int(ay)), 4)
                pygame.draw.circle(screen, (90, 210, 255), (int(bx), int(by)), 4)

        if drag_start and drag_end:
            rx = min(drag_start[0], drag_end[0])
            ry = min(drag_start[1], drag_end[1])
            rw = abs(drag_end[0] - drag_start[0])
            rh = abs(drag_end[1] - drag_start[1])
            pygame.draw.rect(screen, SELECTION_GREEN, (rx, ry, rw, rh), 2)

        # Ghost preview for building placement
        if build_mode and mouse_pos[0] >= SIDE_PANEL_WIDTH and mouse_pos[1] >= TOP_BAR_HEIGHT:
            wx, wy = camera.screen_to_world(*mouse_pos)
            size = BUILDING_STATS[build_mode][1]
            valid = state.can_place_building(build_mode, wx, wy)
            col = SELECTION_GREEN if valid else INVALID_RED
            sx, sy = camera.apply(wx, wy)
            ghost_rect = pygame.Rect(int(sx - size / 2), int(sy - size / 2), size, size)
            ghost_surf = pygame.Surface((size, size), pygame.SRCALPHA)
            ghost_surf.fill((*col, 95))
            screen.blit(ghost_surf, ghost_rect.topleft)
            pygame.draw.rect(screen, col, ghost_rect, 2)

        draw_ui(screen, font, small_font, state, camera, selected_units, selected_building, build_mode, selected_node=selected_node)

        if guard_mode:
            banner = small_font.render("GUARD MODE: Left-click destination point on map (ESC / Right-click to cancel)", True, WHITE)
            pygame.draw.rect(surface, (20, 45, 75), (SIDE_PANEL_WIDTH + 14, TOP_BAR_HEIGHT + 8, banner.get_width() + 16, 24), border_radius=4)
            screen.blit(banner, (SIDE_PANEL_WIDTH + 22, TOP_BAR_HEIGHT + 12))

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()