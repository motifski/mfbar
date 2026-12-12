# Example plugin. `module`, `Module`, `sh`, `run`, `GLib` are injected by mfutils.
@module("uptime")
class Uptime(Module):
    interval = 30
    def update(self):
        s = float(open("/proc/uptime").read().split()[0])
        self.set(f"up {int(s // 3600)}h{int(s % 3600 // 60):02d}m")
