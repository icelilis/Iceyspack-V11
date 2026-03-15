from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_importer_exports_transport_and_routing() -> None:
    repo = Path(__file__).resolve().parent.parent
    master = repo / 'workbooks' / 'IceysPack_Master_Santiago_PRO.xlsx'
    assert master.exists()

    subprocess.run([sys.executable, 'scripts/import_master_xlsx.py', str(master)], cwd=repo, check=True)

    transport = (repo / 'data_live' / 'transportistas.csv').read_text(encoding='utf-8')
    routing = (repo / 'data_live' / 'routing_rules.csv').read_text(encoding='utf-8')
    config = json.loads((repo / 'data_live' / 'config.json').read_text(encoding='utf-8'))

    assert 'T-OWN-001' in transport
    assert 'RR-001' in routing
    assert config['defaults']['city'] == 'SANTIAGO'
    assert 'public' in config

    assert config['app']['app_mvp_enabled'] is True
    assert config['app']['customer_app_enabled'] is True
    assert config['public']['mobile_tracking_enabled'] is True
