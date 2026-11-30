from httpx import AsyncClient
import pytest

from api.core.config import settings

EUI_DOMAIN = settings.eui_email_domain


def _valid_register_payload(email: str | None = None) -> dict[str, str]:
    return {
        "full_name": "Kareem Yasser",
        "email": email or f"kareem@{EUI_DOMAIN}",
        "password": "Password123",
        "password_confirm": "Password123",
    }


async def test_register_success_sets_httponly_cookie_and_returns_user(
    client: AsyncClient,
) -> None:
    resp = await client.post("/auth/register", json=_valid_register_payload())
    assert resp.status_code == 201
    body = resp.json()
    assert body["full_name"] == "Kareem Yasser"
    assert body["email"] == f"kareem@{EUI_DOMAIN}"
    assert "password" not in body
    assert "password_hash" not in body

    set_cookie = resp.headers.get("set-cookie", "")
    assert f"{settings.cookie_name}=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()
    assert "Max-Age=86400" in set_cookie


async def test_register_duplicate_email_returns_409(client: AsyncClient) -> None:
    first = await client.post("/auth/register", json=_valid_register_payload())
    assert first.status_code == 201

    second = await client.post("/auth/register", json=_valid_register_payload())
    assert second.status_code == 409
    assert "detail" in second.json()


async def test_register_student_subdomain_returns_201(client: AsyncClient) -> None:
    student_email = f"22-101100@students.{EUI_DOMAIN}"
    resp = await client.post(
        "/auth/register",
        json=_valid_register_payload(email=student_email),
    )
    assert resp.status_code == 201
    assert resp.json()["email"] == student_email


async def test_register_invalid_domain_returns_400(client: AsyncClient) -> None:
    resp = await client.post(
        "/auth/register",
        json=_valid_register_payload(email="student@gmail.com"),
    )
    assert resp.status_code == 400
    assert EUI_DOMAIN in resp.json()["detail"]


@pytest.mark.parametrize(
    ("password", "confirm"),
    [
        ("Pass1", "Pass1"),
        ("alllower123", "alllower123"),
        ("ALLUPPER123", "ALLUPPER123"),
        ("NoDigitsPass", "NoDigitsPass"),
        ("Password123", "Mismatch123"),
    ],
)
async def test_register_weak_password_returns_400(
    client: AsyncClient,
    password: str,
    confirm: str,
) -> None:
    payload = _valid_register_payload(email=f"weak.{password.lower()}@{EUI_DOMAIN}")
    payload["password"] = password
    payload["password_confirm"] = confirm

    resp = await client.post("/auth/register", json=payload)
    assert resp.status_code == 400
    assert "detail" in resp.json()


async def test_login_success_and_wrong_password_generic_error(
    client: AsyncClient,
) -> None:
    reg = await client.post("/auth/register", json=_valid_register_payload())
    assert reg.status_code == 201
    client.cookies.clear()

    wrong_pw = await client.post(
        "/auth/login",
        json={"email": f"kareem@{EUI_DOMAIN}", "password": "WrongPassword1"},
    )
    assert wrong_pw.status_code == 401
    assert wrong_pw.json() == {"detail": "Incorrect email or password"}

    unknown_email = await client.post(
        "/auth/login",
        json={"email": f"nobody@{EUI_DOMAIN}", "password": "Password123"},
    )
    assert unknown_email.status_code == 401
    assert unknown_email.json() == {"detail": "Incorrect email or password"}

    ok = await client.post(
        "/auth/login",
        json={"email": f"KAREEM@{EUI_DOMAIN}", "password": "Password123"},
    )
    assert ok.status_code == 200
    assert ok.json()["email"] == f"kareem@{EUI_DOMAIN}"
    assert "HttpOnly" in ok.headers.get("set-cookie", "")


async def test_me_with_and_without_cookie_and_logout(client: AsyncClient) -> None:
    unauth = await client.get("/auth/me")
    assert unauth.status_code == 401
    assert "detail" in unauth.json()

    reg = await client.post("/auth/register", json=_valid_register_payload())
    assert reg.status_code == 201

    me = await client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == f"kareem@{EUI_DOMAIN}"

    canvas_status = await client.get("/canvas/status")
    assert canvas_status.status_code == 200
    assert canvas_status.json()["connected"] is False

    logout = await client.post("/auth/logout")
    assert logout.status_code == 200

    after_logout = await client.get("/auth/me")
    assert after_logout.status_code == 401
