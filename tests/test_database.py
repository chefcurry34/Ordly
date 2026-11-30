"""Tests for the local database and approval boundaries."""

from pathlib import Path
import tempfile
import unittest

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
