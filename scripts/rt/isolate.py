"""Smart transparent PNG isolation for multi-plane paper-cut diorama plates."""
from bisect import bisect_left
from collections import deque
from fnmatch import fnmatch
from pathlib import Path
import numpy as np
import skia as sk


def _hex_rgb(col):
    if isinstance(col, (tuple, list)):
        return tuple(int(v) for v in col[:3])
    s = str(col).lstrip('#')
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _row_runs(mask):
    """Extract horizontal contiguous True runs [(x0, x1), ...] for every row."""
    h, w = mask.shape
    rows = []
    for y in range(h):
        row = mask[y]
        if not row.any():
            rows.append([])
            continue
        padded = np.empty(w + 2, dtype=np.int8)
        padded[0] = 0
        padded[-1] = 0
        padded[1:-1] = row
        diff = np.diff(padded)
        starts = np.flatnonzero(diff == 1)
        ends = np.flatnonzero(diff == -1)
        rows.append(list(zip(starts.tolist(), ends.tolist())))
    return rows


def _flood_fill_mask(mask, seeds):
    """Fast scanline-run BFS flood-fill on a boolean mask."""
    h, w = mask.shape
    rows = _row_runs(mask)
    starts_by_row = [[a for a, _ in r] for r in rows]
    visited = [[False] * len(r) for r in rows]
    queue = deque()

    def enqueue_point(x, y):
        if not (0 <= y < h and 0 <= x < w) or not mask[y, x]:
            return
        starts = starts_by_row[y]
        idx = bisect_left(starts, x + 1) - 1
        if 0 <= idx < len(rows[y]):
            a, b = rows[y][idx]
            if a <= x < b and not visited[y][idx]:
                visited[y][idx] = True
                queue.append((y, idx))

    for sx, sy in seeds:
        enqueue_point(sx, sy)

    while queue:
        y, idx = queue.popleft()
        a, b = rows[y][idx]
        for ny in (y - 1, y + 1):
            if not (0 <= ny < h) or not rows[ny]:
                continue
            n_starts = starts_by_row[ny]
            j = max(0, bisect_left(n_starts, a) - 1)
            n_row = rows[ny]
            n_vis = visited[ny]
            while j < len(n_row):
                na, nb = n_row[j]
                if na >= b:
                    break
                if nb > a and not n_vis[j]:
                    n_vis[j] = True
                    queue.append((ny, j))
                j += 1

    out = np.zeros((h, w), dtype=bool)
    for y, (r, v) in enumerate(zip(rows, visited)):
        for (a, b), hit in zip(r, v):
            if hit:
                out[y, a:b] = True
    return out


def _clean_corner_watermark(fg_mask, corner_frac=0.11):
    """Remove isolated floating watermark islands wholly inside the bottom-right corner zone."""
    h, w = fg_mask.shape
    x0 = max(0, int(round(w * (1.0 - corner_frac))))
    y0 = max(0, int(round(h * (1.0 - corner_frac))))
    sub = fg_mask[y0:h, x0:w]
    if not sub.any():
        return fg_mask, False
    sh, sw = sub.shape
    # Flood foreground pixels connected to the inner boundary (top/left edges of corner box).
    inner_seeds = []
    for x in range(sw):
        if sub[0, x]:
            inner_seeds.append((x, 0))
    for y in range(sh):
        if sub[y, 0]:
            inner_seeds.append((0, y))
    connected = _flood_fill_mask(sub, inner_seeds) if inner_seeds else np.zeros_like(sub)
    isolated = sub & ~connected
    if not isolated.any():
        return fg_mask, False
    # Only clear small/medium floating marks (up to 40% of the corner box area).
    if int(isolated.sum()) > int(sh * sw * 0.40):
        return fg_mask, False
    cleaned = fg_mask.copy()
    cleaned[y0:h, x0:w] &= ~isolated
    return cleaned, True


def _blur3x3(arr):
    """Fast separable 3x3 Gaussian-like smoothing ([1, 2, 1] / 4) on a 2D float32 array."""
    p = np.pad(arr, 1, mode='edge')
    horiz = (p[:, :-2] + 2.0 * p[:, 1:-1] + p[:, 2:]) * 0.25
    return (horiz[:-2, :] + 2.0 * horiz[1:-1, :] + horiz[2:, :]) * 0.25


def _dilate_once(mask):
    p = np.pad(mask, 1, mode='constant', constant_values=False)
    return (
        p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
        p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
        p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
    )


def _dilate_disk(mask, radius):
    r = int(round(radius))
    if r <= 0:
        return mask
    h, w = mask.shape
    p = np.pad(mask, r, mode='constant', constant_values=False)
    out = np.zeros_like(mask)
    r2 = radius * radius + 1e-6
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r2:
                out |= p[r + dy:r + dy + h, r + dx:r + dx + w]
    return out


