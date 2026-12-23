"""Sprite modifier: paint a short dark beard on the subject, following its head motion."""

import numpy as np

BEARD_D = np.array([34, 28, 36], dtype=np.uint8)
BEARD_M = np.array([56, 44, 48], dtype=np.uint8)
BEARD_L = np.array([82, 64, 63], dtype=np.uint8)


def _set_skin_as_beard(out, skin, x0, y0, cond_fn, color_fn):
    ys, xs = np.nonzero(skin)
    for sy, sx in zip(ys, xs):
        ay, ax = int(sy + y0), int(sx + x0)
        if cond_fn(ay, ax):
            out[sy, sx, :3] = color_fn(ay, ax)


def apply_beards(person, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    out = person.copy()
    for i in range(out.shape[0]):
        s = out[i]
        r = s[..., 0].astype(np.int32)
        alpha = s[..., 3] > 0
        skin = alpha & (r >= 99) & (r <= 146)

        rows = {}
        ys, xs = np.nonzero(skin)
        for sy, sx in zip(ys, xs):
            rows.setdefault(int(sy + y0), []).append(int(sx + x0))
        if not rows:
            continue
        row_min = {y: min(v) for y, v in rows.items()}
        row_cnt = {y: len(v) for y, v in rows.items()}
        broad = sorted(y for y, c in row_cnt.items() if c >= 12)

        def put_ext(y, xa, xb, colfn):
            for ax in range(xa, xb + 1):
                sy, sx = y - y0, ax - x0
                if 0 <= sy < s.shape[0] and 0 <= sx < s.shape[1] and s[sy, sx, 3] == 0:
                    s[sy, sx, :3] = colfn(ax)
                    s[sy, sx, 3] = 255

        if len(broad) >= 15:
            top, last = min(broad), max(broad)
            Hf = last - top
            side_y = top + 0.42 * Hf
            full_y = int(round(top + 0.62 * Hf))

            def front(y):
                yy = y
                while yy <= last + 10:
                    if yy in row_min:
                        return row_min[yy]
                    yy += 1
                return row_min[last]

            rmin = min(front(y) for y in range(full_y, full_y + 5))
            yjump = last + 1
            for y in range(full_y, last + 1):
                if front(y) > rmin + 2:
                    yjump = y
                    break

            def is_beard(y, x):
                if y < side_y:
                    return False
                if y < full_y:
                    return x >= 266
                if y < yjump:
                    return True
                if y <= yjump + 7:
                    return x <= rmin + 13
                return False

            def col(y, x):
                if y >= yjump + 5 or (y >= full_y and x >= rmin + 11):
                    return BEARD_D
                return BEARD_M

            _set_skin_as_beard(s, skin, x0, y0, is_beard, col)

            for y in range(int(full_y), int(yjump)):
                put_ext(y, front(y) - 1, front(y) - 1, lambda ax: BEARD_L)
            for k in range(3):
                y = yjump + k
                put_ext(
                    y,
                    rmin + 1,
                    front(y) - 1,
                    lambda ax, rr=rmin: BEARD_L if ax <= rr + 1 else BEARD_M,
                )
            for k in range(3, 6):
                y = yjump + k
                put_ext(y, rmin + 3, front(y) - 1, lambda ax: BEARD_M)
            for k in range(6, 9):
                y = yjump + k
                put_ext(y, rmin + 5, front(y) - 1, lambda ax: BEARD_D)
        else:
            b10 = sorted(y for y, c in row_cnt.items() if c >= 10)
            if not b10:
                continue
            t0 = min(b10)
            rmin = row_min[t0]

            def is_beard_h(y, x):
                return t0 <= y <= t0 + 4 and x <= rmin + 10

            _set_skin_as_beard(
                s,
                skin,
                x0,
                y0,
                is_beard_h,
                lambda y, x: BEARD_D if y in (t0, t0 + 4) else BEARD_M,
            )
            for k in range(0, 5):
                y = t0 + k
                put_ext(
                    y,
                    rmin - 2,
                    rmin - 1,
                    lambda ax, rr=rmin, kk=k: (
                        BEARD_L if (ax == rr - 1 and 1 <= kk <= 3) else BEARD_M
                    ),
                )
    return out


MODIFIERS = {"beard": lambda frames, box: apply_beards(frames, box)}
