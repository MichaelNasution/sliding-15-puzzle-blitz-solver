from binascii import a2b_base64
import gc as _gc
import os
import zlib

TMAP = (0, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15, 4, 8, 12)
TSQ = tuple(((sq & 3) << 2) | (sq >> 2) for sq in range(16))

P5_GROUPS = ((1, 2, 3, 4, 8), (5, 6, 9, 10, 13), (7, 11, 12, 14, 15))
P6_GROUPS = ((1, 2, 5, 6, 9), (3, 4, 7, 8, 11), (10, 12, 13, 14, 15))

P5_SLOT = [0] * 16
P5_GRP = [0] * 16
for _gi, _grp in enumerate(P5_GROUPS):
    for _ti, _t in enumerate(_grp):
        P5_SLOT[_t] = _gi * 5 + (4 - _ti)
        P5_GRP[_t] = _gi
P5T_SLOT = tuple(P5_SLOT[TMAP[_t]] if _t else 0 for _t in range(16))
P5_SLOT = tuple(P5_SLOT)
P5_GRP = tuple(P5_GRP)

P6_SLOT = [0] * 16
for _gi, _grp in enumerate(P6_GROUPS):
    for _ti, _t in enumerate(_grp):
        P6_SLOT[_t] = _gi * 5 + (4 - _ti)
P6T_SLOT = tuple(P6_SLOT[TMAP[_t]] if _t else 0 for _t in range(16))
P6_SLOT = tuple(P6_SLOT)

GOAL_P5 = 0
for _t in range(1, 16):
    GOAL_P5 |= (_t - 1) << (P5_SLOT[_t] * 4)

TILE_MD = [[0] * 16 for _ in range(16)]
for _t in range(1, 16):
    _gr, _gc_c = (_t - 1) >> 2, (_t - 1) & 3
    for _sq in range(16):
        TILE_MD[_t][_sq] = abs((_sq >> 2) - _gr) + abs((_sq & 3) - _gc_c)
TILE_MD = tuple(tuple(_row) for _row in TILE_MD)

# Precompute neighbor moves: (nz, nz*4, z^nz, tsq(z)^tsq(nz), half_shift, half_shift_t)
MOVES = tuple(
    tuple(
        (
            ((_z >> 2) + _dr) << 2 | ((_z & 3) + _dc),
            ((((_z >> 2) + _dr) << 2 | ((_z & 3) + _dc)) * 4),
            _z ^ (((_z >> 2) + _dr) << 2 | ((_z & 3) + _dc)),
            TSQ[_z] ^ TSQ[(((_z >> 2) + _dr) << 2 | ((_z & 3) + _dc))],
            0 if ((((_z >> 2) + _dr) << 2 | ((_z & 3) + _dc)) < 8) else 4,
            0 if (TSQ[(((_z >> 2) + _dr) << 2 | ((_z & 3) + _dc))] < 8) else 4,
        )
        for _dr, _dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        if 0 <= (_z >> 2) + _dr < 4 and 0 <= (_z & 3) + _dc < 4
    )
    for _z in range(16)
)

P5_XOR = tuple((_x << (P5_SLOT[_t] * 4)) if _t else 0 for _t in range(16) for _x in range(16))
P5T_XOR = tuple((_x << (P5T_SLOT[_t] * 4)) if _t else 0 for _t in range(16) for _x in range(16))
P6_XOR = tuple((_x << (P6_SLOT[_t] * 4)) if _t else 0 for _t in range(16) for _x in range(16))
P6T_XOR = tuple((_x << (P6T_SLOT[_t] * 4)) if _t else 0 for _t in range(16) for _x in range(16))
BOARD_SWAP = tuple(
    ((_t << (_nz * 4)) | (_t << (_z * 4))) if _t else 0
    for _t in range(16)
    for _z in range(16)
    for _nz in range(16)
)
MD_STEP = tuple(
    (TILE_MD[_t][_z] - TILE_MD[_t][_nz]) if _t else 0
    for _t in range(16)
    for _z in range(16)
    for _nz in range(16)
)

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "p.txt"), "rb") as _f:
    _line5 = _f.readline().strip()
    _line6 = _f.readline().strip()

_raw5 = zlib.decompress(a2b_base64(_line5))
T5_0 = _raw5[0:1048576]
T5_1 = _raw5[1048576:2097152]
T5_2 = _raw5[2097152:3145728]

