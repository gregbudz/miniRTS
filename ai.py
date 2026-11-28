import csv
import json
import math
import os
import random
import statistics
from collections import Counter
from multiprocessing import Pool, cpu_count

"""os.environ.setdefault("SDL_VIDEODRIVER", "dummy")"""
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from config import (BARRACKS_UNIT_CAPACITY, BUILDING_COSTS, BUILDING_INFLUENCE_RADIUS, UNIT_COSTS,
                    WORLD_HEIGHT, WORLD_WIDTH)
from entities import GameState
from fast_pathfinder import FastPathfinder
from terrain import TerrainGrid

NUM_GENES = 14
GENE_MIN, GENE_MAX = 0.0, 1.0


def random_chromosome(rng=random):
    return [rng.uniform(0.05, 1.0) for _ in range(NUM_GENES)]


class AIController:
    """
    AI řízená vektorem 14 vah v rozsahu 0-1.

    Ekonomika:
    [0] priorita dřeva, [1] kamene, [2] zlata
    [3] stavba House, [4] stavba Barracks, [5] stavba Tower
    [6] pravděpodobnost tréninku Worker
    [7] pravděpodobnost tréninku Melee/Knight
    [8] pravděpodobnost tréninku Range/Healer (nezávisle na [7])
    Útok:
    [9]  práh velikosti armády pro útok (5 až 18 jednotek)
    [13] opatrnost při výběru cíle: 0 = vždy nejbližší citadela,
         víc = vyhýbá se citadelám se silnou armádou
    Poměr a obrana:
    [10] cílový podíl dělníků v populaci (20 % až 90 %)
    [11] poloměr, ve kterém nepřátelská armáda spouští obranu (250 až 850)
    [12] jaká část armády DOMA se při hrozbě stahuje bránit (30 % až 100 %);
         útočný oddíl u nepřátelské základny se nestahuje
    """
    MAX_HOUSES = 8
    MAX_BARRACKS = 3
    MAX_TOWERS = 4

    RALLY_DISTANCE = 170      # kde se armáda drží kolem citadely
    RALLY_TRIGGER = 260       # od jaké vzdálenosti se jednotka vrací domů
    DEFENSE_ARRIVE = 150      # jednotka blíž než tohle k hrozbě už je na místě
    RAID_DISTANCE = 220       # osamělý nepřítel blíž než tohle k budově už je hrozba
    TOWER_AVOID_RADIUS = 300  # dělníci netěží u zdrojů v dosahu nepřátelské věže

    def __init__(self, faction_id: int, weights: list[float] = None):
        self.faction_id = faction_id
        if weights is None:
            self.weights = random_chromosome()
        else:
            w = list(weights) + [0.5] * (NUM_GENES - len(weights))  # starší kratší chromozomy
            self.weights = [max(GENE_MIN, min(GENE_MAX, x)) for x in w[:NUM_GENES]]

        self.decision_interval = 30
        self.tick_counter = random.randint(0, self.decision_interval - 1)

    def update(self, state: GameState):
        self.tick_counter += 1
        if self.tick_counter < self.decision_interval:
            return
        self.tick_counter = 0

        citadel = state.factions[self.faction_id]["citadel"]
        if citadel not in state.buildings or citadel.hp <= 0:
            return

        prev_faction = state.active_faction
        state.select_faction(self.faction_id)
        try:
            threat = self._detect_threat(state)
            self._manage_workers(state)
            self._manage_economy_and_building(state, citadel, threat)
            self._manage_military(state, citadel, threat)
        finally:
            state.select_faction(prev_faction)

    # ---------------- hrozba (vzdálenost nepřátel) ----------------
    def _detect_threat(self, state: GameState):
        """
        Vrátí (x, y, počet) nejbližší nepřátelské vojenské skupiny v obranném poloměru
        od kterékoli z mých budov, jinak None. Souřadnice míří na nepřítele nejbližšího
        k mým budovám.
        """
        radius = 250 + self.weights[11] * 600
        mine = [b for b in state.buildings if b.faction_id == self.faction_id]
        if not mine:
            return None

        closest = None
        closest_d = None
        count = 0
        for u in state.units:
            if u.faction_id == self.faction_id or u.u_type == 'worker':
                continue
            d = min(math.hypot(u.x - b.x, u.y - b.y) for b in mine)
            if d <= radius:
                count += 1
                if closest_d is None or d < closest_d:
                    closest, closest_d = u, d

        if closest is None:
            return None
        # jeden zatoulaný voják, který není u mých budov, hrozba není
        if count < 2 and closest_d > self.RAID_DISTANCE:
            return None
        return (closest.x, closest.y, count)

    # ---------------- dělníci ----------------
    def _manage_workers(self, state: GameState):
        my_workers = [u for u in state.units if u.faction_id == self.faction_id and u.u_type == 'worker']
        res = state.resources

        resource_scores = {
            'wood': self.weights[0] / (res['wood'] + 10),
            'stone': self.weights[1] / (res['stone'] + 10),
            'gold': self.weights[2] / (res['gold'] + 10),
        }
        preferred_type = max(resource_scores, key=resource_scores.get)

        enemy_towers = [
            b for b in state.buildings
            if b.b_type == 'tower' and b.faction_id != self.faction_id and b.hp > 0
        ]

        def is_safe(node):
            return all(
                math.hypot(node.x - t.x, node.y - t.y) > self.TOWER_AVOID_RADIUS
                for t in enemy_towers
            )

        safe_nodes = [n for n in state.nodes if n.amount > 0 and is_safe(n)]

        for w in my_workers:
            # těžící dělník, jehož zdroj se ocitl v dosahu nepřátelské věže, ustoupí
            if (w.state == 'gather' and hasattr(w.target_entity, 'r_type')
                    and not is_safe(w.target_entity)):
                w.reset_stuck_tracker()
                w.target_entity = None
                w.state = 'idle'
            if w.state != 'idle':
                continue
            # i záložní výběr jde jen přes bezpečné uzly; když žádný není, dělník počká
            candidates = [n for n in safe_nodes if n.r_type == preferred_type] or safe_nodes
            if candidates:
                target_node = min(candidates, key=lambda n: math.hypot(n.x - w.x, n.y - w.y))
                w.reset_stuck_tracker()
                w.target_entity = target_node
                w.state = 'gather'

    # ---------------- ekonomika a stavba ----------------
    def _manage_economy_and_building(self, state: GameState, citadel, threat):
        my_buildings = [b for b in state.buildings if b.faction_id == self.faction_id]
        houses = [b for b in my_buildings if b.b_type == 'house']
        barracks = [b for b in my_buildings if b.b_type == 'barracks']
        towers = [b for b in my_buildings if b.b_type == 'tower']

        worker_cnt = state.get_worker_count(self.faction_id)
        worker_cap = state.get_worker_capacity(self.faction_id)
        mil_cnt = state.get_military_count(self.faction_id)
        mil_cap = state.get_military_capacity(self.faction_id)

        # 1) Stavba budov: vyhodnocuje se před tréninkem vojáků a bez 50% umělé brzdy,
        # aby armáda nevyžrala suroviny dřív, než vyroste infrastruktura.
        options = []
        if len(houses) < self.MAX_HOUSES:
            need = 1.8 if worker_cnt >= worker_cap - 1 else 0.6
            options.append(('house', self.weights[3] * need))
        if len(barracks) < self.MAX_BARRACKS:
            need = 2.0 if len(barracks) == 0 else (1.0 if mil_cnt >= mil_cap - 2 else 0.4)
            options.append(('barracks', self.weights[4] * need))
        if len(towers) < self.MAX_TOWERS:
            need = 1.8 if threat else 0.5
            options.append(('tower', self.weights[5] * need))

        options = [(t, s) for t, s in options if s > 0 and state.can_afford(BUILDING_COSTS[t])]
        if options:
            b_type = random.choices([t for t, _ in options], weights=[s for _, s in options])[0]
            pos = self._find_build_spot(state, citadel, b_type)
            if pos:
                state.build_structure(b_type, pos[0], pos[1])

        # 2) Poměr dělníků a armády: pod cílovým podílem se víc cvičí dělníci,
        # nad ním víc armáda. Při hrozbě se armáda cvičí vždy naplno.
        total = worker_cnt + mil_cnt
        worker_share = worker_cnt / total if total else 0.0
        target_share = 0.2 + 0.7 * self.weights[10]
        need_workers = worker_share < target_share

        worker_p = self.weights[6] * (1.0 if need_workers else 0.2)
        army_mult = 1.0 if (not need_workers or threat) else 0.3

        if worker_cnt < worker_cap and houses and random.random() < worker_p:
            state.train_unit('worker', random.choice(houses))

        if barracks:
            for b in barracks:
                if state.get_military_count(self.faction_id) >= state.get_military_capacity(self.faction_id):
                    break
                if random.random() < self.weights[7] * army_mult:
                    u_type = 'knight' if state.can_afford(UNIT_COSTS['knight']) else 'melee'
                    state.train_unit(u_type, b)
                if random.random() < self.weights[8] * army_mult:
                    cnt = state.get_military_count(self.faction_id)
                    u_type = 'healer' if (cnt > 3 and random.random() < 0.3) else 'range'
                    state.train_unit(u_type, b)

    def _find_build_spot(self, state: GameState, citadel, b_type: str):
        # věže se stavějí ke směru, odkud přijde nepřítel (±30° od náhodné nepřátelské citadely)
        toward = None
        if b_type == 'tower':
            enemies = [
                b for b in state.buildings
                if b.b_type == 'citadel' and b.faction_id != self.faction_id and b.hp > 0
            ]
            if enemies:
                toward = random.choice(enemies)

        for attempt in range(15):
            dist = random.uniform(110, BUILDING_INFLUENCE_RADIUS - 40)
            if toward is not None and attempt < 10:
                base = math.atan2(toward.y - citadel.y, toward.x - citadel.x)
                angle = base + math.radians(random.uniform(-30, 30))
            else:
                angle = random.uniform(0, 2 * math.pi)
            bx = citadel.x + math.cos(angle) * dist
            by = citadel.y + math.sin(angle) * dist
            if state.can_place_building(b_type, bx, by):
                return (bx, by)
        return None

    # ---------------- armáda ----------------
    def _manage_military(self, state: GameState, citadel, threat):
        army = [u for u in state.units if u.faction_id == self.faction_id and u.u_type != 'worker']
        if not army:
            return

        enemy_citadels = [
            b for b in state.buildings
            if b.b_type == 'citadel' and b.faction_id != self.faction_id and b.hp > 0
        ]

        # 1) Obrana stahuje jen jednotky doma. Oddíl u nepřátelské základny pracuje dál.
        defenders = []
        if threat:
            defenders = self._defend(state, citadel, army, threat, enemy_citadels)
        defender_ids = {id(u) for u in defenders}
        free_army = [u for u in army if id(u) not in defender_ids]

        if not enemy_citadels or not free_army:
            return

        # 2) Útok, když je armáda dost velká (minimálně 5 jednotek, aby AI neposílala osamělé sebevrahy)
        attack_threshold = 5 + int(self.weights[9] * 13)
        if len(army) >= attack_threshold:
            target = self._choose_attack_target(state, citadel, enemy_citadels)
            for i, u in enumerate(free_army):
                if u.state == 'idle':
                    angle = (2 * math.pi * i) / len(free_army)
                    state.assign_unit_move(
                        u,
                        target.x + math.cos(angle) * 60,
                        target.y + math.sin(angle) * 60,
                    )
            return

        # 3) Armáda je malá: drží se u základny (jednotky bojující u nepřítele se nestahují)
        for i, u in enumerate(free_army):
            if u.state != 'idle':
                continue
            if math.hypot(u.x - citadel.x, u.y - citadel.y) <= self.RALLY_TRIGGER:
                continue
            if min(math.hypot(u.x - c.x, u.y - c.y) for c in enemy_citadels) < 300:
                continue
            angle = (2 * math.pi * i) / len(free_army)
            state.assign_unit_move(
                u,
                citadel.x + math.cos(angle) * self.RALLY_DISTANCE,
                citadel.y + math.sin(angle) * self.RALLY_DISTANCE,
            )

    def _choose_attack_target(self, state: GameState, citadel, enemy_citadels):
        """Skóre = vzdálenost * (1 + opatrnost * síla armády nepřítele / 5). Nižší je lepší."""
        enemy_army = Counter(
            u.faction_id for u in state.units
            if u.faction_id != self.faction_id and u.u_type != 'worker'
        )
        caution = self.weights[13]
        return min(
            enemy_citadels,
            key=lambda c: math.hypot(c.x - citadel.x, c.y - citadel.y)
            * (1.0 + caution * enemy_army[c.faction_id] / 5.0),
        )

    def _defend(self, state: GameState, citadel, army, threat, enemy_citadels):
        """Pošle bránit jen jednotky, které jsou blíž domovu než nepřátelské citadele.
        Vrací seznam obránců, aby je útok nepřebíral."""
        px, py, _count = threat

        def closer_to_home(u):
            if not enemy_citadels:
                return True
            d_home = math.hypot(u.x - citadel.x, u.y - citadel.y)
            d_enemy = min(math.hypot(u.x - c.x, u.y - c.y) for c in enemy_citadels)
            return d_home < d_enemy

        eligible = [u for u in army if closer_to_home(u)]
        if not eligible:
            return []

        fraction = 0.3 + 0.7 * self.weights[12]
        n_send = max(1, math.ceil(len(eligible) * fraction))
        defenders = sorted(eligible, key=lambda u: math.hypot(u.x - px, u.y - py))[:n_send]

        for u in defenders:
            if u.state == 'move' and math.hypot(u.tx - px, u.ty - py) < self.DEFENSE_ARRIVE:
                continue  # už míří k hrozbě
            if u.state == 'idle' and math.hypot(u.x - px, u.y - py) < self.DEFENSE_ARRIVE:
                continue  # už je na místě a bojuje
            state.assign_unit_move(u, px, py)
        return defenders


