from domain.entities.generated_test import GeneratedTest
from domain.interfaces.mcq_generator import IMcqGenerator
from domain.interfaces.query_processor import IQueryProcessor
from domain.interfaces.question_repository import IQuestionRepository
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline
from domain.interfaces.test_repository import ITestRepository
from domain.interfaces.unit_of_work import IUnitOfWork


class TestGeneratorService:
    """Generates a multiple-choice test for a given chapter/subject/
    difficulty and persists it. Content retrieval is delegated to the
    existing RAG retrieval stack (IRagRetrievalPipeline - the same interface
    RagPipeline and the Study Agent's AgenticRagRetrieval already depend on,
    see services/knowledge_base/rag_retrieval_service.py) rather than a new,
    duplicated retrieval implementation.

    Generates MCQs only (delegates to IMcqGenerator) and never evaluates or
    grades an answer - test_attempts/answers/scores are a separate,
    not-yet-built concern this service never touches."""

    def __init__(
        self,
        query_processor: IQueryProcessor,
        rag_retrieval_pipeline: IRagRetrievalPipeline,
        mcq_generator: IMcqGenerator,
        test_repository: ITestRepository,
        question_repository: IQuestionRepository,
        unit_of_work: IUnitOfWork,
    ) -> None:
        self._query_processor = query_processor
        self._rag_retrieval_pipeline = rag_retrieval_pipeline
        self._mcq_generator = mcq_generator
        self._test_repository = test_repository
        self._question_repository = question_repository
        self._unit_of_work = unit_of_work

    async def generate(self, chapter: str, subject: str, difficulty: str, question_count: int) -> GeneratedTest:
        processed_query = self._query_processor.process(f"{subject}: {chapter}")
        retrieval_result = await self._rag_retrieval_pipeline.retrieve(processed_query)

        generated_mcqs = self._mcq_generator.generate(
            chunks=list(retrieval_result.retrieved_chunks),
            subject=subject,
            chapter=chapter,
            difficulty=difficulty,
            question_count=question_count,
        )

        try:
            test = await self._test_repository.create(
                title=f"{subject} - {chapter} ({difficulty})",
                topic=chapter,
                total_questions=len(generated_mcqs),
            )
            questions = await self._question_repository.create_many(test.id, generated_mcqs)
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise

        return GeneratedTest(test=test, questions=tuple(questions))
