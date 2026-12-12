# Workspaces via the ext-workspace-v1 Wayland protocol (what Swindle implements).
# Needs: pip install pywayland. Click a workspace to switch, scroll to cycle.
try:
    from pywayland.client import Display
    from pywayland.protocol.ext_workspace_v1 import ExtWorkspaceManagerV1
except ImportError:
    Display = None

@module("workspaces")
class Workspaces(Module):
    interval = 3600
    def __init__(self, cfg):
        super().__init__(cfg)
        self.recs, self.vis, self.spans, self.mgr = [], [], [], None
        if Display is None:
            print("mfutils: workspaces module needs `pip install pywayland`"); return
        self.d = Display(); self.d.connect()
        self.reg = self.d.get_registry(); self.reg.dispatcher["global"] = self.on_global
        self.d.roundtrip(); self.d.roundtrip()
        if not self.mgr:
            print("mfutils: compositor doesn't offer ext_workspace_manager_v1"); return
        GLib.io_add_watch(self.d.get_fd(), GLib.IOCondition.IN | GLib.IOCondition.HUP, self.on_fd)

    def on_global(self, reg, id_, iface, ver):
        if iface == "ext_workspace_manager_v1" and not self.mgr:
            self.mgr = reg.bind(id_, ExtWorkspaceManagerV1, 1)
            self.mgr.dispatcher["workspace"] = self.on_ws
            self.mgr.dispatcher["done"] = lambda _m: self.refresh()

    def on_ws(self, _mgr, h):
        rec = {"h": h, "name": "", "state": 0, "n": len(self.recs)}
        self.recs.append(rec)
        h.dispatcher["name"] = lambda _h, v: rec.update(name=v)
        h.dispatcher["state"] = lambda _h, v: rec.update(state=int(v))   # 1 active, 2 urgent, 4 hidden
        h.dispatcher["removed"] = lambda _h: (self.recs.remove(rec), _h.destroy())

    def refresh(self):
        c = self.cfg
        vis = [r for r in self.recs if not r["state"] & 4]
        vis.sort(key=lambda r: (int(r["name"]) if r["name"].isdigit() else 10**6, r["n"]))
        labels = []
        for r in vis:
            if c.get("names"):
                labels.append(f"[{r['name']}]" if r["state"] & 1 else r["name"] or "?")
            else:
                labels.append(c.get("urgent", "◉") if r["state"] & 2 else
                              c.get("active", "●") if r["state"] & 1 else c.get("idle", "○"))
        pos = len(c.get("format", "{}").split("{}")[0].encode()); self.spans = []
        for lab in labels:   # byte spans, because Pango indexes are UTF-8 byte offsets
            self.spans.append((pos, pos + len(lab.encode()))); pos += len(lab.encode()) + 1
        self.vis = vis
        self.set(" ".join(labels))

    def go(self, rec):
        rec["h"].activate(); self.mgr.commit(); self.d.flush()

    def press(self, x, button):
        if button != 1 or not self.layout or not self.mgr: return False
        ok, idx, _ = self.layout.xy_to_index(int(x * 1024), self.layout.get_pixel_size()[1] * 512)
        if not ok: return False
        for (a, b), r in zip(self.spans, self.vis):
            if a <= idx <= b: self.go(r); return True
        return False

    def wheel(self, dy):
        if not self.vis or not self.mgr: return False
        i = next((k for k, r in enumerate(self.vis) if r["state"] & 1), 0)
        self.go(self.vis[(i + (1 if dy > 0 else -1)) % len(self.vis)])
        return True

    def on_fd(self, fd, cond):
        if cond & GLib.IOCondition.HUP: return False
        try: self.d.dispatch(block=True)
        except Exception as e: print("mfutils workspaces:", e); return False
        return True
