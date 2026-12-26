from pathlib import Path

from suralis_sort.core.models import SuralisReceipt


class SuralisSortError(Exception): ...


class UnitNotFoundError(SuralisSortError):
    def __init__(
        self, receipt: SuralisReceipt | None = None, unit: int | str | None = None
    ) -> None:
        if receipt is not None:
            msg = f"El cliente N°{receipt.client_number} no está asociado a ninguna unidad."
        elif isinstance(unit, int):
            msg = f"No se encontró unidad con el ID {unit}"
        elif isinstance(unit, str):
            msg = f'No se encontró unidad llamada "{unit}"'
        else:
            msg = "Unidad no encontrada."

        super().__init__(msg)


class ClientNumberNotFound(SuralisSortError):
    def __init__(self, client_number: str) -> None:
        msg = f"No hay cliente registrado con ID {client_number}"
        super().__init__(msg)


class MeterNotFoundError(SuralisSortError):
    def __init__(self, receipt: SuralisReceipt) -> None:
        msg = (
            f"Boleta {receipt.receipt_number}: el medidor N°{receipt.meter_number} no está "
            f"registrado para el cliente N°{receipt.client_number}. Revísala y, si "
            f"corresponde, ejecuta: suralis-sort meter add -n {receipt.meter_number} "
            f"-c {receipt.client_number}"
        )
        super().__init__(msg)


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


class RepeatedClientNumberError(SuralisSortError):
    def __init__(self, client_number: str, unit_name: str) -> None:
        msg = f'El número de cliente {client_number} ya está registrado en la unidad "{unit_name}".'
        super().__init__(msg)


class RepeatedMeterError(SuralisSortError):
    def __init__(self, meter_number: str, client_number: str, unit_name: str) -> None:
        msg = (
            f"El medidor N°{meter_number} ya está registrado para la unidad "
            f'"{unit_name}" con el cliente N°{client_number}.'
        )
        super().__init__(msg)

#################
# CONFIG ERRORS
################


class ConfigError(SuralisSortError): ...