def _unmatte_edge(arr, mask, bg):
    """Recover coverage where a scanned edge mixes interior pigment and backdrop.

    Work only on the inside pixel of the flood boundary. Do not erode thin
    details, enclosed highlights or edges that do not fit a matte mixture.
    """
    edge = mask & _dilate_once(~mask)
    core = mask & ~edge
    y, x = np.nonzero(edge & _dilate_once(core))
    if not len(y):
        return 0
    weight = _blur3x3(core.astype(np.float32))[y,x]
    interior = np.stack([_blur3x3(arr[:,:,i]*core.astype(np.float32))[y,x]
                         for i in range(3)], axis=1) / weight[:,None]
    pigment = interior - bg
    observed = arr[y,x,:3].astype(np.float32) - bg
    strength = (pigment*pigment).sum(axis=1)
    coverage = (observed*pigment).sum(axis=1) / np.maximum(1, strength)
    residual = np.abs(observed - pigment*coverage[:,None]).max(axis=1)
    ok = (strength > 90**2) & (coverage > 0) & (coverage < .95) & (residual < 10)
    arr[y[ok],x[ok],:3] = np.rint(interior[ok]).astype(np.uint8)
    arr[y[ok],x[ok],3] = np.rint(255*coverage[ok]).astype(np.uint8)
    return int(ok.sum())


