from sources.ecb_adapter import EcbAdapter
from sources.eurostat_adapter import EurostatAdapter
from sources.uk_adapters import BoeAdapter, LandRegistryAdapter, OecdAdapter, OnsAdapter

def build_adapters() -> dict:
    """Връща инстанцирани адаптери по име на източник."""
    return {
        "eurostat": EurostatAdapter(),
        "ecb": EcbAdapter(),
        # ПРОЛЕТР4С2 (Великобритания): каналите на петата страна; за еврозоната са празни.
        "ons": OnsAdapter(),
        "boe": BoeAdapter(),
        "oecd": OecdAdapter(),
        "landreg": LandRegistryAdapter(),
    }
