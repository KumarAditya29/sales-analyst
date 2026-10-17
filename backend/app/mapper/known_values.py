from pydantic import BaseModel

from app import db


class KnownValues(BaseModel):
    regions: list[str]
    sub_regions: list[str]
    territories: dict[str, str]  # code -> name
    currencies: list[str]

    def valid(self, dim: str) -> set[str]:
        return {
            "region": set(self.regions),
            "sub_region": set(self.sub_regions),
            "territory": set(self.territories),
            "currency": set(self.currencies),
        }.get(dim, set())


def load_known_values() -> KnownValues:
    con = db.connect()
    t = con.execute("select territory_code, territory_name, region_code, sub_region, currency from territories order by 1").fetchall()
    return KnownValues(
        regions=sorted({r[2] for r in t}),
        sub_regions=sorted({r[3] for r in t}),
        territories={r[0]: r[1] for r in t},
        currencies=sorted({r[0] for r in con.execute("select distinct currency from distributors").fetchall()}),
    )
