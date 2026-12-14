import click
from .chat_service import ChatService
import os


API_KEY = 'open router api key'  # Ganti dengan API key OpenRouter Anda atau gunakan variabel lingkungan OPENROUTER_API_KEY


def chat():
    service = ChatService(API_KEY)
    print('Chat AI TikTok Scrapper (jawab hanya dari data folder data/)')
    print('Ketik ":reply [comment_id]" untuk membuat balasan AI ke komentar tertentu.')
    while True:
        try:
            question = input('Tanya: ')
            if question.lower() in ['exit', 'quit', 'keluar']:
                break
            if question.startswith(':reply '):
                parts = question.split(' ', 2)
                comment_id = parts[1]
                instruction = parts[2] if len(parts) > 2 else None
                answer = service.generate_reply_by_comment_id(comment_id, instruction)
                print('Balasan AI:', answer)
            else:
                answer = service.ask(question)
                print('Jawaban:', answer)
        except KeyboardInterrupt:
            break

if __name__ == '__main__':
    chat()
