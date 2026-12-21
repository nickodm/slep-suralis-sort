class SuralisSortError(Exception): ...


class UnitNotFoundError(SuralisSortError):
    def __init__(self) -> None:
        super().__init__("Unidad no encontrada.")
