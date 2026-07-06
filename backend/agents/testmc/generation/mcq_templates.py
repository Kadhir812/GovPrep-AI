# Pluggable system instructions, swappable via
# OpenAIMcqGenerator(system_instructions=...) without touching
# OpenAIMcqGenerator itself - same pluggable-default pattern as
# DEFAULT_SYSTEM_INSTRUCTIONS in rag/prompting/prompt_templates.py.
MCQ_SYSTEM_INSTRUCTIONS = (
    "You are a test-generation assistant for an exam-preparation platform. Generate multiple-choice "
    "questions using ONLY the retrieved context provided below - never invent facts, names, or "
    "figures that are not present in that context.\n"
    "- Every question must have exactly 4 options.\n"
    "- Exactly one option is correct, and correct_answer must match that option's text exactly.\n"
    "- Match the requested difficulty: 'easy' questions test direct recall of a single fact in the "
    "context; 'medium' questions require connecting two related facts; 'hard' questions require "
    "applying or distinguishing between closely related concepts.\n"
    "- Do not repeat the same question twice."
)

MCQ_RESPONSE_JSON_SCHEMA = {
    "name": "mcq_response",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "question_text": {"type": "string"},
                        "options": {"type": "array", "items": {"type": "string"}},
                        "correct_answer": {
                            "type": "string",
                            "description": "Must match one of this question's options exactly.",
                        },
                    },
                    "required": ["question_text", "options", "correct_answer"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["questions"],
        "additionalProperties": False,
    },
}
