"""A small QR code maker, for the address the phone scans. Standard library only.

Bytes, error correction level M, versions 1 to 10 (up to 213 bytes): enough for any address.
Follows ISO/IEC 18004: data and Reed-Solomon blocks, the fixed patterns, the eight masks
scored by the standard's four penalties.
"""
from __future__ import annotations

# version: (error correction bytes per block, blocks, data bytes per block, longer blocks at the end), level M
BLOCKS = {1: (10, 1, 16, 0), 2: (16, 1, 28, 0), 3: (26, 1, 44, 0), 4: (18, 2, 32, 0), 5: (24, 2, 43, 0), 6: (16, 4, 27, 0),
          7: (18, 4, 31, 0), 8: (22, 2, 38, 2), 9: (22, 3, 36, 2), 10: (26, 4, 43, 1)}
ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}
MASKS = [lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3, lambda r, c: (r // 2 + c // 3) % 2,
         lambda r, c: r * c % 2 + r * c % 3, lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2]

EXP, LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    EXP[_i] = EXP[_i + 255] = _x
    LOG[_x] = _i
    _x = _x << 1 ^ (0x11D if _x & 128 else 0)


def _correction(data: list[int], count: int) -> list[int]:
    gen = [1]
    for i in range(count):
        gen = [a ^ b for a, b in zip([*gen, 0], [0, *(EXP[LOG[g] + i] if g else 0 for g in gen)])]
    rest = [*data, *[0] * count]
    for i in range(len(data)):
        if rest[i]:
            k = LOG[rest[i]]
            for j, g in enumerate(gen):
                if g:
                    rest[i + j] ^= EXP[LOG[g] + k]
    return rest[len(data):]


def _codewords(text: bytes) -> tuple[int, list[int]]:
    for version, (ec, blocks, size, longer) in BLOCKS.items():
        room = blocks * size + longer * (size + 1)
        width = 8 if version < 10 else 16
        if 4 + width + 8 * len(text) <= room * 8:
            break
    else:
        raise ValueError("too long for a QR code")
    bits = f"0100{len(text):0{width}b}" + "".join(f"{b:08b}" for b in text)
    bits += "0" * min(4, room * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(room - len(data))]
    parts, at = [], 0
    for k in range(blocks + longer):
        n = size + (k >= blocks)
        parts.append(data[at:at + n])
        at += n
    fixes = [_correction(p, ec) for p in parts]
    out = [p[i] for i in range(size + 1) for p in parts if i < len(p)]
    return version, out + [f[i] for i in range(ec) for f in fixes]


def _checked(value: int, bits: int, poly: int) -> int:
    rest = value << bits
    while rest.bit_length() > bits:
        rest ^= poly << rest.bit_length() - bits - 1
    return value << bits | rest


def make(text: str) -> list[str]:
    """The code as rows of 0 and 1, without the white edge around it."""
    version, words = _codewords(text.encode("utf-8"))
    n = 17 + 4 * version
    grid = [[None] * n for _ in range(n)]           # None: free for data

    def put(r, c, on):
        if 0 <= r < n and 0 <= c < n:
            grid[r][c] = int(on)
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                put(top + r, left + c, 0 <= r <= 6 and 0 <= c <= 6 and max(abs(r - 3), abs(c - 3)) != 2)
    for i in range(8, n - 8):
        grid[6][i] = grid[i][6] = 1 - i % 2
    last = ALIGN[version][-1:] or [0]
    for r in ALIGN[version]:
        for c in ALIGN[version]:
            if (r, c) not in ((6, 6), (6, last[0]), (last[0], 6)):
                for y in range(-2, 3):
                    for x in range(-2, 3):
                        put(r + y, c + x, max(abs(y), abs(x)) != 1)
    spots = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]       # the first copy, high bit first
    twin = [(n - 1 - i, 8) for i in range(7)] + [(8, n - 8 + i) for i in range(8)]
    for r, c in spots + twin:
        grid[r][c] = 0
    grid[n - 8][8] = 1
    if version >= 7:
        info = _checked(version, 12, 0x1F25)
        for i in range(18):
            a, b = i // 3, n - 11 + i % 3
            grid[a][b] = grid[b][a] = info >> i & 1
    free = [[v is None for v in row] for row in grid]

    bits = iter("".join(f"{w:08b}" for w in words))
    up, c = True, n - 1
    while c > 0:
        c -= c == 6                                 # the upright timing line is stepped over
        for r in range(n - 1, -1, -1) if up else range(n):
            for x in (c, c - 1):
                if free[r][x]:
                    grid[r][x] = int(next(bits, "0"))
        up, c = not up, c - 2

    best = None
    for k, mask in enumerate(MASKS):
        g = [[v ^ (free[r][c] and mask(r, c) == 0) for c, v in enumerate(row)] for r, row in enumerate(grid)]
        code = _checked(k, 10, 0x537) ^ 0x5412      # level M is 00, so the mask number is all there is
        for i in range(15):
            for r, c in (spots[i], twin[i]):
                g[r][c] = code >> 14 - i & 1
        score = _penalty(g)
        if best is None or score < best[0]:
            best = (score, g)
    return ["".join(map(str, map(int, row))) for row in best[1]]


def _penalty(g) -> int:
    n, score = len(g), 0
    for lines in (g, list(zip(*g))):
        for line in lines:
            s = "".join(str(int(v)) for v in line)
            run = 1
            for a, b in zip(s, s[1:] + "x"):
                if a == b:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run = 1
            score += 40 * sum(s.startswith(p, i) for i in range(n - 10) for p in ("10111010000", "00001011101"))
    score += 3 * sum(g[r][c] == g[r][c + 1] == g[r + 1][c] == g[r + 1][c + 1] for r in range(n - 1) for c in range(n - 1))
    dark = sum(map(sum, g)) * 100 / (n * n)
    return score + 10 * int(abs(dark - 50) // 5)
