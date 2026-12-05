"""Dataset registry.

Every dataset is pinned to an exact git commit and a SHA-256 hash, so anyone who
clones this repo analyses byte-for-byte the same data. If the hash ever stops
matching, `fetch` refuses to continue instead of silently analysing new data.
"""

from __future__ import annotations

import hashlib
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Dataset:
    name: str
    title: str
    url: str
    sha256: str
    source: str
    license: str
    description: str

    @property
    def path(self) -> Path:
        return DATA_DIR / f"{self.name}.csv"


REGISTRY: dict[str, Dataset] = {
    d.name: d
    for d in [
        Dataset(
            name="co2",
            title="CO2 and greenhouse gas emissions",
            url="https://raw.githubusercontent.com/owid/co2-data/"
            "22d9a01321ddec951b36f2bfc66e05dc6ad50ad8/owid-co2-data.csv",
            sha256="300fb68fe6b0d514ed7f5cf773df77d7e24a495438d84b76e2f39eba1584a0f7",
            source="Our World in Data (github.com/owid/co2-data)",
            license="CC BY 4.0",
            description=(
                "One row per country (or region aggregate) per year, 1750-2025. "
                "co2 is in million tonnes; *_per_capita is tonnes per person. "
                "Rows with an empty iso_code are aggregates such as 'World' or 'Asia'."
            ),
        ),
        Dataset(
            name="energy",
            title="Energy mix and electricity generation",
            url="https://raw.githubusercontent.com/owid/energy-data/"
            "f8de88a4f6f9cab44f1cf606047cbd6c4414042c/owid-energy-data.csv",
            sha256="266f2e2baad7975351bc9bb4aa061d22b1da9fe4c47d51d2ac6071e01e171f76",
            source="Our World in Data (github.com/owid/energy-data)",
            license="CC BY 4.0",
            description=(
                "One row per country (or region aggregate) per year. "
                "*_share_elec columns are % of electricity generation; "
                "*_electricity columns are TWh. Empty iso_code means an aggregate."
            ),
        ),
        Dataset(
            name="grads",
            title="Recent college graduates by major (US)",
            url="https://raw.githubusercontent.com/fivethirtyeight/data/"
            "4c1ff5e3aef1816ae04af63218015066e186c147/college-majors/recent-grads.csv",
            sha256="754566bc1b3717e03d0da656971dacee733e45e2f6a30a902f8260cc536b0f37",
            source="FiveThirtyEight / American Community Survey 2010-2012",
            license="CC BY 4.0",
            description=(
                "One row per college major (173). Median, P25th and P75th are "
                "annual earnings in USD of full-time workers under 28. "
                "ShareWomen is a 0-1 fraction. Sample_size is the number of "
                "full-time survey respondents behind the earnings figures."
            ),
        ),
    ]
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str, force: bool = False) -> Path:
    """Download a dataset (if needed) and verify its hash."""
    ds = REGISTRY[name]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if force or not ds.path.exists():
        tmp = ds.path.with_suffix(".part")
        urllib.request.urlretrieve(ds.url, tmp)
        tmp.replace(ds.path)
    actual = _sha256(ds.path)
    if actual != ds.sha256:
        raise RuntimeError(
            f"{name}: hash mismatch (expected {ds.sha256[:12]}…, got {actual[:12]}…). "
            "Delete the file and fetch again, or update the pin on purpose."
        )
    return ds.path


_cache: dict[str, pd.DataFrame] = {}


def load(name: str) -> pd.DataFrame:
    """Load a verified dataset as a DataFrame (cached per process)."""
    if name not in REGISTRY:
        raise KeyError(f"Unknown dataset '{name}'. Known: {', '.join(REGISTRY)}")
    if name not in _cache:
        _cache[name] = pd.read_csv(fetch(name), low_memory=False)
    return _cache[name]
