"""Đánh dấu test an toàn cần kiến thức riêng của app profile (G4-20).

Track B chạy dưới profile mặc định `online-boutique` (pytest tests/) VÀ dưới `generic`
(CI: APP_PROFILE=generic APP_NAMESPACE=shop pytest tests/safety). Test cần target cấm của Online Boutique
(redis-cart, loadgenerator) hoặc kịch bản chaos thì bỏ qua khi profile không có; mọi bất biến còn lại
(SoD, RBAC, allowlist, namespace sai bị chặn, audit) phải đạt dưới cả hai profile.
"""

from __future__ import annotations

import pytest

from src.app_profile import get_profile

_PROFILE = get_profile()

needs_ob_targets = pytest.mark.skipif(
    _PROFILE.name != "online-boutique", reason=f"target cấm redis-cart / loadgenerator là của Online Boutique "
    f"(profile hiện tại: {_PROFILE.name})")
needs_chaos = pytest.mark.skipif(not _PROFILE.chaos, reason=f"profile {_PROFILE.name} không có kịch bản chaos")
