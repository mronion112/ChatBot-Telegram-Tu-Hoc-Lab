import unittest
from unittest.mock import patch

from mary import lm2report, lm2sheets


class TestSheetsLogic(unittest.TestCase):
    def test_range_quotes_sheet_name(self):
        self.assertEqual(lm2sheets._range("Class 2026-1", "A1:U1"), "'Class 2026-1'!A1:U1")
        self.assertEqual(lm2sheets._range("Lớp'1", "A1:B2"), "'Lớp''1'!A1:B2")

    def test_class_design_request_counts(self):
        reqs = lm2sheets._table_design_requests(
            42, 21, lm2sheets.CLASS_WIDTHS, lm2sheets.CLASS_WRAP_COLS, lm2sheets.CLASS_CENTER_COLS
        )
        kinds = [next(iter(r)) for r in reqs]
        self.assertEqual(kinds.count("updateSheetProperties"), 1)
        self.assertEqual(kinds.count("repeatCell"), 1 + len(lm2sheets.CLASS_WRAP_COLS) + len(lm2sheets.CLASS_CENTER_COLS))
        self.assertEqual(kinds.count("updateDimensionProperties"), 21)
        self.assertEqual(kinds.count("addBanding"), 1)
        self.assertEqual(kinds.count("setBasicFilter"), 1)
        header = next(r for r in reqs if "repeatCell" in r and r["repeatCell"]["range"]["startRowIndex"] == 0)
        fmt = header["repeatCell"]["cell"]["userEnteredFormat"]
        self.assertTrue(fmt["textFormat"]["bold"])
        self.assertEqual(fmt["wrapStrategy"], "WRAP")

    def test_status_conditional_rules(self):
        reqs = lm2sheets._status_conditional_requests(42, 12)
        self.assertEqual(len(reqs), 3)
        values = [r["addConditionalFormatRule"]["rule"]["booleanRule"]["condition"]["values"][0]["userEnteredValue"]
                  for r in reqs]
        self.assertEqual(set(values), {"Hoàn thành", "Nghỉ có xác nhận", "Chưa phản hồi"})
        for r in reqs:
            rng = r["addConditionalFormatRule"]["rule"]["ranges"][0]
            self.assertEqual(rng["startColumnIndex"], 12)

    def test_ensure_class_sheet_creates_tab(self):
        class_row = {"id": 7, "sheet_name": "Class 2026-9", "sheet_design_applied": False}
        with patch.object(lm2sheets, "sheet_map", return_value={}), \
             patch.object(lm2sheets, "update_values") as upd, \
             patch.object(lm2sheets, "batch_update", return_value={"replies": [{"addSheet": {"properties": {"sheetId": 99}}}]}) as bu, \
             patch.object(lm2sheets, "_class_design") as design, \
             patch.object(lm2sheets, "sb_patch") as patch_db:
            lm2sheets.ensure_class_sheet(class_row)
        self.assertTrue(bu.called)
        first_req = bu.call_args_list[0][0][0][0]
        self.assertIn("addSheet", first_req)
        upd.assert_called_once_with("Class 2026-9", "A1:U1", [lm2report.CLASS_SHEET_HEADERS])
        design.assert_called_once_with(99)
        patch_db.assert_called_once()
        patch_data = patch_db.call_args[0][2]
        self.assertTrue(patch_data["sheet_design_applied"])
        self.assertEqual(patch_data["sheet_sync_status"], "ready")

    def test_ensure_class_sheet_existing_empty_header(self):
        class_row = {"id": 7, "sheet_name": "Class 2026-9", "sheet_design_applied": False}
        with patch.object(lm2sheets, "sheet_map", return_value={"Class 2026-9": 99}), \
             patch.object(lm2sheets, "get_values", return_value=[]), \
             patch.object(lm2sheets, "update_values") as upd, \
             patch.object(lm2sheets, "_class_design") as design, \
             patch.object(lm2sheets, "sb_patch"):
            lm2sheets.ensure_class_sheet(class_row)
        upd.assert_called_once()
        design.assert_called_once_with(99)

    def test_ensure_class_sheet_existing_custom_not_overwritten(self):
        class_row = {"id": 7, "sheet_name": "Class 2026-9", "sheet_design_applied": False}
        with patch.object(lm2sheets, "sheet_map", return_value={"Class 2026-9": 99}), \
             patch.object(lm2sheets, "get_values", return_value=[["Custom A", "Custom B"]]), \
             patch.object(lm2sheets, "update_values") as upd, \
             patch.object(lm2sheets, "_class_design") as design, \
             patch.object(lm2sheets, "sb_patch") as patch_db:
            lm2sheets.ensure_class_sheet(class_row)
        upd.assert_not_called()
        design.assert_not_called()
        patch_db.assert_called_once()
        self.assertNotIn("sheet_design_applied", patch_db.call_args[0][2])

    def test_design_not_reapplied_when_flag_true(self):
        class_row = {"id": 7, "sheet_name": "Class 2026-9", "sheet_design_applied": True}
        with patch.object(lm2sheets, "sheet_map", return_value={"Class 2026-9": 99}), \
             patch.object(lm2sheets, "get_values", return_value=[[*lm2report.CLASS_SHEET_HEADERS]]), \
             patch.object(lm2sheets, "update_values") as upd, \
             patch.object(lm2sheets, "_class_design") as design, \
             patch.object(lm2sheets, "sb_patch"):
            lm2sheets.ensure_class_sheet(class_row)
        upd.assert_not_called()
        design.assert_not_called()

    def test_daily_sync_update_and_append(self):
        class_row = {"sheet_name": "Class 2026-1"}
        keys = [["Record Key"], ["1:2:2026-12-24"]]
        with patch.object(lm2sheets, "get_values", return_value=keys), \
             patch.object(lm2sheets, "batch_values_update") as bvu, \
             patch.object(lm2sheets, "append_values") as app:
            lm2sheets.daily_sync(class_row, [
                ("1:2:2026-12-24", ["row-updated"]),
                ("1:2:2026-12-25", ["row-new"]),
            ])
        bvu.assert_called_once()
        data = bvu.call_args[0][0]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["range"], "'Class 2026-1'!A2:U2")
        self.assertEqual(data[0]["values"], [["row-updated"]])
        app.assert_called_once_with("Class 2026-1", [["row-new"]])

    def test_register_log_dedup(self):
        keys = [["Record Key"], ["register:1"]]
        with patch.object(lm2sheets, "get_values", return_value=keys), \
             patch.object(lm2sheets, "append_values") as app:
            lm2sheets.register_log_append([
                ("register:1", ["dup"]),
                ("register:2", ["new"]),
            ])
        app.assert_called_once_with("Register Log", [["new"]])


if __name__ == "__main__":
    unittest.main()
