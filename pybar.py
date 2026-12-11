#!/usr/bin/env python3
"""pybar: a hackable Wayland bar. Bending bar, bending text, marquees, dropdown trays."""
import glob, importlib.util, math, os, signal, subprocess, sys, threading, time, tomllib
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo
from gi.repository import Gtk4LayerShell as LS
import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.expanduser("~/.config/pybar")

# ---------------------------------------------------------------- helpers
def rgba(s):
    s = s.lstrip("#"); s += "ff" if len(s) == 6 else ""
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4, 6))

def run(cmd):  # fire and forget
    subprocess.Popen(cmd, shell=True, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def sh(cmd, timeout=5):  # capture output (call from a thread)
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""

def rrect(ctx, x, y, w, h, r):
    r = min(r, h / 2, w / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()

class Bend:
    """x -> vertical offset in [-amp, amp]. Drives both the bar's edge and the text warp."""
    def __init__(self, c):
        self.kind = c.get("kind", "none")
        self.amp = float(c.get("amplitude", 0)) if self.kind != "none" else 0.0
        self.freq = c.get("frequency", 1.0)
        self.speed = c.get("speed", 0.0)
    def __call__(self, x, w, t):
        if self.kind == "arc":
            u = 2 * x / w - 1
            return self.amp * (1 - 2 * u * u)
        if self.kind == "wave":
            return self.amp * math.sin(2 * math.pi * self.freq * x / w + self.speed * t)
        return 0.0

def warped_path(ctx, layout, ox, fn):
    """Turn a Pango layout into outlines and push every point through fn(x) -> dy."""
    ctx.new_path(); PangoCairo.layout_path(ctx, layout)
    path = ctx.copy_path_flat(); ctx.new_path()
    cur = (0, 0)
    for kind, p in path:
        if kind == cairo.PATH_MOVE_TO:
            ctx.move_to(p[0], p[1] + fn(ox + p[0])); cur = p
        elif kind == cairo.PATH_LINE_TO:
            n = max(1, int(math.hypot(p[0] - cur[0], p[1] - cur[1]) / 2))  # subdivide long edges
            for i in range(1, n + 1):
                px = cur[0] + (p[0] - cur[0]) * i / n; py = cur[1] + (p[1] - cur[1]) * i / n
                ctx.line_to(px, py + fn(ox + px))
            cur = p
        elif kind == cairo.PATH_CLOSE_PATH:
            ctx.close_path()

# ---------------------------------------------------------------- modules
REGISTRY = {}
def module(name):
    def deco(cls): REGISTRY[name] = cls; return cls
    return deco

class Module:
    interval = 1.0
    def __init__(self, cfg):
        self.cfg, self.text, self.layout, self.bar = cfg, "", None, None
        self.x = self.w = self.tw = 0
    def update(self): pass
    def press(self, x, button): return False   # x is relative to the text's left edge; True = handled
    def wheel(self, dy): return False         # scroll hook; True = handled
    def set(self, text):  # safe to call from GLib.idle_add
        if text != self.text:
            self.text, self.layout = text, None
            if self.bar: self.bar.da.queue_draw()
        return False
    def get_layout(self, da, font):
        if self.layout is None:
            self.layout = da.create_pango_layout(self.cfg.get("format", "{}").format(self.text))
            self.layout.set_font_description(font)
        return self.layout

@module("clock")
class Clock(Module):
    def update(self): self.set(time.strftime(self.cfg.get("fmt", "%a %d %b  %H:%M")))

@module("cpu")
class Cpu(Module):
    interval = 2
    def update(self):
        v = list(map(int, open("/proc/stat").readline().split()[1:])); idle, tot = v[3] + v[4], sum(v)
        p = getattr(self, "p", None)
        if p and tot > p[1]: self.set(f"{100 * (1 - (idle - p[0]) / (tot - p[1])):.0f}%")
        self.p = (idle, tot)

@module("ram")
class Ram(Module):
    interval = 3
    def update(self):
        m = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
        self.set(f"{100 * (1 - m['MemAvailable'] / m['MemTotal']):.0f}%")

@module("battery")
class Battery(Module):
    interval = 30
    def update(self):
        for f in glob.glob("/sys/class/power_supply/BAT*/capacity"):
            return self.set(open(f).read().strip() + "%")

@module("exec")
class Exec(Module):
    interval = 2
    def update(self):
        threading.Thread(target=lambda: GLib.idle_add(self.set, sh(self.cfg["cmd"])), daemon=True).start()

@module("combo")
class Combo(Module):
    """Combine child modules into one formatted, scrollable line."""
    interval = 1

    def __init__(self, cfg):
        super().__init__(cfg)
        self.children = []
        module_cfgs = cfg.get("_modules", {})
        for name in cfg.get("modules", []):
            child_cfg = module_cfgs.get(name, {"type": name})
            child_cls = REGISTRY.get(child_cfg.get("type", name))
            if child_cls is None:
                print(f"pybar: unknown combo child module '{name}'")
                continue
            child = child_cls(child_cfg)
            child._next_update = 0.0
            self.children.append(child)

    def update(self):
        now = time.monotonic()
        parts = []
        for child in self.children:
            if now >= child._next_update:
                child.update()
                child._next_update = now + float(child.cfg.get("interval", child.interval))
            if child.text:
                parts.append(child.cfg.get("format", "{}").format(child.text))
        self.set(self.cfg.get("separator", " ").join(parts))

def load_plugins():
    for d in (os.path.join(HERE, "modules"), os.path.join(CONF, "modules")):
        for f in sorted(glob.glob(d + "/*.py")):
            spec = importlib.util.spec_from_file_location(os.path.basename(f)[:-3], f)
            m = importlib.util.module_from_spec(spec)
            m.module, m.Module, m.sh, m.run, m.GLib = module, Module, sh, run, GLib
            spec.loader.exec_module(m)

# ---------------------------------------------------------------- dropdown tray
class Tray(Gtk.Window):
    def __init__(self, app, cfg, top):
        super().__init__(application=app)
        self.add_css_class("tray"); self.cfg, self.dyn, self.busy, self.timer = cfg, [], False, 0
        self.width = cfg.get("width", 320)
        LS.init_for_window(self); LS.set_layer(self, LS.Layer.OVERLAY); LS.set_namespace(self, "pybar-tray")
        LS.set_anchor(self, LS.Edge.TOP, True); LS.set_anchor(self, LS.Edge.LEFT, True)
        LS.set_margin(self, LS.Edge.TOP, top + cfg.get("gap", 0))
        LS.set_keyboard_mode(self, LS.KeyboardMode.ON_DEMAND)
        self.rev = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
                                transition_duration=cfg.get("duration", 220))
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        body.add_css_class("tray-body"); body.set_size_request(self.width, -1)
        for wc in cfg.get("widgets", []): body.append(self.make(wc))
        self.rev.set_child(body); self.set_child(self.rev)
        self.rev.connect("notify::child-revealed",
                         lambda r, _: self.hide() if not (r.get_child_revealed() or r.get_reveal_child()) else None)
        mc = Gtk.EventControllerMotion()
        mc.connect("enter", lambda *a: self.timer and (GLib.source_remove(self.timer), setattr(self, "timer", 0)))
        mc.connect("leave", self.on_leave); self.add_controller(mc)
        kc = Gtk.EventControllerKey()
        kc.connect("key-pressed", lambda c, k, *a: self.close_tray() if k == Gdk.KEY_Escape else None)
        self.add_controller(kc)

    def make(self, wc):
        t = wc.get("type", "label")
        if t == "label":
            l = Gtk.Label(label=wc.get("text", ""), xalign=0); l.add_css_class("tray-label")
            if wc.get("mono"): l.add_css_class("mono")
            self.dyn.append(("label", l, wc)); return l
        if t == "button":
            b = Gtk.Button(label=wc.get("label", "")); b.connect("clicked", lambda *_: run(wc["cmd"])); return b
        if t == "buttons":
            row = Gtk.Box(spacing=8, homogeneous=True)
            for it in wc.get("items", []):
                b = Gtk.Button(label=it["label"]); b.connect("clicked", lambda _b, c=it["cmd"]: run(c)); row.append(b)
            return row
        if t == "slider":
            row = Gtk.Box(spacing=10); row.append(Gtk.Label(label=wc.get("label", "")))
            s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, wc.get("min", 0), wc.get("max", 100), 1)
            s.set_hexpand(True)
            s.connect("value-changed", lambda s: None if self.busy else run(wc["cmd"].replace("{}", str(int(s.get_value())))))
            row.append(s); self.dyn.append(("slider", s, wc)); return row
        return Gtk.Label(label=f"unknown widget: {t}")

    def refresh(self):
        for kind, w, wc in self.dyn:
            cmd = wc.get("exec") if kind == "label" else wc.get("get")
            if cmd:
                threading.Thread(target=lambda w=w, k=kind, c=cmd: GLib.idle_add(self.apply, k, w, sh(c)), daemon=True).start()

    def apply(self, kind, w, out):
        if kind == "label": w.set_text(out)
        else:
            self.busy = True
            try: w.set_value(float(out))
            except ValueError: pass
            self.busy = False
        return False

    def open_at(self, cx, bar_w):
        LS.set_margin(self, LS.Edge.LEFT, int(max(8, min(cx - self.width / 2, bar_w - self.width - 8))))
        self.refresh(); self.present(); self.rev.set_reveal_child(True)

    def close_tray(self): self.rev.set_reveal_child(False)

    def on_leave(self, *_):
        if self.cfg.get("autoclose", True):
            self.timer = GLib.timeout_add(600, lambda: (self.close_tray(), setattr(self, "timer", 0), False)[2])

