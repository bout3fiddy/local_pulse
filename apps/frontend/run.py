#!/usr/bin/env python3
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "apps.frontend.main:app",
        host="0.0.0.0",  # nosec B104 - binding to all interfaces is intentional for container deployment
        port=int(os.environ.get("PORT", 8080)),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
