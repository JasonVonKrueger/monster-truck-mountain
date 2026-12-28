"""Drive the monster truck in the viewport.
Press the DRIVE button in the 3D viewport header (or sidebar N > Drive).
If the button is missing after reopening the file, open this text in the
Scripting tab and press Run (Blender blocks file scripts until you allow them)."""
import bpy, math, random, time
import numpy as np
from mathutils import Vector, Quaternion, Matrix

SCENE = "Monster Truck Mountain"
WX, WY, WR = 1.32, 1.85, .84
DROOP, TRAVEL = -.86, .75              # wheel centre z at full droop, suspension travel
MASS = 4500.0
INERTIA = Vector((10500, 6000, 11500))  # pitch(X), roll(Y), yaw(Z)
K_SPRING, C_DAMP = 44000.0, 6500.0
DRIVE, TOP = 14500.0, 75.0               # N per wheel, m/s
WHEELS = (("FL", -WX, WY), ("FR", WX, WY), ("RL", -WX, -WY), ("RR", WX, -WY))
HALF_W, HALF_L = 1.70, 3.25             # solid footprint, tyres and bumpers included
TREE_R = 1.1                            # solid tree radius: trunk plus the stiff inner branches
HULL = [Vector(p) for p in ((-1, 3, .4), (1, 3, .4), (-1, -3, .4), (1, -3, .4), (-1, 2.9, 1.1), (1, 2.9, 1.1),
                            (-1, -2.9, 1.35), (1, -2.9, 1.35), (-.78, .25, 2.03), (.78, .25, 2.03),
                            (-.78, -.6, 2.03), (.78, -.6, 2.03), (0, 0, -.1))]


class Ground:
    def __init__(self, ob):
        me = ob.data
        self.n, self.size = int(ob["grid_n"]), float(ob["grid_size"])
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        ma = np.empty(len(me.vertices) * 4, np.float32)
        me.attributes["mask"].data.foreach_get("color", ma)
        self.z = co[2::3].tolist()
        self.mud = ma[1::4].tolist()
        self.k = (self.n - 1) / self.size

    def cell(self, x, y):
        lim = self.n - 1.001
        gx = min(max((x + self.size / 2) * self.k, 0), lim)
        gy = min(max((y + self.size / 2) * self.k, 0), lim)
        i, j = int(gx), int(gy)
        return j * self.n + i, gx - i, gy - j

    def sample(self, x, y):
        """height, unit normal"""
        a, fx, fy = self.cell(x, y)
        z, n = self.z, self.n
        z00, z10, z01, z11 = z[a], z[a + 1], z[a + n], z[a + n + 1]
        l, r = z00 + (z01 - z00) * fy, z10 + (z11 - z10) * fy
        dx = (r - l) * self.k
        dy = ((z01 - z00) * (1 - fx) + (z11 - z10) * fx) * self.k
        return l + (r - l) * fx, Vector((-dx, -dy, 1)).normalized()

    def mud_at(self, x, y):
        a, fx, fy = self.cell(x, y)
        return self.mud[a]


