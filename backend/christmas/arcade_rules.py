"""Replay bounded input streams against the server-issued layout. No wallet writes."""
from math import isfinite, pi

LIMIT = (0, 30000, 20000, 30000, 10000)
MAX_INPUTS = (0, 250, 240, 750, 6000)


class InvalidRound(ValueError):
    pass


def require(ok):
    if not ok:
        raise InvalidRound()


def random_index(seed):
    # Same unsigned 32-bit sequence as arcade/play.js. Used only for board layout.
    def draw(size):
        nonlocal seed
        seed = (1664525 * seed + 1013904223) & 0xffffffff
        return seed * size >> 32
    return draw


def neighbor(a, b, size):
    return abs(a % size - b % size) + abs(a // size - b // size) == 1


LINES = [list(range(i, i+7)) for i in range(0, 49, 7)] + [list(range(i, 49, 7)) for i in range(7)]


def matches(board):
    cells, bonus = set(), 0
    for line in LINES:
        start = 0
        for end in range(1, 8):
            if end < 7 and board[line[start]] == board[line[end]]:
                continue
            if end - start >= 3:
                cells.update(line[start:end])
                bonus += end - start - 3
            start = end
    return cells, bonus


def available(board):
    for i in range(49):
        for j in (i+1, i+7):
            if j >= 49 or not neighbor(i, j, 7) or board[i] == board[j]:
                continue
            board[i], board[j] = board[j], board[i]
            hits, _ = matches(board)
            board[i], board[j] = board[j], board[i]
            if i in hits or j in hits:
                return i, j


def fresh(draw):
    for _ in range(50):
        board = []
        for i in range(49):
            choices = [x for x in range(6)
                       if not (i % 7 >= 2 and board[-1] == board[-2] == x)
                       and not (i >= 14 and board[-7] == board[-14] == x)]
            board.append(choices[draw(len(choices))])
        if available(board):
            return board
    raise InvalidRound()


def tree(draw, inputs, tutorial):
    board = fresh(draw)
    score = pause = unlock = 0
    first = None
    if tutorial:
        require(inputs and inputs[0][0] == 0 and set(inputs[0][1:]) == set(available(board)))
    for t, a, b in inputs:
        require(t >= unlock and t < 30000 + pause and 0 <= a < 49 and 0 <= b < 49 and neighbor(a, b, 7))
        board[a], board[b] = board[b], board[a]
        hits, extra = matches(board)
        if not hits:
            board[a], board[b] = board[b], board[a]
            unlock = t + 140
        else:
            if first is None:
                first = t
            unlock = t + 95
        stage = 0
        while True:
            while hits:
                score += (len(hits) + extra + stage) * 100
                stage += 1
                unlock += 145
                require(unlock < 45000)
                for x in range(7):
                    column = range(42+x, -1, -7)
                    kept = [board[i] for i in column if i not in hits]
                    for k, i in enumerate(column):
                        board[i] = kept[k] if k < len(kept) else draw(6)
                hits, extra = matches(board)
                if hits:
                    unlock += 95
            if unlock >= 30000 + pause or available(board):
                break
            pause += 650
            unlock += 650
            require(pause <= 10000)
            for _ in range(50):
                board = [draw(6) for _ in range(49)]
                hits, extra = matches(board)
                if hits or available(board):
                    break
            else:
                raise InvalidRound()
            stage = 1
    return score, first, max(30000 + pause, unlock)


def sort_gifts(draw, inputs):
    score, first = 0, None
    for t, box in inputs:
        require(0 <= box <= 2)
        correct = draw(3) == box
        if correct and first is None:
            first = t
        score = max(0, score + (1 if correct else -1))
    return score, first, 20000


# Shared with the client via the start response.
MAPS = (
    "...........#..A..1...2.....##...B..R..#..#..3......#..C.........",
    "...A.....#...#....1.2......R..#...#..3..B...#..C..#.............",
    ".........A...#....1..2.B.#..#......R......#..3.....C..#.........",
    "..#......1...A.....#..#.B.2..R...#..#.......3.C....#............",
    ".....#....A.........1.#..#.R..B....#2.....3..#...C..........#...",
)
DIRECTIONS = (-8, -1, 8, 1)


def reachable(plan, pos, boxes, target):
    # Push search with a flood fill for the courier at each box position.
    pending = [(pos, target)]
    visited = set()
    for person, box in pending:
        if (person, box) in visited:
            continue
        walk = [person]
        seen = {person}
        for at in walk:
            visited.add((at, box))
            for d in DIRECTIONS:
                to = at+d
                if not (0 <= to < 64 and neighbor(at, to, 8)) or plan[to] == '#' or to in boxes:
                    continue
                if to == box:
                    after = box+d
                    if not (0 <= after < 64 and neighbor(box, after, 8)) or plan[after] == '#' or after in boxes:
                        continue
                    if plan[after] in 'ABC':
                        return True
                    if (box, after) not in visited:
                        pending.append((box, after))
                elif to not in seen:
                    walk.append(to)
                    seen.add(to)
    return False


def delivery(draw, inputs, layout):
    plan = MAPS[layout]
    pos = plan.index('R')
    boxes = [plan.index(c) for c in '123']
    score, first, searches = 0, None, 0
    for t, d in inputs:
        dest = pos+d
        require(d in DIRECTIONS and 0 <= dest < 64 and neighbor(pos, dest, 8) and plan[dest] != '#')
        if dest in boxes:
            after = dest+d
            require(0 <= after < 64 and neighbor(dest, after, 8) and plan[after] != '#' and after not in boxes)
            boxes.remove(dest)
            if plan[after] in 'ABC':
                score += 100
                if first is None:
                    first = t
            else:
                boxes.append(after)
        pos = dest
        while len(boxes) < 3:
            pool = [i for i in range(64) if i not in (0, 7, 56, 63, pos)
                    and i not in boxes and plan[i] not in '#ABC']
            while pool:
                candidate = pool.pop(draw(len(pool)))
                searches += 1
                require(searches <= 500)
                if reachable(plan, pos, boxes, candidate):
                    boxes.append(candidate)
                    break
            else:
                break
    return score, first, 30000


def thaw(inputs):
    heat = 0
    last = 0
    # Ten rotations, with at most a quarter-turn per pointer sample.
    # Burst allowance for coalesced browser events; max 12 revolutions/s sustained.
    budget = 10
    for i, (t, angle) in enumerate(inputs):
        require(type(angle) in (int, float) and 0 < angle <= pi/2 and isfinite(angle))
        delta = angle * 5 / pi
        budget = min(10, budget + (t-last)*.12) - delta
        require(budget >= -1e-8)
        heat = max(0, heat - max(0, t-last-200)/100) + delta
        last = t
        if heat >= 100-1e-8:
            require(i == len(inputs)-1)
            return t//10, t, t
    return None, None, 10000


def replay(game, setup, inputs):
    require(type(inputs) is list and len(inputs) <= MAX_INPUTS[game])
    last = 0
    for row in inputs:
        require(type(row) is list and len(row) == (3 if game == 1 else 2))
        require(all(type(v) is int for v in (row[:1] if game == 4 else row)))
        t = row[0]
        require(last <= t <= (40000 if game == 1 else LIMIT[game]))
        if game in (2, 3):
            require(t < LIMIT[game] and t-last >= (80 if game == 2 else 35))
        last = t
    draw = random_index(setup['seed'])
    if game == 1:
        return tree(draw, inputs, setup['tutorial'])
    if game == 2:
        return sort_gifts(draw, inputs)
    if game == 3:
        return delivery(draw, inputs, setup['layout'])
    return thaw(inputs)
