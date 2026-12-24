"""Koepfe, Koerper und Lider der vier Katzen (Knuddel, Zip/sphinx, Astro, Neon).

Im Spiel waren Kopf und Rumpf Stapel sich durchdringender Kugeln: an Huefte, Hals und
Wangen sah man gezackte Schnittkanten. Hier werden dieselben Kugeln (Masse aus CAT_DEFS in
secret/glappa64.js) weich vereinigt (Abstandsfeld, `Field`) und dann wird EINE geschlossene
Haut darueber gelegt:

  Kopf    Ringe um die Achse Hinterkopf -> Schnauze, vorn dichter (skin_head)
  Rumpf   waagrechte Ringe von unten bis in den Hals (skin_body)

Augen, Nase, Ohren und Muster sind kleine Schalen, die auf der Haut sitzen.

ACHTUNG Achsen: anders als cats.py rechnet dieses Modul in SPIEL-Koordinaten (x, y oben,
z vorn), damit die Zahlen direkt mit CAT_DEFS vergleichbar sind; `Mesh.object` dreht am Ende
nach Blender. Ursprung jedes Teils = Rig-Gelenk; die Lider werden im Spiel von y = 0 aus
senkrecht skaliert (Blinzeln).
"""

import math

from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import g64_build as B
from props import bevel

INK, WHITE = B.hexc('#0b0e14'), B.hexc('#ffffff')


def mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


class Mesh:
    """Sammelt Flaechen in Spiel-Koordinaten. Farbe je Flaeche: Tupel oder Funktion(punkt)."""

    def __init__(self):
        self.v, self.f, self.c, self.s = [], [], [], []

    def add(self, verts, faces, col, smooth=True, m=None):
        """col: eine Farbe/Funktion fuer alles oder eine Liste je Flaeche."""
        o = len(self.v)
        self.v += [tuple(m @ Vector(p)) if m else tuple(p) for p in verts]
        self.f += [tuple(o + i for i in f) for f in faces]
        self.c += col if isinstance(col, list) else [col] * len(faces)
        self.s += [smooth] * len(faces)
        return self

    def add_object(self, ob):
        """Fertiges Blender-Objekt (B.lathe, B.cuboid ...) einsammeln und loeschen."""
        me, ca = ob.data, ob.data.color_attributes['Col'].data
        o = len(self.v)
        self.v += [(p.co.x, p.co.z, -p.co.y) for p in me.vertices]
        for p in me.polygons:
            self.f.append(tuple(o + i for i in p.vertices))
            self.c.append(tuple(ca[p.loop_start].color[:3]))
            self.s.append(p.use_smooth)
        B.bpy.data.objects.remove(ob, do_unlink=True)
        return self

    def object(self, name):
        ob = B.mesh_from(name, [(x, -z, y) for x, y, z in self.v], self.f,
                         [(1, 1, 1) if callable(c) else c for c in self.c], self.s)
        ca = ob.data.color_attributes['Col'].data
        for p, c in zip(ob.data.polygons, self.c):
            if callable(c):
                for li, vi in zip(p.loop_indices, p.vertices):
                    ca[li].color = (*c(self.v[vi]), 1.0)
        return ob

    def tree(self):
        return BVHTree.FromPolygons(self.v, self.f)


class Field:
    """Weiche Vereinigung von Ellipsoiden: [(mitte, radien, weichheit), ...]."""

    def __init__(self, parts):
        self.parts = parts

    def __call__(self, p):
        d = None
        for c, r, k in self.parts:
            q = [(p[i] - c[i]) for i in range(3)]
            k0 = math.sqrt(sum((q[i] / r[i]) ** 2 for i in range(3)))
            k1 = math.sqrt(sum((q[i] / r[i] ** 2) ** 2 for i in range(3))) or 1e-9
            e = k0 * (k0 - 1) / k1 if k0 > 1e-6 else -min(r)
            if d is None:
                d = e
            else:
                h = max(k - abs(d - e), 0.0) / k
                d = min(d, e) - h * h * k * 0.25
        return d

    def hit(self, o, d, far=1.4):
        """Aeusserster Treffer des Strahls o + t*d (von aussen nach innen gesucht)."""
        o, d = Vector(o), Vector(d).normalized()
        t, step = far, 0.01
        while t > -0.2 and self(o + d * t) > 0:
            t -= step
        a, b = t, t + step
        for _ in range(20):
            m = (a + b) / 2
            if self(o + d * m) > 0:
                b = m
            else:
                a = m
        return o + d * a

    def normal(self, p, e=1e-3):
        return Vector([self([p[j] + (e if j == i else 0) for j in range(3)])
                       - self([p[j] - (e if j == i else 0) for j in range(3)]) for i in range(3)]).normalized()

    def seat(self, x, y, out=0.0, roll=0.0):
        """Wie onSurf() im Spiel: Matrix auf der Vorderseite bei (x, y), +z zeigt nach aussen."""
        p = self.hit((x, y, 0), (0, 0, 1))
        return frame(p, self.normal(p), out, roll)


