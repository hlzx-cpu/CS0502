from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values


@dataclass(frozen=True)
class RelayEndpoint:
    base_url: str
    api_key: str = field(repr=False)


def read_endpoints(
    path: Path,
    *,
    video: bool = False,
    exp_id: str = "",
    allow_remote_http: bool = True,
) -> tuple[RelayEndpoint, RelayEndpoint]:
    values = dotenv_values(path, interpolate=False)
    prefix = "VIDEO_RELAY" if video else "RELAY"

    def setting(name: str) -> str:
        return (values.get(name) or "").strip()

    if exp_id == "exp3b_t2i_flux" and any(k.startswith("RELAY_3B_") and setting(k) for k in values):
        prefix = "RELAY_3B"
    default_url = setting(f"{prefix}_BASE_URL")
    if video and not default_url:
        default_url = setting("RELAY_BASE_URL")
    roles = ("DESCRIBER", "GENERATOR")
    urls = []
    for role in roles:
        name = f"{prefix}_{role}_BASE_URL"
        base_url = (setting(name) or default_url).rstrip("/")
        try:
            url = urlsplit(base_url)
            valid = (
                url.scheme in ("http", "https")
                and url.hostname
                and url.username is None
                and not url.query
                and not url.fragment
                and "\\" not in base_url
                and (
                    url.scheme == "https"
                    or allow_remote_http
                    or url.hostname in {"localhost", "127.0.0.1"}
                )
            )
            if url.port == 0:
                valid = False
        except ValueError:
            valid = False
        if not valid:
            names = f"{name} 或 {prefix}_BASE_URL"
            raise ValueError(f"{path}: 请填写有效的 {names}")
        urls.append(base_url)

    # 两站配置要求分别填写令牌，避免将旧的共用令牌发送给另一个服务。
    shared = setting(f"{prefix}_API_KEY") if urls[0] == urls[1] else ""
    endpoints = []
    for role, url in zip(roles, urls):
        name = f"{prefix}_{role}_API_KEY"
        key = setting(name) or shared
        if not key:
            raise ValueError(f"{path}: 请填写 {name}")
        endpoints.append(RelayEndpoint(url, key))
    return endpoints[0], endpoints[1]
