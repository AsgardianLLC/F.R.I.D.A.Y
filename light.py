"""Her shape, drawn as points of light."""
import numpy as np


class Light:
    """Her shape: an endless knot of light, wrapped in mist, that moves as she talks."""

    def __init__(self, size):
        self.size = size
        rng = np.random.default_rng(3)
        n = int(3600 * max(1, size / 400) ** 1.5)
        self.along = np.linspace(0, 2 * np.pi, n, endpoint=False)
        # Most points hug the strand. The rest drift away from it as mist.
        self.drift = rng.normal(0, 1, (3, n)) * np.where(rng.random(n) < 0.6, 0.025, 0.13)
        self.shine = rng.uniform(0.35, 1.0, n)
        offsets = np.arange(-2, 3)
        self.dx, self.dy = (a.ravel() for a in np.meshgrid(offsets, offsets))
        # For the mist: draw it small, then enlarge it smoothly.
        self.small = small = max(24, size // 8)
        at = (np.arange(size) + 0.5) / size * small - 0.5
        low = np.clip(np.floor(at).astype(int), 0, small - 2)
        part = np.clip(at - low, 0, 1)
        self.enlarge = np.zeros((size, small), np.float32)
        self.enlarge[np.arange(size), low] = 1 - part
        self.enlarge[np.arange(size), low + 1] = part
        edge = np.clip(np.minimum(np.arange(size), np.arange(size)[::-1]) / (size * 0.12), 0, 1)
        self.edge = np.outer(edge, edge).astype(np.float32)
        self.angle = 0.0
        self.clock = 0.0

    def frame(self, backdrop, color, loud, speed, dt):
        self.angle += dt * speed
        self.clock += dt * (1 + 1.5 * loud)
        size, t, a = self.size, self.clock, self.along
        wave = 0.05 + 0.22 * loud
        ring = 1 + 0.42 * np.cos(5 * a) + wave * np.sin(9 * a + 2.6 * t)
        spread = 1 + 1.6 * loud
        x = ring * np.cos(3 * a) + self.drift[0] * spread
        z = ring * np.sin(3 * a) + self.drift[1] * spread
        y = 0.62 * np.sin(5 * a) + wave * np.sin(7 * a - 2.1 * t) + self.drift[2] * spread
        c, s = np.cos(self.angle), np.sin(self.angle)
        x, z = x * c + z * s, z * c - x * s
        lean = 0.95 + 0.12 * np.sin(0.5 * t)
        y, z = y * np.cos(lean) - z * np.sin(lean), y * np.sin(lean) + z * np.cos(lean)
        depth = np.clip((z + 1.6) / 3.2, 0, 1)
        scale = size * 0.26 * (1 + 0.16 * (depth - 0.5))
        sx, sy = size / 2 + x * scale, size / 2 + y * scale
        flow = 0.65 + 0.35 * np.sin(2 * a - 1.8 * t)
        bright = (0.14 + 1.15 * depth ** 1.6) * self.shine * flow * (0.7 + 0.8 * loud)

        ix, iy = np.rint(sx).astype(int), np.rint(sy).astype(int)
        gx, gy = ix[:, None] + self.dx, iy[:, None] + self.dy
        width = 0.55 + 0.45 * depth[:, None] * size / 400
        glow = np.exp(-((gx - sx[:, None]) ** 2 + (gy - sy[:, None]) ** 2)
                      / (2 * width ** 2)) * bright[:, None]
        keep = (gx >= 0) & (gx < size) & (gy >= 0) & (gy < size)
        light = np.bincount((gy * size + gx)[keep], glow[keep], minlength=size * size)
        light = light.reshape(size, size).astype(np.float32)

        m = self.small
        mx = np.clip((sx * m / size).astype(int), 0, m - 1)
        my = np.clip((sy * m / size).astype(int), 0, m - 1)
        mist = np.bincount(my * m + mx, bright, minlength=m * m).reshape(m, m)
        for _ in range(3):
            mist = (mist + np.roll(mist, 1, 0) + np.roll(mist, -1, 0)) / 3
            mist = (mist + np.roll(mist, 1, 1) + np.roll(mist, -1, 1)) / 3
        mist = self.enlarge @ mist.astype(np.float32) @ self.enlarge.T
        mist *= 0.17 * self.edge

        total = np.minimum(mist + light, 2.2)[..., None]
        image = backdrop + total * color + np.clip(total - 0.75, 0, 1) * 130
        return np.clip(image, 0, 255).astype(np.uint8)
