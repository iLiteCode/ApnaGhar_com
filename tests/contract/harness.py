"""Reusable lock-step contract harness (used from Phase 6 on; contract_auth_user.py has its own older copy of the same idea).

The SAME request is sent, one after the other, to the monolith ("mono") and to the service under test ("svc"). Status code and JSON body must be
identical after masking per-target temporary ids, files and volatile keys. Safety: mutating requests must only target temporary data the test
created; real data may only be READ (cases flagged real=True never print response values).

Run inside the backend container (it needs the Docker network and the ORM)."""
import json
import os
import re
import sys

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "docker_settings")
import django  # noqa: E402

django.setup()
import requests  # noqa: E402
from django.apps import apps  # noqa: E402

def _make_png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), (200, 30, 30)).save(buf, "PNG")
    return buf.getvalue()


PNG = _make_png()                       # a real, valid image (the monolith validates uploads with Pillow)


def model_counts():
    out = {}
    for m in apps.get_models():
        try:
            out[m._meta.label] = m.objects.count()
        except Exception:   # noqa: BLE001
            out[m._meta.label] = "n/a"
    return out


def shape(v):
    if isinstance(v, dict):
        return {k: shape(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return [shape(v[0])] if v else []
    return type(v).__name__


def diff_paths(a, b, path="", out=None, limit=4):
    """First few JSON paths where two documents differ (used only for non-real, non-personal cases)."""
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if type(a) != type(b):
        out.append(f"{path or '$'}: type {type(a).__name__} != {type(b).__name__}")
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: only in {'mono' if k in a else 'svc'}")
            else:
                diff_paths(a[k], b[k], f"{path}.{k}", out, limit)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(f"{path}: list length {len(a)} != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            diff_paths(x, y, f"{path}[{i}]", out, limit)
    elif a != b:
        out.append(f"{path}: {str(a)[:50]!r} != {str(b)[:50]!r}")
    return out[:limit]


def canon(obj):
    """Order-insensitive form: every list is sorted by its JSON text (for endpoints whose list order is not deterministic)."""
    if isinstance(obj, dict):
        return {k: canon(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return sorted((canon(v) for v in obj), key=lambda v: json.dumps(v, sort_keys=True, default=str))
    return obj


def snapshot_ids(models):
    """{model: set of primary keys} taken BEFORE a test so rows created during it can be recognised afterwards."""
    return {m: {str(r.pk) for r in m.objects.all()} for m in models}


def cleanup_new_rows(models, before, temp_ids):
    """Delete rows that did not exist before AND demonstrably reference one of this test's temporary ids; never delete anything else.
    Returns (deleted_by_model, skipped_by_model) - a skipped row is reported so a human can look at it."""
    temp = {str(t) for t in temp_ids if t}
    deleted, skipped = {}, {}
    for m in models:
        for r in m.objects.all():
            if str(r.pk) in before.get(m, set()):
                continue
            values = " ".join(str(v) for v in r.__dict__.values() if not str(v).startswith("<"))
            key = m.__name__
            if any(t in values for t in temp):
                r.delete(); deleted[key] = deleted.get(key, 0) + 1
            else:
                skipped[key] = skipped.get(key, 0) + 1
    return deleted, skipped


class Harness:
    def __init__(self, mono, svc, volatile=(), regexes=(), host="localhost:8000"):
        self.target = {"mono": {"base": mono, "vars": {}}, "svc": {"base": svc, "vars": {}}}
        self.volatile = {"created_at", "updated_at", "last_login", "date_joined", "login_time", "deleted_at", "token", "key", *volatile}
        self.regexes = [(re.compile(p), r) for p, r in regexes]
        self.swap = {}
        self.host = host
        self.results, self.shapes = [], {}

    # ---- per-target variables (ids, tokens) and their placeholders
    def setvar(self, label, name, value, placeholder=None):
        self.target[label]["vars"][name] = value
        if placeholder and value:
            self.swap[str(value)] = placeholder

    def var(self, label, name):
        return self.target[label]["vars"].get(name)

    # ---- masking
    def mask(self, obj):
        if isinstance(obj, dict):
            return {k: self.mask(v) for k, v in obj.items() if k not in self.volatile}
        if isinstance(obj, list):
            return [self.mask(v) for v in obj]
        if isinstance(obj, str):
            for a, b in self.swap.items():
                obj = obj.replace(a, b)
            for rx, rep in self.regexes:
                obj = rx.sub(rep, obj)
            return obj
        return obj

    # ---- request
    def call(self, label, method, path, body=None, files=None, token_var=None):
        t = self.target[label]
        headers = {"Host": self.host}
        if token_var and t["vars"].get(token_var):
            headers["Authorization"] = f"Token {t['vars'][token_var]}"
        kw = {"headers": headers, "timeout": 120}
        if files is not None:
            kw["data"], kw["files"] = body or {}, files
        elif body is not None:
            kw["json"] = body
        r = requests.request(method, t["base"] + path, **kw)
        try:
            data = r.json()
        except ValueError:
            data = {"__non_json__": r.text[:60]}
        return r.status_code, data

    def case(self, name, method, path, build=None, files=None, token_var=None, real=False, after=None, unordered=False):
        """build(label) -> body dict (JSON, or form fields when `files` is given). files(label) -> multipart files dict."""
        out = {}
        for label in ("mono", "svc"):
            body = build(label) if build else None
            f = files(label) if files else None
            out[label] = self.call(label, method, path(label) if callable(path) else path, body, f, token_var)   # `path` may be a function of the target (ids differ per target)
            if after:
                after(label, *out[label])
        (sa, da), (sb, db) = out["mono"], out["svc"]
        if os.environ.get("SHOW") and os.environ["SHOW"] in name:      # debugging aid: print the monolith response of a non-real case
            print("   [SHOW]", json.dumps(da)[:600])
        ma, mb = self.mask(da), self.mask(db)
        if unordered:
            ma, mb = canon(ma), canon(mb)
        ok = sa == sb and ma == mb
        self.results.append(ok)
        note = ""
        if not ok:
            note = "   status differs" if sa != sb else ("   body differs (values hidden)" if real else "   " + "; ".join(diff_paths(ma, mb)))
        if callable(path):
            path = path("mono").replace(str(self.var("mono", "nid") or "-"), "<ID>")
        print(f"{'PASS' if ok else 'FAIL'}  {method:6} {path[:38]:38} {name[:50]:50} [{sa} vs {sb}]{note}")
        self.shapes[f"{method} {path} :: {name}"] = {"status": sa, "shape": shape(da)}
        return out

    def finish(self, extra_ok=(), shapes_path=None):
        self.results.extend(bool(x) for x in extra_ok)
        if shapes_path:
            json.dump(self.shapes, open(shapes_path, "w"), indent=1, sort_keys=True)
            print("response shapes (no values) written to", shapes_path)
        print("\n%d/%d checks passed" % (sum(self.results), len(self.results)))
        return all(self.results)
