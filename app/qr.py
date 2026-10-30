"""관리자 표시와 CLI가 동일한 출석 URL을 사용한다."""
import socket
from ipaddress import ip_address
from urllib.parse import urlparse, urlunparse

from .tokens import session_token


class LocalAddressUnavailable(RuntimeError):
    pass


def current_lan_ipv4() -> str:
    # UDP connect로 OS의 기본 경로를 조회한다. 데이터는 전송하지 않는다.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("1.1.1.1", 80))
            address = probe.getsockname()[0]
        parsed = ip_address(address)
        if parsed.is_loopback or parsed.is_unspecified or parsed.is_link_local:
            raise ValueError("No LAN address")
        return address
    except (OSError, ValueError) as error:
        raise LocalAddressUnavailable("컴퓨터의 네트워크 연결을 확인해 주세요.") from error


def phone_base_url(settings, request_base: str = "") -> str:
    base = (settings.public_base_url or request_base).rstrip("/")
    if not base:
        raise ValueError("PUBLIC_BASE_URL 또는 --base에 휴대폰에서 접속할 주소를 설정해 주세요.")
    url = urlparse(base)
    if settings.auto_local_address and settings.dev_mode and url.scheme == "http":
        try:
            local = ip_address(url.hostname).is_private
        except ValueError:
            local = url.hostname == "localhost"
        # 직접 설정한 공개 도메인과 HTTPS 배포 주소는 그대로 사용한다.
        if local:
            address = current_lan_ipv4()
            netloc = f"{address}:{url.port}" if url.port else address
            base = urlunparse(url._replace(netloc=netloc)).rstrip("/")
    return base


def checkin_url(settings, session, request_base: str = "") -> str:
    base = phone_base_url(settings, request_base)
    return f"{base}/c?t={session_token(settings.qr_secret, session.id, session.date)}"


def is_loopback_url(url: str) -> bool:
    return urlparse(url).hostname in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
