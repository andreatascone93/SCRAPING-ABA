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
        self.assertEqual(sidecar.percorso_taccuino("/articolo/ab12"), "/studio/ab12")
        self.assertEqual(sidecar.percorso_taccuino("/lettura/ab12/riassunto"), "/studio/ab12")
        self.assertEqual(sidecar.percorso_taccuino("/studio/ab12"), "/studio/ab12")
        self.assertEqual(sidecar.percorso_taccuino("/studio"), "/studio")
        self.assertEqual(sidecar.percorso_taccuino("/libreria"), "/studio")
        self.assertEqual(sidecar.percorso_taccuino("/studio/miniatura/x.png"), "/studio")