def frame(p, n, out=0.0, roll=0.0):
    n = Vector(n).normalized()
    ry, rx = math.atan2(n.x, n.z), -math.asin(max(-1, min(1, n.y)))
    return (Matrix.Translation(Vector(p) + n * out) @ Matrix.Rotation(ry, 4, 'Y')
            @ Matrix.Rotation(rx, 4, 'X') @ Matrix.Rotation(roll, 4, 'Z'))


def _tube(rings, closed_start, closed_end):
    """Flaechen fuer Ringe gleicher Laenge; closed_*: der erste/letzte Eintrag ist ein Pol (ein Punkt)."""
    verts, base = [], []
    for r in rings:
        base.append(len(verts))
        verts += r
    faces, band = [], []
    for i in range(len(rings) - 1):
        a, b = base[i], base[i + 1]
        n = max(len(rings[i]), len(rings[i + 1]))
        for j in range(n):
            k = (j + 1) % n
            if i == 0 and closed_start:
                f = (a, b + k, b + j)
            elif i == len(rings) - 2 and closed_end:
                f = (a + j, a + k, b)
            else:
                f = (a + j, a + k, b + k, b + j)
            faces.append(f)
            band.append(i)
    return verts, faces, band


HEAD_RINGS = (0, 12, 23, 35, 48, 63, 80, 98, 118, 140, 161, 180)


def skin_head(field, centre, nose, col, segs=16):
    """Kopfhaut: Ringe um die Achse centre -> nose (Schnauze). Umlauf: Pol vorn, dann nach hinten."""
    a = (Vector(nose) - Vector(centre)).normalized()
    u = Vector((1, 0, 0))
    v = a.cross(u).normalized()
    if v.y < 0:
        v = -v
    rings = []
    for d in HEAD_RINGS:
        th = math.radians(d)
        if d in (0, 180):
            rings.append([field.hit(centre, a * math.cos(th))])
            continue
        # gegen den Uhrzeigersinn von vorn gesehen, damit die Flaechen nach aussen zeigen
        rings.append([field.hit(centre, a * math.cos(th) + (u * math.cos(p) + v * math.sin(p)) * math.sin(th))
                      for p in (-j / segs * math.tau for j in range(segs))])
    verts, faces, _ = _tube(rings, True, True)
    return Mesh().add(verts, faces, col)


def body_ring(field, y, segs, out=0.0):
    r = []
    for j in range(segs):
        a = -j / segs * math.tau
        d = Vector((math.cos(a), 0, math.sin(a)))
        r.append(field.hit((0, y, 0), d) + d * out)
    return r


def skin_body(field, ys, col, segs=12, mid=0.0):
    rings = [[field.hit((0, mid, 0), (0, -1, 0))]]
    rings += [body_ring(field, y, segs) for y in ys]
    rings.append([(0, ys[-1] + 0.02, rings[-1][0][2])])
    verts, faces, _ = _tube(rings, True, True)
    return Mesh().add(verts, faces, col)


def band(mesh, field, y0, y1, out, col, segs=12):
    """Guertel/Leuchtring: folgt genau den Kanten der Koerperhaut (gleiche segs), steht um `out` vor."""
    rings = [body_ring(field, y0, segs, -0.01), body_ring(field, y0, segs, out),
             body_ring(field, y1, segs, out), body_ring(field, y1, segs, -0.01)]
    verts, faces, _ = _tube(rings, False, False)
    mesh.add(verts, faces, col, smooth=False)


