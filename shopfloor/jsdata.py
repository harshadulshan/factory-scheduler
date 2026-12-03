"""
Job shop test problems (Fisher & Thompson, Lawrence, Adams-Balas-Zawack, Applegate-Cook, Storer-Wu-Vaccari,
Yamada-Nakano, Taillard), downloaded on first use from a pinned commit of JSPLIB and checked by SHA-256; kept in
data_cache/jobshop/ (not part of this repository). Best known bounds in benchmarks/jobshop_instances.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request

ROOT = os.environ.get("FS_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data_cache", "jobshop")
URL = "https://raw.githubusercontent.com/tamy0612/JSPLIB/eea2b60dd7e2f5c907ff7302662c61812eb7efdf/instances/{name}"
INDEX = os.path.join(ROOT, "benchmarks", "jobshop_instances.json")


def instances():
    return json.load(open(INDEX))["instances"]


def text(name):
    meta = {d["name"]: d for d in instances()}[name]
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        urllib.request.urlretrieve(URL.format(name=name), path + ".part")
        os.replace(path + ".part", path)
    raw = open(path, "rb").read()
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError(f"{name}: checksum does not match; delete {path} and run again")
    return raw.decode()
