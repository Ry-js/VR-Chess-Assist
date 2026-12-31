"""Read a VRChat chessboard screenshot and return piece placement.

Handoff note for the board reader. This describes the current source only.

What is in this file
- Close-up 2D boards are found from the green and cream square colors in
  _square_masks. That color filter is what separates the board from the table
  and room. Contours of that mask are turned into corner candidates with
  approxPolyDP, minAreaRect, and the extreme hull corners.
- A candidate is kept only when the warped square corners look like a green
  checkerboard. The best quad is warped, then _grid_lines and _fit_lines find
  nine evenly spaced grid lines. find_2d_board crops to that inner 8x8 and
  resizes it to 640x640 before the squares are read.
- Each cropped square is marked occupied when enough pixels differ from the
  square-corner background. The piece is then chosen by normalized
  cross-correlation against piece_templates_2d.npz, searching a small shift.
  When that match is a queen, color comes from the square-center brightness:
  a dark queen is written as q, and a lighter queen is written as Q. Other
  pieces still keep the template's color. The cutoff is the median gray of
  the square center, and a median below 75 is written as q. A plain mean of
  the whole square is not used, because that mean called the close-up queen
  on d5 black.
- Those 2D templates are mixed. Most were cut from the close-up sample after
  that board was cropped. The close-up has no black queen, so the black queen
  template was cut from the chess.com reference board in the standard starting
  position. The other reference starting-position pieces are not the templates
  used for the close-up read.
- If the 2D read does not contain both kings, recognize_bgr falls back to the
  older gold-border reader: gold mask, RANSAC border lines, perspective warp,
  occupancy from local contrast, and piece_templates.npz.
- The screenshot watcher still deletes a new file only after recognition and
  the window update return. That behavior is in watcher.py and gui.py, not in
  this file.

Explored, and not integrated
- Hole-filling inside piece masks is not in this reader. The 2D occupancy test
  is a color-difference fraction, with no hole fill.
- Piece sprite bounding-box checks are not in this reader. piece_shapes.npz is
  used to draw the on-screen board, not to accept or reject a detected piece.
- Using the full standard starting position as the 2D template bank was tried
  and did not read the close-up. It is not the integrated template set.

What is unfinished
- Far-angle perspective warp still breaks the later square read. On the far
  2D samples the crop can drop the a-file, and far2d-c can miss the board
  entirely. Several other far shots return a FEN that does not match the
  pieces on the board.
- Close-up grid crops can still shift, so a piece can bleed across a square
  edge. The current close-up sample happened to read as
  rnb1kbnr/ppp1pppp/8/3Q4/8/2N5/PPPP1PPP/R1BQKBNR, and that alignment is not
  yet reliable for every crop.
- The earlier gold-border reader is still the fallback, but a far shot that
  misses the 2D grid does not reliably return the FEN that reader used to
  produce.

What to do next
- Fix the perspective warp for far-angle boards so the 8x8 crop keeps every
  file and rank.
- Correct crop alignment on close-ups so pieces stay inside their squares.
- Then run the close-up and the far-angle samples end to end, and keep the
  gold-border fallback from replacing a bad 2D read with another bad FEN.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np

SIZE = 640
CELL = 80

_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), "piece_templates.npz")
_TEMPLATE_2D_PATH = os.path.join(os.path.dirname(__file__), "piece_templates_2d.npz")
_BANK = None
_BANK_2D = None


@dataclass
class Recognition:
    placement: str
    fen: str
    black_side: bool
    ok: bool
    message: str
    warped: np.ndarray | None = None


def _gold_mask(im, sat_min=70):
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, (14, sat_min, 70), (40, 255, 255))


def _border_mask(im, sat_min=70):
    h, w = im.shape[:2]
    mask = _gold_mask(im, sat_min)
    roi = np.zeros_like(mask)
    roi[int(h * 0.16) : int(h * 0.98), int(w * 0.08) : int(w * 0.92)] = 255
    mask = cv2.bitwise_and(mask, roi)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    cleaned = np.zeros_like(mask)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= 12:
            cleaned[labels == i] = 255
    return cleaned


def _ransac_line(pts, thresh=3.5, iters=600, min_inliers=12):
    if len(pts) < min_inliers:
        return None, None
    best_inliers = None
    best_count = 0
    rng = np.random.default_rng(1)
    n = len(pts)
    for _ in range(iters):
        i, j = rng.choice(n, 2, replace=False)
        p1, p2 = pts[i], pts[j]
        d = p2 - p1
        norm = np.linalg.norm(d)
        if norm < 12:
            continue
        d = d / norm
        normal = np.array([-d[1], d[0]], dtype=np.float32)
        dist = np.abs((pts - p1) @ normal)
        inliers = dist <= thresh
        count = int(inliers.sum())
        if count > best_count:
            best_count = count
            best_inliers = inliers
    if best_inliers is None or best_count < min_inliers:
        return None, None
    sel = pts[best_inliers]
    vx, vy, x0, y0 = cv2.fitLine(sel, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
    return (float(x0), float(y0), float(vx), float(vy)), best_inliers


def _line_angle(line):
    ang = np.degrees(np.arctan2(line[3], line[2]))
    return (ang + 180.0) % 180.0


def _angle_diff(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _intersect(l1, l2):
    x1, y1, vx1, vy1 = l1
    x2, y2, vx2, vy2 = l2
    matrix = np.array([[vx1, -vx2], [vy1, -vy2]], dtype=np.float64)
    rhs = np.array([x2 - x1, y2 - y1], dtype=np.float64)
    try:
        t, _u = np.linalg.solve(matrix, rhs)
    except np.linalg.LinAlgError:
        return None
    return np.array([x1 + t * vx1, y1 + t * vy1], dtype=np.float32)


def _far_end(side_pts, side_line, near_pt):
    order = np.argsort(side_pts[:, 1])
    tip = side_pts[order[0]]
    x0, y0, vx, vy = side_line
    direction = np.array([vx, vy], dtype=np.float32)
    t = np.dot(tip - np.array([x0, y0], dtype=np.float32), direction)
    proj = np.array([x0, y0], dtype=np.float32) + t * direction
    if proj[1] >= near_pt[1] - 20:
        proj = tip
    return proj.astype(np.float32)


def _quad_usable(im, quad):
    if quad is None or getattr(quad, "shape", None) != (4, 2):
        return False
    if not np.isfinite(quad).all():
        return False
    height, width = im.shape[:2]
    area = float(cv2.contourArea(quad.astype(np.float32)))
    if area < 0.06 * height * width:
        return False
    sides = [float(np.linalg.norm(quad[(i + 1) % 4] - quad[i])) for i in range(4)]
    return min(sides) >= 80.0


def _find_board_quad_at(im, sat_min):
    mask = _border_mask(im, sat_min)
    ys, xs = np.where(mask > 0)
    if len(xs) < 40:
        return None
    pts = np.stack([xs, ys], axis=1).astype(np.float32)
    near, near_inl = _ransac_line(pts, thresh=3.2, min_inliers=40)
    if near is None:
        return None
    rest = pts[~near_inl]
    sides = []
    remain = rest
    for _ in range(6):
        line, inl = _ransac_line(remain, thresh=3.4, min_inliers=20)
        if line is None:
            break
        if _angle_diff(_line_angle(line), _line_angle(near)) >= 25:
            sides.append((line, remain[inl]))
        remain = remain[~inl]
        if len(sides) >= 2:
            break
    if len(sides) < 2:
        return None
    sides = sorted(sides, key=lambda item: item[1][:, 0].mean())
    left, right = sides[0][0], sides[1][0]
    left_pts, right_pts = sides[0][1], sides[1][1]
    bl = _intersect(near, left)
    br = _intersect(near, right)
    if bl is None or br is None:
        return None
    tl = _far_end(left_pts, left, bl)
    tr = _far_end(right_pts, right, br)
    far_candidates = remain
    if len(far_candidates) >= 6:
        mid_y = 0.5 * (tl[1] + tr[1])
        band = far_candidates[np.abs(far_candidates[:, 1] - mid_y) < 28]
        if len(band) >= 6:
            far, _ = _ransac_line(band, thresh=4.0, iters=250, min_inliers=6)
            if far is not None and _angle_diff(_line_angle(far), _line_angle(near)) <= 25:
                tl2 = _intersect(far, left)
                tr2 = _intersect(far, right)
                if tl2 is not None and np.linalg.norm(tl2 - tl) < 35:
                    tl = tl2
                if tr2 is not None and np.linalg.norm(tr2 - tr) < 35:
                    tr = tr2
    return np.stack([tl, tr, br, bl]).astype(np.float32)


def find_board_quad(im):
    # The default gold mask finds the metallic boards. Dimmer shots let the
    # square interiors into that mask, so a missing or collapsed quad retries
    # with a stricter saturation cut that keeps the gold border.
    quad = _find_board_quad_at(im, 70)
    if _quad_usable(im, quad):
        return quad
    fallback = _find_board_quad_at(im, 170)
    if _quad_usable(im, fallback):
        return fallback
    return None


def warp_board(im, quad, size=SIZE):
    dst = np.array(
        [[0, 0], [size - 1, 0], [size - 1, size - 1], [0, size - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(quad, dst)
    return cv2.warpPerspective(im, matrix, (size, size))


def camera_behind_black(board):
    gray = cv2.cvtColor(board, cv2.COLOR_BGR2GRAY)
    near = float(gray[7 * CELL :, :].mean())
    far = float(gray[:CELL, :].mean())
    return near < far


def _features(board):
    gray = cv2.cvtColor(board, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mean = cv2.blur(gray, (5, 5))
    sq = cv2.blur(gray * gray, (5, 5))
    std = np.sqrt(np.maximum(sq - mean * mean, 0))
    mask = (std > 9).astype(np.uint8)
    for y in range(SIZE):
        if min(y % CELL, CELL - (y % CELL)) <= 6:
            mask[y, :] = 0
    hsv = cv2.cvtColor(board, cv2.COLOR_BGR2HSV)
    feats = []
    for r in range(8):
        row = []
        for c in range(8):
            upper = std[r * CELL + 8 : r * CELL + 34, c * CELL + 12 : c * CELL + 68]
            band = mask[r * CELL + 38 : r * CELL + 72, c * CELL + 8 : c * CELL + 72]
            green = hsv[r * CELL + 20 : r * CELL + 70, c * CELL + 16 : c * CELL + 64]
            gfrac = float(
                (
                    (green[:, :, 0] >= 35)
                    & (green[:, :, 0] <= 95)
                    & (green[:, :, 1] > 50)
                    & (green[:, :, 2] > 40)
                ).mean()
            )
            row.append(
                {
                    "u": float((upper > 9).mean()),
                    "base": int(band.sum(axis=1).max()) if band.size else 0,
                    "green": gfrac,
                }
            )
        feats.append(row)
    return feats


def _occupancy(feats):
    occ = [[False] * 8 for _ in range(8)]
    for c in range(8):
        feat = feats[0][c]
        occ[0][c] = feat["u"] >= 0.08 or feat["base"] >= 32
        feat = feats[1][c]
        occ[1][c] = feat["base"] >= 32
    for r in range(2, 6):
        for c in range(8):
            feat = feats[r][c]
            behind = feats[r - 1][c]
            occ[r][c] = feat["base"] >= 40 and behind["u"] >= 0.09
    for c in range(8):
        feat = feats[6][c]
        behind = feats[5][c]
        continues = behind["u"] >= 0.08
        occ[6][c] = feat["base"] >= 42 or (
            (feat["u"] >= 0.09 or feat["green"] >= 0.10) and continues
        )
        feat = feats[7][c]
        occ[7][c] = feat["u"] >= 0.20 or feat["base"] >= 40
    return occ


def piece_patch(board, r, c):
    y0 = max(0, r * CELL - 36)
    y1 = min(SIZE, (r + 1) * CELL - 4)
    x0 = c * CELL + 4
    x1 = (c + 1) * CELL - 4
    crop = board[y0:y1, x0:x1]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (40, 64), interpolation=cv2.INTER_AREA)
    return cv2.equalizeHist(gray)


def _score(a, b):
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    a = (a - a.mean()) / (a.std() + 1e-6)
    b = (b - b.mean()) / (b.std() + 1e-6)
    return float((a * b).mean())


def _load_bank():
    global _BANK
    if _BANK is None:
        if not os.path.isfile(_TEMPLATE_PATH):
            raise RuntimeError("Piece templates are missing: " + _TEMPLATE_PATH)
        data = np.load(_TEMPLATE_PATH, allow_pickle=False)
        _BANK = {
            "chars": data["chars"],
            "bands": data["bands"],
            "sides": data["sides"],
            "patches": data["patches"],
        }
    return _BANK


def _classify(board, occ, black_side):
    bank = _load_bank()
    types = [[None] * 8 for _ in range(8)]
    side_flag = 1 if black_side else 0
    for r in range(8):
        for c in range(8):
            if not occ[r][c]:
                continue
            patch = piece_patch(board, r, c)
            band = 0 if r <= 1 else (2 if r >= 6 else 1)
            best = None
            best_score = -9.0
            for i in range(len(bank["chars"])):
                if int(bank["sides"][i]) != side_flag:
                    continue
                score = _score(patch, bank["patches"][i])
                if int(bank["bands"][i]) == band:
                    score += 0.03
                if score > best_score:
                    best_score = score
                    best = str(bank["chars"][i])
            types[r][c] = best or "P"
    return types


def placement_from_types(types, black_side):
    grid = [[""] * 8 for _ in range(8)]
    for r in range(8):
        for c in range(8):
            piece = types[r][c]
            if not piece:
                continue
            if black_side:
                rank = r
                file_index = 7 - c
            else:
                rank = 7 - r
                file_index = c
            grid[rank][file_index] = piece
    rows = []
    for rank in range(7, -1, -1):
        empty = 0
        text = ""
        for file_index in range(8):
            piece = grid[rank][file_index]
            if not piece:
                empty += 1
            else:
                if empty:
                    text += str(empty)
                    empty = 0
                text += piece
        if empty:
            text += str(empty)
        rows.append(text)
    return "/".join(rows)


def castling_field(placement):
    # Keep a right only while that king and rook still stand on their home squares.
    rights = ""
    rows = placement.split("/")
    if len(rows) != 8:
        return "-"
    rank8 = rows[0]
    rank1 = rows[7]

    def expand(row):
        out = []
        for ch in row:
            if ch.isdigit():
                out.extend(["."] * int(ch))
            else:
                out.append(ch)
        return out

    white = expand(rank1)
    black = expand(rank8)
    if len(white) == 8 and white[4] == "K":
        if white[7] == "R":
            rights += "K"
        if white[0] == "R":
            rights += "Q"
    if len(black) == 8 and black[4] == "k":
        if black[7] == "r":
            rights += "k"
        if black[0] == "r":
            rights += "q"
    return rights or "-"


def _square_masks(im):
    b, g, r = cv2.split(im)
    ri, gi, bi = r.astype(np.int16), g.astype(np.int16), b.astype(np.int16)
    light = (ri > 145) & (gi > 145) & (bi > 110) & (np.abs(ri - gi) < 50) & (gi + 12 >= bi) & (ri + 18 >= bi)
    dark = (gi > 75) & (gi > ri + 6) & (gi > bi + 12) & (ri > 40) & (ri < 190) & (bi < 160) & (gi < 220)
    return light, dark


def _order_quad(pts):
    pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
    sums = pts.sum(axis=1)
    diff = np.diff(pts, axis=1).ravel()
    ordered = np.stack([pts[np.argmin(sums)], pts[np.argmin(diff)], pts[np.argmax(sums)], pts[np.argmax(diff)]])
    if len({(round(float(p[0]), 1), round(float(p[1]), 1)) for p in ordered}) < 4:
        center = pts.mean(axis=0)
        ang = np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0])
        ordered = pts[np.argsort(ang)]
        start = int(np.argmin(ordered.sum(axis=1)))
        ordered = np.roll(ordered, -start, axis=0)
    return ordered.astype(np.float32)


def _expand_quad(quad, frac):
    quad = _order_quad(quad)
    center = quad.mean(axis=0)
    return (center + (quad - center) * (1.0 + frac)).astype(np.float32)


def _square_corner_means(lab, cell):
    means = np.zeros((8, 8, 3), np.float32)
    inset = max(1, int(round(cell * 0.18)))
    rad = max(1, int(round(cell * 0.08)))
    height, width = lab.shape[:2]
    for r in range(8):
        for c in range(8):
            samples = []
            y1 = r * cell
            x1 = c * cell
            corners = (
                (x1 + inset, y1 + inset),
                (x1 + cell - inset, y1 + inset),
                (x1 + inset, y1 + cell - inset),
                (x1 + cell - inset, y1 + cell - inset),
            )
            for x, y in corners:
                xa, xb = max(0, x - rad), min(width, x + rad + 1)
                ya, yb = max(0, y - rad), min(height, y + rad + 1)
                if xb > xa and yb > ya:
                    samples.append(lab[ya:yb, xa:xb].reshape(-1, 3).mean(axis=0))
            if samples:
                means[r, c] = np.mean(samples, axis=0)
    return means


def _checker_score(board):
    lab = cv2.cvtColor(board, cv2.COLOR_BGR2LAB).astype(np.float32)
    cell = board.shape[0] // 8
    means = _square_corner_means(lab, cell)
    even = []
    odd = []
    for r in range(8):
        for c in range(8):
            (even if (r + c) % 2 == 0 else odd).append(means[r, c])
    even = np.stack(even)
    odd = np.stack(odd)
    even_m = even.mean(axis=0)
    odd_m = odd.mean(axis=0)
    sep = float(np.linalg.norm(even_m - odd_m))
    spread = float(even.std(axis=0).mean() + odd.std(axis=0).mean())
    greenish = min(even_m[1], odd_m[1]) < 128 and abs(even_m[1] - odd_m[1]) > 4
    score = sep - 0.65 * spread
    if not greenish:
        score *= 0.35
    return score


def _candidate_quads(im):
    light, dark = _square_masks(im)
    mask = np.where(light | dark, 255, 0).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
    found, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    height, width = im.shape[:2]
    quads = []
    for cnt in found:
        area = cv2.contourArea(cnt)
        if area < 0.006 * height * width:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        if dark[y : y + bh, x : x + bw].mean() < 0.04 or light[y : y + bh, x : x + bw].mean() < 0.04:
            continue
        hull = cv2.convexHull(cnt)
        peri = cv2.arcLength(hull, True)
        options = []
        for eps in np.linspace(0.01, 0.08, 12):
            approx = cv2.approxPolyDP(hull, float(eps) * peri, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                options.append(approx.reshape(4, 2).astype(np.float32))
                break
        options.append(cv2.boxPoints(cv2.minAreaRect(cnt)).astype(np.float32))
        pts = hull.reshape(-1, 2).astype(np.float32)
        if len(pts) >= 4:
            options.append(
                _order_quad(
                    np.stack(
                        [
                            pts[np.argmin(pts[:, 0] + pts[:, 1])],
                            pts[np.argmin(-pts[:, 0] + pts[:, 1])],
                            pts[np.argmax(pts[:, 0] + pts[:, 1])],
                            pts[np.argmax(-pts[:, 0] + pts[:, 1])],
                        ]
                    )
                )
            )
        for quad in options:
            quad = _order_quad(quad)
            if np.any(quad[:, 0] < -0.05 * width) or np.any(quad[:, 0] > 1.05 * width):
                continue
            if np.any(quad[:, 1] < -0.05 * height) or np.any(quad[:, 1] > 1.05 * height):
                continue
            board = warp_board(im, quad, 256)
            quads.append((_checker_score(board), quad))
    quads.sort(key=lambda item: item[0], reverse=True)
    return quads


def _edge_clusters(proj):
    thr = float(proj.mean() + 0.55 * proj.std())
    idx = np.where(proj > thr)[0]
    clusters = []
    for x in idx:
        if not clusters or x - clusters[-1][-1] > 6:
            clusters.append([int(x)])
        else:
            clusters[-1].append(int(x))
    return [int(round(float(np.mean(c)))) for c in clusters]


def _grid_lines(board):
    lab = cv2.cvtColor(board, cv2.COLOR_BGR2LAB).astype(np.int16)
    da = np.abs(np.diff(lab[:, :, 1], axis=1))
    dl = np.abs(np.diff(lab[:, :, 0], axis=1))
    vproj = np.median(da, axis=0) + 0.35 * np.median(dl, axis=0)
    db = np.abs(np.diff(lab[:, :, 1], axis=0))
    dly = np.abs(np.diff(lab[:, :, 0], axis=0))
    hproj = np.median(db, axis=1) + 0.35 * np.median(dly, axis=1)
    return _edge_clusters(vproj), _edge_clusters(hproj)


def _fit_lines(lines, size=SIZE):
    if len(lines) < 7:
        return None
    lines = sorted(lines)
    best = None
    for i in range(len(lines)):
        for j in range(i + 6, len(lines)):
            span = lines[j] - lines[i]
            cell = span / 8.0
            if cell < size / 10.0 or cell > size / 7.2:
                continue
            expect = [lines[i] + k * cell for k in range(9)]
            err = 0.0
            used = 0
            for e in expect:
                dist = min(abs(e - ln) for ln in lines)
                if dist < cell * 0.18:
                    used += 1
                    err += dist
            if used < 7:
                continue
            score = used * 10 - err
            if best is None or score > best[0]:
                best = (score, expect)
    if best is None:
        return None
    return best[1]


def find_2d_board(im):
    # Locate the green 8x8, then crop to the inner grid so side panels stay out.
    quads = _candidate_quads(im)
    if not quads or quads[0][0] < 12:
        return None
    warped = warp_board(im, _expand_quad(quads[0][1], 0.02), SIZE)
    vlines, hlines = _grid_lines(warped)
    vfit, hfit = _fit_lines(vlines), _fit_lines(hlines)
    if vfit is None or hfit is None:
        return None
    x0, x1 = int(round(vfit[0])), int(round(vfit[-1]))
    y0, y1 = int(round(hfit[0])), int(round(hfit[-1]))
    crop = warped[max(0, y0) : min(SIZE, y1), max(0, x0) : min(SIZE, x1)]
    if crop.size == 0 or crop.shape[0] < 200 or crop.shape[1] < 200:
        return None
    return cv2.resize(crop, (SIZE, SIZE), interpolation=cv2.INTER_AREA)


def _bg_of(patch):
    h, w = patch.shape[:2]
    corners = np.concatenate(
        [
            patch[2:10, 2:10].reshape(-1, 3),
            patch[2:10, w - 10 : w - 2].reshape(-1, 3),
            patch[h - 10 : h - 2, 2:10].reshape(-1, 3),
            patch[h - 10 : h - 2, w - 10 : w - 2].reshape(-1, 3),
        ]
    ).astype(np.float32)
    return np.median(corners, axis=0)


def _piece_feature(patch):
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32)
    bg = _bg_of(patch)
    bg_gray = float(cv2.cvtColor(np.uint8([[bg]]), cv2.COLOR_BGR2GRAY)[0, 0])
    feat = gray - bg_gray
    feat[:4, :] = 0
    feat[-4:, :] = 0
    feat[:, :4] = 0
    feat[:, -4:] = 0
    feat[:14, :14] = 0
    feat[-14:, -16:] = 0
    return feat


def _ncc(a, b):
    a = a.astype(np.float32).ravel()
    b = b.astype(np.float32).ravel()
    a = a - a.mean()
    b = b - b.mean()
    denom = float(np.sqrt((a * a).sum() * (b * b).sum())) + 1e-6
    return float((a * b).sum() / denom)


def _best_shift(feat, templ):
    best = -1.0
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            shifted = np.roll(np.roll(templ, dy, 0), dx, 1)
            score = _ncc(feat, shifted)
            if score > best:
                best = score
    return best


def _occupied_2d(patch):
    bg = _bg_of(patch)
    diff = np.linalg.norm(patch.astype(np.float32) - bg, axis=2)
    core = diff[6:74, 6:74]
    return float((core > 20).mean())


def _load_bank_2d():
    global _BANK_2D
    if _BANK_2D is None:
        if not os.path.isfile(_TEMPLATE_2D_PATH):
            raise RuntimeError("2D piece templates are missing: " + _TEMPLATE_2D_PATH)
        data = np.load(_TEMPLATE_2D_PATH, allow_pickle=False)
        _BANK_2D = {
            "names": [str(n) for n in data["names"]],
            "features": data["features"],
        }
    return _BANK_2D


# Square-center median gray. Dark queens on the far boards measured 45 to 67.
# The shaded white queen on the close-up measured 84, and the other white
# queens on these boards measured above 160.
_QUEEN_DARK_MEDIAN = 75


def _queen_from_brightness(patch):
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    center = gray[20:60, 20:60]
    if float(np.median(center)) < _QUEEN_DARK_MEDIAN:
        return "q"
    return "Q"


def _classify_2d(board):
    bank = _load_bank_2d()
    rows = []
    for r in range(8):
        row = []
        for c in range(8):
            patch = board[r * CELL : (r + 1) * CELL, c * CELL : (c + 1) * CELL]
            if _occupied_2d(patch) < 0.06:
                row.append(None)
                continue
            feat = _piece_feature(patch)
            best = None
            best_score = -9.0
            for i, name in enumerate(bank["names"]):
                score = _best_shift(feat, bank["features"][i])
                if score > best_score:
                    best_score = score
                    best = name
            if best in ("Q", "q"):
                best = _queen_from_brightness(patch)
            row.append(best)
        rows.append(row)
    return rows


def _black_side_2d(rows):
    bottom_w = bottom_b = top_w = top_b = 0
    for r in range(8):
        for c in range(8):
            piece = rows[r][c]
            if not piece:
                continue
            if r >= 6:
                if piece.isupper():
                    bottom_w += 1
                else:
                    bottom_b += 1
            if r <= 1:
                if piece.isupper():
                    top_w += 1
                else:
                    top_b += 1
    return bottom_b + top_w > bottom_w + top_b


def _recognize_gold(im, side_to_move):
    quad = find_board_quad(im)
    if quad is None:
        return None
    board = warp_board(im, quad)
    black_side = camera_behind_black(board)
    feats = _features(board)
    occ = _occupancy(feats)
    types = _classify(board, occ, black_side)
    placement = placement_from_types(types, black_side)
    return placement, black_side, board


def _recognition(placement, black_side, board, side_to_move):
    turn = "w" if side_to_move == "w" else "b"
    fen = "%s %s %s - 0 1" % (placement, turn, castling_field(placement))
    side = "black" if black_side else "white"
    return Recognition(placement, fen, black_side, True, "Read the board from the %s side." % side, board)


def recognize_bgr(im, side_to_move="w"):
    if im is None or im.size == 0:
        return Recognition("", "", False, False, "The screenshot could not be read.")
    board_2d = find_2d_board(im)
    partial = None
    if board_2d is not None:
        rows = _classify_2d(board_2d)
        black_side = _black_side_2d(rows)
        placement = placement_from_types(rows, black_side)
        partial = (placement, black_side, board_2d)
        if "K" in placement and "k" in placement:
            return _recognition(placement, black_side, board_2d, side_to_move)
    gold = _recognize_gold(im, side_to_move)
    if gold is not None:
        placement, black_side, board = gold
        return _recognition(placement, black_side, board, side_to_move)
    if partial is not None:
        placement, black_side, board = partial
        return _recognition(placement, black_side, board, side_to_move)
    return Recognition("", "", False, False, "No chessboard border was found in the screenshot.")


def recognize_path(path, side_to_move="w"):
    im = cv2.imread(path)
    if im is None:
        return Recognition("", "", False, False, "Could not read image: " + path)
    return recognize_bgr(im, side_to_move)
