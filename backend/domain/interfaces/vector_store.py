from abc import ABC, abstractmethod

from domain.entities.vector_record import VectorRecord


class IVectorStore(ABC):
    @abstractmethod
    def insert(self, records: list[VectorRecord]) -> None: ...

    @abstractmethod
    def update(self, records: list[VectorRecord]) -> None: ...

    @abstractmethod
    def delete(self, ids: list[str]) -> None: ...
