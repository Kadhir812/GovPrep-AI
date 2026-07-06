from agents.study.formatting.study_response_formatter import StudyResponseFormatter
from agents.study.generation.study_answer_generator import StudyAnswerGenerator
from agents.study.models.response import StudyAgentResponse
from agents.study.retrieval.agentic_rag import AgenticRagRetrieval
from domain.interfaces.intent_classifier import IIntentClassifier
from domain.interfaces.query_processor import IQueryProcessor
from domain.interfaces.study_prompt_builder import IStudyPromptBuilder


class StudyAgentPipeline:
    """Orchestrates one Study Agent turn end-to-end: query processing ->
    intent detection -> Agentic RAG retrieval -> Study Agent prompt building
    -> answer generation -> response formatting. Every step is a
    constructor-injected collaborator built by earlier, standalone tasks;
    this class only sequences them. Purely sequential method calls - no
    LangGraph, no planning/tool-use loop, matching every other pipeline in
    this codebase (see services/knowledge_base/rag_pipeline.py)."""

    def __init__(
        self,
        query_processor: IQueryProcessor,
        intent_classifier: IIntentClassifier,
        agentic_rag: AgenticRagRetrieval,
        prompt_builder: IStudyPromptBuilder,
        answer_generator: StudyAnswerGenerator,
        response_formatter: StudyResponseFormatter,
    ) -> None:
        self._query_processor = query_processor
        self._intent_classifier = intent_classifier
        self._agentic_rag = agentic_rag
        self._prompt_builder = prompt_builder
        self._answer_generator = answer_generator
        self._response_formatter = response_formatter

    async def run(self, question: str) -> StudyAgentResponse:
        processed_query = self._query_processor.process(question)
        intent = self._intent_classifier.classify(question)

        retrieval_result = await self._agentic_rag.run(processed_query)

        prompt = self._prompt_builder.build(question, intent, list(retrieval_result.retrieved_chunks))
        generated_answer = self._answer_generator.generate(prompt)

        return self._response_formatter.format(generated_answer, retrieval_result)
