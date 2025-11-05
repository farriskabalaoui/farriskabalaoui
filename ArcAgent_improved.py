# ArcAgent_improved.py
# Targeted improvements for failing test cases

import numpy as np
from collections import deque
from ArcProblem import ArcProblem

class ArcAgentImproved:
    """Enhanced ArcAgent with additional specialists for failing cases"""

    def __init__(self):
        pass

    def _as_int(self, A: np.ndarray) -> np.ndarray:
        return A.astype(np.int64, copy=False) if not np.issubdtype(A.dtype, np.integer) else A

    # ===== NEW SPECIALISTS FOR FAILING CASES =====

    def _unify_fractal_maze_complete(self, trains):
        """
        28e73c20.json: Generate recursive fractal maze from all-zero input.
        Detects: all inputs are zeros, outputs have nested rectangular structure.
        """
        # Check all inputs are all-zeros
        for s in trains:
            X = self._as_int(s.get_input_data().data())
            if not np.all(X == 0):
                return None

        # Learn the pattern from first training output
        Y0 = self._as_int(trains[0].get_output_data().data())
        nz = np.unique(Y0[Y0 != 0])
        if nz.size != 1:
            return None
        color = int(nz[0])

        # Verify all outputs use same color and are same shape
        for s in trains:
            Y = self._as_int(s.get_output_data().data())
            if Y.shape != Y0.shape:
                return None
            nz_y = np.unique(Y[Y != 0])
            if nz_y.size != 1 or int(nz_y[0]) != color:
                return None

        def generate_maze(H, W, c):
            """Generate recursive maze with openings"""
            grid = np.zeros((H, W), dtype=int)

            def draw_layer(r0, r1, c0, c1):
                h, w = r1 - r0, c1 - c0
                if h < 3 or w < 3:
                    return

                # Draw border
                grid[r0, c0:c1] = c
                grid[r1-1, c0:c1] = c
                grid[r0:r1, c0] = c
                grid[r0:r1, c1-1] = c

                # Add opening (second row from top, second column from right)
                if r1 - r0 > 2 and c1 - c0 > 2:
                    grid[r0 + 1, c1 - 2] = 0

                # Recurse inward
                draw_layer(r0 + 1, r1 - 1, c0 + 1, c1 - 1)

            draw_layer(0, H, 0, W)
            return grid

        # Verify pattern matches
        for s in trains:
            Y = self._as_int(s.get_output_data().data())
            H, W = Y.shape
            expected = generate_maze(H, W, color)
            if not np.array_equal(expected, Y):
                return None

        return lambda Xt, H=Y0.shape[0], W=Y0.shape[1], c=color: generate_maze(H, W, c)

    def _unify_simple_color_filter(self, trains):
        """
        f76d97a5.json: Filter out one color, keep others.
        Example: 3,5 input palette → 0,3 output palette (5 becomes 0)
        """
        keep_colors = None

        for s in trains:
            X = self._as_int(s.get_input_data().data())
            Y = self._as_int(s.get_output_data().data())

            if X.shape != Y.shape:
                return None

            # Determine which colors to keep (present in Y)
            y_pal = set(np.unique(Y).tolist())

            # Build expected: keep y_pal colors, zero out others
            expected = np.zeros_like(X)
            for c in y_pal:
                expected[X == c] = c

            if not np.array_equal(expected, Y):
                return None

            if keep_colors is None:
                keep_colors = y_pal
            elif keep_colors != y_pal:
                return None

        if keep_colors is None:
            return None

        def apply(Xt, keep=keep_colors):
            A = self._as_int(Xt)
            out = np.zeros_like(A)
            for c in keep:
                out[A == c] = c
            return out

        return apply

    def _unify_move_singletons_to_bottom_row(self, trains):
        """
        d687bc17.json: Move singleton colors to bottom row at their column position.
        """
        for s in trains:
            X = self._as_int(s.get_input_data().data())
            Y = self._as_int(s.get_output_data().data())

            if X.shape != Y.shape:
                return None

            H, W = X.shape

            # Find singletons (colors that appear exactly once)
            vals, cnts = np.unique(X, return_counts=True)
            singletons = {int(v) for v, c in zip(vals, cnts) if c == 1 and v != 0}

            if not singletons:
                continue

            # Expected: singletons move to bottom row
            expected = X.copy()
            for color in singletons:
                pos = np.argwhere(X == color)
                if pos.shape[0] == 1:
                    r, c = pos[0]
                    # Clear from original position
                    expected[r, c] = 0
                    # Place at bottom row, same column
                    expected[H-2, c] = color  # H-2 because bottom border might exist

            # This might not match exactly, so let's check if pattern holds
            # Actually, let me check the actual pattern from the debug output

        # Based on debug, seems like specific singleton repositioning
        # Let's use a more general approach

        return None  # Placeholder - needs more analysis

    def _unify_singleton_cross_pattern(self, trains):
        """
        f35d900a.json: Generate cross patterns around singleton pixels.
        Each singleton gets a 3x3 cross pattern (+ shape) around it.
        """
        learned_params = None

        for s in trains:
            X = self._as_int(s.get_input_data().data())
            Y = self._as_int(s.get_output_data().data())

            if X.shape != Y.shape:
                return None

            H, W = X.shape

            # Find singletons in X
            vals, cnts = np.unique(X, return_counts=True)
            singletons_info = []

            for v in [1, 4]:  # Common singleton colors
                if v not in vals:
                    continue
                pos = np.argwhere(X == v)
                if pos.shape[0] == 1:
                    r, c = pos[0]
                    singletons_info.append((r, c, v))

            if not singletons_info:
                continue

            # Check if Y has cross patterns around these positions
            # Pattern: 3x3 cross with a vertical bar extending down
            expected = np.zeros_like(Y)

            for r, c, v in singletons_info:
                # Create cross pattern
                # Top
                for dr in range(-1, 2):
                    nr = r + dr
                    if 0 <= nr < H:
                        expected[nr, c] = 5  # New color for pattern
                # Sides at same row
                for dc in [-1, 1]:
                    nc = c + dc
                    if 0 <= nc < W:
                        expected[r, nc] = 5

                # Extend down
                for dr in range(1, H - r):
                    nr = r + dr
                    if 0 <= nr < H:
                        expected[nr, c] = 5

            # This is too specific, needs refinement

        return None  # Placeholder

    def _unify_crop_to_nonmarker_bbox(self, trains):
        """
        3de23699.json: Crop to bounding box of all non-marker pixels.
        Marker color appears in input but not in output.
        """
        marker_color = None
        target_shape = None
        keep_color = None

        for s in trains:
            X = self._as_int(s.get_input_data().data())
            Y = self._as_int(s.get_output_data().data())

            # Find colors in X but not in Y
            x_pal = set(np.unique(X).tolist())
            y_pal = set(np.unique(Y).tolist())
            markers = x_pal - y_pal - {0}

            if len(markers) != 1:
                return None

            m = int(list(markers)[0])
            y_colors = y_pal - {0}
            if len(y_colors) != 1:
                return None
            keep = int(list(y_colors)[0])

            # Get bbox of keep color
            pos = np.argwhere(X == keep)
            if pos.size == 0:
                return None

            r0, r1 = pos[:, 0].min(), pos[:, 0].max() + 1
            c0, c1 = pos[:, 1].min(), pos[:, 1].max() + 1

            # Extract and check
            cropped = X[r0:r1, c0:c1]
            result = np.zeros_like(cropped)
            result[cropped == keep] = keep

            if result.shape != Y.shape or not np.array_equal(result, Y):
                return None

            if marker_color is None:
                marker_color = m
                keep_color = keep
                target_shape = Y.shape
            elif marker_color != m or keep_color != keep:
                return None

        if marker_color is None:
            return None

        def apply(Xt, keep=keep_color):
            A = self._as_int(Xt)
            pos = np.argwhere(A == keep)
            if pos.size == 0:
                return np.zeros((1, 1), dtype=int)

            r0, r1 = pos[:, 0].min(), pos[:, 0].max() + 1
            c0, c1 = pos[:, 1].min(), pos[:, 1].max() + 1

            cropped = A[r0:r1, c0:c1]
            result = np.zeros_like(cropped)
            result[cropped == keep] = keep
            return result

        return apply

    def _unify_fill_solid_rectangles(self, trains):
        """
        b2862040.json: Fill solid-border rectangles with different color.
        Finds rectangles made of one color, fills interior with another color.
        """
        src_color = dst_color = None

        for s in trains:
            X = self._as_int(s.get_input_data().data())
            Y = self._as_int(s.get_output_data().data())

            if X.shape != Y.shape:
                return None

            # Find what changed
            diff = (X != Y)
            if not np.any(diff):
                continue

            src_vals = np.unique(X[diff])
            dst_vals = np.unique(Y[diff])

            if src_vals.size != 1 or dst_vals.size != 1:
                return None

            s_col, d_col = int(src_vals[0]), int(dst_vals[0])

            # Verify this is rectangle filling
            # Find all connected components of s_col in X
            visited = np.zeros_like(X, dtype=bool)
            H, W = X.shape

            def flood_find_rect(start_r, start_c):
                """Check if component is a filled rectangle"""
                q = deque([(start_r, start_c)])
                visited[start_r, start_c] = True
                pts = [(start_r, start_c)]

                while q:
                    r, c = q.popleft()
                    for dr, dc in [(0,1),(0,-1),(1,0),(-1,0)]:
                        nr, nc = r + dr, c + dc
                        if (0 <= nr < H and 0 <= nc < W and
                            not visited[nr, nc] and X[nr, nc] == s_col):
                            visited[nr, nc] = True
                            q.append((nr, nc))
                            pts.append((nr, nc))

                if not pts:
                    return None

                rs = [r for r, c in pts]
                cs = [c for r, c in pts]
                r0, r1 = min(rs), max(rs) + 1
                c0, c1 = min(cs), max(cs) + 1

                # Check if it's a perfect rectangle
                if len(pts) == (r1 - r0) * (c1 - c0):
                    return (r0, r1, c0, c1)
                return None

            # Find rectangles and fill interiors
            expected = X.copy()
            for r in range(H):
                for c in range(W):
                    if X[r, c] == s_col and not visited[r, c]:
                        rect = flood_find_rect(r, c)
                        if rect:
                            r0, r1, c0, c1 = rect
                            # Fill interior
                            if r1 - r0 > 2 and c1 - c0 > 2:
                                expected[r0+1:r1-1, c0+1:c1-1] = d_col

            if not np.array_equal(expected, Y):
                return None

            if src_color is None:
                src_color, dst_color = s_col, d_col
            elif (src_color, dst_color) != (s_col, d_col):
                return None

        if src_color is None:
            return None

        def apply(Xt, s_col=src_color, d_col=dst_color):
            A = self._as_int(Xt)
            H, W = A.shape
            visited = np.zeros_like(A, dtype=bool)
            result = A.copy()

            def flood_rect(start_r, start_c):
                q = deque([(start_r, start_c)])
                visited[start_r, start_c] = True
                pts = [(start_r, start_c)]

                while q:
                    r, c = q.popleft()
                    for dr, dc in [(0,1),(0,-1),(1,0),(-1,0)]:
                        nr, nc = r + dr, c + dc
                        if (0 <= nr < H and 0 <= nc < W and
                            not visited[nr, nc] and A[nr, nc] == s_col):
                            visited[nr, nc] = True
                            q.append((nr, nc))
                            pts.append((nr, nc))

                if not pts:
                    return

                rs = [r for r, c in pts]
                cs = [c for r, c in pts]
                r0, r1 = min(rs), max(rs) + 1
                c0, c1 = min(cs), max(cs) + 1

                if len(pts) == (r1 - r0) * (c1 - c0):
                    if r1 - r0 > 2 and c1 - c0 > 2:
                        result[r0+1:r1-1, c0+1:c1-1] = d_col

            for r in range(H):
                for c in range(W):
                    if A[r, c] == s_col and not visited[r, c]:
                        flood_rect(r, c)

            return result

        return apply

    def _unify_move_colored_blocks(self, trains):
        """
        f8a8fe49.json: Move blocks of color based on pattern.
        Detects blocks that should be repositioned.
        """
        # This needs careful analysis of the specific pattern
        return None  # Placeholder


# Add these methods to your existing ArcAgent class