# ==========================================
# FITNESS FUNKCE
# ==========================================
# Každá složka se nejdřív spočítá jako normalizovaná metrika (0..1, u rozdílů -1..1)
# a pak se vynásobí váhou v bodech. Váhy a referenční hodnoty se ladí tady nahoře.

START_RESOURCE_VALUE = 200 + 150 + 80  # počáteční suroviny (viz GameState)

FITNESS_WEIGHTS = {
    # zásadní: vítězství a přežití
    'victory':         1000.0,
    'citadel_alive':    200.0,
    'survival_time':    100.0,
    # boj
    'army_efficiency':  300.0,   # čistá hodnota způsobená mimo domov minus utrpěná (-1..1)
    'citadel_defense':  250.0,   # totéž v zóně vlastní citadely (0, když nikdo nezaútočil)
    'army_activity':    100.0,   # celkový čas v boji, počítá se jen při kladné efektivitě
    # ekonomika a budovy
    'economy':          200.0,   # těžba v měřítku × jak velká část příjmu šla do jednotek
    'hoarding':         -60.0,   # penalizace za nevyužité suroviny na konci
    'workers':          120.0,   # využití dělníků (ne jejich počet)
    'buildings':        150.0,   # využití budov vážené jejich cenou
    'build_waste':     -100.0,   # penalizace za zaplacené, ale nevyužité budovy
}

