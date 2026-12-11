import unittest
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from mywhoosh import Client


def response(status_code, data=None, text=""):
    result = Mock(status_code=status_code, text=text)
    result.json.return_value = data
    return result


class ClientAuthenticationTests(unittest.TestCase):
    def test_refreshes_tokens_and_retries_after_unauthorized_response(self):
        with TemporaryDirectory() as token_dir:
            client = Client(token_dir, email="user@example.com", password="secret")
            client._token = "expired-token"
            client._refresh_token_value = "old-refresh-token"
            client._session = Mock()
            client._session.post.side_effect = [
                response(401, text="expired"),
                response(
                    200,
                    {"data": {"results": [], "totalPages": 1}},
                ),
            ]
            client._session.get.return_value = response(
                200,
                {
                    "AccessToken": "new-token",
                    "RefreshToken": "new-refresh-token",
                },
            )

            self.assertEqual(client.get_activities(), [])

            calls = client._session.post.call_args_list
            self.assertEqual(len(calls), 2)
            self.assertEqual(
                calls[0].kwargs["headers"]["Authorization"],
                "Bearer expired-token",
            )
            self.assertEqual(
                calls[1].kwargs["headers"]["Authorization"],
                "Bearer new-token",
            )
            client._session.get.assert_called_once()
            self.assertEqual(
                client._session.get.call_args.kwargs["headers"]["Authorization"],
                "Bearer old-refresh-token",
            )
            self.assertEqual(client._token, "new-token")
            self.assertEqual(client._refresh_token_value, "new-refresh-token")

            restored_client = Client(token_dir)
            self.assertTrue(restored_client.resume())
            self.assertEqual(restored_client._refresh_token_value, "new-refresh-token")

    def test_falls_back_to_login_when_refresh_token_is_rejected(self):
        client = Client(email="user@example.com", password="secret")
        client._token = "expired-token"
        client._refresh_token_value = "expired-refresh-token"
        client._session = Mock()
        client._session.get.return_value = response(401, text="expired")
        client._session.post.side_effect = [
            response(401, text="expired"),
            response(200, {"Success": True, "AccessToken": "new-token"}),
            response(200, {"data": {"results": [], "totalPages": 1}}),
        ]

        self.assertEqual(client.get_activities(), [])

        self.assertEqual(client._session.post.call_count, 3)
        self.assertEqual(client._token, "new-token")

    def test_unauthorized_without_credentials_fails_without_retry(self):
        client = Client()
        client._token = "expired-token"
        client._session = Mock()
        client._session.post.return_value = response(401, text="expired")

        with self.assertRaisesRegex(ConnectionError, "credentials are required"):
            client.get_activities()

        client._session.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