def shell(mesh, m, w, h, d, col, radii=(0.55, 0.88, 1.0), segs=10, sink=0.0):
    """Flache Kuppel auf Matrix m (+z aussen), hinten offen. col: Farbe oder je Ring eine Farbe.

    radii > 1 laeuft als Rand schraeg nach innen weiter (Augenrand)."""
    rings = [[(0, 0, d)]]
    for r in radii:
        z = d * math.sqrt(max(0.0, 1 - r * r)) if r < 1 else -(r - 1) * 0.1
        rings.append([(math.cos(j / segs * math.tau) * w * r, math.sin(j / segs * math.tau) * h * r, z - sink)
                      for j in range(segs)])
    verts, faces, bnd = _tube(rings, True, False)
    faces = [tuple(reversed(f)) for f in faces]
    cols = [col[b] for b in bnd] if isinstance(col, list) else col
    mesh.add(verts, faces, cols, m=m)


def eye(mesh, m, w, h, rim, ball, iris=None, iris_k=0.8, pupil=None, ball_mesh=None):
    """Ein Auge aus EINER Kuppel: Iris, Augapfel und Rand sind Farbringe - die Kanten bleiben sauber."""
    d = 0.06
    out = (ball_mesh or mesh)
    if iris:
        shell(out, m, w, h, d, [iris, iris, ball], (0.45, iris_k, 1.0), 12)
    else:
        shell(out, m, w, h, d, ball, (0.55, 0.88, 1.0), 12)
    # Rand als Ring darum, steht hinter dem Augapfel
    seg = 12
    rr = []
    for r, z in ((0.95, 0.018), (1.13, 0.014), (1.19, -0.035)):
        rr.append([(math.cos(j / seg * math.tau) * w * r, math.sin(j / seg * math.tau) * h * r, z) for j in range(seg)])
    verts, faces, _ = _tube(rr, False, False)
    mesh.add(verts, [tuple(reversed(f)) for f in faces], rim, m=m)
    if pupil:
        shell(mesh, m @ Matrix.Translation((0, 0, 0.007)), w * pupil[0], h * pupil[1], d, INK, (0.5, 0.85, 1.0), 8)
    for x, y, r in ((-0.3, 0.32, 0.22), (0.28, -0.32, 0.11)):
        z = d * math.sqrt(1 - x * x - y * y)
        mesh_s = ball_mesh or mesh
        shell(mesh_s, m @ Matrix.Translation((x * w, y * h, z + 0.002)), w * r, w * r, 0.012, WHITE, (1.0,), 7)


def lid(mesh, m, w, h, col):
    shell(mesh, m @ Matrix.Translation((0, 0, 0.012)), w * 1.2, h * 1.27, 0.078, col, (0.45, 0.8, 1.0), 12)


def ear(mesh, m, r, h, depth, col, inner, inner_mesh=None):
    """Ohr als hohle Tuete: hinten rund, vorn eine Mulde in der Innenfarbe, leicht geschwungene Seiten."""
    rings = []
    for t in (0.0, 0.3, 0.6, 0.84):
        w = r * (1 - t) ** 0.8 * (1 + 0.16 * math.sin(t * math.pi))
        d = depth * r * (1 - t * 0.75)
        k = 0.76                                                  # Breite der Mulde
        y = h * t
        rings.append([(w, y, 0), (w * k, y, d * 0.16), (0, y, -d * 0.42), (-w * k, y, d * 0.16),
                      (-w, y, 0), (-w * 0.62, y, -d * 0.78), (0, y, -d), (w * 0.62, y, -d * 0.78)])
    rings.append([(0, h, -depth * r * 0.2)])
    verts, faces, _ = _tube(rings, False, True)
    n = 8
    keep_f, in_f = [], []
    for i, f in enumerate(faces):
        (in_f if i % n in (1, 2) and i < n * 3 else keep_f).append(tuple(reversed(f)))
    mesh.add(verts, keep_f, col, m=m)
    (inner_mesh or mesh).add(verts, in_f, inner, m=m)