def isolate_array(rgba, *, frame=False, tolerance=26, feather=1.0, clean_watermark=True,
                  crop=None, crop_pad=2, bg_color=(255, 255, 255), extra_seeds=(),
                  sticker_border=0, sticker_color='F7F2E7'):
    """Isolate foreground artwork from a solid backdrop array (H, W, 4 uint8 RGBA)."""
    arr = np.array(rgba, dtype=np.uint8, copy=True)
    h, w = arr.shape[:2]
    rgb = arr[:, :, :3].astype(np.int16)
    alpha_in = arr[:, :, 3]
    # Existing transparent cutouts already contain an authored matte. Keying
    # their white pixels again eats pale contours and softens hair twice.
    clear_corners = sum(alpha_in[y,x] < 16 for y in (0,-1) for x in (0,-1))
    native = bool((alpha_in < 16).mean() > .01 and clear_corners >= 2)

    if bg_color == 'auto':
        corners = np.array([
            arr[0, 0, :3], arr[0, w - 1, :3],
            arr[h - 1, 0, :3], arr[h - 1, w - 1, :3],
        ], dtype=np.int16)
        bg = np.median(corners, axis=0).astype(np.int16)
    else:
        bg = np.array(_hex_rgb(bg_color), dtype=np.int16)

    max_diff = np.max(np.abs(rgb - bg[None, None, :]), axis=2)
    bg_cand = (max_diff <= int(tolerance)) | (alpha_in < 16)

    # Seed all 4 outer edges.
    seeds = []
    for x in range(w):
        if bg_cand[0, x]:
            seeds.append((x, 0))
        if bg_cand[h - 1, x]:
            seeds.append((x, h - 1))
    for y in range(1, h - 1):
        if bg_cand[y, 0]:
            seeds.append((0, y))
        if bg_cand[y, w - 1]:
            seeds.append((w - 1, y))

    # For 16:9 foreground framing cutouts, also seed the central open window.
    if frame:
        for fy in (0.35, 0.50, 0.65):
            for fx in (0.32, 0.42, 0.50, 0.58, 0.68):
                sx = min(w - 1, max(0, int(round(fx * (w - 1)))))
                sy = min(h - 1, max(0, int(round(fy * (h - 1)))))
                if bg_cand[sy, sx]:
                    seeds.append((sx, sy))

    if native:
        seeds = []  # Only explicit holes should change an existing matte.
    for sx, sy in extra_seeds:
        px = int(round(sx * (w - 1))) if isinstance(sx, float) and 0.0 <= sx <= 1.0 else int(sx)
        py = int(round(sy * (h - 1))) if isinstance(sy, float) and 0.0 <= sy <= 1.0 else int(sy)
        if 0 <= px < w and 0 <= py < h and bg_cand[py, px]:
            seeds.append((px, py))

    if native:
        fg_mask = alpha_in > 0
        if seeds:
            fg_mask &= ~_flood_fill_mask(bg_cand & fg_mask, seeds)
    else:
        fg_mask = ~_flood_fill_mask(bg_cand, seeds) & (alpha_in >= 16)

    wm_removed = False
    if clean_watermark:
        # Match the QA visibility threshold. Faint fringe pixels can bridge
        # an otherwise isolated speck to the artwork on transparent input.
        visible = fg_mask & (alpha_in >= 16)
        cleaned, wm_removed = _clean_corner_watermark(visible)
        if wm_removed:
            fg_mask &= ~(visible & ~cleaned)

    recovered = 0
    if not native and feather and feather > 0 and not sticker_border and np.all(alpha_in == 255):
        recovered = _unmatte_edge(arr, fg_mask, bg)

    # Optional die-cut paper sticker border around isolated cutouts.
    if sticker_border and sticker_border > 0 and fg_mask.any():
        expanded = _dilate_disk(fg_mask, sticker_border)
        rim = expanded & ~fg_mask
        sr, sg, sb = _hex_rgb(sticker_color)
        arr[rim, 0] = sr
        arr[rim, 1] = sg
        arr[rim, 2] = sb
        alpha_in[rim] = 255
        fg_mask = expanded

    alpha = np.where(fg_mask, alpha_in, 0).astype(np.float32)

    # Subtle 1 px edge feathering + gentle white-fringe decontamination along boundary only.
    if not native and feather and feather > 0 and fg_mask.any():
        bg_now = ~fg_mask
        fg_edge = fg_mask & _dilate_once(bg_now)
        bg_edge = bg_now & _dilate_once(fg_mask)
        boundary = fg_edge | bg_edge
        soft = alpha.copy()
        passes = max(1, int(round(feather)))
        for _ in range(passes):
            blurred = _blur3x3(soft)
            # Keep interior crisp at 255; soften only the 1-px transition rim.
            soft = np.where(boundary, blurred, soft)
        # Preserve foreground core solidity while removing harsh aliasing steps.
        alpha = np.where(fg_mask & ~fg_edge, alpha, soft)
        alpha = np.where(bg_now & ~bg_edge, 0.0, alpha)

        # Decontaminate semi-transparent outer fringe toward nearest interior foreground color.
        if bg_edge.any():
            interior_rgb = np.where(fg_mask[:, :, None], arr[:, :, :3].astype(np.float32), 0.0)
            weight = fg_mask.astype(np.float32)
            w_blur = _blur3x3(weight)
            for ch in range(3):
                c_blur = _blur3x3(interior_rgb[:, :, ch])
                safe = np.where(w_blur > 1e-4, c_blur / np.maximum(w_blur, 1e-4), arr[:, :, ch])
                arr[:, :, ch] = np.where(bg_edge, np.clip(np.round(safe), 0, 255), arr[:, :, ch]).astype(np.uint8)

    arr[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    # Zero RGB on fully transparent pixels for clean PNG compression.
    arr[arr[:, :, 3] == 0, :3] = 0

    do_crop = (not frame) if crop is None else bool(crop)
    crop_box = (0, 0, w, h)
    if do_crop:
        nz = np.argwhere(arr[:, :, 3] > 0)
        if len(nz):
            y0, x0 = nz.min(axis=0)
            y1, x1 = nz.max(axis=0) + 1
            x0 = max(0, int(x0) - int(crop_pad))
            y0 = max(0, int(y0) - int(crop_pad))
            x1 = min(w, int(x1) + int(crop_pad))
            y1 = min(h, int(y1) + int(crop_pad))
            arr = np.ascontiguousarray(arr[y0:y1, x0:x1])
            crop_box = (x0, y0, x1, y1)

    transparent_ratio = round(float((arr[:, :, 3] == 0).mean()), 4)
    meta = {
        'width': int(arr.shape[1]),
        'height': int(arr.shape[0]),
        'source_size': [w, h],
        'crop_box': list(crop_box),
        'cropped': do_crop,
        'frame': bool(frame),
        'watermark_removed': wm_removed,
        'native_alpha': native,
        'unmatted_pixels': recovered,
        'transparent_ratio': transparent_ratio,
    }
    return arr, meta


def isolate_image(src, dest, **kwargs):
    """Read an image file, isolate transparent cutout alpha, and save lossless PNG."""
    src, dest = Path(src), Path(dest)
    im = sk.Image.open(str(src))
    if im is None:
        raise ValueError(f'Could not read image: {src}')
    rgba = im.toarray(colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kUnpremul_AlphaType)
    out_arr, meta = isolate_array(rgba, **kwargs)
    dest.parent.mkdir(parents=True, exist_ok=True)
    out_im = sk.Image.fromarray(
        np.ascontiguousarray(out_arr),
        colorType=sk.kRGBA_8888_ColorType,
        alphaType=sk.kUnpremul_AlphaType,
    )
    out_im.save(str(dest), sk.kPNG)
    meta['source'] = str(src)
    meta['dest'] = str(dest)
    return meta


def isolate_dir(src_dir, dest_dir, *, frame_patterns=('*frame*', 'fg_*', 'fg-*', '*gate*', '*doorway*', '*window*'),
                **kwargs):
    """Batch-isolate a directory of generated cutouts into transparent plate PNGs."""
    src_dir, dest_dir = Path(src_dir), Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for path in sorted(src_dir.iterdir()):
        if path.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
            continue
        stem = path.stem.lower()
        is_frame = kwargs.get('frame')
        if is_frame is None:
            is_frame = any(fnmatch(stem, pat) for pat in frame_patterns)
        opts = dict(kwargs)
        opts['frame'] = is_frame
        results.append(isolate_image(path, dest_dir / f'{path.stem}.png', **opts))
    return results
