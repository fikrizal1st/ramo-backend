import os
import json
from typing import List, Dict, Any

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')

def load_all_comments() -> List[Dict[str, Any]]:
    comments = []
    for fname in os.listdir(DATA_DIR):
        if fname.endswith('.json'):
            with open(os.path.join(DATA_DIR, fname), encoding='utf-8') as f:
                try:
                    data = json.load(f)
                    comments.append({'filename': fname, 'data': data})
                except Exception:
                    pass
    return comments