FITNESS_REFS = {
    'net_off': 800.0,           # čistý rozdíl hodnot, při kterém tanh dosáhne ~0.76
    'net_def': 500.0,
    'combat_ticks_ref': 900.0,  # součet bojových ticků jednotek pro plnou aktivitu (netrestá čekání na armádu)
    'gather_per_tick': 0.15,    # očekávaná těžba za tick pro plné měřítko ekonomiky
    'hoard_free': 300.0,        # rezerva, kterou je normální mít
    'hoard_span': 1500.0,       # kolik nad rezervu už je plná penalizace
    'workers_ref': 6.0,         # od kolika průměrných dělníků se už počet nezapočítává
    'build_ref': 500.0,         # investice do budov, od které je plné měřítko
    'waste_span': 300.0,        # zaplacená nevyužitá hodnota budov = plná penalizace
}


def _clip01(x: float) -> float:
    return max(0.0, min(1.0, x))


def fitness_metrics(state: GameState, faction_id: int, ticks_survived: int, max_ticks: int) -> dict:
    """Normalizované složky fitness (bez vah)."""
    f = faction_id
    s = state.stats
    R = FITNESS_REFS
    citadel = state.factions[f]["citadel"]
    alive = citadel in state.buildings and citadel.hp > 0
    elapsed = max(1, state.tick)

    enemy_citadels_alive = sum(
        1 for b in state.buildings
        if b.b_type == 'citadel' and b.faction_id != f and b.hp > 0
    )

    m = {}
    m['victory'] = 1.0 if (alive and enemy_citadels_alive == 0) else 0.0
    m['citadel_alive'] = 1.0 if alive else 0.0
    m['survival_time'] = ticks_survived / max_ticks

    # Efektivita armády: čistá hodnota způsobená mimo domov (útok, otevřené pole).
    # tanh = ohraničené a zahrnuje měřítko i poměr: velké ztráty dávají zápor,
    # bez boje je výsledek 0, takže se nevyplatí ani pasivita, ani bezhlavý útok.
    m['army_efficiency'] = math.tanh((s['off_inflicted'][f] - s['off_suffered'][f]) / R['net_off'])

    # Obrana: stejně, ale jen události v zóně vlastní citadely. Bez útoku na ni je 0.
    m['citadel_defense'] = math.tanh((s['def_inflicted'][f] - s['def_suffered'][f]) / R['net_def'])

    # Aktivita armády: absolutní bojová aktivita při kladné efektivitě (netrestá late-game přípravu).
    m['army_activity'] = _clip01(s['combat_ticks'][f] / R['combat_ticks_ref']) * max(0.0, m['army_efficiency'])

    # Ekonomika: měřítko těžby × podíl příjmu, který se proměnil v jednotky nebo budovy.
    # Jestli byly budovy užitečné, posuzuje zvlášť složka budov a její penalizace za plýtvání.
    gathered = s['gathered'][f]
    invest = _clip01(s['spent'][f] / (gathered + START_RESOURCE_VALUE))
    scale = _clip01(gathered / (R['gather_per_tick'] * elapsed))
    m['economy'] = scale * invest
    leftover = sum(state.factions[f]["resources"].values())
    m['hoarding'] = _clip01((leftover - R['hoard_free']) / R['hoard_span'])

    # Dělníci: podíl času, kdy dělník pracuje, v měřítku, které se zastaví na workers_ref.
    active = s['worker_active_ticks'][f]
    idle = s['worker_idle_ticks'][f]
    util = active / (active + idle) if (active + idle) else 0.0
    avg_workers = (active + idle) / elapsed
    m['workers'] = util * _clip01(avg_workers / R['workers_ref'])

    # Budovy: každý typ má vlastní míru využití a váží se cenou, kterou do něj AI vložila.
    cost = {k: float(sum(BUILDING_COSTS[k].values())) for k in ('house', 'barracks', 'tower')}
    peak_h, peak_b, peak_t = s['houses_peak'][f], s['barracks_peak'][f], s['towers_peak'][f]
    util_b = {
        'house': s['house_util_sum'][f] / s['house_samples'][f] if s['house_samples'][f] else 0.0,
        'barracks': _clip01(s['trained_military'][f] / (BARRACKS_UNIT_CAPACITY * peak_b)) if peak_b else 0.0,
        'tower': _clip01(s['towers_used'][f] / peak_t) if peak_t else 0.0,
    }
    invested = {'house': peak_h * cost['house'], 'barracks': peak_b * cost['barracks'],
                'tower': peak_t * cost['tower']}
    total_inv = sum(invested.values())
    used_inv = sum(invested[k] * util_b[k] for k in invested)
    m['buildings'] = (used_inv / total_inv if total_inv else 0.0) * _clip01(total_inv / R['build_ref'])
    m['build_waste'] = _clip01((total_inv - used_inv) / R['waste_span'])
    return m


