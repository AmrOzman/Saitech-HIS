"""Centralized ORM model registry so Alembic & Base.metadata discover all 6 schemas."""

from app.modules.accountant import models as accountant_models  # noqa: F401
from app.modules.core import models as core_models  # noqa: F401
from app.modules.his import models as his_models  # noqa: F401
from app.modules.hr import models as hr_models  # noqa: F401
from app.modules.lis import models as lis_models  # noqa: F401
from app.modules.pharmacy import models as pharmacy_models  # noqa: F401
from app.shared.base_model import Base  # noqa: F401
