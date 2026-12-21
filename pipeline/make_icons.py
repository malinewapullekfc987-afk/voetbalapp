"""Maakt de app-iconen (PNG) zonder extra bibliotheken dan numpy."""
import pathlib, struct, zlib
import numpy as np

def png(arr):
    h, w, _ = arr.shape
    raw = b"".join(bytes([0]) + arr[y].tobytes() for y in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return bytes([137, 80, 78, 71, 13, 10, 26, 10]) + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")

def draw(size):
    y, x = np.mgrid[0:size, 0:size].astype(float) / size
    bg = np.array([11, 18, 16, 255], float); lime = np.array([198, 244, 50, 255], float)
    img = np.tile(bg, (size, size, 1))
    d = np.hypot(x - .5, y - .5)
    ring = np.clip(1 - np.abs(d - .36) / .028, 0, 1)                  # ring
    pts = [(.2, .55), (.35, .55), (.43, .36), (.52, .68), (.6, .5), (.8, .5)]   # "pulse"-lijn
    line = np.zeros_like(x)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy), 0, 1)
        dist = np.hypot(x - (x0 + t * dx), y - (y0 + t * dy))
        line = np.maximum(line, np.clip(1 - dist / .022, 0, 1))
    a = np.maximum(ring * .55, line)[..., None]
    img = img * (1 - a) + lime * a
    return img.clip(0, 255).astype(np.uint8)

def main(out="docs/icons"):
    d = pathlib.Path(out); d.mkdir(parents=True, exist_ok=True)
    for s in (192, 512):
        (d / f"icon-{s}.png").write_bytes(png(draw(s)))
    print("iconen geschreven")

if __name__ == "__main__":
    main()