class Sim:
    DT = 1 / 200

    def __init__(self, sc):
        self.g = Ground(sc.objects["Terrain"])
        t = list(sc["trail_xy"])
        self.trail = list(zip(t[::2], t[1::2]))
        # read straight from the scene, so trees and boulders you move or add stay solid
        self.movers = []                        # heavy animals close to the truck
        self.grid = {}
        for o in sc.objects:
            tree = o.name.startswith("Pine Tree")
            if not (tree or o.name.startswith("Boulder")):
                continue
            x, y, z = o.location
            k = (abs(o.scale.x) + abs(o.scale.y)) / 2
            r, top = (TREE_R * k, z + 8 * o.scale.z) if tree else (.8 * k, z + .7 * o.scale.z)
            for i in range(-1, 2):
                for j in range(-1, 2):
                    self.grid.setdefault((int(x // 6) + i, int(y // 6) + j), []).append((x, y, r, top))
        self.spawn(0)

    def spawn(self, i):
        n = len(self.trail)
        (x, y), (x2, y2) = self.trail[i % n], self.trail[(i + 3) % n]
        h, nrm = self.g.sample(x, y)
        f = Vector((x2 - x, y2 - y, 0))
        f = (f - nrm * f.dot(nrm)).normalized()
        rt = f.cross(nrm)
        self.q = Matrix((rt, f, nrm)).transposed().to_quaternion()
        self.p = Vector((x, y, h)) + nrm * 1.6
        self.v, self.w = Vector(), Vector()     # world linear / angular velocity
        self.steer = self.throttle = 0.0
        self.comp = [.25] * 4
        self.roll = [0.0] * 4
        self.rate = [0.0] * 4
        self.hit = [None] * 4                   # contact point, mud amount
        self.acc = 0.0
        self.crash = self.thump = 0.0           # hardest hits since the sounds last looked

    def nearest(self):
        return min(range(len(self.trail)), key=lambda i: (self.trail[i][0] - self.p.x)**2 + (self.trail[i][1] - self.p.y)**2)

    def reset(self):
        self.spawn(self.nearest())

    @property
    def fwd(self):
        return self.q @ Vector((0, 1, 0))

    def speed(self):
        return self.v.dot(self.fwd)

    def advance(self, dt, gas, turn, brake):
        self.acc = min(self.acc + dt, .06)
        while self.acc >= self.DT:
            self.acc -= self.DT
            self.step(self.DT, gas, turn, brake)

    def step(self, dt, gas, turn, brake):
        q, p, v, w, g = self.q, self.p, self.v, self.w, self.g
        up, fw, rt = q @ Vector((0, 0, 1)), q @ Vector((0, 1, 0)), q @ Vector((1, 0, 0))
        spd = v.dot(fw)
        lim = .55 / (1 + (abs(spd) / 13)**2) + .05
        self.steer += max(-2.4 * dt, min(2.4 * dt, turn * lim - self.steer))
        self.throttle += max(-5 * dt, min(5 * dt, gas - self.throttle))
        thr = self.throttle
        braking = brake or (gas < 0 and spd > 1.5) or (gas > 0 and spd < -1.5)
        F = Vector((0, 0, -9.81 * MASS)) - v * (v.length * 1.6)
        T = Vector()
        rear = -.45 * self.steer * max(0, 1 - abs(spd) / 12)
        for i, (tag, wx, wy) in enumerate(WHEELS):
            arm0 = rt * wx + fw * wy
            c = p + arm0 + up * DROOP
            h, n = g.sample(c.x, c.y)
            mud = g.mud_at(c.x, c.y)
            pen = WR - .16 * mud - (c.z - h) * n.z
            comp = pen / max(up.dot(n), .35) if up.dot(n) > .15 else 0
            free = thr * (34 if thr > 0 else 14)
            if comp <= 0:
                self.comp[i] += (0 - self.comp[i]) * min(1, 12 * dt)
                self.hit[i] = None
                self.rate[i] += ((0 if brake else free) - self.rate[i]) * min(1, 4 * dt)
                self.roll[i] += self.rate[i] * dt
                continue
            vis = min(comp, TRAVEL)
            self.comp[i] = vis
            cp = p + arm0 + up * (DROOP + vis) - n * WR
            arm = cp - p
            vc = v + w.cross(arm)
            N = K_SPRING * vis + 260000 * max(0, comp - TRAVEL) - C_DAMP * vc.dot(n)
            N = max(0.0, min(N, 90000.0))
            if self.hit[i] is None:
                self.thump = max(self.thump, -vc.dot(n))
            st = self.steer if wy > 0 else rear
            d = fw * math.cos(st) - rt * math.sin(st)
            d = (d - n * d.dot(n)).normalized()
            s = d.cross(n)
            vl, vs = vc.dot(d), vc.dot(s)
            mu = 1.22 - .50 * mud
            want = 0.0
            if braking:
                fl = -max(-1, min(1, vl / .4)) * 9500
            else:
                want = thr * DRIVE * (1 if thr > 0 else .6) * max(0, 1 - abs(vl) / (TOP if thr > 0 else 11))
                fl = want - vl * (60 + 420 * mud + (260 if abs(gas) < .05 else 0))
                if abs(gas) < .05 and abs(vl) < .6:
                    fl = -vl * 16000
            fs = -vs * 13000
            m = math.hypot(fl, fs)
            slip = max(0.0, abs(want) - mu * N * .8) / DRIVE
            if m > mu * N:
                fl, fs = fl * mu * N / m, fs * mu * N / m
            fv = n * N + d * fl + s * fs
            F += fv
            # tyre forces act partway up toward the CG so the truck leans without tipping too easily
            T += arm.cross(n * N) + (arm + up * .75).cross(d * fl + s * fs)
            tgt = 0 if brake and mud > .3 else vl / WR + math.copysign(min(1, slip * 1.6 + mud * .5 * abs(thr)), thr) * 14 * abs(thr)
            self.rate[i] += (tgt - self.rate[i]) * min(1, 25 * dt)
            self.roll[i] += self.rate[i] * dt
            self.hit[i] = (cp, mud, d, abs(self.rate[i] * WR - vl))
        # body hitting the ground (rollovers, nose dives)
        for hp in HULL:
            a = q @ hp
            c = p + a
            h, n = g.sample(c.x, c.y)
            pen = (h - c.z) * n.z
            if pen > 0:
                vc = v + w.cross(a)
                self.crash = max(self.crash, -vc.dot(n))
                N = max(0.0, min(130000 * pen - 6000 * vc.dot(n), 120000))
                tv = vc - n * vc.dot(n)
                f = n * N - (tv * min(4000, .5 * N / tv.length) if tv.length > 1e-4 else Vector())
                F += f
                T += a.cross(f)
        # keep inside the drivable square
        e = g.size / 2 - 6
        for ax in (0, 1):
            over = abs(p[ax]) - e
            if over > 0:
                F[ax] -= math.copysign(over * 60000, p[ax]) + v[ax] * 6000
        if not any(self.hit):                   # gentle levelling in the air
            T += up.cross(Vector((0, 0, 1))) * 18000
            T += rt * (-thr * 2500)
        v += F * (dt / MASS)
        qi = q.inverted()
        wb, tb = qi @ w, qi @ T
        Iw = Vector((wb.x * INERTIA.x, wb.y * INERTIA.y, wb.z * INERTIA.z))
        tb -= wb.cross(Iw)
        wb += Vector((tb.x / INERTIA.x, tb.y / INERTIA.y, tb.z / INERTIA.z)) * dt
        wb *= max(0, 1 - .5 * dt)
        if wb.length > 7:
            wb *= 7 / wb.length
        self.w = q @ wb
        self.p = p + v * dt
        a = self.w.length * dt
        if a > 1e-9:
            self.q = (Quaternion(self.w.normalized(), a) @ q).normalized()
        self.solid()

    def solid(self):
        """Trees and boulders are immovable: push the truck's footprint out and bounce it."""
        p, v, w = self.p, self.v, self.w
        near = self.grid.get((int(p.x // 6), int(p.y // 6)), []) + self.movers
        if not near:
            return
        f = self.fwd
        fl = math.hypot(f.x, f.y)
        if fl < .05:
            f = self.q @ Vector((0, 0, -1))
            fl = max(math.hypot(f.x, f.y), 1e-6)
        fx, fy = f.x / fl, f.y / fl
        for x, y, r, top in near:
            if p.z - 1.2 > top:                  # jumped clean over it
                continue
            dx, dy = x - p.x, y - p.y
            lx, ly = dx * fy - dy * fx, dx * fx + dy * fy          # obstacle in truck space
            cx, cy = max(-HALF_W, min(HALF_W, lx)), max(-HALF_L, min(HALF_L, ly))
            ex, ey = cx - lx, cy - ly
            d = math.hypot(ex, ey)
            if d >= r:
                continue
            if d > 1e-6:
                nx, ny, pen = ex / d, ey / d, r - d
            else:                                # centre is inside the footprint: shortest way out
                ox, oy = HALF_W - abs(lx), HALF_L - abs(ly)
                if ox < oy:
                    nx, ny, pen = -math.copysign(1, lx), 0.0, ox + r
                else:
                    nx, ny, pen = 0.0, -math.copysign(1, ly), oy + r
            wnx, wny = nx * fy + ny * fx, -nx * fx + ny * fy       # back to world space
            ax, ay = cx * fy + cy * fx, -cx * fx + cy * fy
            p.x += wnx * pen
            p.y += wny * pen
            ux, uy = v.x - w.z * ay, v.y + w.z * ax
            vn = ux * wnx + uy * wny
            if vn < 0:
                rn = ax * wny - ay * wnx
                j = -1.18 * vn / (1 / MASS + rn * rn / INERTIA.z)
                tx, ty = -wny, wnx
                vt = ux * tx + uy * ty
                rt = ax * ty - ay * tx
                jt = max(-.25 * j, min(.25 * j, -vt / (1 / MASS + rt * rt / INERTIA.z)))
                jx, jy = wnx * j + tx * jt, wny * j + ty * jt
                v.x += jx / MASS
                v.y += jy / MASS
                w.z += (ax * jy - ay * jx) / INERTIA.z
                self.crash = max(self.crash, -vn)


class AutoDriver:
    """Kids mode: follows the trail by itself. go=True drives, go=False rolls gently to a stop."""
    CRUISE, CORNER = 14.0, 7.0                  # m/s on straights / tightest bends

    def __init__(self):
        self.stuck = 0.0

    def drive(self, sim, dt, go):
        tr, n, v = sim.trail, len(sim.trail), sim.speed()
        i = sim.nearest()
        f = sim.fwd

        def heading(a, b):
            return math.atan2(tr[b % n][1] - tr[a % n][1], tr[b % n][0] - tr[a % n][0])
        x, y = tr[(i + int(5 + abs(v) * .6)) % n]
        ax, ay = x - sim.p.x, y - sim.p.y
        turn = math.atan2(f.x * ay - f.y * ax, f.x * ax + f.y * ay) * 2.6
        bend = 0.0                              # how sharply the trail turns just ahead
        for k in range(0, 24, 6):
            d = heading(i + k + 6, i + k + 10) - heading(i + k, i + k + 4)
            bend = max(bend, abs((d + math.pi) % (2 * math.pi) - math.pi))
        want = max(self.CORNER, self.CRUISE - 7 * bend)
        up = (sim.q @ Vector((0, 0, 1))).z
        self.stuck = self.stuck + dt if (go and abs(v) < .6) or up < .4 else 0.0
        if self.stuck > 2.0:                    # tipped or jammed: pop back onto the trail
            sim.reset()
            self.stuck = 0.0
        if go:
            return max(0.0, min(1.0, (want - v) * .7 + .15)), max(-1, min(1, turn)), v > want + 2
        k = max(0.0, 1 - 1.1 * dt)
        sim.v.x *= k
        sim.v.y *= k
        return 0.0, max(-1, min(1, turn)), abs(v) < 1.2


class Rig:
    """Pushes simulation state onto the Blender objects."""

    def __init__(self, sc, sim):
        o = sc.objects
        self.sc, self.sim, self.cam = sc, sim, sc.camera
        self.root = o["Truck"]
        self.parts = [(o["Wheel " + t], o["Shock " + t], o["Spring " + t]) for t, _, _ in WHEELS]
        self.axles = (o["Front Axle"], o["Rear Axle"])
        self.clods = [[ob, None, 0.0] for ob in o if ob.name.startswith("Clod ")]
        self.next = 0
        self.mode = 0
        self.cam_p = None
        self.cam.rotation_mode = 'QUATERNION'
        self.dog = [o.get("Husky " + k) for k in ("Lean", "Head", "Tail", "Ear L", "Ear R")]
        self.dog = self.dog if all(self.dog) else None
        self.dp, self.dv = [0.0] * 3, [0.0] * 3     # lean fore-aft, lean sideways, hop; and their speeds
        self.pv, self.air, self.woof = sim.v.copy(), 0.0, False
        self.look, self.gaze, self.look_t, self.wag, self.clock = 0.0, 0.0, 2.0, 0.0, 0.0
        self.prey, self.barks, self.bark_t, self.jerk, self.told = None, 0, 0.0, 0.0, {}

    def spot(self, dt, animals):
        """pick an animal we are passing, stare at it and bark two or three times"""
        s = self.sim
        self.bark_t -= dt

        def away(c):
            return math.hypot(c.p.x - s.p.x, c.p.y - s.p.y)
        if self.prey and (self.prey.state != 'ok' or away(self.prey) > 24 or (self.barks <= 0 and self.bark_t < -.5)):
            self.prey, self.bark_t = None, random.uniform(1.4, 3.2)      # squashed, left behind or told off
        if not self.prey and self.bark_t <= 0:
            near = [c for c in animals if c.state == 'ok' and away(c) < (18 if c.big else 13)
                    and self.clock - self.told.get(c.ob.name, -99) > 15]
            if near:
                self.prey = min(near, key=away)
                self.told[self.prey.ob.name] = self.clock
                self.barks, self.bark_t = random.randint(2, 3), .15     # a moment to turn its head first
        if self.prey:
            d = s.q.inverted() @ (self.prey.p - s.p)
            self.gaze = max(-2.3, min(2.3, math.atan2(-d.x, d.y + 2)))
            self.look_t = .8
            if self.barks > 0 and self.bark_t <= 0:
                self.barks -= 1
                self.bark_t = random.uniform(.26, .42)
                self.woof = True

    def pet(self, dt, animals=()):
        """the husky in the bed leans, hops, wags and looks around"""
        if not self.dog:
            return
        s, (lean, head, tail, el, er) = self.sim, self.dog
        a = s.q.inverted() @ ((s.v - self.pv) / dt)
        a = Vector([max(-40, min(40, c)) for c in a])
        self.pv = s.v.copy()
        speed = s.v.length
        self.clock += dt
        flying = not any(s.hit)
        if flying and self.air == 0 and speed > 5:
            self.dv[2] = max(self.dv[2], .8)
        was, self.air = self.air, self.air + dt if flying else 0.0
        self.woof = was < .45 <= self.air           # a happy bark on every big jump
        want = (max(-.24, min(.24, a.y * .020)), max(-.24, min(.24, -a.x * .020)))
        p, v = self.dp, self.dv
        for i in (0, 1):
            v[i] += (80 * (want[i] - p[i]) - 9 * v[i]) * dt
            p[i] = max(-.35, min(.35, p[i] + v[i] * dt))
        v[2] -= max(1.5, 9.81 + a.z) * dt            # weightless in the air, back down on landing
        p[2] += v[2] * dt
        if p[2] <= 0 or p[2] > .22:
            p[2], v[2] = max(0.0, min(.22, p[2])), 0.0
        self.spot(dt, animals)
        if self.woof:
            self.jerk = 1.0
        self.jerk = max(0.0, self.jerk - 6 * dt)
        self.look_t -= dt
        if self.look_t <= 0:                         # ahead, to the side, or back over the shoulder at you
            self.gaze = random.choice((0, 0, .2, -.2, .9, -.9, 2.25, -2.25))
            self.look_t = random.uniform(1.2, 3.2)
        self.look += (self.gaze - self.look) * min(1, (10 if self.prey else 6) * dt)
        self.wag += dt * (17 if flying or abs(self.gaze) > 2 else 11)
        lean.location = (0, 0, p[2])
        lean.rotation_euler = (p[0], p[1], self.look * .12)
        head.rotation_euler = (-.6 * p[0] + .05 * math.sin(self.clock * 9) - (.12 if flying else 0) + .30 * math.sin(math.pi * self.jerk), -.6 * p[1], self.look * .88)
        tail.rotation_euler = (0, .10 * math.sin(self.wag + .8), .42 * math.sin(self.wag))
        back = min(.55, speed * .026) * max(0, math.cos(self.look))        # ears blow back in the wind
        for e, sd, ph in ((el, -1, 0), (er, 1, 1.3)):
            e.rotation_euler = (back + min(.12, speed * .008) * math.sin(self.clock * 31 + ph) - (.2 if flying else 0), sd * .14, 0)

    def dog_sit(self):
        if self.dog:
            for ob in self.dog[:3]:
                ob.rotation_euler = (0, 0, 0)
            self.dog[0].location = (0, 0, 0)
            for ob, sd in zip(self.dog[3:], (-1, 1)):
                ob.rotation_euler = (0, sd * .14, 0)

    def wash(self):
        """clean truck; object colour carries (mud amount, how much height matters) to the materials"""
        self.mud = {"body": 0.0, "FL": 0.0, "FR": 0.0, "RL": 0.0, "RR": 0.0, "axles": 0.0}
        self.skin = []
        for o in self.root.children:
            tag = o.name[6:8] if o.name.startswith("Wheel ") else "axles" if o.name.startswith(("Shock", "Spring", "Front Axle", "Rear Axle")) else "body"
            self.skin.append((o, tag, 1.0 if tag == "body" else 0.0))
        self.shown = dict.fromkeys(self.mud, -1.0)
        self.paint()

    def paint(self):
        for o, tag, lift in self.skin:
            if abs(self.mud[tag] - self.shown[tag]) > .006:
                o.color = (self.mud[tag], lift, 0, 1)
        for k, v in self.mud.items():
            if abs(v - self.shown[k]) > .006:
                self.shown[k] = v

    def dirty(self, dt):
        s, m = self.sim, self.mud
        speed, total = s.v.length, 0.0
        for i, (tag, _, _) in enumerate(WHEELS):
            h = s.hit[i]
            wet = h[1] if h else 0.0
            total += wet / 4
            spin = abs(s.rate[i]) * WR
            m[tag] += (wet * (.1 + spin * .06) * max(0, 1 - m[tag]) - (0 if wet > .1 else .0011 * spin)) * dt      # tyres slowly fling it off
            m[tag] = max(.22 if m[tag] > .22 else 0, min(1.0, m[tag]))
        m["axles"] += total * (.1 + speed * .05) * (.85 - m["axles"]) * dt
        m["body"] += total * speed * .075 * (.70 - m["body"]) * dt           # quick to show, never hides the name
        self.paint()

    def apply(self):
        s = self.sim
        self.root.location = s.p
        self.root.rotation_quaternion = s.q
        rear = -.45 * s.steer * max(0, 1 - abs(s.speed()) / 12)
        zs = []
        for i, (tag, wx, wy) in enumerate(WHEELS):
            wh, sh, sp = self.parts[i]
            z = DROOP + s.comp[i]
            zs.append(z)
            wh.location = (wx, wy, z)
            # forward rolling is a negative turn about +X
            wh.rotation_euler = (-(s.roll[i] % (2 * math.pi)), 0, s.steer if wy > 0 else rear)
            top = sh.location
            d = Vector((math.copysign(.82, wx), wy, z)) - top
            r = d.to_track_quat('-Z', 'Y')
            for ob in (sh, sp):
                ob.rotation_quaternion = r
                ob.scale = (1, 1, d.length)
        for k, ax in enumerate(self.axles):
            zl, zr = zs[k * 2], zs[k * 2 + 1]
            ax.location.z = (zl + zr) / 2
            ax.rotation_euler = (0, -math.atan2(zr - zl, 2 * WX), 0)

    def spray(self, dt):
        s = self.sim
        for i, hit in enumerate(s.hit):
            if hit and self.clods:
                cp, mud, d, slip = hit
                amount = mud * (slip * 2.2 + s.v.length * 1.3) + (1 - mud) * max(0, slip - 5) * .35
                if random.random() < amount * dt * (3.2 if i > 1 else 1.2):
                    c = self.clods[self.next]
                    self.next = (self.next + 1) % len(self.clods)
                    c[0].location = cp + Vector((random.uniform(-.3, .3), random.uniform(-.3, .3), .25))
                    c[1] = (s.v * .45 - d * random.uniform(1, 2 + slip * .4)
                            + Vector((random.uniform(-2, 2), random.uniform(-2, 2), random.uniform(2.5, 6.5))))
                    c[2] = 1.6
                    k = random.uniform(.5, 2.0)
                    c[0].scale = (k, k * random.uniform(.6, 1.3), k)
        for c in self.clods:
            if c[1] is not None:
                c[2] -= dt
                c[1].z -= 9.81 * dt
                loc = c[0].location + c[1] * dt
                if c[2] <= 0 or loc.z < s.g.sample(loc.x, loc.y)[0] - .1:
                    c[1] = None
                    loc = Vector((0, 0, -500))
                c[0].location = loc

    def camera(self, dt):
        s, cam = self.sim, self.cam
        f = s.fwd.copy()
        if self.mode == 1:                       # hood
            cam.location = s.p + s.q @ Vector((0, 1.0, 2.35))
            look = s.p + s.q @ Vector((0, 14, 1.2))
            cam.rotation_quaternion = (look - cam.location).to_track_quat('-Z', 'Y')
            self.cam_p = None
            return
        f.z = 0
        f = f.normalized() if f.length > .1 else Vector((0, 1, 0))
        if self.mode == 2:                       # low side view
            want = s.p + f * 5 + f.cross(Vector((0, 0, 1))) * 7.5 + Vector((0, 0, .8))
        else:
            want = s.p - f * 10.5 + Vector((0, 0, 3.3))
        if self.cam_p is None:
            self.cam_p = want.copy()
        self.cam_p += (want - self.cam_p) * (1 - math.exp(-5.5 * dt))
        self.cam_p.z = max(self.cam_p.z, s.g.sample(self.cam_p.x, self.cam_p.y)[0] + 1.2)
        cam.location = self.cam_p
        look = s.p + Vector((0, 0, 2.5)) + (f * 2.5 if self.mode == 0 else Vector())
        cam.rotation_quaternion = (look - self.cam_p).to_track_quat('-Z', 'Y')


#            alert dist, freeze odds, run, walk, stride, call
KINDS = {"deer": (17, .55, 6.0, 1.3, 3.6, "snort"), "cat": (11, .50, 4.2, .9, 8.0, "meow"),
         "elephant": (24, .60, 4.0, 1.0, 1.7, "trumpet"), "rhino": (20, .45, 6.0, 1.1, 2.6, "grunt"),
         "trex": (36, 0, 10.5, 1.5, 1.15, "roar"), "raptor": (18, .30, 9.0, 1.8, 2.4, "screech"),
         "triceratops": (20, .50, 5.5, 1.0, 2.2, "bellow"), "stegosaurus": (18, .60, 3.8, .8, 2.2, "bellow"),
         "brontosaurus": (28, .70, 2.6, .9, 1.1, "bellow"), "bigfoot": (32, 0, 6.0, 2.2, 1.9, "howl")}
DINOS = ("trex", "raptor", "triceratops", "stegosaurus", "brontosaurus")
# solid radius; these stop a slow truck
HEAVY = {"elephant": 1.25, "rhino": 1.0, "trex": 1.1, "triceratops": 1.15, "stegosaurus": 1.1, "brontosaurus": 1.7, "bigfoot": .62}
# m/s needed to flatten a heavy one (8.5 = 19 mph, 11 = 25 mph, 13 = 29 mph)
FLATTEN = {"elephant": 8.5, "rhino": 8.5, "triceratops": 8.5, "stegosaurus": 8.5, "trex": 11.0, "brontosaurus": 13.0, "bigfoot": 5.0}


class Critter:
    """One deer or cat: wanders, bolts (or freezes) when the truck comes, squashes flat, pops back up."""

    def __init__(self, ob, legs, gentle=False, road=None):
        # gentle (kids mode): always hops clear, never squashed. Slowpokes can be flattened in both modes.
        self.ob, self.legs, self.gentle, self.soft = ob, legs, gentle and not road, gentle
        self.kind = ob["critter"]
        self.deer = self.kind in ("deer", "raptor")            # light enough to go flying
        self.big = HEAVY.get(self.kind, 0)
        self.alert, self.freeze, self.run, self.walk, self.stride, self.call = KINDS[self.kind]
        self.size = float(ob["base_scale"])
        self.p0, self.q0 = ob.location.copy(), ob.rotation_quaternion.copy()
        self.p = self.p0.copy()
        self.road = road                        # slowpokes: a stretch of trail to plod about on, never in a hurry
        if road:
            x, y = random.choice(road)
            self.p.x, self.p.y = x + random.uniform(-1.2, 1.2), y + random.uniform(-1.2, 1.2)
        self.need = 0 if not self.big else (0 if gentle else 5.0) if road else FLATTEN[self.kind]     # m/s to flatten it
        f = self.q0 @ Vector((0, 1, 0))
        self.yaw = math.atan2(-f.x, f.y)
        self.state, self.t = 'ok', random.uniform(0, 4)
        self.goal = None
        if self.road:
            self.t = 0.0
        self.spd = self.phase = 0.0
        self.mood = None                        # None, 'freeze' or 'flee' while the truck is near
        self.v, self.spin = Vector(), 0.0
        self.met, self.rise, self.hoot = False, 0.0, 0.0        # Bigfoot: seen the truck, arms up 0..1, next howl
        self.flat = 0.0                         # 0 upright .. 1 pancake

    def restore(self):
        self.ob.location, self.ob.rotation_quaternion = self.p0, self.q0
        self.ob.scale = (self.size,) * 3
        for g in self.legs:
            g.rotation_euler = (0, 0, 0)

    def update(self, dt, sim, say):
        g = sim.g
        dx, dy = self.p.x - sim.p.x, self.p.y - sim.p.y
        dist = math.hypot(dx, dy)
        if dist > 130 and self.state == 'ok':
            return None
        event = None
        near = max(0.0, 1 - dist / 45)           # how loud it is from the truck
        f = sim.fwd
        fl = max(math.hypot(f.x, f.y), 1e-3)
        fx, fy = f.x / fl, f.y / fl
        lx, ly = dx * fy - dy * fx, dx * fx + dy * fy
        speed = math.hypot(sim.v.x, sim.v.y)
        if self.state == 'ok':
            alert = self.alert
            if dist < alert and speed > 2:
                if self.mood is None and self.kind == "trex" and not self.gentle:
                    self.mood, self.chase = 'chase', random.uniform(9, 14)
                    say(self.call, .35 + .6 * near, random.uniform(.9, 1.1))
                elif self.mood is None:
                    self.mood = 'lazy' if self.road else 'freeze' if not self.gentle and random.random() < self.freeze else 'flee'
                    say(self.call, .15 + .5 * near, random.uniform(.85, 1.2))
            elif dist > alert * 1.7:
                self.mood = None
            want, turn = 0.0, None
            scare = self.kind == 'bigfoot' and self.mood is not None and dist < alert * 1.2
            self.rise += (scare - self.rise) * min(1, 7 * dt)
            if scare:                           # Bigfoot stands his ground: faces the truck, arms up, howling
                self.met, turn = True, math.atan2(dx, -dy)
                self.hoot -= dt
                if self.hoot <= 0:
                    self.hoot = random.uniform(3, 4.5)
                    say(self.call, .35 + .6 * near, random.uniform(.9, 1.1))
            elif self.mood == 'chase':            # the T-rex comes after the truck, then runs out of puff
                self.chase -= dt
                if self.chase > 0:
                    turn, want = math.atan2(dx, -dy), self.run if dist > 7.5 else 0.0
                    if self.chase % 4 < dt:
                        say(self.call, .25 + .6 * near, random.uniform(.85, 1.1))
                else:                           # and gets out of the way
                    self.mood = 'flee'
            elif self.mood == 'flee' and dist < alert * 1.5:
                side = 1 if lx >= 0 else -1     # dash sideways out of the truck's path
                ax, ay = side * fy + .5 * fx, -side * fx + .5 * fy
                turn, want = math.atan2(-ax, ay), self.run
                if self.gentle:
                    want = max(want, 7.0)
                    if abs(lx) > 5 + self.big:  # safely off the trail: stop and watch the truck go by
                        turn, want = math.atan2(dx, -dy), 0.0
            elif self.mood not in ('freeze', 'chase'):
                self.t -= dt
                if self.t <= 0:                 # stroll somewhere near home, or stop for a while
                    if self.goal:
                        self.goal, self.t = None, random.uniform(1, 4) if self.road else random.uniform(1.5, 6)
                    elif self.road:             # amble to another spot in the middle of the road
                        x, y = random.choice(self.road)
                        self.goal, self.t = (x + random.uniform(-1.3, 1.3), y + random.uniform(-1.3, 1.3)), 25.0
                    else:
                        a, r = random.random() * 6.283, random.uniform(3, 11)
                        self.goal = (self.p0.x + math.cos(a) * r, self.p0.y + math.sin(a) * r)
                        self.t = random.uniform(4, 10)
                if self.goal:
                    ax, ay = self.goal[0] - self.p.x, self.goal[1] - self.p.y
                    if math.hypot(ax, ay) < .6:
                        self.t = 0
                    else:
                        turn, want = math.atan2(-ax, ay), self.walk * (.6 if self.road else 1)
            if turn is not None:
                da = (turn - self.yaw + math.pi) % (2 * math.pi) - math.pi
                self.yaw += max(-1, min(1, da * 3)) * (7 if want > 3 else 2.5) * (2.2 if scare else .75 if self.kind == 'trex' else .45 if self.big else 1) * dt
            self.spd += (want - self.spd) * min(1, 6 * dt)
            self.p.x -= math.sin(self.yaw) * self.spd * dt
            self.p.y += math.cos(self.yaw) * self.spd * dt
            for x, y, r, top in sim.grid.get((int(self.p.x // 6), int(self.p.y // 6)), ()):
                ex, ey = self.p.x - x, self.p.y - y
                d = math.hypot(ex, ey)
                gap = r + (self.big or .3)
                if 1e-3 < d < gap:
                    self.p.x, self.p.y = x + ex / d * gap, y + ey / d * gap
            lim = g.size / 2 - 8
            self.p.x, self.p.y = max(-lim, min(lim, self.p.x)), max(-lim, min(lim, self.p.y))
            self.p.z = g.sample(self.p.x, self.p.y)[0]
            self.flat *= max(0, 1 - 9 * dt)
            # did the truck get it?  tyres flatten; the front end sends deer flying
            tyre_z = sim.p.z - 1.45
            if self.gentle:
                clear = 2.0 + (self.big * self.size or .6)
                if abs(ly) < 4.4 + self.big and abs(lx) < clear:
                    step = min(clear - abs(lx), 10 * dt) * (1 if lx >= 0 else -1)
                    self.p.x += fy * step
                    self.p.y -= fx * step
            elif self.big:
                rad = self.big * self.size
                if speed < self.need:       # too slow: it is like hitting a wall
                    if dist < 9:
                        sim.movers.append((self.p.x, self.p.y, rad, self.p.z + 2 * self.size))
                elif speed > .8 and abs(lx) < 1.5 + rad and abs(ly) < 3.3 + rad and tyre_z < self.p.z + 1.6 * self.size:
                    self.state, self.t, event = 'flat', random.uniform(12, 18), 'hit'
                    say("crash", .7, .8)
                    say("splat", 1.0, .6)
                    sim.v *= .85 if self.soft else .72
                    sim.v.z += 1.5 if self.soft else 2.4
            elif speed > .8 and tyre_z < self.p.z + (1.5 if self.deer else .7):
                tyre = abs(lx) < 1.95 and abs(abs(ly) - WY) < 1.0
                nose = self.deer and abs(lx) < 1.5 and abs(ly) < 3.6
                if nose and speed > 7 and ly > 1:
                    self.state, event = 'fly', 'hit'
                    self.v = Vector((sim.v.x * 1.15, sim.v.y * 1.15, random.uniform(4, 7))) \
                        + Vector((fy, -fx, 0)) * math.copysign(random.uniform(1, 4), lx)
                    self.spin = random.choice((-1, 1)) * random.uniform(6, 11)
                    self.roll = 0.0
                    say("thump", .8, 1.2)
                    sim.v *= .97
                elif tyre or nose:
                    self.state, self.t, event = 'flat', random.uniform(10, 16), 'hit'
                    say("splat", 1.0, random.uniform(.8, 1.0) if self.deer else random.uniform(1.15, 1.4))
                    sim.v *= .985
                    sim.v.z += .5 if self.deer else .2
        elif self.state == 'fly':
            self.v.z -= 9.81 * dt
            self.p += self.v * dt
            self.roll += self.spin * dt
            h = g.sample(self.p.x, self.p.y)[0]
            if self.p.z <= h and self.v.z < 0:
                self.p.z = h
                self.state, self.t = 'flat', random.uniform(10, 16)
                say("splat", .3 + .7 * near, random.uniform(.8, 1.0))
        else:
            self.flat += (1 - self.flat) * min(1, 22 * dt)
            self.p.z = g.sample(self.p.x, self.p.y)[0]
            self.t -= dt
            if self.t <= 0 and dist > 9:         # shake it off
                self.state, self.mood, self.goal, self.t = 'ok', None, None, 2.0
                self.spd = 0
                say("boing", .5 * near, {'deer': 1.0, 'cat': 1.5}.get(self.kind, .6))
        self.pose(dt, g)
        return event

    def pose(self, dt, g):
        n = g.sample(self.p.x, self.p.y)[1]
        q = Quaternion((0, 0, 1), self.yaw)
        ob = self.ob
        if self.state == 'fly':
            ob.location = self.p + Vector((0, 0, .9))
            ob.rotation_quaternion = q @ Quaternion((1, .3, .2), self.roll)
        else:
            ob.location = self.p + n * (.05 * self.flat)
            tilt = Vector((0, 0, 1)).rotation_difference(n)
            ob.rotation_quaternion = (tilt if self.flat > .05 else Quaternion().slerp(tilt, .6)) @ q
        k = self.size
        fl = self.flat
        ob.scale = (k * (1 + .75 * fl), k * (1 + .30 * fl), k * (1 - (.96 if self.big else .93) * fl))
        self.phase += self.spd * dt * self.stride
        amp = min(.62 if self.kind == 'trex' else .45 if self.big else .75, self.spd * (.35 if self.kind == 'cat' else .22))
        for i, leg in enumerate(self.legs):
            if self.state == 'fly':
                a = math.sin(self.roll * 2 + i * 1.7) * .9
            elif self.spd > 3 and len(self.legs) == 4 and self.kind != 'bigfoot':     # gallop: front pair, then back pair
                a = math.sin(self.phase * .8 + (0 if i < 2 else 2.4) + (i % 2) * .35) * amp
            else:                               # walk: diagonal pairs
                a = math.sin(self.phase + (0 if i in (0, 3) else math.pi)) * amp
            s = -1 if i % 2 == 0 else 1
            if self.kind == 'bigfoot' and i < 2:    # wave both arms over his head
                a += (2.65 + .32 * math.sin(self.phase + time.perf_counter() * 9 + i * 1.2) - a) * self.rise
            leg.rotation_euler = (a * (1 - fl) + (.6 if i < 2 else -.6) * fl, -s * 1.25 * fl, 0)


class Critters:
    def __init__(self, sc, gentle=False):
        legs = {}
        for o in sc.objects:
            if "leg" in o and o.parent:
                legs.setdefault(o.parent.name, []).append(o)
        xy = list(sc["trail_xy"])
        trail = list(zip(xy[::2], xy[1::2]))
        self.all, seen = [], {}
        for o in sorted((o for o in sc.objects if "critter" in o), key=lambda o: o.name):
            kind, road = o["critter"], None
            seen[kind] = seen.get(kind, 0) + 1
            if kind not in ("trex", "raptor") and seen[kind] % 5 in (1, 3, 4):   # three in every five are slowpokes
                i = min(range(len(trail)), key=lambda k: (trail[k][0] - o.location.x)**2 + (trail[k][1] - o.location.y)**2)
                road = [trail[(i + k) % len(trail)] for k in range(-7, 8)]
                road = [q for q in road if math.hypot(q[0] - trail[0][0], q[1] - trail[0][1]) > 16] or None    # not on the start line
            if kind == "bigfoot":               # somewhere different every game, but early enough to be seen
                road = self.stretch(trail, int(len(trail) * random.uniform(.08, .30)))
            self.all.append(Critter(o, sorted(legs.get(o.name, []), key=lambda g: g["leg"]), gentle, road))
        self.score = dict.fromkeys(KINDS, 0)
        self.flash, self.trail = 0.0, trail

    @staticmethod
    def stretch(trail, i):
        return [trail[(i + k) % len(trail)] for k in range(-5, 6)]

    def sneak(self, c, sim):
        """once the truck has gone by, Bigfoot turns up on another part of the trail"""
        spots = [i for i, (x, y) in enumerate(self.trail) if math.hypot(x - sim.p.x, y - sim.p.y) > 75
                 and math.hypot(x - self.trail[0][0], y - self.trail[0][1]) > 25]
        if spots:
            c.road = self.stretch(self.trail, random.choice(spots))
            c.p.x, c.p.y = random.choice(c.road)
            c.met, c.mood, c.goal, c.t, c.flat, c.rise, c.hoot = False, None, None, 0.0, 0.0, 0.0, 0.0

    def update(self, dt, sim, snd):
        say = snd.shot if snd else (lambda *a: None)
        self.flash = max(0, self.flash - dt)
        sim.movers = []
        for c in self.all:
            if c.met and c.state == 'ok' and math.hypot(c.p.x - sim.p.x, c.p.y - sim.p.y) > 75:
                self.sneak(c, sim)
            if c.update(dt, sim, say):
                self.score[c.kind] += 1
                self.flash = 1.2

    def restore(self):
        for c in self.all:
            c.restore()


RATE = 44100


def _band(rng, secs, lo, hi):
    """looping noise limited to a frequency band"""
    n = int(secs * RATE)
    sp = np.fft.rfft(rng.standard_normal(n))
    fr = np.fft.rfftfreq(n, 1 / RATE)
    sp *= 1 / (1 + (lo / np.maximum(fr, 1))**4) / (1 + (fr / hi)**4)
    y = np.fft.irfft(sp, n)
    return y / np.abs(y).max()


def _norm(x, peak=.9):
    return x / np.abs(x).max() * peak


def make_sounds():
    """Every sound is synthesised here, so the .blend needs no audio files."""
    rng = np.random.default_rng(4)
    out = {}
    # V8 at 2200 rpm: 8 uneven exhaust pulses per two crank turns
    cyc = int(RATE * 60 / 2200 * 2)
    reps = 18
    n = cyc * reps
    tl = np.arange(int(.09 * RATE)) / RATE
    low, high = np.zeros(n), np.zeros(n)
    bank = [1.0, .72, .95, .60, 1.0, .82, .66, .90]             # the lumpy V8 burble
    for c in range(reps):
        for k in range(8):
            i0 = int(c * cyc + (k + .10 * (k % 3 == 1)) * cyc / 8)
            amp = bank[k] * rng.uniform(.88, 1.1)
            idx = (i0 + np.arange(len(tl))) % n
            low[idx] += amp * np.exp(-tl / .016) * (np.sin(2 * np.pi * 105 * tl) + .55 * np.sin(2 * np.pi * 212 * tl + .6))
            high[idx] += amp * (np.exp(-tl / .010) * (np.sin(2 * np.pi * 160 * tl) + .8 * np.sin(2 * np.pi * 390 * tl)
                                                      + .45 * np.sin(2 * np.pi * 870 * tl))
                                + .45 * np.exp(-tl / .005) * rng.standard_normal(len(tl)))
    out["idle"] = _norm(np.tanh(1.6 * _norm(low)))
    out["load"] = _norm(np.tanh(3.2 * _norm(low * .6 + high)))
    t = np.arange(RATE) / RATE                                   # supercharger whine
    out["whine"] = _norm(sum(np.sin(2 * np.pi * f * t) * a for f, a in ((620, 1), (1240, .45), (1860, .2), (626, .5))), .8)
    out["gravel"] = _norm(_band(rng, 3, 180, 1500) * (.65 + .35 * _band(rng, 3, 4, 14)))
    m = np.clip(_band(rng, 3, 3, 9) * 1.6, 0, 1)                 # wet, gulping mud
    out["mud"] = _norm(_band(rng, 3, 120, 700) * (.25 + m) + .35 * _band(rng, 3, 900, 2600) * m**2)
    # mountain air: soft wind and a few birds
    n = 14 * RATE
    air = _band(rng, 14, 120, 420) * (.6 + .4 * _band(rng, 14, .05, .3)) * .5
    for at, f0, cnt in ((1.6, 3100, 4), (5.2, 2500, 3), (8.1, 3600, 5), (11.3, 2800, 3)):
        for k in range(cnt):
            tt = np.arange(int(.11 * RATE)) / RATE
            i = int((at + k * .19) * RATE)
            air[i:i + len(tt)] += .10 * np.sin(np.pi * tt / .11)**2 * np.sin(2 * np.pi * (f0 * tt + 2600 * tt * tt * (-1)**k))
    out["air"] = _norm(air, .7)
    t = np.arange(int(.9 * RATE)) / RATE
    nz = rng.standard_normal(len(t))
    crunch = np.convolve(nz, np.ones(5) / 5, 'same') * np.exp(-t / .10)
    for _ in range(16):                                          # splintering wood and bent metal
        i = int(rng.uniform(.0, .35) * RATE)
        q = t[:len(t) - i]
        crunch[i:] += rng.uniform(.2, .7) * np.exp(-q / .012) * np.sin(2 * np.pi * rng.uniform(500, 2400) * q)
    out["crash"] = _norm(np.tanh(1.8 * (crunch + 1.5 * np.exp(-t / .13) * np.sin(2 * np.pi * 62 * t))))
    out["thump"] = _norm(np.exp(-t / .09) * np.sin(2 * np.pi * (78 * t - 30 * t * t)) + .35 * np.exp(-t / .03) * np.convolve(nz, np.ones(12) / 12, 'same'))
    spl = _band(rng, .9, 350, 3200)
    out["splash"] = _norm(spl * np.minimum(t / .02, 1) * np.exp(-t / .22))
    t = np.arange(int(.5 * RATE)) / RATE                          # rubber blade on wet glass
    u = t / t[-1]
    sw = _band(rng, .5, 500, 2600)[:len(t)] * np.sin(np.pi * u)
    sq = np.sin(2 * np.pi * np.cumsum(760 + 240 * u + 25 * np.sin(2 * np.pi * 31 * t)) / RATE) * np.sin(np.pi * np.clip((u - .35) / .6, 0, 1))**2
    out["wipe"] = _norm(sw + .22 * sq + .8 * np.exp(-((t - .46) / .012)**2) * np.sin(2 * np.pi * 120 * t))
    # animals
    t = np.arange(int(.55 * RATE)) / RATE
    w = rng.standard_normal(len(t))
    sq = np.convolve(w, np.ones(14) / 14, 'same') * np.exp(-t / .05) * 3
    for _ in range(9):                                           # wet little pops
        i = int(rng.uniform(.01, .22) * RATE)
        q = t[:len(t) - i]
        f0 = rng.uniform(260, 620)
        sq[i:] += rng.uniform(.3, .8) * np.exp(-q / .022) * np.sin(2 * np.pi * (f0 * q - f0 * 4 * q * q))
    out["splat"] = _norm(np.tanh(1.5 * (sq + np.exp(-t / .07) * np.sin(2 * np.pi * 85 * t))))
    t = np.arange(int(.75 * RATE)) / RATE
    u = t / t[-1]
    f0 = 430 + 330 * np.sin(np.pi * u**.7) + 6 * np.sin(2 * np.pi * 7 * t)
    ph = 2 * np.pi * np.cumsum(f0) / RATE
    form = 700 + 1500 * np.sin(np.pi * np.minimum(u * 1.25, 1))  # mouth opens and closes: mee-ow
    me = sum(np.sin(k * ph) * (np.exp(-((k * f0 - form) / 650)**2) + .25 / k) for k in range(1, 10))
    out["meow"] = _norm(me * np.minimum(u / .12, 1) * np.minimum((1 - u) / .35, 1))
    t = np.arange(int(1.1 * RATE)) / RATE                        # elephant trumpet
    u = t / t[-1]
    f0 = 330 + 260 * np.minimum(u / .25, 1) - 120 * u**3 + 14 * np.sin(2 * np.pi * 27 * t) + 9 * _band(rng, 1.1, 20, 80)[:len(t)]
    ph = 2 * np.pi * np.cumsum(f0) / RATE
    tr = sum(np.sin(k * ph) * a for k, a in ((1, .6), (2, 1), (3, .9), (4, .6), (5, .45), (6, .25)))
    out["trumpet"] = _norm(np.tanh(1.4 * tr + .25 * _band(rng, 1.1, 800, 4000)[:len(t)]) * np.minimum(u / .06, 1) * np.minimum((1 - u) / .3, 1))
    t = np.arange(int(1.7 * RATE)) / RATE                        # T-rex roar: growl under a tearing howl
    u = t / t[-1]
    env = np.minimum(u / .08, 1) * np.minimum((1 - u) / .45, 1)
    ph = 2 * np.pi * np.cumsum(62 + 55 * np.sin(np.pi * u**.6)) / RATE
    ro = sum(np.sin(k * ph + .6 * np.sin(3.1 * k + ph * .5)) / k**.45 for k in range(1, 14))
    ro = ro * (.7 + .5 * _band(rng, 1.7, 12, 45)[:len(t)]) + 5 * _band(rng, 1.7, 180, 1500)[:len(t)] * (.6 + .4 * np.sin(ph * .5))
    out["roar"] = _norm(np.tanh(.55 * ro) * env)
    t = np.arange(int(.6 * RATE)) / RATE                         # raptor screech
    u = t / t[-1]
    ph = 2 * np.pi * np.cumsum(900 + 750 * np.sin(np.pi * u**.5) + 60 * np.sin(2 * np.pi * 43 * t)) / RATE
    out["screech"] = _norm(np.tanh(np.sin(ph) + .6 * np.sin(2 * ph) + .9 * _band(rng, .6, 1200, 5000)[:len(t)]) * np.minimum(u / .05, 1) * (1 - u)**.7, .7)
    t = np.arange(int(1.3 * RATE)) / RATE                        # plant eaters: long low bellow
    u = t / t[-1]
    ph = 2 * np.pi * np.cumsum(105 + 45 * np.sin(np.pi * u) + 3 * np.sin(2 * np.pi * 6 * t)) / RATE
    out["bellow"] = _norm(np.tanh(sum(np.sin(k * ph) * a for k, a in ((1, 1), (2, .8), (3, .55), (4, .3), (5, .2)))) * np.sin(np.pi * u)**.6)
    t = np.arange(int(.24 * RATE)) / RATE                        # husky bark
    u = t / t[-1]
    ph = 2 * np.pi * np.cumsum(330 + 330 * np.sin(np.pi * u**.55)) / RATE
    wf = sum(np.sin(k * ph) * a for k, a in ((1, 1), (2, .8), (3, .5), (4, .25))) + .8 * _band(rng, .24, 500, 2600)[:len(t)]
    out["bark"] = _norm(np.tanh(1.3 * wf) * np.minimum(u / .06, 1) * (1 - u)**1.1, .8)
    t = np.arange(int(.7 * RATE)) / RATE                         # rhino grunt
    ph = 2 * np.pi * np.cumsum(78 - 25 * t / .7) / RATE
    gr = sum(np.sin(k * ph) / k**.6 for k in range(1, 9)) + 3 * _band(rng, .7, 150, 900)[:len(t)]
    out["grunt"] = _norm(np.tanh(gr * .5) * np.minimum(t / .04, 1) * np.exp(-t / .28))
    t = np.arange(int(.42 * RATE)) / RATE                        # deer snort
    sn = np.convolve(rng.standard_normal(len(t)), np.ones(9) / 9, 'same')
    out["snort"] = _norm(sn * np.minimum(t / .02, 1) * np.exp(-t / .09) * (1 + .5 * np.sin(2 * np.pi * 38 * t)))
    t = np.arange(int(.6 * RATE)) / RATE
    out["boing"] = _norm(np.sin(2 * np.pi * (170 * t + 190 * t * t) + 3.2 * np.exp(-t / .3) * np.sin(2 * np.pi * 19 * t)) * np.exp(-t / .2))
    t = np.arange(RATE) / RATE                                   # air horn chord, whole cycles in 1 s
    horn = sum(np.sign(np.sin(2 * np.pi * f * t)) * .5 + np.sin(2 * np.pi * f * t) for f in (311, 370, 466))
    sp = np.fft.rfft(horn)
    sp *= 1 / (1 + (np.fft.rfftfreq(RATE, 1 / RATE) / 2200)**4)
    out["horn"] = _norm(np.fft.irfft(sp, RATE), .8)
    t = np.arange(int(1.6 * RATE)) / RATE                        # Bigfoot: a rising whoop that breaks into a growl
    u = t / t[-1]
    f0 = np.interp(u, (0, .30, .55, 1), (115, 300, 270, 95)) + 5 * np.sin(2 * np.pi * 7 * t)
    ph = 2 * np.pi * np.cumsum(f0) / RATE
    form = np.interp(u, (0, .3, .6, 1), (380, 720, 800, 420))    # "whooo-aaah"
    ho = sum(np.sin(k * ph) * (np.exp(-((k * f0 - form) / 330)**2) + .22 / k) for k in range(1, 12))
    ho = ho * (1 + .55 * np.clip(u * 2 - .8, 0, 1) * np.sin(2 * np.pi * 31 * t)) + (.4 + u) * _band(rng, 1.6, 250, 1400)[:len(t)]
    out["howl"] = _norm(np.tanh(1.2 * ho) * np.minimum(u / .07, 1) * np.minimum((1 - u) / .35, 1))
    return out


class Sounds:
    GEARS = (8.0, 15.0, 24.0, 40.0)              # top speed of each gear, m/s
    LOOPS = ("idle", "load", "whine", "gravel", "mud", "air", "horn")
    cache = None

    def __init__(self):
        import aud
        if Sounds.cache is None:
            Sounds.cache = {k: aud.Sound.buffer(v.astype(np.float32).reshape(-1, 1), RATE) for k, v in make_sounds().items()}
        self.dev = aud.Device()
        self.loops = {}
        for k in self.LOOPS:
            h = self.dev.play(Sounds.cache[k])
            h.volume = 0.0
            h.loop_count = -1
            self.loops[k] = h
        self.vol = dict.fromkeys(self.LOOPS, 0.0)
        self.shots = []
        self.rpm, self.gear, self.muted, self.wet = 900.0, 0, False, 0.0
        self.quiet = dict.fromkeys(("crash", "thump", "splash", "splat", "meow", "snort", "boing", "trumpet", "grunt", "wipe", "roar", "screech", "bellow", "bark", "howl"), 0.0)

    def shot(self, name, vol, pitch):
        if self.quiet[name] > 0 or self.muted:
            return
        self.quiet[name] = .25
        h = self.dev.play(Sounds.cache[name])
        h.volume, h.pitch = min(vol, 1.0), pitch
        self.shots = [x for x in self.shots if x.status] + [h]

    def update(self, sim, dt, horn):
        for k in self.quiet:
            self.quiet[k] -= dt
        gas = abs(sim.throttle)
        wheel = sum(abs(r) for r in sim.rate) / 4 * WR
        top = self.GEARS[self.gear]
        if wheel > top * .96 and self.gear < 3:
            self.gear += 1
        elif self.gear and wheel < self.GEARS[self.gear - 1] * .72:
            self.gear -= 1
        want = 850 + 4700 * min(1.1, wheel / self.GEARS[self.gear]) + 700 * gas
        self.rpm += (want - self.rpm) * min(1, 9 * dt)
        pitch = self.rpm / 2200
        down = [h for h in sim.hit if h]
        speed = sim.v.length
        mud = sum(h[1] for h in down) / 4
        slip = sum(min(h[3], 12) for h in down) / 4
        rev = min(1, self.rpm / 5500)
        goal = {"idle": .42 - .17 * gas, "load": gas * (.34 + .20 * rev) + .06 * rev, "whine": .07 * gas * rev + .015 * rev,
                "gravel": min(.30, speed * .013 + slip * .02) * (len(down) / 4) * (1 - mud),
                "mud": min(.55, (speed * .05 + slip * .05)) * mud, "air": .13, "horn": .40 if horn else 0}
        for k, h in self.loops.items():
            self.vol[k] += (goal[k] - self.vol[k]) * min(1, (30 if k == "horn" else 12) * dt)
            h.volume = 0.0 if self.muted else self.vol[k]
        self.loops["idle"].pitch = self.loops["load"].pitch = pitch
        self.loops["whine"].pitch = .5 + pitch * .75
        self.loops["gravel"].pitch = .7 + min(speed, 25) * .025
        self.loops["mud"].pitch = .75 + min(speed + slip, 25) * .02
        if sim.crash > 1.2:
            self.shot("crash", .25 + sim.crash * .06, random.uniform(.85, 1.1))
        if sim.thump > 2.2:
            self.shot("thump", .12 + sim.thump * .08, random.uniform(.85, 1.1))
        if mud > .35 and self.wet < .1 and speed > 2:
            self.shot("splash", .2 + speed * .03, random.uniform(.8, 1.05))
        self.wet = mud
        sim.crash = sim.thump = 0.0

    def stop(self):
        for h in list(self.loops.values()) + self.shots:
            try:
                h.stop()
            except Exception:
                pass


class ScreenMud:
    """Mud thrown at the chase view, as if it were the windshield of a truck following behind.
    Positions are in screen heights, so it looks the same at any window size."""
    MIN_SPEED = 6.0                             # m/s (13 mph) before any mud reaches the screen
    MAX = 170
    SEG = 44
    ROWS = 7

    def __init__(self):
        self.blobs, self.queue = [], []
        self.debt = 0.0
        self.was_in = False
        self.aspect = 1.7
        a = np.linspace(0, 2 * math.pi, self.SEG, endpoint=False)
        self.ring = np.stack([np.cos(a), np.sin(a)], 1)
        n = self.SEG
        i = np.arange(n)
        j = (i + 1) % n
        # vertices: 0 centre, then inner ring, body ring, soft edge ring
        tri = [np.stack([0 * i, 1 + i, 1 + j], 1)]
        for r in (0, 1):
            a0, b0 = 1 + r * n, 1 + (r + 1) * n
            tri += [np.stack([a0 + i, b0 + i, b0 + j], 1), np.stack([a0 + i, b0 + j, a0 + j], 1)]
        self.blob_tri = np.concatenate(tri)
        self.phase, self.cycles, self.held = 0.0, 0, False
        self.flying = []
        self.proj = ((1.44, 0, 0), (0, 2.4, 0))  # replaced by the real view on the first redraw
        self.smears = []                        # [pivot, radius, angle0, angle1, half width, age, colour]
        q = []
        for k in range(self.ROWS - 1):          # streak: 4 columns (soft, solid, solid, soft)
            for c in range(3):
                v = k * 4 + c
                q += [(v, v + 1, v + 5), (v, v + 5, v + 4)]
        self.streak_tri = np.array(q)

    def clear(self):
        self.blobs, self.queue, self.debt, self.smears, self.flying = [], [], 0.0, [], []

    LOW, HIGH, REACH = math.radians(1.5), math.radians(112), .97
    SWEEP = 1.15                                # seconds out and back

    def pivots(self):
        return ((self.aspect * .10, -.015), (self.aspect * .53, -.015))

    def blade(self):
        return self.LOW + (self.HIGH - self.LOW) * (.5 - .5 * math.cos(2 * math.pi * self.phase))

    def wipe(self, dt, pressed, say):
        """E: two sweeps per tap, or keep going while held. The blades carry off what they touch."""
        if pressed and not self.held:
            self.cycles = max(self.cycles, 2)
        elif pressed and self.cycles < 1:
            self.cycles = 1
        self.held = pressed
        for m in self.smears:
            m[5] += dt
        self.smears = [m for m in self.smears if m[5] < 2.5][-60:]
        if self.cycles < 1:
            return
        a0, p0 = self.blade(), self.phase
        self.phase += dt / self.SWEEP
        if p0 == 0 or (p0 < .5 <= self.phase):
            say("wipe", .22, 1.0 if p0 == 0 else .88)
        if self.phase >= 1:
            self.phase = 0.0
            self.cycles -= 1
        a1 = self.blade()
        lo, hi = min(a0, a1) - .015, max(a0, a1) + .015
        keep = []
        for b in self.blobs:
            gone = False
            for px, py in self.pivots():
                dx, dy = b["x"] - px, b["y"] - py
                d = math.hypot(dx, dy)
                pad = b["r"] / max(d, .05)
                if .05 < d < self.REACH + b["r"] * .5 and lo - pad < math.atan2(dy, dx) < hi + pad:
                    gone = True
                    if b["r"] > .012:           # a thin smear follows the blade
                        way = 1 if a1 >= a0 else -1
                        a = math.atan2(dy, dx)
                        self.smears.append([(px, py), min(d, self.REACH), a, a + way * random.uniform(.15, .5), b["r"] * .5, 0.0, b["col"]])
                    break
                ty = b["y0"] - py               # only the streak was crossed: cut it off
                if math.hypot(dx, ty) < self.REACH and lo < math.atan2(ty, dx) < hi:
                    b["y0"] = b["y"]
            if not gone:
                keep.append(b)
        self.blobs = keep

    GLASS = 1.7                                 # metres in front of the camera where the windshield is

    def launch(self, force, sim, cam):
        """Throw one clump off a back tyre. It is tracked in camera space until it reaches the glass."""
        P = self.proj
        wheels = [i for i in (2, 3) if sim.hit[i] and sim.hit[i][1] > .15] or [2, 3]
        i = random.choice(wheels)
        a = random.uniform(.15, 1.25)           # leaves the back of the tread, part way up
        q = sim.q @ Vector((WHEELS[i][1] + random.uniform(-.34, .34), WHEELS[i][2] - math.cos(a) * WR * 1.05,
                            DROOP + sim.comp[i] + math.sin(a) * WR * 1.05))
        inv = cam.rotation_quaternion.inverted()
        start = inv @ (sim.p + q - cam.location)
        if start.z > -3:
            return
        hits = random.random() < .52
        rnd = random.random()
        r = random.uniform(.007, .020) if rnd < .62 else random.uniform(.022, .042) if rnd < .92 else random.uniform(.05, .085)
        r *= .8 + .4 * force
        sx = (P[0][0] * start.x / -start.z + 1) / 2 * self.aspect       # where the tyre is on screen
        x = random.gauss(sx, .34 * self.aspect) if random.random() < .6 else random.uniform(0, self.aspect)
        if hits:
            x, y = min(max(x, .01), self.aspect - .01), random.uniform(.16, 1.0)**.8
        else:                                   # sails past the edge of the glass or drops short
            r *= .8
            y = random.choice((random.uniform(1.12, 1.7), random.uniform(-.9, -.15)))
        d = self.GLASS
        end = Vector((d * (2 * x / self.aspect - 1 + P[0][2]) / P[0][0], d * (2 * y - 1 + P[1][2]) / P[1][1], -d))
        up = inv @ Vector((0, 0, 1))
        self.flying.append({"a": start, "b": end, "up": up * random.uniform(.5, 2.0), "t": 0.0, "T": random.uniform(.42, .80) - .12 * force,
                            "R": 2 * r * d / P[1][1], "r": r, "x": x, "y": y, "hit": hits, "force": force,
                            "shape": self.outline(r), "col": self.colour(), "turn": random.uniform(-9, 9)})

    def where(self, m, t):
        """screen position and radius of a flying clump at time t"""
        u = max(0.0, t / m["T"])
        c = m["a"].lerp(m["b"], u) + m["up"] * (4 * u * (1 - u))
        z = max(-c.z, .3)
        P = self.proj
        return ((P[0][0] * c.x / z - P[0][2] + 1) / 2 * self.aspect, (P[1][1] * c.y / z - P[1][2] + 1) / 2, m["R"] * P[1][1] / z / 2)

    def colour(self):
        return np.array(random.choice(((.23, .135, .065), (.28, .165, .08), (.19, .11, .055), (.32, .20, .105))))

    def outline(self, r):
        t = np.arctan2(self.ring[:, 1], self.ring[:, 0])
        ph = np.random.uniform(0, 2 * np.pi, 3)
        out = 1 + .09 * np.sin(2 * t + ph[0]) + .07 * np.sin(3 * t + ph[1]) + .03 * np.sin(5 * t + ph[2])
        for _ in range(random.randint(2, 5) if r > .018 else random.randint(0, 2)):      # rounded, gloopy lobes
            d = (t - random.uniform(-math.pi, math.pi) + np.pi) % (2 * np.pi) - np.pi
            out += random.uniform(.12, .42) * np.exp(-(d / random.uniform(.13, .24))**2)
        return out

    def make(self, force, src=None):
        if src:
            r, x, y, c, out = src["r"], src["x"], src["y"], src["col"], self.outline(src["r"])
        else:                                   # the droplets scattered round a big splat
            r, x, y = .012, 0.0, 0.0
            c, out = self.colour(), self.outline(r)
        if r > .03 and force >= 0:              # droplets scattered round a big splat
            for _ in range(random.randint(3, 7)):
                k = self.make(-1)
                a, q = random.uniform(0, 6.283), r * random.uniform(1.35, 2.3)
                k["r"], k["col"] = r * random.uniform(.08, .22), c
                k["x"], k["y"] = x + math.cos(a) * q, y + math.sin(a) * q
                k["y0"], k["stick"] = k["y"], random.uniform(1.2, 4)
                self.blobs.append(k)
        return {"x": x, "y": y, "y0": y, "r": r, "shape": out, "col": c, "age": 0.0, "v": 0.0,
                "stick": random.uniform(.4, 1.8) * (1.4 if r < .02 else .7),
                "vmax": random.uniform(.014, .034) + r * random.uniform(.55, 1.2),
                "ph": random.uniform(0, 6.3), "life": random.uniform(16, 24), "wob": np.random.uniform(-.12, .12, self.ROWS)}

    def update(self, dt, sim, on, say, wiper=False, cam=None):
        if on:
            self.wipe(dt, wiper, say)
        if not on:
            self.clear()
            self.was_in = False
            return
        mud = sum(h[1] for h in sim.hit[2:] if h) / 2           # only the back tyres throw at us
        speed = math.hypot(sim.v.x, sim.v.y)
        inside = mud > .25
        if inside and speed > self.MIN_SPEED:
            force = min(1.0, (speed - self.MIN_SPEED) / 11)
            self.debt += mud * (24 + 150 * force) * dt
            if not self.was_in:                 # the first big wave
                self.debt += 8 + 34 * force
                say("splat", .20 + .30 * force, .7)
            while self.debt >= 1:
                self.debt -= 1
                self.queue.append([random.uniform(0, .22), force])       # peels off the tyre over a moment
        self.was_in = inside
        for q in self.queue:
            q[0] -= dt
            if q[0] <= 0 and cam:
                self.launch(q[1], sim, cam)
        self.queue = [q for q in self.queue if q[0] > 0]
        for m in self.flying:
            m["t"] += dt
            if m["t"] >= m["T"] and m["hit"]:
                self.blobs.append(self.make(m["force"], m))
        self.flying = [m for m in self.flying if m["t"] < m["T"]][-220:]
        for b in self.blobs:
            b["age"] += dt
            if b["age"] > b["stick"]:           # lets go, then slides in fits and starts
                grip = .55 + .45 * math.sin(b["age"] * 3.1 + b["ph"]) * math.sin(b["age"] * 1.3 + 2 * b["ph"])
                b["v"] += (b["vmax"] * max(.08, grip) - b["v"]) * min(1, 3.5 * dt)
                b["y"] -= b["v"] * dt
                b["x"] += math.sin(b["age"] * 2.2 + b["ph"]) * b["v"] * .05 * dt
        self.blobs = [b for b in self.blobs if b["age"] < b["life"] and b["y0"] > -.02 and b["y"] > -.35][-self.MAX:]

    def draw(self, w, h):
        self.aspect = w / max(h, 1)
        import gpu
        from gpu_extras.batch import batch_for_shader
        P, C, T, base = [], [], [], 0
        n = self.SEG
        for m in sorted(self.flying, key=lambda m: m["t"] / m["T"]):       # clumps in the air, far ones first
            x, y, r = self.where(m, m["t"])
            x0, y0, _ = self.where(m, m["t"] - .022)
            r = max(r, .0022)
            vx, vy = x - x0, y - y0
            L = math.hypot(vx, vy)
            ex, ey = (vx / L, vy / L) if L > 1e-6 else (0, 1)
            a = m["turn"] * m["t"]
            ca, sa = math.cos(a), math.sin(a)
            g = self.ring * m["shape"][:, None]
            g = np.stack([g[:, 0] * ca - g[:, 1] * sa, g[:, 0] * sa + g[:, 1] * ca], 1)
            along = g[:, 0] * ex + g[:, 1] * ey  # stretch backwards along its path, like motion blur
            k = np.where(along < 0, min(1.8, L / r * .55), 0.0)[:, None] * along[:, None]
            g = g + k * np.array([ex, ey])
            o = np.array([x, y])
            pos = np.concatenate([[o + (-.2 * r, .28 * r)], o + g * r * .55, o + g * r, o + g * (r + .0016)])
            cc = np.empty((1 + 3 * n, 4))
            cc[0, :3], cc[1:1 + n, :3], cc[1 + n:, :3] = m["col"] * 1.3, m["col"] * 1.08, m["col"] * .72
            cc[:, 3] = .97
            cc[1 + 2 * n:, 3] = 0
            P.append(pos)
            C.append(cc)
            T.append(self.blob_tri + base)
            base += len(pos)
        for (px, py), rad, a0, a1, hw, age, col in self.smears:
            k = np.linspace(a0, a1, self.ROWS)
            u = np.linspace(0, 1, self.ROWS)
            d = np.stack([np.cos(k), np.sin(k)], 1)
            wid = hw * (1 - .7 * u)
            pos = np.stack([np.array([px, py]) + d * (rad + f * wid)[:, None] for f in (-1.3, -.5, .5, 1.3)], 1).reshape(-1, 2)
            al = np.repeat((1 - u) * .42 * (1 - age / 2.5), 4)
            al[0::4] = al[3::4] = 0
            P.append(pos)
            C.append(np.concatenate([np.repeat(col[None], len(pos), 0), al[:, None]], 1))
            T.append(self.streak_tri + base)
            base += len(pos)
        for b in self.blobs:
            fade = min(1, (b["life"] - b["age"]) / 3)
            pop = min(1, .8 + b["age"] / .3)     # flattens out as it hits
            r = b["r"] * pop
            drop = b["y0"] - b["y"]
            r *= max(.62, 1 - drop * .45)       # it thins out as it leaves mud behind
            x, y, col = b["x"], b["y"], b["col"]
            if drop > r * .4:                   # wet streak left above the sliding blob
                k = np.linspace(0, 1, self.ROWS)
                wid = r * (.70 - .42 * k) * (1 + b["wob"] * 2)
                cx = x + b["wob"] * r * .8 * k
                yy = y + drop * k
                pos = np.stack([np.stack([cx + f * wid, yy], 1) for f in (-1.25, -.8, .8, 1.25)], 1).reshape(-1, 2)
                al = np.repeat((.80 - .62 * k) * fade, 4)
                al[0::4] = al[3::4] = 0
                P.append(pos)
                C.append(np.concatenate([np.repeat((col * .92)[None], len(pos), 0), al[:, None]], 1))
                T.append(self.streak_tri + base)
                base += len(pos)
            sag = min(.55, b["v"] * 6)        # heavy drip shape while moving
            ooze = min(.75, drop * 4)           # lobes melt back into a smooth drip as it runs
            ring = self.ring * (b["shape"] * (1 - ooze) + ooze)[:, None]
            ring = ring * np.array([1 - .25 * sag, 1.0])
            ring[:, 1] *= np.where(ring[:, 1] < 0, 1 + sag, 1 - .3 * sag)
            o = np.array([x, y])
            feather = r + .0022
            pos = np.concatenate([[o + (-.22 * r, .30 * r)], o + ring * r * .55 + (-.06 * r, .08 * r), o + ring * r, o + ring * feather])
            cc = np.empty((1 + 3 * n, 4))
            cc[0, :3] = np.minimum(col * 1.42 + .03, 1)          # wet shine
            cc[1:1 + n, :3] = col * 1.14
            cc[1 + n:, :3] = col * .66                           # dark thick rim
            cc[:, 3] = .97 * fade
            cc[1 + 2 * n:, 3] = 0
            P.append(pos)
            C.append(cc)
            T.append(self.blob_tri + base)
            base += len(pos)
        a = self.blade()                        # wiper arms on top, parked along the bottom edge when idle
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        for pv in self.pivots():
            pv = np.array(pv)
            for r0, r1, w0, w1, off, g in ((0, .60, .011, .006, .010, .06), (.12, self.REACH, .0075, .0065, 0, .015), (.12, self.REACH, .0018, .0018, .006, .20)):
                e = np.array([pv + u * r0 + v * (off - w0), pv + u * r0 + v * (off + w0), pv + u * r1 + v * (off * .3 + w1), pv + u * r1 + v * (off * .3 - w1)])
                P.append(e)
                C.append(np.tile([g, g, g, 1.0], (4, 1)))
                T.append(np.array([(0, 1, 2), (0, 2, 3)]) + base)
                base += 4
        pos = (np.concatenate(P) * h).astype(np.float32)
        sh = gpu.shader.from_builtin('SMOOTH_COLOR')
        batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "color": np.concatenate(C).astype(np.float32)},
                                 indices=np.concatenate(T).astype(np.int32))
        gpu.state.blend_set('ALPHA')
        batch.draw(sh)
        gpu.state.blend_set('NONE')


def draw_hud(op):
    import blf
    ctx = bpy.context
    if ctx.area != op.area:
        return
    if op.rig.mode == 0:
        if ctx.region_data:
            op.splats.proj = [tuple(r) for r in ctx.region_data.window_matrix]
        op.splats.draw(ctx.region.width, ctx.region.height)          # under the text, so the speed stays readable
    if op.easy:
        draw_kids_hud(op, ctx)
        return
    s = op.sim
    u = ctx.preferences.system.ui_scale
    x, y = 30 * u, 40 * u

    def txt(px, py, size, col, t):
        blf.size(0, size * u)
        blf.enable(0, blf.SHADOW)
        blf.shadow(0, 5, 0, 0, 0, .9)
        blf.color(0, *col)
        blf.position(0, px, py, 0)
        blf.draw(0, t)
    txt(x, y + 28 * u, 46, (1, .75, .15, 1), f"{abs(s.speed()) * 2.23694:.0f} mph")
    txt(x, y, 14, (1, 1, 1, .95), "W/S gas-reverse   A/D steer   Space brake   R reset   C camera   E wipers   H horn   M mute   Esc quit")
    sc_ = op.critters.score
    if op.critters.all:
        hot = op.critters.flash > 0
        txt(x, y + 82 * u, 26 if hot else 18, (1, .45, .25, 1) if hot else (1, 1, 1, .95),
            ("SMOOSHED!   " if hot else "Smooshed:   ") + f"Deer {sc_['deer']}   Cats {sc_['cat']}   Elephants {sc_['elephant']}   Rhinos {sc_['rhino']}   Dinos {sum(sc_[k] for k in DINOS)}   Bigfoot {sc_['bigfoot']}")
    if any(h and h[1] > .4 for h in s.hit):
        txt(x + 190 * u, y + 32 * u, 22, (.80, .52, .28, 1), "MUD!")


def draw_kids_hud(op, ctx):
    """A big pulsing space bar while the truck is waiting, and nothing else to distract."""
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader
    w, h = ctx.region.width, ctx.region.height
    u = ctx.preferences.system.ui_scale
    got = sum(op.critters.score.values())
    if got:                                     # simple smoosh counter, big for a moment after each one
        hot = op.critters.flash > 0
        blf.size(0, (54 if hot else 34) * u)
        blf.enable(0, blf.SHADOW)
        blf.shadow(0, 5, 0, 0, 0, .9)
        blf.color(0, *((1, .45, .25, 1) if hot else (1, 1, 1, .95)))
        label = f"SMOOSH! {got}" if hot else f"Smooshed: {got}"
        blf.position(0, (w - blf.dimensions(0, label)[0]) / 2, h - 120 * u, 0)
        blf.draw(0, label)
        blf.disable(0, blf.SHADOW)
    if not op.going() and abs(op.sim.speed()) < 2.5:
        k = 1 + .06 * math.sin(time.perf_counter() * 5)
        cx, cy, bw, bh = w / 2, h * .20, w * .24 * k, h * .060 * k
        sh = gpu.shader.from_builtin('UNIFORM_COLOR')

        def pill(cx, cy, bw, bh, col):
            r = bh * .55
            pts = [(cx, cy)]
            for qx, qy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
                for a in range(0, 91, 15):
                    t = math.radians(a0 + a)
                    pts.append((cx + qx * (bw - r) + math.cos(t) * r, cy + qy * (bh - r) + math.sin(t) * r))
            m = len(pts) - 1
            sh.uniform_float("color", col)
            batch_for_shader(sh, 'TRIS', {"pos": pts}, indices=[(0, 1 + j, 1 + (j + 1) % m) for j in range(m)]).draw(sh)
        gpu.state.blend_set('ALPHA')
        sh.bind()
        pill(cx, cy - bh * .22, bw * 1.02, bh * 1.10, (.03, .22, .05, .9))
        pill(cx, cy, bw, bh, (.16, .74, .20, .97))
        gpu.state.blend_set('NONE')
        size = bh * 1.25
        blf.size(0, size)
        blf.disable(0, blf.SHADOW)
        blf.color(0, 1, 1, 1, 1)
        tw, th = blf.dimensions(0, "GO!")
        blf.position(0, cx - tw / 2, cy - th / 2, 0)
        blf.draw(0, "GO!")
    t = "Grown-ups: hold Esc to stop"
    blf.size(0, 12 * u)
    blf.enable(0, blf.SHADOW)
    blf.shadow(0, 5, 0, 0, 0, .9)
    blf.color(0, 1, 1, 1, .75)
    blf.position(0, 24 * u, 18 * u, 0)
    blf.draw(0, t)


KEYS = {'W': 'up', 'UP_ARROW': 'up', 'S': 'down', 'DOWN_ARROW': 'down', 'A': 'left', 'LEFT_ARROW': 'left',
        'D': 'right', 'RIGHT_ARROW': 'right', 'SPACE': 'brake', 'H': 'horn', 'E': 'wipe'}


class TRUCK_OT_drive(bpy.types.Operator):
    bl_idname = "truck.drive"
    bl_label = "Drive Monster Truck"
    bl_description = "Drive with WASD or the arrow keys. Esc to stop"
    running = False
    easy: bpy.props.BoolProperty(name="Kids Mode", description="Space bar makes it go; the truck steers itself",
                                 default=False, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, ctx, props):
        return "For little kids: press the space bar to go. The truck steers itself and stays on the trail" if props.easy else cls.bl_description

    def going(self):
        return self.space or time.perf_counter() < self.go_until

    @classmethod
    def poll(cls, ctx):
        return not TRUCK_OT_drive.running and ctx.scene.name == SCENE and ctx.area and ctx.area.type == 'VIEW_3D'

    def invoke(self, ctx, event):
        if ctx.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')   # leave edit / paint modes by ourselves
        self.area = ctx.area
        sp = ctx.space_data
        self.old = (sp.shading.type, sp.overlay.show_overlays, sp.region_3d.view_perspective, sp.show_gizmo)
        sp.shading.type = 'RENDERED'
        sp.overlay.show_overlays = False
        sp.show_gizmo = False
        sp.region_3d.view_perspective = 'CAMERA'
        sp.region_3d.view_camera_zoom = 29
        sp.region_3d.view_camera_offset = (0, 0)
        self.sim = Sim(ctx.scene)
        self.rig = Rig(ctx.scene, self.sim)
        self.rig.wash()                         # every drive starts with a clean truck
        self.auto = AutoDriver()
        self.space, self.go_until, self.esc_at, self.dry = False, 0.0, None, 0.0
        self.critters = Critters(ctx.scene, gentle=self.easy)
        self.splats = ScreenMud()
        try:
            self.snd = Sounds()
        except Exception as ex:                  # no speakers: still let them drive
            self.snd = None
            self.report({'WARNING'}, f"Driving without sound: {ex}")
        self.down = set()
        self.last = time.perf_counter()
        wm = ctx.window_manager
        self.timer = wm.event_timer_add(1 / 60, window=ctx.window)
        self.hud = bpy.types.SpaceView3D.draw_handler_add(draw_hud, (self,), 'WINDOW', 'POST_PIXEL')
        wm.modal_handler_add(self)
        TRUCK_OT_drive.running = True
        return {'RUNNING_MODAL'}

    def modal(self, ctx, ev):
        try:
            return self.tick(ctx, ev)
        except Exception as ex:
            self.finish(ctx)
            self.report({'ERROR'}, f"Driving stopped: {ex}")
            raise

    def easy_keys(self, ev):
        """Only Space does anything. Grown-ups hold Esc for a second to leave."""
        now = time.perf_counter()
        if ev.type == 'SPACE':
            if ev.value == 'PRESS':
                self.space = True
            elif ev.value == 'RELEASE':
                self.space, self.go_until = False, now + 2.5     # little taps still give a good long go
        elif ev.type == 'ESC':
            if ev.value == 'RELEASE':
                self.esc_at = None
            elif self.esc_at is None:
                self.esc_at = now
        elif ev.type == 'WINDOW_DEACTIVATE':
            self.space, self.esc_at = False, None
        return self.esc_at is not None and now - self.esc_at > 1.0

    def tick(self, ctx, ev):
        if self.easy:
            if self.easy_keys(ev):
                self.finish(ctx)
                return {'FINISHED'}
            if ev.type != 'TIMER':
                return {'PASS_THROUGH'} if ev.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'} else {'RUNNING_MODAL'}
        if ev.type == 'ESC' and ev.value == 'PRESS':
            self.finish(ctx)
            return {'FINISHED'}
        if ev.type == 'WINDOW_DEACTIVATE':
            self.down.clear()
        if ev.type in KEYS:
            (self.down.add if ev.value == 'PRESS' else self.down.discard)(ev.type)
            return {'RUNNING_MODAL'}
        if ev.type in {'R', 'C', 'M'}:
            if ev.value == 'PRESS' and not ev.is_repeat:
                if ev.type == 'M':
                    if self.snd:
                        self.snd.muted = not self.snd.muted
                    return {'RUNNING_MODAL'}
                if ev.type == 'R':
                    self.sim.reset()
                    self.splats.clear()
                else:
                    self.rig.mode = (self.rig.mode + 1) % 3
                self.rig.cam_p = None
            return {'RUNNING_MODAL'}
        if ev.type == 'TIMER':
            now = time.perf_counter()
            dt = now - self.last
            if dt < .008:
                return {'RUNNING_MODAL'}
            self.last = now
            dt = min(dt, .06)
            k = {KEYS[d] for d in self.down}
            if self.easy:
                wet = any(h and h[1] > .2 for h in self.sim.hit)
                self.dry = 0.0 if wet else self.dry + dt
                k = {'wipe'} if self.dry > 1.6 and len(self.splats.blobs) > 14 else set()     # wipers run themselves
                self.sim.advance(dt, *self.auto.drive(self.sim, dt, self.going()))
            else:
                self.sim.advance(dt, ('up' in k) - ('down' in k), ('left' in k) - ('right' in k), 'brake' in k)
            self.critters.update(dt, self.sim, self.snd)
            self.splats.update(dt, self.sim, self.rig.mode == 0, self.snd.shot if self.snd else (lambda *a: None), 'wipe' in k, self.rig.cam)
            self.rig.dirty(dt)
            self.rig.apply()
            self.rig.pet(dt, self.critters.all)
            if self.rig.woof and self.snd:
                self.snd.shot("bark", .55, random.uniform(.92, 1.12))
            self.rig.spray(dt)
            self.rig.camera(dt)
            if self.snd:
                self.snd.update(self.sim, dt, 'horn' in k)
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if ev.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}                 # swallow other keys so nothing gets edited by accident

    def finish(self, ctx):
        TRUCK_OT_drive.running = False
        if self.snd:
            self.snd.stop()
        ctx.window_manager.event_timer_remove(self.timer)
        bpy.types.SpaceView3D.draw_handler_remove(self.hud, 'WINDOW')
        self.critters.restore()
        self.rig.dog_sit()
        for c in self.rig.clods:
            c[0].location = (0, 0, -500)
        try:
            sp = self.area.spaces.active
            sp.shading.type, sp.overlay.show_overlays, _, sp.show_gizmo = self.old
            self.area.tag_redraw()
        except ReferenceError:
            pass


class TRUCK_PT_panel(bpy.types.Panel):
    bl_label = "Monster Truck"
    bl_space_type, bl_region_type, bl_category = 'VIEW_3D', 'UI', "Drive"

    def draw(self, ctx):
        c = self.layout.column()
        c.scale_y = 1.8
        c.operator("truck.drive", text="DRIVE", icon='PLAY').easy = False
        c.operator("truck.drive", text="KIDS", icon='HEART').easy = True
        self.layout.label(text="KIDS: Space = go. It steers itself.")
        for t in ("W / S: gas, brake-reverse", "A / D: steer", "Space: brake", "R: reset onto trail", "C: change camera", "E: wipers", "H: horn", "M: mute", "Esc: stop"):
            self.layout.label(text=t)


def truck_header_button(self, ctx):
    if ctx.scene.name == SCENE:
        self.layout.operator("truck.drive", text="DRIVE", icon='PLAY').easy = False
        self.layout.operator("truck.drive", text="KIDS", icon='HEART').easy = True


def register():
    H = bpy.types.VIEW3D_HT_header
    for f in list(getattr(H.draw, "_draw_funcs", [])):
        if f.__name__ == "truck_header_button":
            H.remove(f)
    for c in (TRUCK_OT_drive, TRUCK_PT_panel):
        old = getattr(bpy.types, c.__name__, None)
        if old:
            bpy.utils.unregister_class(old)
        bpy.utils.register_class(c)
    H.append(truck_header_button)


if __name__ == "__main__" or __name__ == "drive.py":
    register()
