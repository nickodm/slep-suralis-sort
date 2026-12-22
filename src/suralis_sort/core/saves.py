"""This module manages the saves directory."""

import os
from pathlib import Path

from suralis_sort.core.config import get_config
from suralis_sort.core.models import SuralisReceipt, Unit


def _get_receipt_dest(receipt: SuralisReceipt, unit: Unit) -> Path:
    conf = get_config()
    client_dir = conf.saves_dir / unit.name / receipt.client_number
    actual_month = receipt.actual_read.strftime("%m-%Y")
    filename = f"{receipt.client_number} {actual_month} {unit.name}.pdf"
    return client_dir / filename


def save_receipt(receipt: SuralisReceipt, unit: Unit) -> Path:
    """Save a receipt's PDF in the saves directory."""
    dest = _get_receipt_dest(receipt, unit)
    dest.parent.mkdir(parents=True, exist_ok=True)

    assert receipt.pdf is not None
    assert receipt.write_pdf(dest)

    return dest


def receipt_has_file(receipt: SuralisReceipt, unit: Unit) -> bool:
    """Check whether the receipt has a PDF file in saves."""
    return _get_receipt_dest(receipt, unit).exists()


def clear() -> int:
    saves_dir = get_config().saves_dir

    if not saves_dir.exists():
        return 0

    counter = 0
    for root, dirs, files in os.walk(saves_dir):
        for file in files:
            os.remove(os.path.join(root, file))
            counter += 1

    return counter