# ---------------------------------------------------------------- the bar
class Bar(Gtk.Window):
    def __init__(self, app, cfg):
        super().__init__(application=app)
        self.add_css_class("pybar"); self.app = app
        st = self.st = cfg.get("style", {})
        self.h = st.get("height", 36)
        self.font = Pango.FontDescription.from_string(st.get("font", "Sans 10"))
        bc = cfg.get("bar_bend", {}); tc = dict(cfg.get("text_bend", {}))
        if tc.pop("follow_bar", False): tc = {**bc, **tc}   # same wave/arc as the bar, own amplitude
        self.bend, self.tbend = Bend(bc), Bend(tc)
        self.amp = int(self.bend.amp); self.W = 1; self.hover = None; self.t0 = time.monotonic()
        c = lambda k, d: rgba(st.get(k, d))
        self.bg, self.bg2 = c("bg", "#11111bf2"), (rgba(st["bg2"]) if "bg2" in st else None)
        self.fg, self.border = c("fg", "#cdd6f4"), c("border", "#89b4fa")
        self.pill_bg, self.hover_bg = c("pill_bg", "#313244"), c("hover_bg", "#45475a")

        LS.init_for_window(self); LS.set_layer(self, LS.Layer.TOP); LS.set_namespace(self, "pybar")
        for e in (LS.Edge.TOP, LS.Edge.LEFT, LS.Edge.RIGHT): LS.set_anchor(self, e, True)
        LS.set_exclusive_zone(self, self.h)

        self.sides, self.mods = {}, []
        for side in ("left", "center", "right"):
            self.sides[side] = []
            for name in cfg.get("layout", {}).get(side, []):
                mc = cfg.get("modules", {}).get(name, {}); cls = REGISTRY.get(mc.get("type", name))
                if not cls: print(f"pybar: unknown module '{name}'"); continue
                if mc.get("type") == "combo":
                    mc = dict(mc, _modules=cfg.get("modules", {}))
                m = cls(mc); m.bar = self; self.sides[side].append(m); self.mods.append(m)
                m.update(); GLib.timeout_add(int(mc.get("interval", m.interval) * 1000), lambda m=m: (m.update(), True)[1])

        self.da = Gtk.DrawingArea(hexpand=True); self.da.set_content_height(self.h + 2 * self.amp)
        self.da.set_draw_func(self.draw); self.da.connect("resize", self.on_resize); self.set_child(self.da)
        if self.bend.speed or self.tbend.speed or any(
            m.cfg.get("max_width") or m.cfg.get("always_scroll") or m.cfg.get("fill")
            for m in self.mods
        ):
            self.da.add_tick_callback(lambda w, clk: (w.queue_draw(), True)[1])
        g = Gtk.GestureClick(); g.set_button(0); g.connect("pressed", self.on_click); self.da.add_controller(g)
        mo = Gtk.EventControllerMotion(); mo.connect("motion", self.on_motion)
        mo.connect("leave", lambda *a: self.set_hover(None)); self.da.add_controller(mo)
        sc = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        sc.connect("scroll", self.on_scroll); self.da.add_controller(sc)

    # --- input
    def hit(self, x, y):
        if y > self.h: return None
        return next((m for m in self.mods if m.w and m.x <= x <= m.x + m.w), None)
    def set_hover(self, m):
        if m is not self.hover: self.hover = m; self.da.queue_draw()
    def on_motion(self, _c, x, y): self.set_hover(self.hit(x, y))
    def on_click(self, g, n, x, y):
        m = self.hit(x, y)
        if not m: return
        b = g.get_current_button()
        if m.press(x - m.x - m.cfg.get("padding", self.st.get("padding", 10)), b): return
        if b == 1 and m.cfg.get("tray"): self.app.toggle_tray(m.cfg["tray"], m)
        cmd = m.cfg.get({1: "on_click", 2: "on_middle", 3: "on_right"}.get(b, ""))
        if cmd: run(cmd)
    def on_scroll(self, _c, dx, dy):
        m = self.hover
        if m and m.wheel(dy): return True
        cmd = m and m.cfg.get("on_scroll_down" if dy > 0 else "on_scroll_up")
        if cmd: run(cmd)
        return bool(cmd)
    def on_resize(self, da, w, h):  # clicks below the bar's solid part fall through to windows underneath
        try: self.get_surface().set_input_region(cairo.Region(cairo.RectangleInt(0, 0, w, self.h)))
        except Exception: pass

    # --- drawing
    def draw(self, da, ctx, w, h):
        t = time.monotonic() - self.t0; self.W = w; ctx.set_tolerance(0.05)
        self.paint_bar(ctx, w, t)
        st = self.st; ip, gap, mg = st.get("padding", 10), st.get("gap", 6), st.get("margin", 12)

        # Measure every module before positioning the three layout groups.
        groups = {}
        for side, mods in self.sides.items():
            vis = []
            for m in mods:
                m.w = 0
                if not m.text:
                    continue
                m.tw = m.get_layout(da, self.font).get_pixel_size()[0]
                pad = m.cfg.get("padding", ip)
                always = m.cfg.get("always_scroll", False)
                mw = m.cfg.get("max_width", 200 if always else 0)
                m.scroll = bool(mw) and (m.tw > mw or always)
                m.w = (mw if m.scroll else m.tw) + 2 * pad
                vis.append(m)
            total = sum(m.w for m in vis) + gap * max(0, len(vis) - 1)
            groups[side] = (vis, total)

        left, left_total = groups["left"]
        center, center_total = groups["center"]
        right, right_total = groups["right"]

        # A center-side fill module occupies the space between the left and right groups.
        fill_mod = next((m for m in center if m.cfg.get("fill")), None)
        if fill_mod:
            left_edge = mg + left_total + (gap if left else 0)
            right_edge = w - mg - right_total - (gap if right else 0)
            other_center = sum(m.w for m in center if m is not fill_mod)
            other_gaps = gap * max(0, len(center) - 1)
            available = max(0, right_edge - left_edge - other_center - other_gaps)
            fill_mod.w = available
            pad = fill_mod.cfg.get("padding", ip)
            always = fill_mod.cfg.get("always_scroll", False)
            viewport = max(0, available - 2 * pad)
            fill_mod.scroll = always or fill_mod.tw > viewport
            if fill_mod.scroll and not always:
                fill_mod.cfg.setdefault("max_width", viewport)

        for side, (vis, total) in groups.items():
            if side == "left":
                x = mg
            elif side == "right":
                x = w - mg - total
            elif fill_mod:
                x = mg + left_total + (gap if left else 0)
            else:
                x = (w - total) / 2
            for m in vis:
                m.x = x
                self.paint_module(ctx, m, t, h, ip)
                x += m.w + gap

    def paint_bar(self, ctx, w, t):
        base = self.h + self.amp; n = max(8, int(w // 6))
        pts = [(w * i / n, base + self.bend(w * i / n, w, t)) for i in range(n + 1)]
        ctx.move_to(0, 0); ctx.line_to(w, 0)
        for x, y in reversed(pts): ctx.line_to(x, y)
        ctx.close_path()
        if self.bg2:
            g = cairo.LinearGradient(0, 0, 0, base); g.add_color_stop_rgba(0, *self.bg); g.add_color_stop_rgba(1, *self.bg2)
            ctx.set_source(g)
        else: ctx.set_source_rgba(*self.bg)
        ctx.fill()
        bw = self.st.get("border_width", 0)
        if bw:
            ctx.set_source_rgba(*self.border); ctx.set_line_width(bw); ctx.move_to(*pts[0])
            for p in pts[1:]: ctx.line_to(*p)
            ctx.stroke()

    def paint_module(self, ctx, m, t, H, ip):
        st = self.st; lay = m.layout; ph = self.h - 2 * st.get("pill_inset", 6)
        if m.cfg.get("pill", st.get("pills", True)) or m is self.hover:
            ctx.set_source_rgba(*(self.hover_bg if m is self.hover else (rgba(m.cfg["bg"]) if "bg" in m.cfg else self.pill_bg)))
            rrect(ctx, m.x, (self.h - ph) / 2, m.w, ph, st.get("radius", 12)); ctx.fill()
        color = rgba(m.cfg["color"]) if "color" in m.cfg else self.fg
        x0, y0 = m.x + m.cfg.get("padding", ip), (self.h - lay.get_pixel_size()[1]) / 2
        ctx.save()
        if m.scroll:
            ctx.rectangle(x0, 0, m.w - 2 * m.cfg.get("padding", ip), H); ctx.clip()
            cyc = max(1, m.tw + m.cfg.get("scroll_gap", 40))
            off = (t * m.cfg.get("scroll_speed", 40)) % cyc
            if m.cfg.get("direction", "left") == "right":
                self.text(ctx, lay, x0 + off, y0, color, t)
                self.text(ctx, lay, x0 + off - cyc, y0, color, t)
            else:
                self.text(ctx, lay, x0 - off, y0, color, t)
                self.text(ctx, lay, x0 - off + cyc, y0, color, t)
        else:
            self.text(ctx, lay, x0, y0, color, t)
        ctx.restore()

    def text(self, ctx, lay, x, y, color, t):
        ctx.set_source_rgba(*color)
        if self.tbend.amp == 0:
            ctx.move_to(x, y); PangoCairo.show_layout(ctx, lay); return
        ctx.save(); ctx.translate(x, y)
        warped_path(ctx, lay, x, lambda px: self.tbend(px, self.W, t))
        ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD); ctx.fill(); ctx.restore()

# ---------------------------------------------------------------- app
class App(Gtk.Application):
    def __init__(self, cfg):
        super().__init__(application_id="dev.pybar"); self.cfg = cfg
    def do_activate(self):
        for p in (os.path.join(CONF, "style.css"), os.path.join(HERE, "style.css")):
            if os.path.exists(p):
                prov = Gtk.CssProvider(); prov.load_from_path(p)
                Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                break
        self.bar = Bar(self, self.cfg); self.bar.present()
        top = self.bar.h + self.bar.amp
        self.trays = {n: Tray(self, c, top) for n, c in self.cfg.get("trays", {}).items()}
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1,
                             lambda: os.execv(sys.executable, [sys.executable] + sys.argv))  # `pkill -USR1 -f pybar.py` reloads
    def toggle_tray(self, name, mod):
        tray = self.trays.get(name)
        if not tray: return
        for t in self.trays.values():
            if t is not tray: t.close_tray()
        if tray.rev.get_reveal_child(): tray.close_tray()
        else: tray.open_at(mod.x + mod.w / 2, self.bar.da.get_width())

def main():
    paths = [sys.argv[1]] if len(sys.argv) > 1 else [os.path.join(CONF, "config.toml"), os.path.join(HERE, "config.toml")]
    path = next(p for p in paths if os.path.exists(p))
    with open(path, "rb") as f: cfg = tomllib.load(f)
    load_plugins()
    App(cfg).run([sys.argv[0]])

if __name__ == "__main__":
    main()
