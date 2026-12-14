import requests
import os

class GeminiClient:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('GEMINI_API_KEY') or "AIzaSyBHimg4F7Hn3HQcPoQ9kyvOzXB0sbYP3YU"
        self.base_url = "https://generativelanguage.googleapis.com/v1/models/gemini-pro:generateContent"

    def ask(self, prompt: str, system_prompt: str = None) -> str:
        # Gemini API expects a 'contents' list with 'parts' (text)
        headers = {"Content-Type": "application/json"}
        data = {
            "contents": [
                {"parts": [{"text": (system_prompt + "\n" if system_prompt else "") + prompt}]}
            ]
        }
        params = {"key": self.api_key}
        resp = requests.post(self.base_url, headers=headers, params=params, json=data)
        resp.raise_for_status()
        result = resp.json()
        # Gemini returns candidates[0].content.parts[0].text
        try:
            return result["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            return str(result)
