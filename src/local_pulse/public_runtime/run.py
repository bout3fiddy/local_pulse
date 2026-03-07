#!/usr/bin/env python3
import uvicorn

from local_pulse.shared.settings import settings

if __name__ == "__main__":
    uvicorn.run(
        "local_pulse.public_runtime.main:app",
        host=settings.resolve_host("0.0.0.0"),  # nosec B104 - binding to all interfaces is intentional for container deployment
        port=settings.resolve_port(8080),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