def fitness_breakdown(state: GameState, faction_id: int, ticks_survived: int, max_ticks: int) -> dict:
    """Složky fitness v bodech (metrika × váha)."""
    metrics = fitness_metrics(state, faction_id, ticks_survived, max_ticks)
    return {k: metrics[k] * FITNESS_WEIGHTS[k] for k in FITNESS_WEIGHTS}


def evaluate_fitness(state: GameState, faction_id: int, ticks_survived: int, max_ticks: int) -> float:
    return sum(fitness_breakdown(state, faction_id, ticks_survived, max_ticks).values())


_SHARED_WORLD = None
_DAMAGE_KEYS = ('damage_citadel', 'damage_buildings', 'damage_military', 'damage_workers')


def _get_shared_world():
    """Terén je deterministický a nemění se, statická navigační mřížka také.
    Stačí je postavit jednou na proces; dynamická část se v GameState přestaví."""
    global _SHARED_WORLD
    if _SHARED_WORLD is None:
        terrain = TerrainGrid(WORLD_WIDTH, WORLD_HEIGHT, cell_size=10)
        _SHARED_WORLD = (terrain, FastPathfinder(terrain, nav_cell_size=20))
    return _SHARED_WORLD


def run_headless_match(chromosomes: list[list[float]], max_ticks: int = 5400, seed: int = None,
                       return_state: bool = False, stall_ticks: int = 0, share_world: bool = True):
    """
    stall_ticks: po prvním střetu platí, že když to tolik ticků po sobě nikdo nikomu neublíží,
    zápas se ukončí (přeživší dostanou plné skóre za přežití). Před prvním střetem se zápas
    nikdy neukončuje, aby se nepenalizovala AI, která bojuje až později. 0 = vypnuto.
    """
    if seed is not None:
        random.seed(seed)

    if share_world:
        terrain, pathfinder = _get_shared_world()
    else:
        terrain, pathfinder = TerrainGrid(WORLD_WIDTH, WORLD_HEIGHT, cell_size=10), None
    state = GameState(terrain, headless=True, pathfinder=pathfinder)

    ais = [AIController(i, chromosomes[i]) for i in range(4)]
    ticks_survived = [0, 0, 0, 0]

    final_tick = max_ticks
    last_damage, last_fight = 0.0, None
    for tick in range(max_ticks):
        alive_count = 0
        for i in range(4):
            citadel = state.factions[i]["citadel"]
            if citadel in state.buildings and citadel.hp > 0:
                alive_count += 1
                ticks_survived[i] = tick
                ais[i].update(state)

        if alive_count <= 1:
            final_tick = tick
            break

        state.step()

        if stall_ticks and tick % 60 == 0:
            damage = sum(sum(state.stats[k]) for k in _DAMAGE_KEYS)
            if damage > last_damage:
                last_damage, last_fight = damage, tick
            elif last_fight is not None and tick - last_fight >= stall_ticks:
                break  # boje utichly, zbytek zápasu by byla jen ekonomika

    for i in range(4):
        citadel = state.factions[i]["citadel"]
        if citadel in state.buildings and citadel.hp > 0:
            ticks_survived[i] = final_tick

    fits = [evaluate_fitness(state, i, ticks_survived[i], max_ticks) for i in range(4)]
    if return_state:
        return fits, state, ticks_survived
    return fits