def spike(mesh, p, d, r, col):
    """Schnurrhaar: schmale dreikantige Nadel von p in Richtung d."""
    p, d = Vector(p), Vector(d)
    a = d.cross(Vector((0, 0, 1))).normalized()
    b = d.cross(a).normalized()
    ring = [p + a * (math.cos(j / 3 * math.tau) * r) + b * (math.sin(j / 3 * math.tau) * r) for j in range(3)]
    mesh.add(ring + [p + d], [(j, (j + 1) % 3, 3) for j in range(3)], col, smooth=False)


def whiskers(mesh, x, y, z, length, col):
    for s in (-1, 1):
        for k in (-1, 0, 1):
            a = k * 0.2 - 0.06
            spike(mesh, (s * x, y + k * 0.03, z), Vector((s * math.cos(a), math.sin(a), -0.3)) * length, 0.0105, col)


def patch(mesh, skin, x, y, w, h, lift, col, segs=18):
    """Farbfleck, der sich an die fertige Haut schmiegt (Bauch). lift: Hoehe in der Mitte."""
    t = skin.tree()

    def on(px, py, out):
        loc, n, _, _ = t.ray_cast(Vector((px, py, 1.5)), Vector((0, 0, -1)))
        return loc + Vector((0, 0, out))
    rings = [[on(x, y, lift)]]
    for r, o in ((0.5, lift), (0.86, lift * 0.8), (1.0, 0.006)):
        rings.append([on(x + math.cos(j / segs * math.tau) * w * r, y + math.sin(j / segs * math.tau) * h * r, o)
                      for j in range(segs)])
    verts, faces, _ = _tube(rings, True, False)
    mesh.add(verts, [tuple(reversed(f)) for f in faces], col)


def star(mesh, m, R, d, col):
    v = [(0, 0, d)] + [(math.cos(math.pi / 2 + i * math.pi / 5) * R * (0.44 if i % 2 else 1),
                        math.sin(math.pi / 2 + i * math.pi / 5) * R * (0.44 if i % 2 else 1), 0) for i in range(10)]
    mesh.add(v, [(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)], col, smooth=False, m=m)


def shade(hi, lo, y0, y1):
    """Weicher Verlauf je Eckpunkt: oben hi, unten lo."""
    return lambda p: mix(lo, hi, max(0.0, min(1.0, (p[1] - y0) / (y1 - y0))))


def lathe(mesh, profile, col, segs=12, at=(0, 0, 0)):
    x, y, z = at
    mesh.add_object(B.place(B.lathe('l', profile, segs, col), (x, -z, y)))


def ear_frame(x, y, z, ry, rx, rz):
    """Gleiche Drehfolge wie M4.from(x, y, z, ry, rx, rz) im Spiel."""
    return (Matrix.Translation((x, y, z)) @ Matrix.Rotation(ry, 4, 'Y')
            @ Matrix.Rotation(rx, 4, 'X') @ Matrix.Rotation(rz, 4, 'Z'))


# ---------------------------------------------------------------------------
# Die vier Entwuerfe
# ---------------------------------------------------------------------------

def _finish(cat, g, gw, b, bw, l):
    out = [g.object(cat + '.head'), b.object(cat + '.body'), l.object(cat + '.lids')]
    if gw.v:
        out.append(gw.object(cat + '.head.glow'))
    if bw.v:
        out.append(bw.object(cat + '.body.glow'))
    return out


