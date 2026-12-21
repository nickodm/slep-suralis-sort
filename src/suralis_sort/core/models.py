import datetime as dt
from dataclasses import dataclass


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
        return {
            "used": self.used,
            "client_number": self.client_number,
            "actual_read": self.actual_read,
            "previous_read": self.previous_read,
            "receipt_number": self.receipt_number,
            "measurer_number": self.meter_number,
            "total_account": self.total_account,
        }
