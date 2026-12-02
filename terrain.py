from collections import deque
import math
import os

import pygame

from config import (
    BLACK,
    EFFECTS_DIR,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SCALE_X,
    SCALE_Y,
    SIDE_PANEL_WIDTH,
    STRUCTURES_DIR,
    TOP_BAR_HEIGHT
)

from pathfinding.core.diagonal_movement import DiagonalMovement
from pathfinding.core.grid import Grid as PyPathGrid
from pathfinding.finder.a_star import AStarFinder

HAS_EXT_PATHFINDING = True


def _find_grass_texture_path():
    candidates = [
        os.path.join(STRUCTURES_DIR, "Grass.png"),
        os.path.join(EFFECTS_DIR, "Grass.png"),
        "Grass.png",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


class TerrainGrid:
    def __init__(self, world_w, world_h, cell_size=10):
        self.world_w = world_w
        self.world_h = world_h
        self.cell_size = cell_size
        self.cols = world_w // cell_size
        self.rows = world_h // cell_size

        self.walkable = [[True for _ in range(self.rows)] for _ in range(self.cols)]
        self.map_surface = pygame.Surface((world_w, world_h))
        self.minimap_surface = pygame.Surface((190, 140))

        self._build_terrain()

    def _build_terrain(self):
        self.walkable = [[True for _ in range(self.rows)] for _ in range(self.cols)]

        raw_grid = pygame.Surface((self.cols, self.rows))
        temp = pygame.Surface((900, 870))
        temp.fill((255, 255, 255))
        border_pts = [
            (80, 90), (180, 50), (280, 70), (390, 20), (490, 60), (630, 35),
            (760, 70), (800, 190), (720, 290), (660, 390), (750, 460), (690, 570),
            (840, 680), (880, 780), (820, 830), (560, 810), (320, 800), (220, 850),
            (80, 840), (55, 720), (140, 580), (140, 480), (60, 430), (140, 320),
            (150, 230), (70, 160)
        ]
        islands = [
            [(310, 115), (345, 135), (355, 195), (325, 225), (285, 200), (285, 145)],
            [(480, 145), (525, 180), (505, 225), (540, 260), (515, 315), (465, 285), (455, 230), (435, 190)],
            [(265, 415), (315, 465), (345, 525), (320, 565), (230, 575), (225, 510)],
            [(490, 385), (525, 465), (560, 530), (540, 580), (490, 580), (480, 505), (500, 440)],
            [(325, 615), (430, 615), (475, 675), (465, 735), (400, 755), (340, 740), (320, 680)]
        ]
        pygame.draw.polygon(temp, BLACK, border_pts, 8)
        for poly in islands:
            pygame.draw.polygon(temp, BLACK, poly, 6)
        pygame.transform.scale(temp, (self.cols, self.rows), raw_grid)

        is_wall = [[False for _ in range(self.rows)] for _ in range(self.cols)]
        for gx in range(self.cols):
            for gy in range(self.rows):
                r, g, b, _ = raw_grid.get_at((gx, gy))
                if r < 65 and g < 65 and b < 65:
                    is_wall[gx][gy] = True

        thick_wall = [[is_wall[x][y] for y in range(self.rows)] for x in range(self.cols)]
        for gx in range(1, self.cols - 1):
            for gy in range(1, self.rows - 1):
                if is_wall[gx][gy]:
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            thick_wall[gx + dx][gy + dy] = True

        visited = [[False for _ in range(self.rows)] for _ in range(self.cols)]
        start_gx = int((130 * SCALE_X) // self.cell_size)
        start_gy = int((115 * SCALE_Y) // self.cell_size)

        queue = deque([(start_gx, start_gy)])
        visited[start_gx][start_gy] = True

        while queue:
            cx, cy = queue.popleft()
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < self.cols and 0 <= ny < self.rows:
                    if not visited[nx][ny] and not thick_wall[nx][ny]:
                        visited[nx][ny] = True
                        queue.append((nx, ny))

        self.walkable = visited

        small_visual = pygame.Surface((self.cols, self.rows))
        terrain_overlay = pygame.Surface((self.cols, self.rows), pygame.SRCALPHA)
        for gx in range(self.cols):
            for gy in range(self.rows):
                orig_col = raw_grid.get_at((gx, gy))
                if thick_wall[gx][gy]:
                    small_visual.set_at((gx, gy), (20, 20, 22))
                    terrain_overlay.set_at((gx, gy), (20, 20, 22, 255))
                elif not self.walkable[gx][gy]:
                    small_visual.set_at((gx, gy), (55, 58, 62))
                    terrain_overlay.set_at((gx, gy), (55, 58, 62, 255))
                else:
                    terrain_overlay.set_at((gx, gy), (0, 0, 0, 0))
                    if orig_col.r > 220 and orig_col.g > 220 and orig_col.b > 220:
                        small_visual.set_at((gx, gy), (48, 120, 48))
                    else:
                        small_visual.set_at((gx, gy), orig_col)

        self.map_surface.fill((48, 120, 48))
        grass_path = _find_grass_texture_path()
        if grass_path is not None:
            tile = pygame.image.load(grass_path)
            tile_width = max(1, tile.get_width())
            tile_height = max(1, tile.get_height())
            for x in range(0, self.world_w, tile_width):
                for y in range(0, self.world_h, tile_height):
                    self.map_surface.blit(tile, (x, y))

        scaled_overlay = pygame.transform.smoothscale(
            terrain_overlay, (self.world_w, self.world_h)
        )
        self.map_surface.blit(scaled_overlay, (0, 0))
        pygame.transform.smoothscale(small_visual, (190, 140), self.minimap_surface)

    def is_point_walkable(self, wx, wy):
        gx = int(wx // self.cell_size)
        gy = int(wy // self.cell_size)
        if 0 <= gx < self.cols and 0 <= gy < self.rows:
            return self.walkable[gx][gy]
        return False

    def is_circle_walkable(self, wx, wy, radius):
        if not self.is_point_walkable(wx, wy):
            return False
        for i in range(8):
            angle = i * (math.pi / 4)
            px = wx + math.cos(angle) * radius
            py = wy + math.sin(angle) * radius
            if not self.is_point_walkable(px, py):
                return False
        return True

    def is_rect_walkable(self, wx, wy, width, height):
        x1 = int((wx - width / 2) // self.cell_size)
        y1 = int((wy - height / 2) // self.cell_size)
        x2 = int((wx + width / 2) // self.cell_size)
        y2 = int((wy + height / 2) // self.cell_size)

        if x1 < 0 or y1 < 0 or x2 >= self.cols or y2 >= self.rows:
            return False

        for gx in range(x1, x2 + 1):
            for gy in range(y1, y2 + 1):
                if not self.walkable[gx][gy]:
                    return False
        return True


class Pathfinder:
    """Thin wrapper around the external pathfinding library."""

    def __init__(self, terrain: TerrainGrid, nav_cell_size=20):
        self.terrain = terrain
        self.cell_size = nav_cell_size
        self.cols = terrain.world_w // nav_cell_size
        self.rows = terrain.world_h // nav_cell_size
        self.clearance = 18

        self.static_grid = [[True for _ in range(self.rows)] for _ in range(self.cols)]
        self._bake_static_terrain()
        self.nav_grid = [row[:] for row in self.static_grid]

    def _bake_static_terrain(self):
        for gx in range(self.cols):
            for gy in range(self.rows):
                wx = gx * self.cell_size + self.cell_size * 0.5
                wy = gy * self.cell_size + self.cell_size * 0.5
                self.static_grid[gx][gy] = self.terrain.is_circle_walkable(wx, wy, self.clearance)

    def rebuild_dynamic_grid(self, buildings):
        self.nav_grid = [row[:] for row in self.static_grid]
        pad = 4
        for b in buildings:
            b_radius = getattr(b, "collision_radius", max(b.width, b.height) * 0.5)
            block_r = b_radius + pad
            x1 = max(0, int((b.x - block_r) // self.cell_size))
            y1 = max(0, int((b.y - block_r) // self.cell_size))
            x2 = min(self.cols - 1, int((b.x + block_r) // self.cell_size))
            y2 = min(self.rows - 1, int((b.y + block_r) // self.cell_size))
            for gx in range(x1, x2 + 1):
                for gy in range(y1, y2 + 1):
                    cx, cy = self.grid_to_world(gx, gy)
                    if math.hypot(cx - b.x, cy - b.y) <= block_r + self.cell_size * 0.35:
                        self.nav_grid[gx][gy] = False

    def world_to_grid(self, wx, wy):
        gx = max(0, min(self.cols - 1, int(wx // self.cell_size)))
        gy = max(0, min(self.rows - 1, int(wy // self.cell_size)))
        return gx, gy

    def grid_to_world(self, gx, gy):
        return (
            gx * self.cell_size + self.cell_size * 0.5,
            gy * self.cell_size + self.cell_size * 0.5,
        )

    def _find_nearest_walkable_cell(self, gx, gy, max_radius=18):
        if self.nav_grid[gx][gy]:
            return gx, gy
        best = None
        best_dist = float('inf')
        for r in range(1, max_radius + 1):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if abs(dx) != r and abs(dy) != r:
                        continue
                    nx, ny = gx + dx, gy + dy
                    if 0 <= nx < self.cols and 0 <= ny < self.rows and self.nav_grid[nx][ny]:
                        d = dx * dx + dy * dy
                        if d < best_dist:
                            best_dist = d
                            best = (nx, ny)
            if best is not None:
                return best
        return gx, gy

    def find_path(self, start_wx, start_wy, goal_wx, goal_wy):
        sgx, sgy = self.world_to_grid(start_wx, start_wy)
        ggx, ggy = self.world_to_grid(goal_wx, goal_wy)

        sgx, sgy = self._find_nearest_walkable_cell(sgx, sgy)
        ggx, ggy = self._find_nearest_walkable_cell(ggx, ggy)

        if (sgx, sgy) == (ggx, ggy):
            return [(goal_wx, goal_wy)]

        grid_matrix = [
            [self.nav_grid[gx][gy] for gx in range(self.cols)]
            for gy in range(self.rows)
        ]
        grid = PyPathGrid(matrix=grid_matrix)
        start = grid.node(sgx, sgy)
        end = grid.node(ggx, ggy)

        finder = AStarFinder(diagonal_movement=DiagonalMovement.always)
        path, _ = finder.find_path(start, end, grid)

        if not path:
            return [(goal_wx, goal_wy)]

        waypoints = [(x * self.cell_size + self.cell_size * 0.5, y * self.cell_size + self.cell_size * 0.5) for x, y in path]
        if waypoints and (ggx, ggy) == self.world_to_grid(goal_wx, goal_wy):
            waypoints[-1] = (goal_wx, goal_wy)
        return waypoints


class Camera:
    def __init__(self, width, height, screen_w=SCREEN_WIDTH, screen_h=SCREEN_HEIGHT):
        self.x = 0
        self.y = 0
        self.max_width = width
        self.max_height = height
        self.screen_w = screen_w
        self.screen_h = screen_h

    def update(self):
        mouse_x, mouse_y = pygame.mouse.get_pos()
        edge_margin = 25
        scroll_speed = 14

        if mouse_x > SIDE_PANEL_WIDTH and mouse_y > TOP_BAR_HEIGHT:
            if mouse_x < SIDE_PANEL_WIDTH + edge_margin:
                self.x -= scroll_speed
            elif mouse_x > self.screen_w - edge_margin:
                self.x += scroll_speed

            if mouse_y < TOP_BAR_HEIGHT + edge_margin:
                self.y -= scroll_speed
            elif mouse_y > self.screen_h - edge_margin:
                self.y += scroll_speed

        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT]:
            self.x -= scroll_speed
        if keys[pygame.K_RIGHT]:
            self.x += scroll_speed
        if keys[pygame.K_UP]:
            self.y -= scroll_speed
        if keys[pygame.K_DOWN]:
            self.y += scroll_speed

        viewport_w = self.screen_w - SIDE_PANEL_WIDTH
        viewport_h = self.screen_h - TOP_BAR_HEIGHT

        self.x = max(0, min(self.x, self.max_width - viewport_w))
        self.y = max(0, min(self.y, self.max_height - viewport_h))

    def apply(self, x, y):
        return x - self.x + SIDE_PANEL_WIDTH, y - self.y + TOP_BAR_HEIGHT

    def screen_to_world(self, sx, sy):
        return sx - SIDE_PANEL_WIDTH + self.x, sy - TOP_BAR_HEIGHT + self.y