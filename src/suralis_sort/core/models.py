import datetime as dt
from dataclasses import asdict, dataclass


@dataclass
class Unit:
    id: int
    name: str
    address: str


@dataclass
class SuralisReceipt:
    actual_read: dt.datetime
    previous_read: dt.datetime
    used: float
    client_number: str
    receipt_number: str
    meter_number: str
    total_account: int

    def as_dict(self) -> dict:
        return asdict(self)
