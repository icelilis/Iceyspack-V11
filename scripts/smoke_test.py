from __future__ import annotations

__test__ = False

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

print(client.get('/health').json())
print(client.post('/api/public/quote', json={'pickup_text': 'Barceló', 'dropoff_text': 'Los Jazmines'}).json())
