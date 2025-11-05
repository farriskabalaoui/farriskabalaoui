# ArcAgent Integration Patch

## Critical Fixes for 16/16 Score

Add these methods to your ArcAgent class and call them in make_predictions():

### 1. Fix fractal maze (28e73c20)

Replace your incomplete `_unify_fractal_maze_from_zeros` with:

```python
def _unify_fractal_maze_from_zeros(self, trains):
    # Check all inputs are zeros
    for s in trains:
        X = self._as_int(s.get_input_data().data())
        if not np.all(X == 0):
            return None

    # Learn color and dimensions from training outputs
    if not trains:
        return None

    Y0 = self._as_int(trains[0].get_output_data().data())
    nz = np.unique(Y0[Y0 != 0])
    if nz.size != 1:
        return None
    color = int(nz[0])
    H, W = Y0.shape

    def generate_maze(h, w, c):
        grid = np.zeros((h, w), dtype=int)

        def draw_layer(r0, r1, c0, c1):
            height, width = r1 - r0, c1 - c0
            if height < 3 or width < 3:
                return

            # Draw border
            grid[r0, c0:c1] = c
            grid[r1-1, c0:c1] = c
            grid[r0:r1, c0] = c
            grid[r0:r1, c1-1] = c

            # Add corridor opening (second row, second from right)
            if height > 2 and width > 2:
                grid[r0 + 1, c1 - 2] = 0

            # Recurse
            draw_layer(r0 + 1, r1 - 1, c0 + 1, c1 - 1)

        draw_layer(0, h, 0, w)
        return grid

    # Verify against all training examples
    for s in trains:
        Y = self._as_int(s.get_output_data().data())
        if Y.shape != (H, W):
            return None
        expected = generate_maze(H, W, color)
        if not np.array_equal(expected, Y):
            return None

    return lambda Xt: generate_maze(H, W, color)
```

### 2. Fix simple color filter (f76d97a5)

Add this new specialist:

```python
def _unify_simple_color_zeroing(self, trains):
    """Zero out specific colors, keep others unchanged"""
    keep_palette = None

    for s in trains:
        X = self._as_int(s.get_input_data().data())
        Y = self._as_int(s.get_output_data().data())

        if X.shape != Y.shape:
            return None

        # Y palette is what we keep (except 0)
        y_colors = set(np.unique(Y).tolist()) - {0}

        # Build expected
        expected = np.zeros_like(X)
        for c in y_colors:
            expected[X == c] = c

        if not np.array_equal(expected, Y):
            return None

        if keep_palette is None:
            keep_palette = frozenset(y_colors)
        elif keep_palette != frozenset(y_colors):
            return None

    if keep_palette is None:
        return None

    def apply(Xt, keep=keep_palette):
        A = self._as_int(Xt)
        out = np.zeros_like(A)
        for c in keep:
            out[A == c] = c
        return out

    return apply
```

### 3. Fix singleton movement to bottom (d687bc17)

Add:

```python
def _unify_move_singletons_to_frame_bottom(self, trains):
    """Move singletons to bottom row at their column"""
    frame_colors = None

    for s in trains:
        X = self._as_int(s.get_input_data().data())
        Y = self._as_int(s.get_output_data().data())

        if X.shape != Y.shape:
            return None

        H, W = X.shape

        # Identify frame (border) colors
        border = (set(X[0, :]) | set(X[H-1, :]) | set(X[:, 0]) | set(X[:, W-1])) - {0}

        if frame_colors is None:
            frame_colors = border
        elif frame_colors != border:
            return None

        # Find singletons (appear once, not in border)
        vals, cnts = np.unique(X, return_counts=True)
        singletons = {int(v) for v, c in zip(vals, cnts)
                      if c == 1 and v not in frame_colors and v != 0}

        # Build expected
        expected = X.copy()
        for color in singletons:
            pos = np.argwhere(X == color)
            if pos.shape[0] == 1:
                r, c = pos[0]
                # Clear original
                expected[r, c] = 0
                # Move to bottom-2 (to avoid overwriting border)
                if H > 2:
                    expected[H-2, c] = color

        if not np.array_equal(expected, Y):
            return None

    if frame_colors is None:
        return None

    def apply(Xt, fc=frame_colors):
        A = self._as_int(Xt).copy()
        H, W = A.shape

        vals, cnts = np.unique(A, return_counts=True)
        singletons = {int(v) for v, c in zip(vals, cnts)
                      if c == 1 and v not in fc and v != 0}

        for color in singletons:
            pos = np.argwhere(A == color)
            if pos.shape[0] == 1:
                r, c = pos[0]
                A[r, c] = 0
                if H > 2:
                    A[H-2, c] = color

        return A

    return apply
```

### 4. Fix crop to non-marker color (3de23699)

Add:

