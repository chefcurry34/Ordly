"""Tests for the local database and approval boundaries."""

import tempfile
import unittest
from pathlib import Path

from download_organizer.core.database import Repository


class RepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.repository = Repository(Path(self.temp_dir.name) / "data" / "organizer.sqlite3")
        self.repository.seed_taxonomy({"Learning": ["Books"], "Engineering": ["3D_Printing"]})
        self.addCleanup(self.repository.close)

    def test_new_category_suggestion_stays_inactive(self) -> None:
        suggestion_id = self.repository.suggest_category(
            "Hobbies", "Woodworking", "Several files appear to be woodworking plans."
        )

        self.assertEqual(self.repository.pending_suggestions()[0]["id"], suggestion_id)
        self.assertNotIn("Hobbies", self.repository.approved_taxonomy())

    def test_human_approval_activates_suggested_category(self) -> None:
        suggestion_id = self.repository.suggest_category("Hobbies", "Woodworking")

        self.repository.decide_suggestion(suggestion_id, approve=True)

        self.assertEqual(self.repository.approved_taxonomy()["Hobbies"], ["Woodworking"])
        self.assertEqual(self.repository.pending_suggestions(), [])

    def test_rejection_does_not_activate_suggestion(self) -> None:
        suggestion_id = self.repository.suggest_category("Temporary", "Unsorted")

        self.repository.decide_suggestion(suggestion_id, approve=False)

        self.assertNotIn("Temporary", self.repository.approved_taxonomy())
        self.assertEqual(self.repository.pending_suggestions(), [])

    def test_pending_suggestions_are_deduplicated_and_require_safe_names(self) -> None:
        suggestion = self.repository.suggest_category("Hobbies", "Woodworking")
        self.assertEqual(self.repository.suggest_category("hobbies", "WOODWORKING"), suggestion)
        with self.assertRaises(ValueError):
            self.repository.suggest_category("Hobbies", "../Woodworking")
        with self.assertRaises(ValueError):
            self.repository.suggest_tag("CON.txt")
        self.assertEqual(len(self.repository.pending_suggestions()), 1)

    def test_tag_suggestion_requires_explicit_approval(self) -> None:
        tag_id = self.repository.suggest_tag("Receipts")
        self.assertEqual(self.repository.suggest_tag("receipts"), tag_id)
        self.assertEqual(self.repository.approved_tags(), [])
        self.assertEqual(self.repository.pending_tag_suggestions()[0]["id"], tag_id)

        self.repository.decide_tag_suggestion(tag_id, approve=True)
        self.repository.decide_tag_suggestion(self.repository.suggest_tag("Draft"), approve=False)

        self.assertEqual(self.repository.approved_tags(), ["Receipts"])
        self.assertEqual(self.repository.pending_tag_suggestions(), [])

    def test_suggestions_can_be_approved_under_renamed_names(self) -> None:
        category_id = self.repository.suggest_category("Receipts", "Invoices")
        self.repository.decide_suggestion(
            category_id, approve=True, category_name="Finance", subcategory_name="Bills"
        )
        self.assertEqual(self.repository.approved_taxonomy()["Finance"], ["Bills"])

        tag_id = self.repository.suggest_tag("Needs sorting")
        self.repository.decide_tag_suggestion(tag_id, approve=True, name="Review")
        self.assertEqual(self.repository.approved_tags(), ["Review"])

    def test_renamed_suggestion_still_validates_safe_names(self) -> None:
        suggestion_id = self.repository.suggest_tag("Draft")
        with self.assertRaises(ValueError):
            self.repository.decide_tag_suggestion(suggestion_id, approve=True, name="../bad")
        with self.assertRaises(ValueError):
            self.repository.decide_tag_suggestion(suggestion_id, approve=True, name="")
        self.assertEqual(len(self.repository.pending_tag_suggestions()), 1)

    def test_taxonomy_loader_rejects_duplicate_keys_and_seed_is_atomic(self) -> None:
        path = Path(self.temp_dir.name) / "taxonomy.json"
        path.write_text('{"Learning": [], "Learning": ["Books"]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            self.repository.load_taxonomy(path)
        with self.assertRaisesRegex(ValueError, "Duplicate subcategory"):
            self.repository.seed_taxonomy({"Hobbies": [], "Media": ["Video", "video"]})
        self.assertNotIn("Hobbies", self.repository.approved_taxonomy())

    def test_correction_is_reused_for_matching_content(self) -> None:
        self.repository.save_correction("abc123", "Engineering", "3D_Printing")

        self.assertEqual(
            self.repository.find_correction("abc123"),
            {"category": "Engineering", "subcategory": "3D_Printing"},
        )
        self.assertIsNone(self.repository.find_correction("different-hash"))

    def test_correction_cannot_activate_unapproved_category(self) -> None:
        with self.assertRaisesRegex(ValueError, "approved category"):
            self.repository.save_correction("abc123", "Hobbies", "Woodworking")

    def test_repeated_category_only_correction_is_unique_and_most_recent_wins(self) -> None:
        self.repository.save_correction("hash", "Learning", None)
        self.repository.save_correction("hash", "Engineering", "3D_Printing")
        self.repository.save_correction("hash", "Learning", None)

        self.assertEqual(self.repository.find_correction("hash"), {
            "category": "Learning", "subcategory": None,
        })
        rows = self.repository.connection.execute(
            "SELECT COUNT(*) FROM corrections WHERE subcategory_id IS NULL"
        )
        self.assertEqual(rows.fetchone()[0], 1)

    def test_classification_requires_approved_pair_and_cannot_override_a_move(self) -> None:
        file_id = self.repository.add_file("/downloads/book.pdf", size_bytes=100)
        self.repository.record_classification(file_id, status="review", reason="Ambiguous PDF")
        with self.assertRaisesRegex(ValueError, "approved subcategory"):
            self.repository.record_classification(
                file_id, status="classified", category="Learning", subcategory="3D_Printing"
            )
        self.assertEqual(self.repository.pending_review()[0]["reason"], "Ambiguous PDF")
        self.repository.record_classification(
            file_id, status="classified", category="Learning", subcategory="Books"
        )
        self.assertEqual(self.repository.pending_review(), [])
        with self.repository.connection:
            self.repository.connection.execute(
                "UPDATE files SET status = 'moving' WHERE id = ?", (file_id,)
            )
        with self.assertRaisesRegex(ValueError, "Cannot transition"):
            self.repository.record_classification(file_id, status="review")

    def test_file_registration_does_not_move_or_classify(self) -> None:
        file_id = self.repository.add_file(
            "/downloads/report.pdf", size_bytes=100, media_type="application/pdf"
        )
        row = self.repository.connection.execute(
            "SELECT * FROM files WHERE id = ?", (file_id,)
        ).fetchone()

        self.assertEqual(row["source_path"], row["current_path"])
        self.assertEqual(row["source_path"], "/downloads/report.pdf")
        self.assertEqual(row["status"], "discovered")
        self.assertIsNone(row["category_id"])


if __name__ == "__main__":
    unittest.main()
