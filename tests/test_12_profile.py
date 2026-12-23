"""Lab 28: profile, password change, avatar upload.

Run: pytest tests/test_12_profile.py
"""
import os
import struct
import uuid
import zlib
from pathlib import Path

import pytest

from tests.conftest import PASSWORD, sign_up

MB = 1_000_000


def png(width: int = 1, height: int = 1) -> bytes:
    """A real PNG picture, made by hand: red pixels."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


# A real 2 x 2 JPEG picture (632 bytes). Every JPEG file starts with ff d8 ff.
JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300100b0c0e0c0a100e0d0e1211101318281a181616183123"
    "251d283a333d3c3933383740485c4e404457453738506d51575f626768673e4d71797064785c656763ffdb0043011112"
    "121815182f1a1a2f63423842636363636363636363636363636363636363636363636363636363636363636363636363"
    "6363636363636363636363636363ffc00011080002000203012200021101031101ffc4001f0000010501010101010100"
    "000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d010203000411051221"
    "31410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a"
    "434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a9293949596979899"
    "9aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1"
    "f2f3f4f5f6f7f8f9faffc4001f0100030101010101010101010000000000000102030405060708090a0bffc400b51100"
    "020102040403040705040400010277000102031104052131061241510761711322328108144291a1b1c109233352f015"
    "6272d10a162434e125f11718191a262728292a35363738393a434445464748494a535455565758595a63646566676869"
    "6a737475767778797a82838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4"
    "c5c6c7c8c9cad2d3d4d5d6d7d8d9dae2e3e4e5e6e7e8e9eaf2f3f4f5f6f7f8f9faffda000c03010002110311003f00c5"
    "a28a2bcb3ef0ffd9"
)


@pytest.fixture
def user(client):
    person = sign_up(client)
    assert person.headers, "POST /users or POST /auth/token does not work yet"
    return person


def me(client, person) -> dict:
    r = client.get("/users/me", headers=person.headers)
    assert r.status_code == 200, r.text
    return r.json()


def upload(client, person, data: bytes, filename="me.png", content_type="image/png"):
    return client.post("/users/me/avatar", files={"file": (filename, data, content_type)}, headers=person.headers)


def avatar_url(client, person, data: bytes) -> str:
    r = upload(client, person, data)
    assert r.status_code == 200, f"POST /users/me/avatar gave {r.status_code}: {r.text}"
    assert r.json().get("avatar_url"), f"UserOut needs avatar_url: {r.json()}"
    return r.json()["avatar_url"]


# ---- Part A: PATCH /users/me -------------------------------------------------

def test_patch_bio_and_display_name(client, user):
    r = client.patch("/users/me", json={"bio": "I sell bikes", "display_name": "Aida"}, headers=user.headers)
    assert r.status_code == 200, f"PATCH /users/me gave {r.status_code}: {r.text}"
    assert r.json()["bio"] == "I sell bikes" and r.json()["display_name"] == "Aida"
    assert me(client, user)["bio"] == "I sell bikes", "the bio must be saved in the database"


def test_new_user_has_no_bio_and_no_avatar(client, user):
    body = me(client, user)
    assert "bio" in body and body["bio"] is None, f"UserOut needs bio (None for a new user): {body}"
    assert "avatar_url" in body and body["avatar_url"] is None, f"UserOut needs avatar_url (None for a new user): {body}"


def test_patch_only_changes_what_was_sent(client, user):
    client.patch("/users/me", json={"bio": "first"}, headers=user.headers)
    r = client.patch("/users/me", json={"display_name": "New name"}, headers=user.headers)
    assert r.status_code == 200, r.text
    assert r.json()["bio"] == "first", "a PATCH without bio must keep the old bio"


@pytest.mark.parametrize("body", [{"role": "admin"}, {"name": "someone"}, {"password": "12345678abc"}])
def test_patch_cannot_change_name_role_or_password(client, user, body):
    r = client.patch("/users/me", json=body, headers=user.headers)
    assert r.status_code == 422, f"PATCH /users/me with {body} gave {r.status_code}: ProfilePatch needs extra=\"forbid\""


def test_bio_too_long_is_422(client, user):
    assert client.patch("/users/me", json={"bio": "x" * 201}, headers=user.headers).status_code == 422


def test_patch_without_token_is_401(client):
    assert client.patch("/users/me", json={"bio": "hi"}).status_code == 401


# ---- Part B: password ----------------------------------------------------------

def change_password(client, person, old, new):
    return client.post("/users/me/password", json={"old_password": old, "new_password": new}, headers=person.headers)


def test_change_password(client, user):
    r = change_password(client, user, PASSWORD, "new-password-2026")
    assert r.status_code == 204, f"POST /users/me/password gave {r.status_code}: {r.text}"
    old = client.post("/auth/token", data={"username": user.name, "password": PASSWORD})
    new = client.post("/auth/token", data={"username": user.name, "password": "new-password-2026"})
    assert old.status_code == 401, "the old password must stop working"
    assert new.status_code == 200, "the new password must work"


def test_wrong_old_password_is_403(client, user):
    r = change_password(client, user, "not-my-password", "new-password-2026")
    assert r.status_code == 403, f"a wrong old password gave {r.status_code}"
    login = client.post("/auth/token", data={"username": user.name, "password": PASSWORD})
    assert login.status_code == 200, "after a 403 the password must stay the same"


def test_short_new_password_is_422(client, user):
    assert change_password(client, user, PASSWORD, "short").status_code == 422


def test_password_change_closes_refresh_tokens(client):
    name = "u" + uuid.uuid4().hex[:8]
    client.post("/users", json={"name": name, "password": PASSWORD})
    tokens = client.post("/auth/token", data={"username": name, "password": PASSWORD}).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    r = client.post("/users/me/password", json={"old_password": PASSWORD, "new_password": "new-password-2026"}, headers=headers)
    assert r.status_code == 204, r.text
    r = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401, "after a password change the old refresh tokens must stop working"


# ---- Part C and D: avatar ------------------------------------------------------

def test_upload_png_avatar(client, user):
    r = upload(client, user, png())
    assert r.status_code == 200, f"POST /users/me/avatar gave {r.status_code}: {r.text}"
    assert r.json()["avatar_url"] == f"/users/{r.json()['id']}/avatar", f"avatar_url is wrong: {r.json()}"


def test_upload_jpeg_avatar(client, user):
    r = upload(client, user, JPEG, "me.jpg", "image/jpeg")
    assert r.status_code == 200, f"a JPEG avatar gave {r.status_code}: {r.text}"


def test_get_avatar_gives_the_same_bytes(client, user):
    picture = png(3, 2)
    url = avatar_url(client, user, picture)
    r = client.get(url, headers=user.headers)
    assert r.status_code == 200, f"GET {url} gave {r.status_code}"
    assert r.content == picture, "GET avatar must give back the file that was uploaded"


def test_new_avatar_replaces_old(client, user):
    upload(client, user, png(1, 1))
    second = png(2, 2)
    url = avatar_url(client, user, second)
    assert client.get(url, headers=user.headers).content == second


def test_big_file_is_413(client, user):
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * MB
    r = upload(client, user, big)
    assert r.status_code == 413, f"a file over 1 MB gave {r.status_code}"
    assert me(client, user)["avatar_url"] is None, "a rejected file must not become the avatar"


def test_text_file_is_415(client, user):
    r = upload(client, user, b"print('hello')", "hack.py", "text/x-python")
    assert r.status_code == 415, f"a .py file gave {r.status_code}"


def test_content_type_is_not_trusted(client, user):
    """The client says image/png and me.png, but the bytes are text."""
    r = upload(client, user, b"<html>not a picture</html>", "me.png", "image/png")
    assert r.status_code == 415, f"text sent as image/png gave {r.status_code}: check the first bytes of the file"


def test_upload_without_file_is_422(client, user):
    assert client.post("/users/me/avatar", headers=user.headers).status_code == 422


def test_upload_without_token_is_401(client):
    assert client.post("/users/me/avatar", files={"file": ("me.png", png(), "image/png")}).status_code == 401


def test_avatar_needs_a_token(client, user):
    url = avatar_url(client, user, png())
    assert client.get(url).status_code == 401, "only logged-in users may see avatars"


def test_other_user_can_see_avatar(client, user):
    url = avatar_url(client, user, png())
    other = sign_up(client)
    assert client.get(url, headers=other.headers).status_code == 200


def test_no_avatar_is_404(client, user):
    user_id = me(client, user)["id"]
    assert client.get(f"/users/{user_id}/avatar", headers=user.headers).status_code == 404
    assert client.get("/users/999999/avatar", headers=user.headers).status_code == 404


def test_server_picks_the_file_name(client, user):
    uploads = Path(os.environ["UPLOAD_DIR"])        # conftest.py sets it to test_uploads/
    avatar_url(client, user, png())
    upload(client, user, png(), "../../evil.png")
    names = [p.name for p in uploads.rglob("*")]
    assert names, "no files in test_uploads/: save avatars under settings.upload_dir"
    assert "evil.png" not in names, "never save under the client's file name"
    assert not (uploads.parent / "evil.png").exists()