def knuddel():
    SK, HI, LO = B.hexc('#74d45a'), B.hexc('#b4f08c'), B.hexc('#489c3a')
    CREAM, PINK, DARK = B.hexc('#ecfbdc'), B.hexc('#ff8fbf'), B.hexc('#2e6a28')
    f = Field([((0, 0, 0), (0.42, 0.37, 0.39), 1), ((0, -0.16, 0.06), (0.36, 0.2, 0.3), 0.1),
               ((-0.24, -0.13, 0.1), (0.165, 0.14, 0.17), 0.1), ((0.24, -0.13, 0.1), (0.165, 0.14, 0.17), 0.1),
               ((0, -0.16, 0.3), (0.13, 0.08, 0.08), 0.08)])
    g, gw, b, bw, l = skin_head(f, (0, -0.03, 0), (0, -0.15, 0.4), shade(HI, SK, -0.2, 0.36)), Mesh(), None, Mesh(), Mesh()
    for s in (-1, 1):
        E = f.seat(s * 0.155, 0.01, -0.016)
        eye(g, E, 0.1, 0.135, DARK, INK, B.hexc('#1f8f8a'), 0.78, (0.44, 0.56))
        lid(l, E, 0.1, 0.135, SK)
        shell(g, f.seat(s * 0.062, -0.165, -0.03), 0.088, 0.07, 0.075, CREAM)
        ear(g, ear_frame(s * 0.25, 0.24, -0.03, s * 0.2, -0.1, -s * 0.5), 0.17, 0.37, 0.5, SK, PINK)
    shell(g, f.seat(0, -0.235, -0.03), 0.075, 0.05, 0.06, CREAM, segs=8)
    shell(g, f.seat(0, -0.1, 0.0), 0.05, 0.034, 0.055, PINK, segs=8)
    whiskers(g, 0.13, -0.15, 0.37, 0.21, DARK)
    g.add_object(B.sweep('ant', [((0, 0.03, 0.32), 0.024), ((0, 0.09, 0.50), 0.017), ((0, 0.05, 0.665), 0.012)], 6, LO))
    gw.add_object(B.place(B.ellipsoid('ball', (0.065, 0.065, 0.065), 8, 5, B.hexc('#ffe45c')), (0, 0.04, 0.71)))

    t = Field([((0, 0.03, 0), (0.29, 0.34, 0.25), 1), ((0, -0.15, 0), (0.275, 0.22, 0.24), 0.14),
               ((0, 0.42, 0), (0.14, 0.26, 0.14), 0.08)])
    b = skin_body(t, (-0.33, -0.25, -0.13, 0.0, 0.13, 0.24, 0.32, 0.39, 0.52), shade(mix(SK, HI, 0.5), SK, -0.28, 0.4))
    patch(b, b, 0, -0.06, 0.17, 0.2, 0.014, CREAM)
    return _finish('knuddel', g, gw, b, bw, l)


def sphinx():
    """Zip, die Nacktkatze: schmaler Kopf, hohe Wangenknochen, Mandelaugen, Riesenohren, Stirnfalten."""
    SK, HI, LO = B.hexc('#74c85f'), B.hexc('#a8e68c'), B.hexc('#447f3a')
    FLESH, NOSE = B.hexc('#e8a3b0'), B.hexc('#c97f8e')
    f = Field([((0, 0.06, -0.02), (0.31, 0.29, 0.31), 1),
               ((-0.16, -0.085, 0.1), (0.125, 0.11, 0.145), 0.09), ((0.16, -0.085, 0.1), (0.125, 0.11, 0.145), 0.09),
               ((0, -0.13, 0.21), (0.135, 0.1, 0.135), 0.07), ((0, -0.205, 0.205), (0.075, 0.05, 0.065), 0.05),
               ((0, 0.0, 0.265), (0.05, 0.12, 0.06), 0.06)])
    g, gw, bw, l = skin_head(f, (0, 0.0, 0), (0, -0.11, 0.35), shade(HI, SK, -0.16, 0.34)), Mesh(), Mesh(), Mesh()
    for s in (-1, 1):
        E = f.seat(s * 0.142, 0.022, -0.016, s * 0.38)
        eye(g, E, 0.1, 0.062, LO, INK, B.hexc('#173f2d'), 0.84)
        lid(l, E, 0.1, 0.062, SK)
        shell(g, f.seat(s * 0.052, -0.15, -0.022), 0.066, 0.05, 0.052, HI)
        ear(g, ear_frame(s * 0.18, 0.25, -0.05, s * 0.3, -0.08, -s * 0.52), 0.19, 0.55, 0.42, SK, FLESH)
    shell(g, f.seat(0, -0.088, 0.0), 0.04, 0.028, 0.045, NOSE, segs=8)
    for k in range(3):
        shell(g, f.seat(0, 0.125 + k * 0.045, -0.006), 0.105 - k * 0.018, 0.0115, 0.017, LO, (0.6, 1.0), 8)

    t = Field([((0, 0.06, 0), (0.27, 0.35, 0.21), 1), ((0, -0.2, 0), (0.24, 0.17, 0.2), 0.16),
               ((0, 0.5, 0.04), (0.108, 0.34, 0.108), 0.12)])
    b = skin_body(t, (-0.34, -0.27, -0.17, -0.05, 0.08, 0.2, 0.3, 0.38, 0.46, 0.7), shade(mix(SK, HI, 0.5), SK, -0.28, 0.4))
    patch(b, b, 0, -0.04, 0.15, 0.17, 0.012, mix(HI, WHITE, 0.18))
    return _finish('sphinx', g, gw, b, bw, l)


