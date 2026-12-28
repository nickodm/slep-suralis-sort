from pathlib import Path


class SuralisSortError(Exception):
    """General error of this app."""

class DatabaseError(SuralisSortError):
    """Error in the database."""

class InvalidReceiptError(SuralisSortError):
    def __init__(self, path: str | Path) -> None:
        path = str(path)
        super().__init__(f'El archivo "{path}" no es una factura válida.')

class ConfigError(SuralisSortError): ...
