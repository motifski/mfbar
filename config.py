"""Config loading: config.toml (hand-edited) with settings.toml (written by the settings menu) layered on top."""
import copy, json, os, re, tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "mfutils")
SETTINGS = os.path.join(CONF, "settings.toml")

def find(name, explicit=None):
    for p in ([explicit] if explicit else [os.path.join(CONF, name), os.path.join(HERE, name)]):
        if p and os.path.exists(p): return p

def read(path):
    if not path or not os.path.exists(path): return {}
    with open(path, "rb") as f: return tomllib.load(f)

def merge(base, over):
    """Deep-merge `over` onto `base`. Tables merge key by key; everything else (lists too) is replaced."""
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out

def load(explicit=None):
    return merge(read(find("config.toml", explicit)), read(SETTINGS))

# --- a tiny TOML writer (the stdlib only reads TOML)
_BARE = re.compile(r"^[A-Za-z0-9_-]+$")
def _key(k): return k if _BARE.match(k) else json.dumps(k)
def _val(v):
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, str): return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list): return "[" + ", ".join(_val(i) for i in v) + "]"
    raise TypeError(f"can't write {type(v).__name__} to TOML")

def dump(d, prefix=""):
    out = [f"{_key(k)} = {_val(v)}" for k, v in d.items() if not isinstance(v, dict)]
    for k, v in d.items():
        if isinstance(v, dict):
            name = f"{prefix}.{_key(k)}" if prefix else _key(k)
            out += ["", f"[{name}]", dump(v, name)]
    return "\n".join(out)

class Store:
    """What the settings menu edits: a small overlay that is saved to settings.toml."""
    def __init__(self, explicit=None):
        self.base, self.over = read(find("config.toml", explicit)), read(SETTINGS)
    @property
    def merged(self): return merge(self.base, self.over)
    def get(self, path, default=None):
        d = self.merged
        for k in path.split("."):
            if not isinstance(d, dict) or k not in d: return default
            d = d[k]
        return d
    def set(self, path, value):
        d = self.over; *ks, last = path.split(".")
        for k in ks: d = d.setdefault(k, {})
        d[last] = value
    def reset(self): self.over = {}
    def save(self):
        os.makedirs(CONF, exist_ok=True)
        tmp = SETTINGS + ".tmp"
        with open(tmp, "w") as f:
            f.write("# Written by the mfutils settings menu. Overrides config.toml; delete this file to undo.\n")
            f.write(dump(self.over).lstrip("\n") + "\n")
        os.replace(tmp, SETTINGS)
