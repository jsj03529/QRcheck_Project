"""로컬 실행 완료 로그에 브라우저로 열 수 있는 주소를 표시한다."""
import logging
from .qr import phone_base_url, LocalAddressUnavailable


class LocalLinksFilter(logging.Filter):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings

    def filter(self, record: logging.LogRecord) -> bool:
        if (not isinstance(record.msg, str) or not record.msg.startswith("Uvicorn running on %s://")
                or not isinstance(record.args, tuple) or len(record.args) != 3):
            return True
        scheme, host, port = record.args
        if host not in {"0.0.0.0", "::", "127.0.0.1", "localhost", "::1"}:
            return True
        local_host = "[::1]" if ":" in host else "127.0.0.1"
        local_base = f"{scheme}://{local_host}:{port}"
        lines = ["Server ready. Stop with Ctrl+C.",
                 f"PC QR:    {local_base}/admin/qr.html",
                 f"PC admin: {local_base}/admin/"]
        try:
            phone_base = phone_base_url(self.settings, local_base)
            lines.append(f"Phone:    {phone_base} (scan the PC QR to check in)")
            if self.settings.auto_local_address:
                lines.append("Local QR address refreshes automatically when the network changes.")
        except LocalAddressUnavailable:
            lines.append("Phone: connect this computer to Wi-Fi to prepare the QR address.")
        record.msg, record.args = "\n".join(lines), ()
        # Uvicorn의 컬러 출력도 같은 주소를 사용한다.
        record.color_message = record.msg
        return True


def configure_console_links(settings) -> None:
    logger = logging.getLogger("uvicorn.error")
    for previous in list(logger.filters):
        if isinstance(previous, LocalLinksFilter):
            logger.removeFilter(previous)
    if settings.dev_mode:
        logger.addFilter(LocalLinksFilter(settings))
