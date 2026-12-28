from suralis_sort.core.errors import DatabaseError
from suralis_sort.core.models import SuralisReceipt


class UnitNotFoundError(DatabaseError):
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


class ClientNumberNotFound(DatabaseError):
    def __init__(self, client_number: str) -> None:
        msg = f"No hay cliente registrado con ID {client_number}"
        super().__init__(msg)


class MeterNotFoundError(DatabaseError):
    def __init__(self, receipt: SuralisReceipt) -> None:
        msg = (
            f"Boleta {receipt.receipt_number}: el medidor N°{receipt.meter_number} no está "
            f"registrado para el cliente N°{receipt.client_number}. Revísala y, si "
            f"corresponde, ejecuta: suralis-sort meter add -n {receipt.meter_number} "
            f"-c {receipt.client_number}"
        )
        super().__init__(msg)


class RepeatedReceiptError(DatabaseError):
    def __init__(self, receipt: SuralisReceipt) -> None:
        id = receipt.receipt_number
        super().__init__(f"La factura N°{id} ya está registrada en la base de datos.")


class ReceiptOutOfRangeError(DatabaseError):
    def __init__(self, receipt: SuralisReceipt) -> None:
        id = receipt.receipt_number
        super().__init__(f"La factura N°{id} está fuera del intervalo de registro.")


class RepeatedClientError(DatabaseError):
    def __init__(self, client_number: str, unit_name: str) -> None:
        msg = f'El número de cliente {client_number} ya está registrado en la unidad "{unit_name}".'
        super().__init__(msg)


class RepeatedMeterError(DatabaseError):
    def __init__(self, meter_number: str, client_number: str, unit_name: str) -> None:
        msg = (
            f"El medidor N°{meter_number} ya está registrado para la unidad "
            f'"{unit_name}" con el cliente N°{client_number}.'
        )
        super().__init__(msg)


class InvalidNumberError(DatabaseError):
    def __init__(self, number: str) -> None:
        super().__init__(f'Número inválido: "{number}". Usa solo dígitos.')


class MeterNotRegisteredError(DatabaseError):
    def __init__(self, meter_number: str, client_number: str) -> None:
        msg = f"El cliente N°{client_number} no tiene un medidor N°{meter_number}."
        super().__init__(msg)


class ClientInUseError(DatabaseError):
    def __init__(self, client_number: str) -> None:
        msg = (
            f"No se puede eliminar el cliente N°{client_number}: tiene medidores "
            "asociados. Elimínalos o muévelos primero."
        )
        super().__init__(msg)


class MeterInUseError(DatabaseError):
    def __init__(self, meter_number: str) -> None:
        msg = (
            f"No se puede eliminar el medidor N°{meter_number}: tiene facturas "
            "registradas."
        )
        super().__init__(msg)


class SchemaVersionError(DatabaseError):
    """The database was created by an incompatible version of the app."""

    def __init__(self, version: int, path: str | None = None) -> None:
        name = f'La base de datos "{path}"' if path else "La base de datos del respaldo"

        if version == 1:
            msg = f"{name} es de la versión 0.4 o anterior y no es compatible."
        else:
            msg = f"{name} no es compatible (esquema {version})."

        if path:
            msg += (
                " No se ha modificado. Para empezar una base nueva, renombra ese "
                "archivo y vuelve a abrir el programa."
            )
        else:
            msg += " No se ha importado nada."

        super().__init__(msg)
