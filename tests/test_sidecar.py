"""Taccuino sull'iPad (Sidecar).  uv run python -m unittest tests.test_sidecar"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import sidecar  # noqa: E402


class TestSidecar(unittest.TestCase):
    def test_trova_lo_schermo_dell_ipad(self):
        self.assertEqual(sidecar.scegli_schermo(["Built-in Retina Display", "Sidecar Display (AirPlay)"]), 1)
        self.assertEqual(sidecar.scegli_schermo(["Built-in Retina Display", "iPad di Andrea"]), 1)
        self.assertIsNone(sidecar.scegli_schermo(["Built-in Retina Display", "DELL U2720Q"]))
        self.assertIsNone(sidecar.scegli_schermo(["Built-in Retina Display"]))
        self.assertIsNone(sidecar.scegli_schermo(["Sidecar Display (AirPlay)"]))   # il principale non conta

    def test_cosa_aprire_sull_ipad(self):
        self.assertEqual(sidecar.uid_da("/studio/ab12"), "ab12")
        self.assertIsNone(sidecar.uid_da("/studio"))
        self.assertIsNone(sidecar.uid_da("/articolo/ab12"))
        self.assertIsNone(sidecar.uid_da("/studio/miniatura/x.png"))
        self.assertEqual(sidecar.percorso_taccuino("ab12"), "/studio/ab12?solo=foglio")

    def test_il_foglio_segue_il_mac(self):
        ponte = sidecar.Ponte("mac", "http://127.0.0.1:8510/")
        r = ponte.pagina_mac("ab12", 4)            # nessun taccuino aperto: si ricorda solo la pagina
        self.assertFalse(r["sganciato"])
        self.assertEqual(sidecar.Ponte("ipad", "x").pagina_attuale(), {"uid": "ab12", "pagina": 4})
        self.assertFalse(sidecar.Ponte("ipad", "x").pagina_mac("zz", 1)["ok"])   # solo il Mac guida


if __name__ == "__main__":
    unittest.main()