def astro():
    SK, HI, PINK = B.hexc('#82da66'), B.hexc('#c0f39e'), B.hexc('#ff93c0')
    SUIT, SUIT_L, SUIT_D = B.hexc('#7550d8'), B.hexc('#a084f4'), B.hexc('#4f33a0')
    GLOVE, GOLD, METAL, RED = B.hexc('#f4f4fa'), B.hexc('#ffc93a'), B.hexc('#c7cfdf'), B.hexc('#e8483e')
    f = Field([((0, 0, 0), (0.37, 0.33, 0.35), 1), ((0, -0.15, 0.05), (0.32, 0.18, 0.27), 0.1),
               ((-0.21, -0.12, 0.08), (0.145, 0.13, 0.15), 0.1), ((0.21, -0.12, 0.08), (0.145, 0.13, 0.15), 0.1),
               ((0, -0.145, 0.27), (0.115, 0.07, 0.07), 0.07)])
    g, gw, bw, l = skin_head(f, (0, -0.03, 0), (0, -0.14, 0.36), shade(HI, SK, -0.18, 0.32)), Mesh(), Mesh(), Mesh()
    for s in (-1, 1):
        E = f.seat(s * 0.14, 0.02, -0.016, s * 0.12)
        eye(g, E, 0.09, 0.11, B.hexc('#2f6a26'), B.hexc('#d6f05a'), B.hexc('#f5bf2e'), 0.84, (0.2, 0.84))
        lid(l, E, 0.09, 0.11, SK)
        shell(g, f.seat(s * 0.056, -0.15, -0.026), 0.078, 0.062, 0.066, HI)
        ear(g, ear_frame(s * 0.22, 0.21, -0.03, s * 0.2, -0.1, -s * 0.48), 0.15, 0.33, 0.5, SK, PINK)
    shell(g, f.seat(0, -0.215, -0.026), 0.065, 0.045, 0.055, HI, segs=8)
    shell(g, f.seat(0, -0.09, 0.0), 0.044, 0.03, 0.05, PINK, segs=8)
    whiskers(g, 0.12, -0.14, 0.34, 0.2, GLOVE)

    t = Field([((0, 0.03, 0), (0.3, 0.34, 0.26), 1), ((0, -0.15, 0), (0.285, 0.21, 0.25), 0.14)])
    b = skin_body(t, (-0.32, -0.24, -0.165, -0.09, 0.03, 0.15, 0.25, 0.32), shade(SUIT_L, SUIT, -0.1, 0.34))
    band(b, t, -0.165, -0.09, 0.014, GOLD)
    star(b, Matrix.Translation((0, -0.128, t.hit((0, -0.128, 0), (0, 0, 1)).z + 0.016)), 0.075, 0.022, GOLD)
    # Reissverschluss folgt der Brust
    zs = [t.hit((0, y, 0), (0, 0, 1)).z + 0.006 for y in (-0.08, 0.03, 0.15, 0.25)]
    zv = [(x, y, z) for y, z in zip((-0.08, 0.03, 0.15, 0.25), zs) for x in (-0.009, 0.009)]
    b.add(zv, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(3)], SUIT_D, smooth=False)
    badge = t.seat(0.13, 0.13, 0.004)
    shell(b, badge, 0.068, 0.068, 0.012, GLOVE, (1.0,), 12)
    star(b, badge @ Matrix.Translation((0, 0, 0.012)), 0.052, 0.006, RED)
    lathe(b, [(0.235, 0.17, 0.17), (0.25, 0.208, 0.2), (0.33, 0.2, 0.19), (0.365, 0.18, 0.172), (0.35, 0.14, 0.135)], METAL)
    lathe(b, [(0.28, 0.135, 0.135), (0.58, 0.125, 0.125), (0.6, 0, 0)], SK, 10)
    pack = bevel(B.cuboid('pack', (0.36, 0.17, 0.4), METAL), 0.03)
    b.add_object(B.paint(B.place(pack, (0, 0.255, 0.06)), lambda c, n: METAL))
    for s in (-1, 1):
        lathe(b, [(-0.2, 0.062, 0.062), (-0.12, 0.045, 0.045)], B.hexc('#555c6a'), 10, (s * 0.1, 0, -0.36))
        lathe(b, [(-0.2, 0, 0), (-0.195, 0.062, 0.062)], INK, 10, (s * 0.1, 0, -0.36))
        lathe(b, [(-0.135, 0, 0), (-0.13, 0.066, 0.066), (-0.1, 0.077, 0.077), (0.24, 0.077, 0.077),
                  (0.295, 0.05, 0.05), (0.31, 0, 0)], RED, 10, (s * 0.1, 0, -0.36))
    return _finish('astro', g, gw, b, bw, l)


