from abc import ABC, abstractmethod


class IUnitOfWork(ABC):
    """Commit/rollback boundary for a pipeline that owns its own transaction
    instead of running inside a request-scoped session dependency."""

    @abstractmethod
    async def commit(self) -> None: ...

    @abstractmethod
    async def rollback(self) -> None: ...
