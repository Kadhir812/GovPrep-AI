from abc import ABC, abstractmethod

from domain.entities.intent import Intent, IntentPrediction


class IIntentClassifier(ABC):
    @abstractmethod
    def classify(self, query: str) -> Intent: ...

    @abstractmethod
    def classify_with_confidence(self, query: str) -> IntentPrediction: ...
