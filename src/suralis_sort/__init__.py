from pathlib import Path

from suralis_sort.parser import SuralisReceipt


def main() -> None:
    file_path = Path(r"examples\SURALIS CLIENTE 1240736.pdf")

    receipt = SuralisReceipt.read_pdf(file_path)
    print(receipt.as_dict())
