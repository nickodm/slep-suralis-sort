from pathlib import Path


class SuralisSortError(Exception): ...


class UnitNotFoundError(SuralisSortError):
    def __init__(self) -> None:
        super().__init__("No se ha encontrado unidad para ese número de cliente.")


class InvalidReceiptError(SuralisSortError):
    def __init__(self, path: str | Path) -> None:
        path = str(Path)
        super().__init__(f'El archivo "{path}" no es una factura válida.')
