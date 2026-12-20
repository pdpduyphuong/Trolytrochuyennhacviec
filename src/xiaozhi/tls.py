"""Chứng chỉ CA cho HTTPS — đặc biệt trên Android (PLAN GĐ 14).

Máy Android không có file CA của hệ thống như PC (`/etc/ssl/certs`) trong khi
OpenSSL của Python chỉ đọc đường dẫn compile sẵn → mọi kết nối HTTPS của
`urllib` bị từ chối với `[SSL: CERTIFICATE_VERIFY_FAILED]` (lỗi khi tải model).

Trong APK đã có `certifi` + `cacert.pem` (p4a tự cài cùng `requests`, đã kiểm
chứng trong `libpybundle.so`) — việc duy nhất cần làm là trỏ
`SSL_CERT_FILE`/`REQUESTS_CA_BUNDLE` vào file đó TRƯỚC khi mở kết nối HTTPS
(urllib/ssl đọc env này lúc tạo SSLContext).
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

# Android 14+ chuyển CA sang APEX; bản cũ nằm ở /system.
SYSTEM_CA_DIRS = (
    "/apex/com.android.conscrypt/cacerts",
    "/system/etc/security/cacerts",
)


def setup_ca_bundle() -> str | None:
    """Trỏ env HTTPS tới certifi (hoặc CA hệ thống Android nếu thiếu certifi).

    - `SSL_CERT_FILE`: urllib / ssl.create_default_context() đọc;
    - `REQUESTS_CA_BUNDLE`: requests ưu tiên env này (chat/STT/list_models).
    Idempotent (setdefault): gọi bao nhiêu lần cũng được. Trả về đường dẫn
    đã dùng, None nếu không tìm thấy gì (giữ nguyên trạng thái cũ).
    """
    try:
        import certifi

        path = certifi.where()
        if os.path.isfile(path):
            os.environ.setdefault("SSL_CERT_FILE", path)
            os.environ.setdefault("REQUESTS_CA_BUNDLE", path)
            return path
        log.debug("certifi.where() khong ton tai: %s", path)
    except Exception as exc:  # certifi thieu/khong doc duoc -> thu CA he thong
        log.debug("certifi khong dung duoc: %s", exc)
    for d in SYSTEM_CA_DIRS:
        if os.path.isdir(d):
            os.environ.setdefault("SSL_CERT_DIR", d)
            return d
    return None


def https_context():
    """SSLContext cho urllib (tai model): cafile tuong minh = certifi.

    Khac viec chi set SSL_CERT_FILE (env co the khong duoc doc dung tren may
    Android), truyen context= vao urlopen de ro rang dung CA nao — cung loai
    nhung loi SSL CERTIFICATE_VERIFY_FAILED con lai (GD 14).
    """
    import ssl

    try:
        import certifi

        path = certifi.where()
        if os.path.isfile(path):
            return ssl.create_default_context(cafile=path)
        log.debug("certifi.where() khong ton tai: %s", path)
    except Exception as exc:
        log.debug("khong dung duoc certifi cho context: %s", exc)
    return ssl.create_default_context()  # doc SSL_CERT_FILE/SSL_CERT_DIR da setup
