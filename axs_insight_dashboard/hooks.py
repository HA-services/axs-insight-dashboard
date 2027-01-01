def uninstall_hook(env):
    """Remove what the module created at run time: dashboard menus, their actions and exported files."""
    dashboards = env['axi.dashboard'].with_context(active_test=False).search([])
    dashboards.mapped('menu_id').unlink()
    dashboards.mapped('action_id').unlink()
    env['ir.actions.client'].search([('tag', '=', 'axi_dashboard')]).filtered(
        lambda a: not a.get_external_id().get(a.id)).unlink()
    env['ir.attachment'].search([('res_model', 'like', 'axi.%')]).unlink()
