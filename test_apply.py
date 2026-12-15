import tempfile
import unittest
from pathlib import Path

from application_server import send_batch


class ApplicationTests(unittest.TestCase):
    def test_cap_duplicate_and_ambiguous_outcome(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder) / "ledger.sqlite3"
            sent = []

            def deliver(draft):
                sent.append(draft["url"])
                if "uncertain" in draft["url"]:
                    raise TimeoutError()

            def draft(name):
                return dict(url="https://example.com/" + name, recipient="jobs@example.com",
                            subject="Application", body="My application", verified=True)

            first, second, uncertain = map(draft, ("first", "second", "uncertain"))
            self.assertEqual([row["status"] for row in send_batch(ledger, deliver, [first, second], 1)],
                             ["sent"])
            self.assertEqual([row["status"] for row in send_batch(ledger, deliver, [first, uncertain, second], 3)],
                             ["sent", "uncertain", "sent"])
            self.assertEqual([row["status"] for row in send_batch(ledger, deliver, [uncertain], 1)],
                             ["uncertain"])
            self.assertEqual(sent, [first["url"], uncertain["url"], second["url"]])

    def test_validates_selected_batch_before_delivery(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                send_batch(Path(folder) / "ledger", self.fail, [
                    dict(url="https://example.com/job", recipient="jobs@example.com",
                         subject="Application", body="My application", verified=False)
                ], 1)
