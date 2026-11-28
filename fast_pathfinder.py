from pathfinding.core.diagonal_movement import DiagonalMovement
from pathfinding.core.grid import Grid as PyPathGrid
from pathfinding.finder.a_star import AStarFinder

from terrain import Pathfinder

MAX_CACHED_PATHS = 4000


class FastPathfinder(Pathfinder):
    """
    Stejné výsledky jako Pathfinder z terrain.py, jen rychleji:

    1. Mřížka knihovny `pathfinding` se nestaví při každém volání (12 500 uzlů),
       ale jednou po každé změně budov a před každým hledáním se jen vyčistí.
    2. Cesty se cachují podle (startovní buňka, cílová buňka). A* je deterministický,
       takže stejná dvojice buněk vždy dá stejnou cestu. Cache se maže při každé
       změně dynamické mřížky (stavba nebo zničení budovy).
    """

    def __init__(self, terrain, nav_cell_size=20):
        super().__init__(terrain, nav_cell_size)
        self._grid = None
        self._path_cache = {}

    def rebuild_dynamic_grid(self, buildings):
        super().rebuild_dynamic_grid(buildings)
        self._grid = None          # průchodnost se změnila, mřížku je třeba postavit znovu
        self._path_cache.clear()

    def _fresh_grid(self):
        matrix = [
            [self.nav_grid[gx][gy] for gx in range(self.cols)]
            for gy in range(self.rows)
        ]
        return PyPathGrid(matrix=matrix)

    def _acquire_grid(self):
        if self._grid is None:
            self._grid = self._fresh_grid()
            return self._grid
        try:
            self._grid.cleanup()
        except AttributeError:     # verze knihovny bez cleanup(): pomalejší, ale správná cesta
            self._grid = self._fresh_grid()
        return self._grid

    def find_path(self, start_wx, start_wy, goal_wx, goal_wy):
        sgx, sgy = self.world_to_grid(start_wx, start_wy)
        ggx, ggy = self.world_to_grid(goal_wx, goal_wy)

        sgx, sgy = self._find_nearest_walkable_cell(sgx, sgy)
        ggx, ggy = self._find_nearest_walkable_cell(ggx, ggy)

        if (sgx, sgy) == (ggx, ggy):
            return [(goal_wx, goal_wy)]

        key = (sgx, sgy, ggx, ggy)
        points = self._path_cache.get(key)
        if points is None:
            grid = self._acquire_grid()
            start = grid.node(sgx, sgy)
            end = grid.node(ggx, ggy)
            finder = AStarFinder(diagonal_movement=DiagonalMovement.always)
            path, _ = finder.find_path(start, end, grid)
            half = self.cell_size * 0.5
            points = tuple(
                (x * self.cell_size + half, y * self.cell_size + half) for x, y in path
            )
            if len(self._path_cache) >= MAX_CACHED_PATHS:
                self._path_cache.clear()
            self._path_cache[key] = points

        if not points:
            return [(goal_wx, goal_wy)]

        waypoints = list(points)   # jednotky z cesty odebírají (pop), proto vždy nový seznam
        if (ggx, ggy) == self.world_to_grid(goal_wx, goal_wy):
            waypoints[-1] = (goal_wx, goal_wy)
        return waypoints