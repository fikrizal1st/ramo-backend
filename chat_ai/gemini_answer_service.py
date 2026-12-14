from .gemini_client import GeminiClient

class GeminiAnswerService:
    """
    Service untuk generate jawaban menggunakan Google Gemini LLM.
    """
    def __init__(self, api_key: str = None):
        self.client = GeminiClient(api_key)

    def generate_answer(self, question: str, system_prompt: str = None) -> str:
        """
        Generate jawaban dari LLM Gemini berdasarkan pertanyaan dan system prompt opsional.
        """
        return self.client.ask(question, system_prompt)
