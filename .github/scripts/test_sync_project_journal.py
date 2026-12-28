import unittest

from sync_project_journal import branch_date, branch_message, md_cell, render_index, render_repository, short_sha


class JournalRenderingTests(unittest.TestCase):
    def test_markdown_cell_escapes_pipes_and_collapses_newlines(self):
        self.assertEqual(md_cell("alpha|beta\nsecond line"), r"alpha\|beta second line")

    def test_short_sha_handles_missing_and_long_values(self):
        self.assertEqual(short_sha("1234567890abcdef"), "1234567890ab")
        self.assertEqual(short_sha(None), "—")

    def test_branch_date_and_message_extract_nested_commit(self):
        branch = {"commit": {"sha": "a" * 40, "commit": {
            "committer": {"date": "2026-12-28T10:00:00Z"},
            "message": "Fix issue\n\nMore details",
        }}}
        self.assertEqual(branch_date(branch), "2026-12-28 10:00 UTC")
        self.assertEqual(branch_message(branch), "Fix issue")

    def test_repository_document_contains_metadata_not_source(self):
        repo = {"name": "sample", "full_name": "p8495p-star/sample", "private": True,
                "default_branch": "main", "pushed_at": "2026-12-28T10:00:00Z"}
        branches = [{"name": "main", "commit": {"sha": "a" * 40, "commit": {
            "committer": {"date": "2026-12-28T10:00:00Z"}, "message": "Initial commit"}}}]
        document = render_repository("Sample", repo, branches, [], [], [], "2026-12-28 10:00 UTC")
        self.assertIn("Default branch: main", document)
        self.assertIn("Initial commit", document)
        self.assertIn("Source files", document)
        self.assertNotIn("SECRET_VALUE", document)

    def test_index_contains_repo_row(self):
        index = render_index([{
            "label": "Sample", "repo_name": "sample",
            "repo_url": "https://github.com/p8495p-star/sample",
            "visibility": "private", "default_branch": "main",
            "head": "a" * 40, "branches": 1, "tags": 2, "releases": 3, "result": "OK",
        }], "2026-12-28 10:00 UTC")
        self.assertIn("[sample](https://github.com/p8495p-star/sample)", index)
        self.assertIn("1 | 2 | 3 | OK", index)


if __name__ == "__main__":
    unittest.main()