# ==========================================
# GENETICKÝ ALGORITMUS
# ==========================================

def _match_job(job):
    group_chroms, seed, max_ticks, stall_ticks = job
    return run_headless_match(group_chroms, max_ticks=max_ticks, seed=seed, stall_ticks=stall_ticks)


def evaluate_population(population, rounds, max_ticks, pool, rng, hof=(), stall_ticks=0):
    """
    Každý jedinec odehraje `rounds` zápasů s náhodnými soupeři na náhodných pozicích.
    Pokud existuje síň slávy, přibude jedno kolo, kde jsou ve čtveřici tři kandidáti
    a jeden člen síně slávy. Fitness členů síně slávy se zahazuje.
    """
    n = len(population)
    jobs, layouts = [], []

    def add_group(members):  # members: [(chromosom, index kandidáta nebo None)]
        rng.shuffle(members)  # náhodné pozice v rozích
        jobs.append(([c for c, _ in members], rng.randrange(1 << 30), max_ticks, stall_ticks))
        layouts.append([i for _, i in members])

    for _ in range(rounds):
        order = list(range(n))
        rng.shuffle(order)
        for g in range(0, n, 4):
            add_group([(population[i], i) for i in order[g:g + 4]])

    if hof:
        order = list(range(n))
        rng.shuffle(order)
        for g in range(0, n, 3):
            members = [(population[i], i) for i in order[g:g + 3]]
            members += [(rng.choice(hof), None) for _ in range(4 - len(members))]
            add_group(members)

    # chunksize=1: zápasy trvají různě dlouho, takže se rozdělují po jednom a jádra nečekají
    results = pool.map(_match_job, jobs, chunksize=1) if pool else [_match_job(j) for j in jobs]

    totals = [0.0] * n
    counts = [0] * n
    for idxs, fits in zip(layouts, results):
        for i, f in zip(idxs, fits):
            if i is None:
                continue  # člen síně slávy
            totals[i] += f
            counts[i] += 1
    return [t / c for t, c in zip(totals, counts)]