def neon():
    SK, HI, NEON = B.hexc('#2f8a60'), B.hexc('#58ba88'), B.hexc('#8dff5a')
    CYAN, DARK = B.hexc('#63f7ff'), B.hexc('#0f2a1f')
    f = Field([((0, 0.03, 0), (0.34, 0.31, 0.32), 1), ((0, -0.13, 0.06), (0.29, 0.18, 0.26), 0.1),
               ((-0.19, -0.1, 0.09), (0.135, 0.12, 0.14), 0.09), ((0.19, -0.1, 0.09), (0.135, 0.12, 0.14), 0.09),
               ((0, -0.135, 0.25), (0.105, 0.065, 0.07), 0.07)])
    g, gw, bw, l = skin_head(f, (0, -0.02, 0), (0, -0.13, 0.34), shade(HI, SK, -0.16, 0.32)), Mesh(), Mesh(), Mesh()
    for s in (-1, 1):
        E = f.seat(s * 0.133, 0.0, -0.016, s * 0.3)
        eye(g, E, 0.095, 0.07, DARK, CYAN, ball_mesh=gw)
        lid(l, E, 0.095, 0.07, SK)
        shell(g, f.seat(s * 0.052, -0.138, -0.026), 0.072, 0.057, 0.062, HI)
        for k in (0, 1):
            shell(gw, f.seat(s * 0.235, -0.095 - k * 0.05, -0.005, -s * 0.2), 0.052, 0.0115, 0.015, NEON, (0.6, 1.0), 8)
        ear(g, ear_frame(s * 0.2, 0.23, -0.03, s * 0.25, -0.1, -s * 0.5), 0.16, 0.45, 0.45, SK, NEON, gw)
    for k in (-1, 0, 1):
        shell(gw, f.seat(k * 0.065, 0.22 - abs(k) * 0.03, -0.006), 0.016, 0.06, 0.018, NEON, (0.6, 1.0), 8)
    shell(g, f.seat(0, -0.21, -0.026), 0.065, 0.045, 0.055, SK, segs=8)
    shell(g, f.seat(0, -0.088, 0.0), 0.042, 0.029, 0.05, DARK, segs=8)

    t = Field([((0, 0.04, 0), (0.27, 0.34, 0.22), 1), ((0, -0.17, 0), (0.25, 0.2, 0.21), 0.15),
               ((0, 0.46, 0), (0.125, 0.3, 0.125), 0.1)])
    b = skin_body(t, (-0.35, -0.27, -0.17, -0.06, 0.07, 0.19, 0.29, 0.36, 0.44, 0.62), shade(mix(SK, HI, 0.5), SK, -0.28, 0.4))
    band(bw, t, 0.226, 0.254, 0.009, NEON)
    band(bw, t, -0.074, -0.046, 0.009, NEON)
    core = t.seat(0, 0.09, 0.004)
    shell(b, core, 0.088, 0.088, 0.014, DARK, (0.6, 1.0), 14)
    shell(bw, core @ Matrix.Translation((0, 0, 0.012)), 0.058, 0.058, 0.012, CYAN, (1.0,), 14)
    return _finish('neon', g, gw, b, bw, l)


def build_all():
    return [o for fn in (knuddel, sphinx, astro, neon) for o in fn()]
