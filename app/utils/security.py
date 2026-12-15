from urllib.parse import urljoin, urlparse

from flask import request


def is_safe_redirect_url(target):
    """Only allow redirects back to this host (prevents open redirects via ?next=)."""
    if not target or target.startswith("//") or "\\" in target:
        return False
    host_url = urlparse(request.host_url)
    redirect_url = urlparse(urljoin(request.host_url, target))
    return redirect_url.scheme in ("http", "https") and host_url.netloc == redirect_url.netloc