# ==========================================
# MĚŘENÍ POKROKU: pevný panel soupeřů
# ==========================================

NAMED_OPPONENTS = [
    # vyvážený, rušivý (brzy útočí), želví (staví, brání, útočí až s velkou armádou)
    [0.5, 0.4, 0.6, 0.6, 0.8, 0.3, 0.7, 0.6, 0.5, 0.4, 0.5, 0.5, 0.6, 0.3],
    [0.4, 0.3, 0.7, 0.3, 1.0, 0.1, 0.4, 0.9, 0.5, 0.05, 0.3, 0.3, 0.3, 0.0],
    [0.5, 0.5, 0.5, 0.8, 0.8, 0.9, 0.9, 0.4, 0.4, 0.9, 0.7, 0.9, 1.0, 0.5],
]


def make_panel():
    rng = random.Random(1234)  # pevné náhodné soupeře, vždy stejné
    return [list(c) for c in NAMED_OPPONENTS] + [random_chromosome(rng) for _ in range(5)]


def _benchmark_job(job):
    chroms, pos, seed, max_ticks, stall_ticks = job
    fits, state, _ = run_headless_match(chroms, max_ticks=max_ticks, seed=seed,
                                        stall_ticks=stall_ticks, return_state=True)
    mine = fits[pos]
    others = [f for i, f in enumerate(fits) if i != pos]
    citadel = state.factions[pos]["citadel"]
    s = state.stats
    return {
        "fitness": mine,
        "opponents": sum(others) / len(others),
        "rank": 1 + sum(1 for f in others if f > mine),
        "alive": 1.0 if (citadel in state.buildings and citadel.hp > 0) else 0.0,
        "citadel_dmg": s['damage_citadel'][pos],
        "kills": s['kills_military'][pos] + s['kills_workers'][pos],
        "lost": s['lost_military'][pos] + s['lost_workers'][pos],
    }


def benchmark(weights, pool=None, matches=8, max_ticks=9000, stall_ticks=0, seed_base=0):
    """Zahraje `matches` zápasů proti panelu (rotace pozic, pevné seedy) a vrátí souhrn."""
    panel = make_panel()
    jobs = []
    for i in range(matches):
        opponents = random.Random(5000 + seed_base + i).sample(panel, 3)
        pos = i % 4
        chroms = [list(c) for c in opponents[:pos]] + [list(weights)] + [list(c) for c in opponents[pos:]]
        jobs.append((chroms, pos, 9000 + seed_base + i, max_ticks, stall_ticks))

    results = pool.map(_benchmark_job, jobs, chunksize=1) if pool else [_benchmark_job(j) for j in jobs]
    mean = lambda key: statistics.mean(r[key] for r in results)
    return {
        "fitness": mean("fitness"),
        "opponents": mean("opponents"),
        "advantage": mean("fitness") - mean("opponents"),
        "wins": sum(1 for r in results if r["rank"] == 1),
        "avg_rank": mean("rank"),
        "matches": matches,
        "alive": mean("alive"),
        "citadel_dmg": mean("citadel_dmg"),
        "kills": mean("kills"),
        "lost": mean("lost"),
    }


_BENCH_KEYS = ("fitness", "opponents", "advantage", "avg_rank", "alive", "citadel_dmg", "kills", "lost")


def _average_benchmarks(weights_list, pool, matches, max_ticks, stall_ticks, seed_base=0):
    results = [benchmark(w, pool, matches, max_ticks, stall_ticks, seed_base) for w in weights_list]
    avg = {k: statistics.mean(r[k] for r in results) for k in _BENCH_KEYS}
    avg["wins"] = statistics.mean(r["wins"] for r in results)
    avg["matches"] = matches
    return avg


