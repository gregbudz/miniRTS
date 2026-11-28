import math
import sys
import traceback

import pygame

from ai import AIController
from config import (
    BUILDING_COSTS,
    BUILDING_STATS,
    FPS,
    INVALID_RED,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SELECTION_GREEN,
    SIDE_PANEL_WIDTH,
    TOP_BAR_HEIGHT,
    WORLD_HEIGHT,
    WORLD_WIDTH,
)
from entities import Building, GameState, Unit
from terrain import Camera, TerrainGrid
from ui import draw_ui, get_action_slots, get_grid_slot_rect


def main():
    try:
        pygame.init()
        screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("YEBA - RTS Sandbox")
        clock = pygame.time.Clock()

        font = pygame.font.SysFont("Arial", 16, bold=True)
        small_font = pygame.font.SysFont("Arial", 12, bold=True)

        terrain = TerrainGrid(WORLD_WIDTH, WORLD_HEIGHT, cell_size=10)
        camera = Camera(WORLD_WIDTH, WORLD_HEIGHT)
        state = GameState(terrain)

        # Frakce 0 ovládá hráč, frakce 1, 2, 3 ovládá AI
        trained_weights = [0.592, 0.868, 0.764, 0.0, 0.549, 1.0, 0.854, 0.882, 0.35, 0.191, 1.0, 0.565, 0.816, 0.761]
        ai_players = [
            AIController(faction_id=1, weights=trained_weights),
            AIController(faction_id=2, weights=trained_weights),
            AIController(faction_id=3, weights=trained_weights),
        ]

        selected_units = []
        selected_building = None
        build_mode = None

        dragging = False
        drag_start = (0, 0)
        minimap_rect = pygame.Rect(15, 50, 190, 140)

        def trigger_action(action_id):
            nonlocal build_mode
            if action_id == "build_house":
                build_mode = 'house'
            elif action_id == "build_barracks":
                build_mode = 'barracks'
            elif action_id == "build_tower":
                build_mode = 'tower'
            elif action_id == "cmd_stop":
                for u in selected_units:
                    u.state = 'idle'
                    u.reset_stuck_tracker()
            elif selected_building:
                if action_id == "train_worker":
                    state.train_unit('worker', selected_building)
                elif action_id == "train_melee":
                    state.train_unit('melee', selected_building)
                elif action_id == "train_range":
                    state.train_unit('range', selected_building)
                elif action_id == "train_healer":
                    state.train_unit('healer', selected_building)
                elif action_id == "train_knight":
                    state.train_unit('knight', selected_building)

        running = True
        while running:
            mx, my = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        build_mode = None
                        selected_units.clear()
                        selected_building = None
                    elif event.key in (pygame.K_F1, pygame.K_F2, pygame.K_F3, pygame.K_F4):
                        faction_id = event.key - pygame.K_F1
                        state.select_faction(faction_id)
                        selected_units.clear()
                        selected_building = None
                        build_mode = None
                        camera.x = int(
                            state.citadel.x - (SCREEN_WIDTH - SIDE_PANEL_WIDTH) / 2
                        )
                        camera.y = int(
                            state.citadel.y - (SCREEN_HEIGHT - TOP_BAR_HEIGHT) / 2
                        )
                    elif event.key == pygame.K_1:
                        build_mode = 'house'
                    elif event.key == pygame.K_2:
                        build_mode = 'barracks'
                    elif event.key == pygame.K_3:
                        build_mode = 'tower'
                    elif event.key == pygame.K_s:
                        for u in selected_units:
                            u.state = 'idle'
                            u.reset_stuck_tracker()
                    elif event.key == pygame.K_w and selected_building:
                        state.train_unit('worker', selected_building)
                    elif event.key == pygame.K_q and selected_building:
                        state.train_unit('melee', selected_building)
                    elif event.key == pygame.K_e and selected_building:
                        state.train_unit('range', selected_building)
                    elif event.key == pygame.K_r and selected_building:
                        state.train_unit('healer', selected_building)
                    elif event.key == pygame.K_t and selected_building:
                        state.train_unit('knight', selected_building)

                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if mx <= SIDE_PANEL_WIDTH:
                        if event.button == 1:
                            if minimap_rect.collidepoint(mx, my):
                                rel_x = (mx - minimap_rect.x) / minimap_rect.width
                                rel_y = (my - minimap_rect.y) / minimap_rect.height
                                camera.x = int(rel_x * WORLD_WIDTH - (SCREEN_WIDTH - SIDE_PANEL_WIDTH) / 2)
                                camera.y = int(rel_y * WORLD_HEIGHT - (SCREEN_HEIGHT - TOP_BAR_HEIGHT) / 2)
                            else:
                                slots = get_action_slots(selected_units, selected_building)
                                for idx in range(9):
                                    if slots[idx] and get_grid_slot_rect(idx).collidepoint(mx, my):
                                        trigger_action(slots[idx][2])
                                        break

                    elif my > TOP_BAR_HEIGHT:
                        wx, wy = camera.screen_to_world(mx, my)

                        if event.button == 1:
                            if build_mode:
                                if state.build_structure(build_mode, wx, wy):
                                    build_mode = None
                            else:
                                dragging = True
                                drag_start = (wx, wy)
                                selected_units.clear()
                                selected_building = None
                                for b in state.buildings:
                                    if (b.x - b.width / 2 <= wx <= b.x + b.width / 2 and
                                            b.y - b.height / 2 <= wy <= b.y + b.height / 2 and
                                            b.faction_id == state.active_faction):
                                        selected_building = b
                                        break

                        elif event.button == 3:
                            build_mode = None
                            clicked_node = next((n for n in state.nodes if math.hypot(n.x - wx, n.y - wy) <= n.radius + 10), None)
                            for i, u in enumerate(selected_units):
                                u.reset_stuck_tracker()
                                if clicked_node and u.u_type == 'worker':
                                    u.target_entity = clicked_node
                                    u.state = 'gather'
                                else:
                                    offset_r = 0 if len(selected_units) == 1 else 28
                                    angle = (2 * math.pi * i) / max(1, len(selected_units))
                                    dest_x = wx + math.cos(angle) * offset_r
                                    dest_y = wy + math.sin(angle) * offset_r
                                    state.assign_unit_move(u, dest_x, dest_y)

                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 1 and dragging:
                        dragging = False
                        wx, wy = camera.screen_to_world(mx, my)
                        x1, y1 = min(drag_start[0], wx), min(drag_start[1], wy)
                        x2, y2 = max(drag_start[0], wx), max(drag_start[1], wy)
                        for u in state.units:
                            if u.faction_id == state.active_faction and (
                                (x1 <= u.x <= x2 and y1 <= u.y <= y2)
                                or math.hypot(u.x - wx, u.y - wy) <= u.radius + 6
                            ):
                                selected_units.append(u)

            if pygame.mouse.get_pressed()[0] and minimap_rect.collidepoint(mx, my):
                rel_x = (mx - minimap_rect.x) / minimap_rect.width
                rel_y = (my - minimap_rect.y) / minimap_rect.height
                camera.x = int(rel_x * WORLD_WIDTH - (SCREEN_WIDTH - SIDE_PANEL_WIDTH) / 2)
                camera.y = int(rel_y * WORLD_HEIGHT - (SCREEN_HEIGHT - TOP_BAR_HEIGHT) / 2)

            camera.update()
            for ai in ai_players:
                if ai.faction_id != state.active_faction:
                    ai.update(state)
            state.step()
            selected_units[:] = [u for u in selected_units if u in state.units]

            screen.blit(terrain.map_surface, (SIDE_PANEL_WIDTH - camera.x, TOP_BAR_HEIGHT - camera.y))

            for n in state.nodes:
                n.draw(screen, camera, small_font)

            for b in state.buildings:
                b.draw(screen, camera, small_font)
                if b == selected_building:
                    sx, sy = camera.apply(b.x, b.y)
                    pygame.draw.rect(
                        screen, SELECTION_GREEN,
                        (int(sx - b.width / 2 - 3), int(sy - b.height / 2 - 3), b.width + 6, b.height + 6), 2
                    )

            for u in state.units:
                if u in selected_units:
                    sx, sy = camera.apply(u.x, u.y)
                    pygame.draw.circle(screen, SELECTION_GREEN, (int(sx), int(sy)), u.radius + 4, 2)
                    if u.path:
                        pts = [(int(sx), int(sy))] + [
                            (int(camera.apply(px, py)[0]), int(camera.apply(px, py)[1])) for px, py in u.path
                        ]
                        if len(pts) >= 2:
                            pygame.draw.lines(screen, (80, 255, 120), False, pts, 1)
                            pygame.draw.circle(screen, (80, 255, 120), pts[-1], 3)
                u.draw(screen, camera)

            if dragging:
                start_sx, start_sy = camera.apply(drag_start[0], drag_start[1])
                rect = pygame.Rect(
                    min(start_sx, mx), min(start_sy, my),
                    abs(mx - start_sx), abs(my - start_sy)
                )
                pygame.draw.rect(screen, SELECTION_GREEN, rect, 1)

            if build_mode and mx > SIDE_PANEL_WIDTH and my > TOP_BAR_HEIGHT:
                wx, wy = camera.screen_to_world(mx, my)
                size = BUILDING_STATS[build_mode][1]
                valid = state.can_place_building(build_mode, wx, wy) and state.can_afford(BUILDING_COSTS[build_mode])
                ghost_col = SELECTION_GREEN if valid else INVALID_RED

                ghost_surf = pygame.Surface((size, size), pygame.SRCALPHA)
                ghost_surf.fill((*ghost_col, 70))
                screen.blit(ghost_surf, (mx - size // 2, my - size // 2))
                pygame.draw.rect(screen, ghost_col, (mx - size // 2, my - size // 2, size, size), 2)

            draw_ui(screen, font, small_font, state, camera, selected_units, selected_building, build_mode)

            pygame.display.flip()
            clock.tick(FPS)

        pygame.quit()
        sys.exit()

    except Exception:
        print("\n--- GAME ERROR ---")
        traceback.print_exc()
        input("\nPress Enter to close the window...")
        pygame.quit()


if __name__ == "__main__":
    main()