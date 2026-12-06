import os
import sys
import unittest

from fastapi import HTTPException

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from silnik.rozcienczenia import policz_objetosc_koncowa_rozcienczenia, round_down_to_pipette_tens
from silnik.constraint_engine import evaluate_parameter_details
from silnik.rozcienczenia import policz_rozcienczenia
from silnik.rozcienczenia_loader import wczytaj_parametry_rozcienczen
from main import parse_workflow_selection_state


class DilutionRoundingTests(unittest.TestCase):
    def test_round_down_to_pipette_tens_always_floors(self):
        self.assertEqual(round_down_to_pipette_tens(59), 50)
        self.assertEqual(round_down_to_pipette_tens(147), 140)
        self.assertEqual(round_down_to_pipette_tens(9.9), 0)

    def test_dilution_preparation_volumes_are_pipette_ready(self):
        diluent_volume, final_dilution_volume = policz_objetosc_koncowa_rozcienczenia(59, 3)

        self.assertEqual(diluent_volume, 100)
        self.assertEqual(final_dilution_volume, 150)


class DilutionRulesTests(unittest.TestCase):
    def test_rule_status_and_missing_rule_are_preserved(self):
        parameter = {
            "dilution_mode": "CONDITIONAL",
            "dilution_rules": {"1:1": "SAFE", "1:2": "REVIEW"},
        }

        self.assertEqual(evaluate_parameter_details(parameter, 2)["status"], "SAFE")
        self.assertEqual(evaluate_parameter_details(parameter, 3)["status"], "REVIEW")
        blocked = evaluate_parameter_details(parameter, 4)
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["reason"], "missing_rule")

    def test_native_only_parameters_require_native_execution(self):
        result = evaluate_parameter_details(
            {"dilution_mode": "NATIVE_ONLY"},
            3,
        )

        self.assertEqual(result["status"], "NATIVE_REQUIRED")
        self.assertEqual(result["reason"], "native_only")

    def test_loader_preserves_branch_csv_rules_and_unicode_names(self):
        root = os.path.dirname(os.path.dirname(__file__))
        parameters = wczytaj_parametry_rozcienczen(
            os.path.join(root, "parametry.csv"),
        )

        self.assertEqual(parameters["ALT"]["dilution_rules"], {"1:1": "SAFE", "1:2": "SAFE"})
        self.assertIn("α-amylaza", parameters)

    def test_available_modes_include_one_to_two_for_full_parameter_set(self):
        root = os.path.dirname(os.path.dirname(__file__))
        parameters = wczytaj_parametry_rozcienczen(
            os.path.join(root, "parametry.csv"),
        )
        result = policz_rozcienczenia(100, list(parameters), parameters)

        self.assertIn("1:1", result["available_df_modes"])
        self.assertIn("1:2", result["available_df_modes"])


class WorkflowSelectionStateTests(unittest.TestCase):
    def test_selection_maps_are_accepted_as_request_state(self):
        state = (
            '{"dilution":{"1:1":["ALT"]},'
            '"native":{"1:2":["Chlorki"]}}'
        )

        self.assertEqual(
            parse_workflow_selection_state(state),
            {
                "dilution": {"1:1": ["ALT"]},
                "native": {"1:2": ["Chlorki"]},
            },
        )

    def test_malformed_selection_state_is_rejected(self):
        with self.assertRaises(HTTPException):
            parse_workflow_selection_state('{"native": ["ALT"]}')


if __name__ == "__main__":
    unittest.main()