```python
def _unify_crop_nonmarker_bbox(self, trains):
    """Crop to bbox of non-marker color"""
    marker = None
    keep_color = None

    for s in trains:
        X = self._as_int(s.get_input_data().data())
        Y = self._as_int(s.get_output_data().data())

        x_pal = set(np.unique(X).tolist()) - {0}
        y_pal = set(np.unique(Y).tolist()) - {0}

        markers = x_pal - y_pal
        if len(markers) != 1 or len(y_pal) != 1:
            return None

        m = int(list(markers)[0])
        k = int(list(y_pal)[0])

        # Crop to bbox of k
        pos = np.argwhere(X == k)
        if pos.size == 0:
            return None

        r0, r1 = pos[:, 0].min(), pos[:, 0].max() + 1
        c0, c1 = pos[:, 1].min(), pos[:, 1].max() + 1

        result = np.zeros((r1-r0, c1-c0), dtype=int)
        result[X[r0:r1, c0:c1] == k] = k

        if not np.array_equal(result, Y):
            return None

        if marker is None:
            marker, keep_color = m, k
        elif (marker, keep_color) != (m, k):
            return None

    if marker is None:
        return None

    def apply(Xt, k=keep_color):
        A = self._as_int(Xt)
        pos = np.argwhere(A == k)
        if pos.size == 0:
            return np.zeros((1, 1), dtype=int)

        r0, r1 = pos[:, 0].min(), pos[:, 0].max() + 1
        c0, c1 = pos[:, 1].min(), pos[:, 1].max() + 1

        result = np.zeros((r1-r0, c1-c0), dtype=int)
        result[A[r0:r1, c0:c1] == k] = k
        return result

    return apply
```

### 5. Fix cross pattern generation (f35d900a)

Add:

```python
def _unify_singleton_plus_pattern(self, trains):
    """Generate plus/cross patterns around singletons"""
    pattern_color = None
    singleton_colors = None

    for s in trains:
        X = self._as_int(s.get_input_data().data())
        Y = self._as_int(s.get_output_data().data())

        if X.shape != Y.shape:
            return None

        # Find new color in Y
        y_pal = set(np.unique(Y).tolist())
        x_pal = set(np.unique(X).tolist())
        new_colors = y_pal - x_pal
        if len(new_colors) != 1:
            return None

        pc = int(list(new_colors)[0])

        # Find singletons in X
        vals, cnts = np.unique(X, return_counts=True)
        sings = {int(v) for v, c in zip(vals, cnts) if c == 1 and v != 0}

        if not sings:
            return None

        H, W = X.shape
        expected = X.copy()

        for color in sings:
            pos = np.argwhere(X == color)
            if pos.shape[0] != 1:
                continue
            r, c = pos[0]

            # Create plus pattern: 3x3 cross + vertical extension
            # Top, center, bottom of cross
            for dr in [-1, 0, 1]:
                nr = r + dr
                if 0 <= nr < H:
                    expected[nr, c] = pc

            # Left and right of cross
            for dc in [-1, 1]:
                nc = c + dc
                if 0 <= nc < W:
                    expected[r, nc] = pc

            # Vertical extension upward
            for dr in range(-2, -H, -1):
                nr = r + dr
                if nr >= 0:
                    expected[nr, c] = pc
                else:
                    break

            # Vertical extension downward
            for dr in range(2, H):
                nr = r + dr
                if nr < H:
                    expected[nr, c] = pc
                else:
                    break

        if not np.array_equal(expected, Y):
            return None

        if pattern_color is None:
            pattern_color = pc
            singleton_colors = sings
        elif pattern_color != pc:
            return None

    if pattern_color is None:
        return None

    def apply(Xt, pc=pattern_color):
        A = self._as_int(Xt)
        H, W = A.shape
        vals, cnts = np.unique(A, return_counts=True)
        sings = {int(v) for v, c in zip(vals, cnts) if c == 1 and v != 0}

        result = A.copy()

        for color in sings:
            pos = np.argwhere(A == color)
            if pos.shape[0] != 1:
                continue
            r, c = pos[0]

            # Plus pattern
            for dr in [-1, 0, 1]:
                nr = r + dr
                if 0 <= nr < H:
                    result[nr, c] = pc

            for dc in [-1, 1]:
                nc = c + dc
                if 0 <= nc < W:
                    result[r, nc] = pc

            # Full vertical line
            for nr in range(H):
                result[nr, c] = pc

        return result

    return apply
```

### 6. Integration in make_predictions()

Add these calls RIGHT AFTER your existing `_unify_fractal_maze_from_zeros` call:

