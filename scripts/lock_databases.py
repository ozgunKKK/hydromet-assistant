"""Regenerate thermo_db/lock.yaml. Run only for a deliberate database update."""
import datetime
import importlib.metadata
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.engines.phreeqc_engine import LOCK_FILE, builtin_db_path, sha256  # noqa: E402

DATABASES = ["phreeqc.dat", "llnl.dat", "minteq.v4.dat", "pitzer.dat", "sit.dat",
             "wateq4f.dat", "PHREEQC_ThermoddemV1.10_15Dec2020.dat"]

lock = {
    "note": "Locked digests of PHREEQC database files shipped with the `phreeqc` pip package.",
    "package": "phreeqc",
    "package_version": importlib.metadata.version("phreeqc"),
    "locked_on": datetime.date.today().isoformat(),
    "databases": {name: {"sha256": sha256(builtin_db_path(name))} for name in DATABASES},
}
LOCK_FILE.write_text(yaml.safe_dump(lock, sort_keys=False, allow_unicode=True), encoding="utf-8")
print(f"written: {LOCK_FILE}")
