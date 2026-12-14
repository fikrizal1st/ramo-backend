import requests
import os

class OpenRouterClient:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('OPENROUTER_API_KEY')
        self.base_url = 'https://openrouter.ai/api/v1/chat/completions'

    def ask(self, prompt: str, system_prompt: str = None, model: str = 'gpt-3.5-turbo') -> str:
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        data = {
            'model': model,
            'messages': [
                {'role': 'system', 'content': system_prompt or 'Jawab hanya berdasarkan data yang diberikan.'},
                {'role': 'user', 'content': prompt}
            ]
        }
        response = requests.post(self.base_url, headers=headers, json=data)
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
