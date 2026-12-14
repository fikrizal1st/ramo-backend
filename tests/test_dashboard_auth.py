import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import psycopg2

from api import (
    AUTH_TOKEN_TTL_SECONDS,
    _create_access_token,
    _decode_access_token,
    _hash_password,
    _verify_password,
    app,
)


class FakeCursor:
    def __init__(self, users):
        self.users = users
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params):
        if query.lstrip().startswith("INSERT"):
            username, email, password_hash = params
            if any(
                user["email"] == email or user["username"] == username
                for user in self.users.values()
            ):
                raise psycopg2.IntegrityError("duplicate account")
            user_id = len(self.users) + 1
            self.users[user_id] = {
                "id": user_id,
                "username": username,
                "email": email,
                "password_hash": password_hash,
            }
            self.result = {
                key: self.users[user_id][key] for key in ("id", "username", "email")
            }
            return

        if "WHERE email = %s" in query:
            user = next(
                (item for item in self.users.values() if item["email"] == params[0]),
                None,
            )
            if user is not None:
                self.result = user
            return

        user_id = params[0]
        user = self.users.get(user_id)
        if user is not None:
            self.result = {key: user[key] for key in ("id", "username", "email")}

    def fetchone(self):
        return self.result


class FakeConnection:
    def __init__(self, users):
        self.users = users

    def cursor(self, **_):
        return FakeCursor(self.users)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class DashboardAuthTests(unittest.TestCase):
    def test_password_hash_verifies_only_matching_password(self):
        password_hash = _hash_password("safe-password-123")

        self.assertTrue(_verify_password("safe-password-123", password_hash))
        self.assertFalse(_verify_password("different-password", password_hash))

    def test_access_token_round_trips_user_id(self):
        secret = b"test-secret-that-is-at-least-32-bytes"
        token = _create_access_token(42, secret)

        self.assertEqual(_decode_access_token(token, secret), 42)

    def test_access_token_rejects_bad_signature(self):
        token = _create_access_token(42, b"test-secret-that-is-at-least-32-bytes")

        with self.assertRaises(HTTPException):
            _decode_access_token(token, b"a-different-secret-at-least-32-bytes")

    def test_access_token_expires_after_one_hour(self):
        secret = b"test-secret-that-is-at-least-32-bytes"
        with patch("api.time.time", return_value=1000):
            token = _create_access_token(42, secret)

        with patch("api.time.time", return_value=1000 + AUTH_TOKEN_TTL_SECONDS + 1):
            with self.assertRaises(HTTPException):
                _decode_access_token(token, secret)

    def test_register_login_and_authenticate_dashboard_account(self):
        users = {}
        secret = "a-random-secret-with-at-least-32-characters"
        with patch.dict(os.environ, {"AUTH_SECRET_KEY": secret}), patch(
            "api.get_db_conn", side_effect=lambda: FakeConnection(users)
        ):
            client = TestClient(app)
            register_response = client.post(
                "/api/auth/register",
                json={
                    "username": "dashboard-user",
                    "email": "USER@example.com",
                    "password": "safe-password-123",
                },
            )
            login_response = client.post(
                "/api/auth/login",
                json={"email": "user@example.com", "password": "safe-password-123"},
            )
            access_token = login_response.json()["access_token"]
            current_user_response = client.get(
                "/api/auth/me",
                headers={"Authorization": "Bearer {}".format(access_token)},
            )

        self.assertEqual(register_response.status_code, 201)
        self.assertEqual(register_response.json()["email"], "user@example.com")
        self.assertNotIn("password_hash", register_response.json())
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.json()["token_type"], "bearer")
        self.assertEqual(current_user_response.status_code, 200)
        self.assertEqual(
            current_user_response.json()["id"], register_response.json()["id"]
        )

    def test_dashboard_endpoint_rejects_missing_token(self):
        response = TestClient(app).get("/api/dashboard")

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
