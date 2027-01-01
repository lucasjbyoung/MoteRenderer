"""Offline checks for the optional NumPy timing study."""
import contextlib
import io
from math import isclose, sqrt
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"bench"))
import focus_budget as study


class TimingTests(unittest.TestCase):
    @patch.object(study, "trial")
    def test_calibration(self, trial):
        trial.side_effect = lambda req, mode, seed, count, mm, radius: ((count*.042,), [])
        for mode, target in ((study.MERGE, 20.), (study.CELL_NET, .1)):
            with self.assertRaisesRegex(RuntimeError, "cannot bracket"):
                study.budgets(None, "test", mode, 0, target)
        self.assertEqual(study.budgets(None, "test", study.MERGE, 3125, 2.), (36, 60))

    def test_spread(self):
        configs = [("test", study.CONE, 0, count) for count in (100, 200)]
        costs = np.ones((2, len(study.RUNS), len(study.MOVES), 5))
        controls = np.ones(len(study.RUNS)*len(study.MOVES))
        costs[1, :, :, 0] = 2
        with contextlib.redirect_stdout(io.StringIO()):
            study.timings(1.5, configs, costs, controls)
            with self.assertRaisesRegex(RuntimeError, "test"):
                study.timings(2.5, configs, costs, controls)
            costs[1, :, :, 0] = 2.15
            with self.assertRaisesRegex(RuntimeError, "test"):
                study.timings(1.5, configs, costs, controls)
            costs[1, :, :, 0] = 2
            controls[:len(study.MOVES)] = 1.07
            with self.assertRaisesRegex(RuntimeError, "control drift"):
                study.timings(1.5, configs, costs, controls)

    def test_interpolation(self):
        # At 1 and 3 ms, MSE = 6/time gives 6 and 2. At 2 ms the
        # interpolated MSE is 4 while the exact value is 3.
        self.assertTrue(isclose(study.inverse_time_offset(1., 3., 2.), sqrt(4/3)-1))

    @patch.object(study, "measure")
    def test_rejected_archive(self, measure):
        controls = np.ones((len(study.RUNS), len(study.MOVES)))
        controls[0] = 1.07
        measure.return_value = ([], [], [0.45], controls)
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            path = Path(folder)/"run.npz"
            with self.assertRaisesRegex(RuntimeError, "control drift"):
                study.checked_measure(2., 65536, path)
            with np.load(path) as data:
                self.assertEqual(data["status"], "rejected")
                np.testing.assert_array_equal(data["controls"], controls)
                np.testing.assert_array_equal(data["frames"], [0.45])


if __name__ == "__main__":
    unittest.main()