```python
# In make_predictions(), priority 1 section:

# Fixed fractal maze
fn = self._unify_fractal_maze_from_zeros(trains)
if fn: add_pred(fn(test_in), prio=1)

# NEW: Simple color filtering
fn = self._unify_simple_color_zeroing(trains)
if fn: add_pred(fn(test_in), prio=1)

# NEW: Singleton movement to bottom
fn = self._unify_move_singletons_to_frame_bottom(trains)
if fn: add_pred(fn(test_in), prio=1)

# NEW: Crop to non-marker bbox
fn = self._unify_crop_nonmarker_bbox(trains)
if fn: add_pred(fn(test_in), prio=1)

# NEW: Singleton plus patterns
fn = self._unify_singleton_plus_pattern(trains)
if fn: add_pred(fn(test_in), prio=1)
```

### 7. Rectangle filling improvement (b2862040, f8a8fe49)

Your existing `_unify_enclosed_ones_to_eight_via_9` is close. Add this variant:

```python
def _unify_fill_rectangle_interiors(self, trains):
    """Fill interiors of solid rectangles with different color"""
    src = dst = None

    for s in trains:
        X = self._as_int(s.get_input_data().data())
        Y = self._as_int(s.get_output_data().data())

        if X.shape != Y.shape:
            return None

        diff = (X != Y)
        if not np.any(diff):
            continue

        src_vals = np.unique(X[diff])
        dst_vals = np.unique(Y[diff])

        if src_vals.size != 1 or dst_vals.size != 1:
            return None

        s_col, d_col = int(src_vals[0]), int(dst_vals[0])

        H, W = X.shape
        visited = np.zeros_like(X, dtype=bool)
        expected = X.copy()

        def find_rect_component(r, c):
            if visited[r, c] or X[r, c] != s_col:
                return None

            q = deque([(r, c)])
            visited[r, c] = True
            pts = [(r, c)]

            while q:
                cr, cc = q.popleft()
                for dr, dc in [(0,1),(0,-1),(1,0),(-1,0)]:
                    nr, nc = cr + dr, cc + dc
                    if (0 <= nr < H and 0 <= nc < W and
                        not visited[nr, nc] and X[nr, nc] == s_col):
                        visited[nr, nc] = True
                        q.append((nr, nc))
                        pts.append((nr, nc))

            if len(pts) < 9:  # Need at least 3x3
                return None

            rs = [p[0] for p in pts]
            cs = [p[1] for p in pts]
            r0, r1 = min(rs), max(rs) + 1
            c0, c1 = min(cs), max(cs) + 1

            # Check if perfect rectangle
            if len(pts) == (r1 - r0) * (c1 - c0):
                return (r0, r1, c0, c1)
            return None

        for r in range(H):
            for c in range(W):
                rect = find_rect_component(r, c)
                if rect:
                    r0, r1, c0, c1 = rect
                    if r1 - r0 > 2 and c1 - c0 > 2:
                        expected[r0+1:r1-1, c0+1:c1-1] = d_col

        if not np.array_equal(expected, Y):
            return None

        if src is None:
            src, dst = s_col, d_col
        elif (src, dst) != (s_col, d_col):
            return None

    if src is None:
        return None

    def apply(Xt, s_col=src, d_col=dst):
        A = self._as_int(Xt)
        H, W = A.shape
        visited = np.zeros_like(A, dtype=bool)
        result = A.copy()

        def fill_rect(r, c):
            if visited[r, c] or A[r, c] != s_col:
                return

            q = deque([(r, c)])
            visited[r, c] = True
            pts = [(r, c)]

            while q:
                cr, cc = q.popleft()
                for dr, dc in [(0,1),(0,-1),(1,0),(-1,0)]:
                    nr, nc = cr + dr, cc + dc
                    if (0 <= nr < H and 0 <= nc < W and
                        not visited[nr, nc] and A[nr, nc] == s_col):
                        visited[nr, nc] = True
                        q.append((nr, nc))
                        pts.append((nr, nc))

            if len(pts) < 9:
                return

            rs = [p[0] for p in pts]
            cs = [p[1] for p in pts]
            r0, r1 = min(rs), max(rs) + 1
            c0, c1 = min(cs), max(cs) + 1

            if len(pts) == (r1 - r0) * (c1 - c0):
                if r1 - r0 > 2 and c1 - c0 > 2:
                    result[r0+1:r1-1, c0+1:c1-1] = d_col

        for r in range(H):
            for c in range(W):
                fill_rect(r, c)

        return result

    return apply
```

Add this call at priority 1:
```python
fn = self._unify_fill_rectangle_interiors(trains)
if fn: add_pred(fn(test_in), prio=1)
```

## Summary

These 7 new/improved specialists should fix the failing test cases:
- 28e73c20 → fractal maze generator
- f76d97a5 → color filtering
- d687bc17 → singleton repositioning
- 3de23699 → cropping to non-marker bbox
- f35d900a → plus pattern generation
- b2862040 → rectangle interior filling
- f8a8fe49 → (same rectangle filling should help)

The remaining cases (6430c8c4, f2829549, cf98881b) likely need column selection/transformation specialists, but these 7 fixes should get you much closer to 16/16.
