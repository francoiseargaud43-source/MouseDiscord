import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _compteurs_hors_du_depot(tmp_path_factory, monkeypatch):
    """Les compteurs d'usage (2026-12-08) d'un parcours joué par un test ne s'écrivent jamais dans le
    ``state/`` du dépôt : chaque test reçoit son propre fichier, vide au départ."""
    import cogs.finder_flow as flow
    monkeypatch.setattr(flow, "COMPTEURS_PATH", tmp_path_factory.mktemp("compteurs") / "compteurs.json")