def _fmt_bench(b):
    return (f"fitness {b['fitness']:.0f} vs soupeři {b['opponents']:.0f} (náskok {b['advantage']:+.0f}) | "
            f"výhry {b['wins']:.0f}/{b['matches']} | pozice {b['avg_rank']:.2f}\n"
            f"      ve hře: citadela přežila {b['alive'] * 100:.0f} % | zničeno HP citadel {b['citadel_dmg']:.0f} | "
            f"zabito {b['kills']:.1f} / ztraceno {b['lost']:.1f} jednotek")


def tournament_select(scored, rng, k=3):
    return max(rng.sample(scored, k), key=lambda x: x[0])[1]


def create_fitness_graph(history, baseline=None):
    with open("fitness_history.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Generace", "Nejlepší fitness", "Průměrná fitness",
                         "Panel: fitness", "Panel: soupeři", "Panel: náskok", "Panel: výhry", "Panel: pozice",
                         "Panel: citadela přežila", "Panel: HP citadel", "Panel: zabito", "Panel: ztraceno"])
        for item in history:
            b = item.get("bench")
            writer.writerow([item["generation"], item["best"], item["average"]] +
                            ([b["fitness"], b["opponents"], b["advantage"], b["wins"], b["avg_rank"],
                              b["alive"], b["citadel_dmg"], b["kills"], b["lost"]] if b else [""] * 9))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    generations = [item["generation"] for item in history]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 9), sharex=True)

    ax1.plot(generations, [item["best"] for item in history], marker="o", label="Nejlepší fitness (šumová)")
    ax1.plot(generations, [item["average"] for item in history], marker="o", label="Průměrná fitness")
    ax1.set_title("Fitness v tréninku (závisí na soupeřích, sama o pokroku nic neříká)")
    ax1.set_ylabel("Fitness")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    bench = [(item["generation"], item["bench"]) for item in history if item.get("bench")]
    if bench:
        ax2.plot([g for g, _ in bench], [b["advantage"] for _, b in bench], marker="o", color="tab:green",
                 label="Náskok nejlepšího proti panelu")
        if baseline:
            ax2.axhline(baseline["advantage"], color="gray", linestyle="--", label="Náhodní jedinci (základ)")
        ax2.axhline(0, color="black", linewidth=0.8)
        ax2.legend()
    ax2.set_title("Skutečný pokrok: fitness nejlepšího minus fitness soupeřů z pevného panelu")
    ax2.set_xlabel("Generace")
    ax2.set_ylabel("Náskok (body)")
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig("fitness_graph.png", dpi=200)
    plt.close()


def train_ai(generations=30, population_size=24, rounds=3, max_ticks=5400,
             mutation_rate=0.2, mutation_sigma=0.15, elite=2, seed=None,
             workers=None, save_path="best_weights.json",
             hof_size=3, hof_interval=5, stall_ticks=0,
             benchmark_every=2, benchmark_matches=8):
    assert population_size % 4 == 0, "population_size musí být násobek 4"
    rng = random.Random(seed)
    population = [random_chromosome(rng) for _ in range(population_size)]
    best_ever = (-1.0, None)
    hof = []
    history = []

    workers = workers or max(1, cpu_count() - 1)
    pool = Pool(workers) if workers > 1 else None
    baseline = None
    best_panel = None
    try:
        if benchmark_every:
            baseline = _average_benchmarks(population[:3], pool, benchmark_matches, max_ticks, stall_ticks)
            print(f"Základ (3 náhodní jedinci proti panelu): {_fmt_bench(baseline)}", flush=True)

        for gen in range(generations):
            fits = evaluate_population(population, rounds, max_ticks, pool, rng, hof, stall_ticks)
            scored = sorted(zip(fits, population), key=lambda x: x[0], reverse=True)
            bench = None
            if benchmark_every and (gen % benchmark_every == 0 or gen == generations - 1):
                bench = benchmark(scored[0][1], pool, benchmark_matches, max_ticks, stall_ticks)
                if best_panel is None or bench["advantage"] > best_panel["advantage"]:
                    best_panel = {"generation": gen + 1, "advantage": bench["advantage"],
                                  "wins": bench["wins"], "weights": list(scored[0][1])}
            history.append({"generation": gen + 1, "best": scored[0][0],
                            "average": statistics.mean(fits), "bench": bench})
            try:
                create_fitness_graph(history, baseline)
            except Exception as exc:
                print(f"  (graf se nepodařilo vykreslit: {exc})")

            if scored[0][0] > best_ever[0]:
                best_ever = (scored[0][0], list(scored[0][1]))

            sigma = mutation_sigma * (1.0 - 0.7 * gen / generations)

            div = [round(statistics.pstdev(c[g] for c in population), 2) for g in range(NUM_GENES)]
            print(f"Gen {gen + 1}/{generations} | nejlepší: {scored[0][0]:.1f} | "
                  f"průměr: {statistics.mean(fits):.1f} | sigma: {sigma:.3f} | HoF: {len(hof)} | "
                  f"váhy: {[round(w, 2) for w in scored[0][1]]}")
            print(f"  diverzita genů: {div}", flush=True)
            if bench:
                print(f"  proti panelu: {_fmt_bench(bench)}", flush=True)

            if gen % hof_interval == 0:
                hof.append(list(scored[0][1]))
                hof = hof[-hof_size:]

            if save_path:
                with open(save_path, "w", encoding="utf-8") as fh:
                    json.dump({"generation": gen + 1, "fitness": best_ever[0],
                               "weights": best_ever[1], "best_by_panel": best_panel,
                               "hall_of_fame": hof}, fh, indent=2)

            next_gen = [list(c) for _, c in scored[:elite]]
            while len(next_gen) < population_size:
                p1 = tournament_select(scored, rng)
                p2 = tournament_select(scored, rng)
                child = [a if rng.random() < 0.5 else b for a, b in zip(p1, p2)]
                child = [
                    max(GENE_MIN, min(GENE_MAX, g + rng.gauss(0, sigma)))
                    if rng.random() < mutation_rate else g
                    for g in child
                ]
                next_gen.append(child)
            population = next_gen
    finally:
        if pool:
            pool.close()
            pool.join()

    if best_panel:
        print(f"\nNejlepší proti panelu: generace {best_panel['generation']}, náskok "
              f"{best_panel['advantage']:+.0f} (váhy jsou v {save_path} pod 'best_by_panel')")
    return best_ever[1]


