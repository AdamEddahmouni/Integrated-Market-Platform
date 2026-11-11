"""Assistant service tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from market_platform_foundation.assistant.audit_store import AssistantAuditStore
from market_platform_foundation.assistant.service import AssistantResearchService, DEFAULT_PRINCIPAL_ID


class AssistantServiceTests(unittest.TestCase):
    def test_submit_prompt_abstains_with_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = AssistantAuditStore(Path(tmp))
            service = AssistantResearchService(store)
            conversation = service.create_conversation("Test", principal_id=DEFAULT_PRINCIPAL_ID)
            result = service.submit_prompt(
                conversation["conversation_id"],
                "What changed?",
                context_citations=({"ref": "as_of:2026", "kind": "as_of_time"},),
            )
            self.assertEqual(result["user_message"]["role"], "user")
            self.assertEqual(result["assistant_message"]["role"], "assistant")
            self.assertTrue(result["assistant_message"]["provenance"]["abstained"])

    def test_list_conversations_after_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = AssistantAuditStore(Path(tmp))
            service = AssistantResearchService(store)
            conversation = service.create_conversation("History test")
            service.submit_prompt(conversation["conversation_id"], "Hello")
            rows = service.list_conversations()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["message_count"], 2)


class AssistantProvenanceResponseAuditTests(unittest.TestCase):
    """The API response guard must not refuse the assistant's own usage counters.

    ``assistant.service._message_payload`` publishes ``tokens_prompt`` and
    ``tokens_completion`` as whole-number counters. The leak audit scans key
    names containing ``token``, so before these two names were allowlisted every
    assistant message read (and prompt response) returned 500
    ``UI_SECRET_LEAK_BLOCKED`` while a valid answer was stored.
    """

    @staticmethod
    def _guard():  # noqa: ANN205 - thin re-export for readability
        from market_platform_foundation.platform.security.leak_audit import (
            SecretLeakError,
            assert_no_secrets_in_payload,
        )

        return SecretLeakError, assert_no_secrets_in_payload

    def test_message_read_payload_passes_the_response_leak_audit(self) -> None:
        _, assert_no_secrets_in_payload = self._guard()
        with tempfile.TemporaryDirectory() as tmp:
            service = AssistantResearchService(AssistantAuditStore(Path(tmp)))
            conversation = service.create_conversation("Audit")
            service.submit_prompt(conversation["conversation_id"], "What changed?")
            payload = service.list_messages(conversation["conversation_id"])
            assistant = [row for row in payload["messages"] if row["role"] == "assistant"][-1]
            self.assertEqual(assistant["provenance"]["tokens_prompt"], 0)
            self.assertEqual(assistant["provenance"]["tokens_completion"], 0)
            assert_no_secrets_in_payload(payload)

    def test_prompt_response_payload_passes_the_response_leak_audit(self) -> None:
        _, assert_no_secrets_in_payload = self._guard()
        with tempfile.TemporaryDirectory() as tmp:
            service = AssistantResearchService(AssistantAuditStore(Path(tmp)))
            conversation = service.create_conversation("Audit")
            result = service.submit_prompt(conversation["conversation_id"], "What changed?")
            assert_no_secrets_in_payload(result)

    def test_a_credential_string_under_a_counter_name_is_still_blocked(self) -> None:
        SecretLeakError, assert_no_secrets_in_payload = self._guard()
        for key in ("tokens_prompt", "tokens_completion"):
            with self.subTest(key=key):
                with self.assertRaises(SecretLeakError):
                    assert_no_secrets_in_payload({"provenance": {key: "sk-live-0123456789"}})

    def test_a_fractional_counter_is_still_blocked(self) -> None:
        SecretLeakError, assert_no_secrets_in_payload = self._guard()
        for key in ("tokens_prompt", "tokens_completion"):
            with self.subTest(key=key):
                with self.assertRaises(SecretLeakError):
                    assert_no_secrets_in_payload({"provenance": {key: 1.5}})


class AssistantResponseGuardHttpTests(unittest.TestCase):
    """The message body must survive the API's own response guard, not just the audit function."""

    def test_messages_body_is_served_instead_of_500_ui_secret_leak_blocked(self) -> None:
        import http.client
        import json
        import threading
        from http.server import ThreadingHTTPServer

        from market_platform_foundation.ui_api.server import UiApiHandler

        with tempfile.TemporaryDirectory() as tmp:
            service = AssistantResearchService(AssistantAuditStore(Path(tmp)))
            conversation = service.create_conversation("HTTP")
            service.submit_prompt(conversation["conversation_id"], "What changed?")
            payload = service.list_messages(conversation["conversation_id"])

        class Handler(UiApiHandler):
            def do_GET(self) -> None:  # noqa: N802 - stdlib handler contract
                self._send_json(payload)

            def log_message(self, *_args: object) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
            connection.request("GET", "/assistant/conversations/test/messages")
            response = connection.getresponse()
            body = response.read().decode("utf-8")
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        self.assertEqual(response.status, 200)
        self.assertNotIn("UI_SECRET_LEAK_BLOCKED", body)
        self.assertEqual(json.loads(body)["messages"][-1]["provenance"]["tokens_prompt"], 0)


if __name__ == "__main__":
    unittest.main()
