"""Approximate Apple II hi-res colour renderer (for previews only)."""
from PIL import Image
COL = {'K': (0, 0, 0), 'W': (255, 255, 255), 'V': (200, 70, 230), 'G': (40, 205, 60),
       'B': (40, 120, 255), 'O': (255, 110, 30)}


def render(rowbytes, scale=3):
    """rowbytes: list of 192 lists of 40 bytes -> PIL image (280x192 at 2:1 pixels scaled)."""
    im = Image.new('RGB', (280, 192))
    px = im.load()
    for y in range(192):
        row = rowbytes[y]
        bits = []
        for b in row:
            for i in range(7):
                bits.append(((b >> i) & 1, b >> 7))
        for x in range(0, 280, 2):
            (a, pa), (b, pb) = bits[x], bits[x + 1]
            if a and b:
                c = 'W'
            elif a:
                c = 'V' if pa == 0 else 'B'
            elif b:
                c = 'G' if pb == 0 else 'O'
            else:
                c = 'K'
            px[x, y] = px[x + 1, y] = COL[c]
    return im.resize((280 * scale, 192 * scale * 1), Image.NEAREST).resize((280 * scale, int(192 * scale * 1.0)))
