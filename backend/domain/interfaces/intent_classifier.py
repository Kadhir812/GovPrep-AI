from abc import ABC, abstractmethod

from domain.entities.intent import Intent


class IIntentClassifier(ABC):
    @abstractmethod
    def classify(self, query: str) -> Intent: ...
