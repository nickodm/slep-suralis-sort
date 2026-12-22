from pathlib import Path

from suralis_sort.core.models import SuralisReceipt


class SuralisSortError(Exception): ...


class UnitNotFoundError(SuralisSortError):
    def __init__(self) -> None:
        super().__init__("No se ha encontrado unidad para ese número de cliente.")


class InvalidReceiptError(SuralisSortError):
    def __init__(self, path: str | Path) -> None:
        path = str(Path)
        super().__init__(f'El archivo "{path}" no es una factura válida.')


class RepeatedReceiptError(SuralisSortError):
    def __init__(self, receipt: SuralisReceipt) -> None:
        id = receipt.receipt_number
        super().__init__(f"La factura N°{id} ya está registrada en la base de datos.")

class ReceiptOutOfRangeError(SuralisSortError):
    def __init__(self, receipt: SuralisReceipt) -> None:
        id = receipt.receipt_number
        super().__init__(f"La factura N°{id} está fuera del intervalo de registro.")


#################
# CONFIG ERRORS
################


class ConfigError(SuralisSortError): ...
