# -*- coding: utf-8 -*-
"""Never uninstall this module alone: without it the platform's old task AI
would answer again. Uninstall Project AI (woow_ai_task) instead, which
removes it too; uninstalling the platform also removes it, with the old task
AI.

The guard sits in ``button_uninstall`` (Apps, the uninstall wizard,
``button_immediate_uninstall``): an uninstall hook is too late, Odoo has
committed the "to remove" state before it runs, and a raise there would
break every later registry load."""

from odoo import models
from odoo.exceptions import UserError

from . import HAS_PLATFORM_SESSION
from .legacy import LEGACY_CRONS, PARKED_PARAM, SESSION_MODEL

BRIDGE = 'woow_ai_task_paas'
# selecting one of these with the bridge is fine: the bridge goes with them
SIDES = {'woow_ai_task', 'woow_paas_platform'}


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    def _register_hook(self):
        super()._register_hook()
        if not HAS_PLATFORM_SESSION and self.sudo().search_count([
                ('name', '=', BRIDGE), ('state', 'in', ('installed', 'to install', 'to upgrade'))]):
            self._woow_project_ai_paas_check_retirement()

    def _woow_project_ai_paas_check_retirement(self):
        """Retirement is not a migration. Refuse ambiguous ownership without changing data."""
        env = self.env
        params = env['ir.config_parameter'].sudo()
        env.cr.execute("SELECT to_regclass('woow_paas_platform_agent_session')")
        table = env.cr.fetchone()[0]
        crons = LEGACY_CRONS + tuple(
            name.replace('woow_paas_platform.', 'woow_paas_legacy_agent.') for name in LEGACY_CRONS)
        if (SESSION_MODEL in env or table
                or env['ir.model'].sudo().search_count([('model', '=', SESSION_MODEL)], limit=1)
                or any(env.ref(name, raise_if_not_found=False) for name in crons)
                or params.get_param(PARKED_PARAM)
                or params.get_param('woow_ai_task_paas.pending_session_bridge_install')):
            raise RuntimeError('Project AI PaaS: legacy session or cron state remains. '
                               'Verify retirement before loading the bridge.')

    def button_uninstall(self):
        names = set(self.mapped('name'))
        if BRIDGE in names and not names & SIDES and self.search_count(
                [('name', '=', 'woow_ai_task'), ('state', 'in', ('installed', 'to upgrade'))]):
            raise UserError(self.env._(
                '"Project AI - PaaS" cannot be uninstalled alone: uninstall "Project AI" (woow_ai_task), which '
                'removes it too. Removing it alone would bring the old task AI back.'))
        return super().button_uninstall()