T6_0 = T6_1 = T6_2 = None


def _ensure_p6():
    global T6_0, T6_1, T6_2
    if T6_0 is None:
        raw6 = zlib.decompress(a2b_base64(_line6))
        T6_0 = raw6[0:1048576]
        T6_1 = raw6[1048576:2097152]
        T6_2 = raw6[2097152:3145728]


BUCKETS = [[[] for _ in range(140)] for _ in range(140)]


def solve_board_p5_only(tiles):
    board = p5 = p5t = md = z0 = 0
    for sq, t in enumerate(tiles):
        board |= t << (sq * 4)
        if t == 0:
            z0 = sq
        else:
            p5 |= sq << (P5_SLOT[t] * 4)
            p5t |= TSQ[sq] << (P5T_SLOT[t] * 4)
            md += TILE_MD[t][sq]
    if p5 == GOAL_P5:
        return 0

    t5_0, t5_1, t5_2 = T5_0, T5_1, T5_2
    hs0 = 0 if z0 < 8 else 4
    hst0 = 0 if TSQ[z0] < 8 else 4
    e0 = (t5_0[p5 & 0xFFFFF] >> hs0) & 15
    e1 = (t5_1[(p5 >> 20) & 0xFFFFF] >> hs0) & 15
    e2 = (t5_2[p5 >> 40] >> hs0) & 15
    h5 = md + ((e0 + e1 + e2) << 1)
    h5t = md + (
        (((t5_0[p5t & 0xFFFFF] >> hst0) & 15) + ((t5_1[(p5t >> 20) & 0xFFFFF] >> hst0) & 15) + ((t5_2[p5t >> 40] >> hst0) & 15))
        << 1
    )
    h0 = h5 if h5 >= h5t else h5t

    buckets = BUCKETS
    buckets[h0][0].append((board, p5, p5t, z0, -1, md, e0, e1, e2, hs0, hst0, 2))
    max_f = h0
    max_g = 0
    best_g = {p5: 0}

    moves = MOVES
    bswap = BOARD_SWAP
    mstep = MD_STEP
    x5, x5t = P5_XOR, P5T_XOR
    p5_grp = P5_GRP
    goal = GOAL_P5
    ans = -1

    for f in range(h0, 140):
        bf = buckets[f]
        g = f
        while g >= 0:
            vec = bf[g]
            if not vec:
                g -= 1
                continue
            st, c5, c5t, z, pz, cur_md, a0, a1, a2, hs, hst, stage = vec.pop()
            if best_g[c5] < g:
                continue
            if c5 == goal:
                ans = g
                break
            cur_g = g

            while True:
                if stage == 1:
                    nf = cur_g + cur_md + (
                        (((t5_0[c5t & 0xFFFFF] >> hst) & 15) + ((t5_1[(c5t >> 20) & 0xFFFFF] >> hst) & 15) + ((t5_2[c5t >> 40] >> hst) & 15))
                        << 1
                    )
                    if nf > f:
                        buckets[nf][cur_g].append((st, c5, c5t, z, pz, cur_md, a0, a1, a2, hs, hst, 2))
                        if nf > max_f:
                            max_f = nf
                        break

                ng = cur_g + 1
                if ng > max_g:
                    max_g = ng
                znz_base = z << 4
                chained = False
                for nz, nz4, xzn, xtzn, nhs, nhst in moves[z]:
                    if nz == pz:
                        continue
                    tile = (st >> nz4) & 15
                    t16 = tile << 4
                    nc5 = c5 ^ x5[t16 | xzn]
                    prev = best_g.get(nc5)
                    if prev is not None and prev <= ng:
                        continue
                    if nc5 == goal:
                        ans = ng
                        break

                    idx4096 = (tile << 8) | znz_base | nz
                    nst = st ^ bswap[idx4096]
                    nmd = cur_md + mstep[idx4096]
                    if nhs == hs:
                        g5 = p5_grp[tile]
                        if g5 == 0:
                            na0 = (t5_0[nc5 & 0xFFFFF] >> nhs) & 15
                            na1, na2 = a1, a2
                        elif g5 == 1:
                            na1 = (t5_1[(nc5 >> 20) & 0xFFFFF] >> nhs) & 15
                            na0, na2 = a0, a2
                        else:
                            na2 = (t5_2[nc5 >> 40] >> nhs) & 15
                            na0, na1 = a0, a1
                    else:
                        na0 = (t5_0[nc5 & 0xFFFFF] >> nhs) & 15
                        na1 = (t5_1[(nc5 >> 20) & 0xFFFFF] >> nhs) & 15
                        na2 = (t5_2[nc5 >> 40] >> nhs) & 15

                    nf = ng + nmd + ((na0 + na1 + na2) << 1)
                    nc5t = c5t ^ x5t[t16 | xtzn]
                    best_g[nc5] = ng

                    if nf > f:
                        buckets[nf][ng].append((nst, nc5, nc5t, nz, z, nmd, na0, na1, na2, nhs, nhst, 1))
                        if nf > max_f:
                            max_f = nf
                        continue

                    nf2 = ng + nmd + (
                        (((t5_0[nc5t & 0xFFFFF] >> nhst) & 15) + ((t5_1[(nc5t >> 20) & 0xFFFFF] >> nhst) & 15) + ((t5_2[nc5t >> 40] >> nhst) & 15))
                        << 1
                    )
                    if nf2 > f:
                        buckets[nf2][ng].append((nst, nc5, nc5t, nz, z, nmd, na0, na1, na2, nhs, nhst, 2))
                        if nf2 > max_f:
                            max_f = nf2
                        continue

                    if not chained:
                        chained = True
                        ch_st, ch_c5, ch_c5t, ch_nz, ch_md, ch_a0, ch_a1, ch_a2, ch_hs, ch_hst = (
                            nst, nc5, nc5t, nz, nmd, na0, na1, na2, nhs, nhst
                        )
                    else:
                        bf[ng].append((nst, nc5, nc5t, nz, z, nmd, na0, na1, na2, nhs, nhst, 2))
                        if ng > g:
                            g = ng

                if ans != -1 or not chained:
                    break
                st, c5, c5t, pz, z, cur_md, a0, a1, a2, hs, hst, cur_g, stage = (
                    ch_st, ch_c5, ch_c5t, z, ch_nz, ch_md, ch_a0, ch_a1, ch_a2, ch_hs, ch_hst, ng, 2
                )
            if ans != -1:
                break
        if ans != -1:
            break

    lim = max_g + 1
    for ff in range(h0, max_f + 1):
        row = buckets[ff]
        for gg in range(lim):
            if row[gg]:
                row[gg].clear()
    return ans


