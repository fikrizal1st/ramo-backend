from .data_loader import load_all_comments
from .openrouter_client import OpenRouterClient
import os



class ChatService:
    def __init__(self, api_key: str = None):
        self.client = OpenRouterClient(api_key)
        self.comments_data = load_all_comments()

    def find_comment_by_id(self, comment_id: str):
        """Cari komentar (atau balasan) berdasarkan comment_id di seluruh data."""
        for item in self.comments_data:
            data = item['data']
            if isinstance(data, dict) and 'comments' in data:
                for c in data.get('comments', []):
                    if isinstance(c, dict):
                        if c.get('comment_id') == comment_id:
                            return c
                        # Cari di replies
                        for r in c.get('replies', []):
                            if isinstance(r, dict) and r.get('comment_id') == comment_id:
                                return r
        return None

    def generate_reply_by_comment_id(self, comment_id: str, instruction: str = None) -> str:
        """Buat balasan AI untuk komentar tertentu berdasarkan comment_id."""
        comment = self.find_comment_by_id(comment_id)
        if not comment:
            return f"Komentar dengan id {comment_id} tidak ditemukan."
        isi_komentar = comment.get('comment', '')
        prompt = f"Buatkan balasan yang relevan dan sopan untuk komentar berikut:\n\n'{isi_komentar}'"
        if instruction:
            prompt += f"\n\nInstruksi tambahan: {instruction}"
        system_prompt = "Balas komentar TikTok dengan bahasa yang sesuai konteks dan tidak keluar dari topik."
        return self.client.ask(prompt, system_prompt)

    def build_stats_summary(self, data: dict) -> str:
        """Buat ringkasan statistik dari data komentar TikTok (dict), termasuk jumlah kata 'bisa'."""
        import re
        comments = data.get('comments', [])
        total_comments = len(comments)
        total_replies = sum(len(c.get('replies', [])) for c in comments if isinstance(c, dict))
        users = set()
        count_bisa = 0
        for c in comments:
            if isinstance(c, dict):
                users.add(c.get('username', ''))
                # Hitung kata 'bisa' di komentar utama
                text = c.get('comment', '')
                count_bisa += len(re.findall(r'\bbisa\b', text, re.IGNORECASE))
                # Hitung kata 'bisa' di balasan
                for r in c.get('replies', []):
                    if isinstance(r, dict):
                        reply_text = r.get('comment', '')
                        count_bisa += len(re.findall(r'\bbisa\b', reply_text, re.IGNORECASE))
        unique_users = len(users)
        caption = data.get('caption', '')
        video_url = data.get('video_url', '')
        return (
            f"Statistik Video:\n"
            f"Caption: {caption}\n"
            f"URL: {video_url}\n"
            f"Total komentar: {total_comments}\n"
            f"Total balasan: {total_replies}\n"
            f"User unik: {unique_users}\n"
            f"Jumlah kata 'bisa': {count_bisa}\n"
        )

    def build_context(self) -> str:
        # Gabungkan data komentar, list, dan statistik menjadi string ringkas
        context = []
        for item in self.comments_data:
            data = item['data']
            fname = item.get('filename', '')
            if isinstance(data, dict) and 'comments' in data:
                # Tambahkan ringkasan statistik
                context.append(self.build_stats_summary(data))
                # Tambahkan beberapa komentar contoh
                comments = data.get('comments', [])
                sample_comments = [c.get('comment', '') for c in comments[:5] if isinstance(c, dict)]
                if sample_comments:
                    context.append(f"Contoh komentar: {', '.join(sample_comments)}")
            elif isinstance(data, list):
                # Contoh: file berisi list video id
                context.append(f"{fname} (list): {', '.join(str(x) for x in data[:20])}")
        return '\n\n'.join(context)

    def ask(self, question: str) -> str:
        # Prompt hanya berdasarkan data di folder data
        system_prompt = "Jawab hanya berdasarkan data komentar TikTok yang tersedia. Jangan gunakan pengetahuan lain."
        context = self.build_context()
        prompt = f"Data:\n{context}\n\nPertanyaan:\n{question}"
        return self.client.ask(prompt, system_prompt)
