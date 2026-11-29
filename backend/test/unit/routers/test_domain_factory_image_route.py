from __future__ import annotations

import pytest
from fastapi import HTTPException

from server.routers import domain_factory_router


@pytest.mark.asyncio
async def test_domain_factory_image_route_rejects_path_traversal():
    with pytest.raises(HTTPException) as exc:
        await domain_factory_router.get_domain_factory_image("../etc/passwd", current_user=None)
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_domain_factory_image_route_rejects_foreign_prefix():
    with pytest.raises(HTTPException) as exc:
        await domain_factory_router.get_domain_factory_image("kb_other/kb-images/a.png", current_user=None)
    assert exc.value.status_code == 400
