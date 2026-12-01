"""Prose layout tables (review finding: MaRisk AT 4.1 points hidden inside a DI "table").

DI can read a two-column text layout (requirement | explanation) as a table. Its paragraphs
were then excluded as duplicate table text, and the table comparison matched no table, so the
text was never compared. A prose layout table is now compared through its paragraphs.
Synthetic text only.
"""
from __future__ import annotations

import unittest

from document_compare.phase1.stages import s03_internal_schema as s03

LONG = ("Das Institut hat die Angemessenheit der Methoden und Verfahren regelmäßig zu überprüfen "
        "und die Ergebnisse nachvollziehbar zu dokumentieren sowie der Geschäftsleitung zu berichten.")
BOX = [1.0, 1.0, 7.0, 1.0, 7.0, 6.0, 1.0, 6.0]


def _region(polygon):
    return [{"pageNumber": 1, "polygon": polygon}]


def _raw(cells, *, columns=2, paragraphs=None):
    """One page, one DI table with the given cell texts, and one paragraph per non-empty cell."""
    rows = (len(cells) + columns - 1) // columns
    table_cells = [{"rowIndex": i // columns, "columnIndex": i % columns, "content": text,
                    "boundingRegions": _region(BOX)} for i, text in enumerate(cells)]
    paragraphs = paragraphs if paragraphs is not None else [
        {"content": text, "boundingRegions": _region([2.0, 2.0, 6.0, 2.0, 6.0, 3.0, 2.0, 3.0]),
         "spans": [{"offset": index * 1000, "length": len(text)}]}
        for index, text in enumerate(cells) if text
    ]
    return {
        "pages": [{"pageNumber": 1, "width": 8.5, "height": 11, "unit": "inch", "angle": 0, "words": []}],
        "paragraphs": paragraphs,
        "tables": [{"rowCount": rows, "columnCount": columns, "cells": table_cells,
                    "boundingRegions": _region(BOX), "spans": [{"offset": 0, "length": 1}]}],
    }


def _model(raw):
    return s03.build_internal_document(raw, None, document_id="DOC-NEW", prefix="NEW")["document"]


class ClassifyTableLayoutTest(unittest.TestCase):
    def _table(self, cells, columns=2):
        return {"table": {"column_count": columns, "cells": [{"text": text} for text in cells]}}

    def test_two_column_running_text_is_prose_layout(self):
        layout = s03.classify_table_layout(self._table([f"5 {LONG}", "", f"6 {LONG}", "Erläuterung " + LONG]))
        self.assertEqual(layout["kind"], "prose_layout")
        self.assertGreaterEqual(layout["prose_word_share"], s03.PROSE_LAYOUT_TABLE_MIN_PROSE_SHARE)

    def test_table_of_contents_stays_data(self):
        cells = []
        for number in range(1, 20):
            cells += [f"AT {number} Abschnitt", str(number + 3)]
        self.assertEqual(s03.classify_table_layout(self._table(cells))["kind"], "data")

    def test_three_column_running_text_is_prose_layout(self):
        layout = s03.classify_table_layout(self._table(["7", LONG, "Erläuterung " + LONG], columns=3))
        self.assertEqual(layout["kind"], "prose_layout")

    def test_field_table_with_long_descriptions_stays_data(self):
        # Field | Status | Description: the description column holds most words, but most cells are short.
        cells = []
        for number in range(8):
            cells += [f"Feld{number}", "M", LONG]
        layout = s03.classify_table_layout(self._table(cells, columns=3))
        self.assertGreaterEqual(layout["prose_word_share"], s03.PROSE_LAYOUT_TABLE_MIN_PROSE_SHARE)
        self.assertEqual(layout["kind"], "data")

    def test_four_columns_short_cells_or_empty_stay_data(self):
        self.assertEqual(s03.classify_table_layout(self._table([LONG] * 4, columns=4))["kind"], "data")
        self.assertEqual(s03.classify_table_layout(self._table(["Feld", "Status", "Wert", "M"]))["kind"], "data")
        self.assertEqual(s03.classify_table_layout(self._table([]))["kind"], "data")

    def test_mostly_short_cells_with_one_long_note_stay_data(self):
        cells = [f"Zeile {i}" for i in range(60)] + [LONG]
        self.assertEqual(s03.classify_table_layout(self._table(cells))["kind"], "data")


class InternalDocumentTest(unittest.TestCase):
    def test_prose_layout_table_paragraphs_are_compared(self):
        raw = _raw([f"5 {LONG}", "", f"6 {LONG}", "Erläuterung " + LONG])
        model = s03.build_internal_document(raw, None, document_id="DOC-NEW", prefix="NEW")
        s03.validate_internal_document(model, raw, None)  # stage invariants still hold
        document = model["document"]
        table = next(e for e in document["elements"] if e["element_type"] == "table")
        paragraphs = [e for e in document["elements"] if e["element_type"] != "table"]
        self.assertEqual(table["table_layout"]["kind"], "prose_layout")
        self.assertFalse(table["comparison_eligible"])
        self.assertEqual(table["exclusion_reasons"], [s03.PROSE_LAYOUT_TABLE_EXCLUSION])
        self.assertEqual(len(paragraphs), 3)
        for paragraph in paragraphs:
            self.assertTrue(paragraph["comparison_eligible"])
            self.assertFalse(paragraph["inside_table"])
            self.assertIsNone(paragraph["represented_by_table_id"])
            self.assertEqual(paragraph["layout_table_id"], table["element_id"])
        self.assertEqual(document["statistics"]["prose_layout_tables"], 1)
        self.assertEqual(document["statistics"]["prose_layout_table_paragraphs"], 3)

    def test_data_table_keeps_paragraphs_as_table_text(self):
        cells = []
        for number in range(1, 20):
            cells += [f"AT {number} Abschnitt", str(number + 3)]
        document = _model(_raw(cells))
        table = next(e for e in document["elements"] if e["element_type"] == "table")
        self.assertEqual(table["table_layout"]["kind"], "data")
        self.assertTrue(table["comparison_eligible"])
        for paragraph in (e for e in document["elements"] if e["element_type"] != "table"):
            self.assertFalse(paragraph["comparison_eligible"])
            self.assertEqual(paragraph["represented_by_table_id"], table["element_id"])
            self.assertNotIn("layout_table_id", paragraph)


if __name__ == "__main__":
    unittest.main()
