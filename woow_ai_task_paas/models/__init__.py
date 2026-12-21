# -*- coding: utf-8 -*-
from odoo.addons.woow_paas_platform import models as platform_models

# Odoo builds inherited models before hooks run. Only extend a session
# declared by the platform itself, never recreate it on a retired platform.
HAS_PLATFORM_SESSION = hasattr(platform_models, 'agent_session')

from . import legacy
if HAS_PLATFORM_SESSION:
    from . import agent_session
from . import cloud_service
from . import ir_http
from . import ir_module
from . import project_project
from . import project_task
from . import workspace_access