def solve_board(tiles):
    board = p5 = p5t = p6 = p6t = md = z0 = 0
    for sq, t in enumerate(tiles):
        board |= t << (sq * 4)
        if t == 0:
            z0 = sq
        else:
            tsq = TSQ[sq]
            p5 |= sq << (P5_SLOT[t] * 4)
            p5t |= tsq << (P5T_SLOT[t] * 4)
            p6 |= sq << (P6_SLOT[t] * 4)
            p6t |= tsq << (P6T_SLOT[t] * 4)
            md += TILE_MD[t][sq]
    if p5 == GOAL_P5:
        return 0

    t5_0, t5_1, t5_2 = T5_0, T5_1, T5_2
    hs0 = 0 if z0 < 8 else 4
    hst0 = 0 if TSQ[z0] < 8 else 4
    e0 = (t5_0[p5 & 0xFFFFF] >> hs0) & 15
    e1 = (t5_1[(p5 >> 20) & 0xFFFFF] >> hs0) & 15
    e2 = (t5_2[p5 >> 40] >> hs0) & 15
    e_base = max(
        e0 + e1 + e2,
        ((t5_0[p5t & 0xFFFFF] >> hst0) & 15) + ((t5_1[(p5t >> 20) & 0xFFFFF] >> hst0) & 15) + ((t5_2[p5t >> 40] >> hst0) & 15),
    )
    if md + (e_base << 1) <= 26 and T6_0 is None:
        return solve_board_p5_only(tiles)

    _ensure_p6()
    t6_0, t6_1, t6_2 = T6_0, T6_1, T6_2
    h0 = md + (
        max(
            e_base,
            ((t6_0[p6 & 0xFFFFF] >> hs0) & 15) + ((t6_1[(p6 >> 20) & 0xFFFFF] >> hs0) & 15) + ((t6_2[p6 >> 40] >> hs0) & 15),
            ((t6_0[p6t & 0xFFFFF] >> hst0) & 15) + ((t6_1[(p6t >> 20) & 0xFFFFF] >> hst0) & 15) + ((t6_2[p6t >> 40] >> hst0) & 15),
        )
        << 1
    )

    buckets = BUCKETS
    buckets[h0][0].append((board, p5, p5t, p6, p6t, z0, -1, md, e0, e1, e2, hs0, hst0, 4))
    max_f = h0
    max_g = 0
    best_g = {p5: 0}

    moves = MOVES
    bswap = BOARD_SWAP
    mstep = MD_STEP
    x5, x5t, x6, x6t = P5_XOR, P5T_XOR, P6_XOR, P6T_XOR
    p5_grp = P5_GRP
    goal = GOAL_P5
    ans = -1

    for f in range(h0, 140):
        bf = buckets[f]
        g = f
        while g >= 0:
            vec = bf[g]
            if not vec:
                g -= 1
                continue
            st, c5, c5t, c6, c6t, z, pz, cur_md, a0, a1, a2, hs, hst, stage = vec.pop()
            if best_g[c5] < g:
                continue
            if c5 == goal:
                ans = g
                break
            cur_g = g

            while True:
                if stage < 4:
                    if stage == 1:
                        nf = cur_g + cur_md + (
                            (((t5_0[c5t & 0xFFFFF] >> hst) & 15) + ((t5_1[(c5t >> 20) & 0xFFFFF] >> hst) & 15) + ((t5_2[c5t >> 40] >> hst) & 15))
                            << 1
                        )
                        if nf > f:
                            buckets[nf][cur_g].append((st, c5, c5t, c6, c6t, z, pz, cur_md, a0, a1, a2, hs, hst, 2))
                            if nf > max_f:
                                max_f = nf
                            break
                    if stage <= 2:
                        nf = cur_g + cur_md + (
                            (((t6_0[c6 & 0xFFFFF] >> hs) & 15) + ((t6_1[(c6 >> 20) & 0xFFFFF] >> hs) & 15) + ((t6_2[c6 >> 40] >> hs) & 15))
                            << 1
                        )
                        if nf > f:
                            buckets[nf][cur_g].append((st, c5, c5t, c6, c6t, z, pz, cur_md, a0, a1, a2, hs, hst, 3))
                            if nf > max_f:
                                max_f = nf
                            break
                    nf = cur_g + cur_md + (
                        (((t6_0[c6t & 0xFFFFF] >> hst) & 15) + ((t6_1[(c6t >> 20) & 0xFFFFF] >> hst) & 15) + ((t6_2[c6t >> 40] >> hst) & 15))
                        << 1
                    )
                    if nf > f:
                        buckets[nf][cur_g].append((st, c5, c5t, c6, c6t, z, pz, cur_md, a0, a1, a2, hs, hst, 4))
                        if nf > max_f:
                            max_f = nf
                        break

                ng = cur_g + 1
                if ng > max_g:
                    max_g = ng
                znz_base = z << 4
                chained = False
                for nz, nz4, xzn, xtzn, nhs, nhst in moves[z]:
                    if nz == pz:
                        continue
                    tile = (st >> nz4) & 15
                    t16 = tile << 4
                    nc5 = c5 ^ x5[t16 | xzn]
                    prev = best_g.get(nc5)
                    if prev is not None and prev <= ng:
                        continue
                    if nc5 == goal:
                        ans = ng
                        break

                    idx4096 = (tile << 8) | znz_base | nz
                    nst = st ^ bswap[idx4096]
                    nmd = cur_md + mstep[idx4096]
                    if nhs == hs:
                        g5 = p5_grp[tile]
                        if g5 == 0:
                            na0 = (t5_0[nc5 & 0xFFFFF] >> nhs) & 15
                            na1, na2 = a1, a2
                        elif g5 == 1:
                            na1 = (t5_1[(nc5 >> 20) & 0xFFFFF] >> nhs) & 15
                            na0, na2 = a0, a2
                        else:
                            na2 = (t5_2[nc5 >> 40] >> nhs) & 15
                            na0, na1 = a0, a1
                    else:
                        na0 = (t5_0[nc5 & 0xFFFFF] >> nhs) & 15
                        na1 = (t5_1[(nc5 >> 20) & 0xFFFFF] >> nhs) & 15
                        na2 = (t5_2[nc5 >> 40] >> nhs) & 15

                    nf = ng + nmd + ((na0 + na1 + na2) << 1)
                    nc5t = c5t ^ x5t[t16 | xtzn]
                    nc6 = c6 ^ x6[t16 | xzn]
                    nc6t = c6t ^ x6t[t16 | xtzn]
                    best_g[nc5] = ng

                    if nf > f:
                        buckets[nf][ng].append((nst, nc5, nc5t, nc6, nc6t, nz, z, nmd, na0, na1, na2, nhs, nhst, 1))
                        if nf > max_f:
                            max_f = nf
                        continue

                    nf2 = ng + nmd + (
                        (((t5_0[nc5t & 0xFFFFF] >> nhst) & 15) + ((t5_1[(nc5t >> 20) & 0xFFFFF] >> nhst) & 15) + ((t5_2[nc5t >> 40] >> nhst) & 15))
                        << 1
                    )
                    if nf2 > f:
                        buckets[nf2][ng].append((nst, nc5, nc5t, nc6, nc6t, nz, z, nmd, na0, na1, na2, nhs, nhst, 2))
                        if nf2 > max_f:
                            max_f = nf2
                        continue
                    nf3 = ng + nmd + (
                        (((t6_0[nc6 & 0xFFFFF] >> nhs) & 15) + ((t6_1[(nc6 >> 20) & 0xFFFFF] >> nhs) & 15) + ((t6_2[nc6 >> 40] >> nhs) & 15))
                        << 1
                    )
                    if nf3 > f:
                        buckets[nf3][ng].append((nst, nc5, nc5t, nc6, nc6t, nz, z, nmd, na0, na1, na2, nhs, nhst, 3))
                        if nf3 > max_f:
                            max_f = nf3
                        continue
                    nf4 = ng + nmd + (
                        (((t6_0[nc6t & 0xFFFFF] >> nhst) & 15) + ((t6_1[(nc6t >> 20) & 0xFFFFF] >> nhst) & 15) + ((t6_2[nc6t >> 40] >> nhst) & 15))
                        << 1
                    )
                    if nf4 > f:
                        buckets[nf4][ng].append((nst, nc5, nc5t, nc6, nc6t, nz, z, nmd, na0, na1, na2, nhs, nhst, 4))
                        if nf4 > max_f:
                            max_f = nf4
                        continue

                    if not chained:
                        chained = True
                        ch_st, ch_c5, ch_c5t, ch_c6, ch_c6t, ch_nz, ch_md, ch_a0, ch_a1, ch_a2, ch_hs, ch_hst = (
                            nst, nc5, nc5t, nc6, nc6t, nz, nmd, na0, na1, na2, nhs, nhst
                        )
                    else:
                        bf[ng].append((nst, nc5, nc5t, nc6, nc6t, nz, z, nmd, na0, na1, na2, nhs, nhst, 4))
                        if ng > g:
                            g = ng

                if ans != -1 or not chained:
                    break
                st, c5, c5t, c6, c6t, pz, z, cur_md, a0, a1, a2, hs, hst, cur_g, stage = (
                    ch_st, ch_c5, ch_c5t, ch_c6, ch_c6t, z, ch_nz, ch_md, ch_a0, ch_a1, ch_a2, ch_hs, ch_hst, ng, 4
                )
            if ans != -1:
                break
        if ans != -1:
            break

    lim = max_g + 1
    for ff in range(h0, max_f + 1):
        row = buckets[ff]
        for gg in range(lim):
            if row[gg]:
                row[gg].clear()
    return ans


def main():
    _gc.disable()
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)

    in_file = None
    for name in os.listdir(input_dir):
        if name.endswith(".in"):
            in_file = name
            break
    if in_file is None:
        return

    with open(os.path.join(input_dir, in_file), "r", encoding="utf-8") as f:
        nums = [int(x) for x in f.read().split()]

    out_lines = [str(solve_board(nums[i : i + 16])) for i in range(0, len(nums), 16)]

    out_name = in_file[:-3] + ".out"
    with open(os.path.join(output_dir, out_name), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out_lines) + "\n")


if __name__ == "__main__":
    main()