def show_breakdown(weights, max_ticks=7200, seed=123):
    """Odehraje jeden zápas a vypíše složky fitness každé frakce (metrika i body)."""
    chroms = [list(weights)] + [random_chromosome() for _ in range(3)]
    fits, state, survived = run_headless_match(chroms, max_ticks, seed, return_state=True)
    for i in range(4):
        metrics = fitness_metrics(state, i, survived[i], max_ticks)
        print(f"\nFrakce {i}{' (testovaná)' if i == 0 else ''} | celkem {fits[i]:.1f}")
        for k, w in FITNESS_WEIGHTS.items():
            print(f"  {k:16s} metrika {metrics[k]:6.2f}  x {w:7.1f}  = {metrics[k] * w:8.1f}")


def run_benchmark_cli(path="best_weights.json", matches=24, max_ticks=9000, stall_ticks=5400):
    """Ověří uložené váhy na nových zápasech a porovná je s náhodnými jedinci. python ai.py --benchmark"""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    candidates = {"uložené váhy (best)": data["weights"]}
    if data.get("best_by_panel"):
        candidates["uložené váhy (best_by_panel)"] = data["best_by_panel"]["weights"]
    rng = random.Random(777)
    randoms = [random_chromosome(rng) for _ in range(4)]

    pool = Pool(max(1, cpu_count() - 1))
    try:
        fresh = 10000
        base = _average_benchmarks(randoms, pool, matches, max_ticks, stall_ticks, fresh)
        print(f"Náhodní jedinci (4x):\n  {_fmt_bench(base)}")
        for name, w in candidates.items():
            print(f"{name}:\n  {_fmt_bench(benchmark(w, pool, matches, max_ticks, stall_ticks, fresh))}")
    finally:
        pool.close()
        pool.join()


def profile_one_match(max_ticks=5400, seed=1):
    """Změří jeden zápas bez profileru a pak s ním. Spuštění: python ai.py --profile"""
    import cProfile
    import pstats
    import time

    chroms = [random_chromosome(random.Random(seed + i)) for i in range(4)]
    run_headless_match(chroms, 300, seed)

    t0 = time.time()
    run_headless_match(chroms, max_ticks, seed)
    print(f"Zápas {max_ticks} ticků: {time.time() - t0:.1f} s (bez profileru)")

    pr = cProfile.Profile()
    pr.enable()
    run_headless_match(chroms, max_ticks, seed)
    pr.disable()
    pstats.Stats(pr).sort_stats("tottime").print_stats(15)


if __name__ == "__main__":
    import sys

    os.environ["SDL_VIDEODRIVER"] = "dummy"

    if "--profile" in sys.argv:
        profile_one_match()
        sys.exit(0)

    if "--benchmark" in sys.argv:
        run_benchmark_cli()
        sys.exit(0)

    best = train_ai(
        generations=10,
        population_size=24,
        max_ticks=9000,
        rounds=6,
        stall_ticks=5400,
        mutation_rate=0.25,
        mutation_sigma=0.18,
        seed=42,
    )
    print("\nNatrénované váhy:", [round(w, 3) for w in best])