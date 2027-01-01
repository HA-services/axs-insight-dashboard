import io
import json
import zipfile

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models import tools
from ..models.ai import LANGUAGES, SIZES


class AxiBuildWizard(models.TransientModel):
    _name = 'axi.build.wizard'
    _description = 'Insight Dashboard: build from a description'

    mode = fields.Selection([('dashboard', 'New dashboard'), ('items', 'Add items')], default='dashboard',
                            required=True)
    dashboard_id = fields.Many2one('axi.dashboard', string='Dashboard')
    name = fields.Char(string='Dashboard Name', help='Empty lets the AI suggest a title.')
    prompt = fields.Text(string='Description',
                         help='For example: monthly sales revenue, top customers and quotations by salesperson.')
    model_ids = fields.Many2many('ir.model', string='Data', domain="[('transient', '=', False)]",
                                 help='Empty guesses the models from the description.')
    size = fields.Selection([('small', 'Small (6 to 8 items)'), ('medium', 'Medium (10 to 12 items)'),
                             ('large', 'Large (15 to 20 items)')], default='small', required=True)
    item_count = fields.Integer(string='Number of Items', default=3)
    types = fields.Selection([('any', 'Any type'), ('values', 'Tiles and KPIs'), ('charts', 'Charts'),
                              ('lists', 'Lists')], default='any', required=True, string='Item Types')
    use_ai = fields.Boolean(string='Use AI', default=lambda self: self.env['axi.ai'].sudo()._provider_ready())
    ai_ready = fields.Boolean(default=lambda self: self.env['axi.ai'].sudo()._provider_ready())
    result = fields.Text(readonly=True)

    def _count(self):
        if self.mode == 'items':
            return max(1, min(self.item_count or 1, 10))
        return SIZES[self.size][1 if self.use_ai else 0]

    def action_suggest_models(self):
        self.ensure_one()
        ids = self.env['axi.ai'].guess_models(self.prompt or '')
        if not ids:
            raise UserError(_('No model matches the description. Choose the data yourself.'))
        self.model_ids = [(6, 0, ids)]
        return self._reopen()

    def action_improve(self):
        self.ensure_one()
        self.prompt = self.env['axi.ai'].improve_prompt(self.prompt or '', self.model_ids.ids)
        return self._reopen()

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new', 'name': _('Build with AI') if self.use_ai else _('Quick Build')}

    def action_generate(self):
        self.ensure_one()
        if self.use_ai and not self.ai_ready:
            raise UserError(_('Set up an AI provider in the settings or turn off "Use AI".'))
        if self.use_ai and not (self.prompt or '').strip():
            raise UserError(_('Describe the dashboard.'))
        allowed = {'values': ['tile', 'kpi'], 'lists': ['list'],
                   'charts': ['line', 'area', 'bar', 'hbar', 'stacked', 'pie', 'doughnut', 'radar', 'funnel']
                   }.get(self.types)
        dashboard = self.dashboard_id if self.mode == 'items' else None
        if self.mode == 'items':
            if not dashboard:
                raise UserError(_('Choose the dashboard.'))
            dashboard._check_editor()
        dashboard, warnings = self.env['axi.ai'].generate(
            self.prompt or '', self.model_ids.ids, self._count(), dashboard=dashboard, name=self.name or None,
            use_ai=self.use_ai, allowed_types=allowed)
        if warnings:
            dashboard.message_post(body=_('Built with some items left out: %s', ' '.join(warnings)))
        return dashboard.action_open()


class AxiTemplateWizard(models.TransientModel):
    _name = 'axi.template.wizard'
    _description = 'Insight Dashboard: new from a template'

    template_id = fields.Many2one('axi.template', required=True, domain="[('available', '=', True)]")
    name = fields.Char(string='Dashboard Name')
    description = fields.Text(related='template_id.description')

    @api.onchange('template_id')
    def _onchange_template(self):
        self.name = self.template_id.name

    def action_create(self):
        self.ensure_one()
        dashboard, _warnings = self.template_id.create_dashboard(self.name or None)
        return dashboard.action_open()


class AxiImportWizard(models.TransientModel):
    _name = 'axi.import.wizard'
    _description = 'Insight Dashboard: import'

    file = fields.Binary(required=True)
    file_name = fields.Char()
    name = fields.Char(string='Dashboard Name', help='Empty keeps the name in the file.')
    warnings = fields.Text(readonly=True)
    dashboard_id = fields.Many2one('axi.dashboard', readonly=True)

    def action_import(self):
        self.ensure_one()
        content = tools.binary_bytes(self.file)
        files = {}
        try:
            if content[:2] == b'PK':
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    names = archive.namelist()
                    if 'dashboard.json' not in names:
                        raise UserError(_('The archive has no dashboard.json file.'))
                    data = json.loads(archive.read('dashboard.json').decode('utf-8'))
                    for name in names:
                        if name.startswith('files/') and not name.endswith('/'):
                            info = archive.getinfo(name)
                            if info.file_size > 50 * 1024 * 1024:
                                raise UserError(_('A file of the archive is too large.'))
                            files[name[len('files/'):]] = archive.read(name)
            else:
                data = json.loads(content.decode('utf-8-sig'))
        except (ValueError, zipfile.BadZipFile) as error:
            raise UserError(_('The file could not be read: %s', error)) from None
        dashboard, warnings = self.env['axi.dashboard']._import_data(data, files, self.name or None)
        self.write({'dashboard_id': dashboard.id, 'warnings': '\n'.join(warnings) or _('Everything was imported.')})
        if not warnings:
            return dashboard.action_open()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new', 'name': _('Import Result')}

    def action_open_dashboard(self):
        self.ensure_one()
        return self.dashboard_id.action_open()


class AxiCopyWizard(models.TransientModel):
    _name = 'axi.copy.wizard'
    _description = 'Insight Dashboard: copy or move items'

    item_ids = fields.Many2many('axi.item', required=True)
    dashboard_id = fields.Many2one('axi.dashboard', required=True, string='To Dashboard')
    move = fields.Boolean(string='Move Instead of Copy')

    def action_apply(self):
        self.ensure_one()
        self.item_ids.copy_to(self.dashboard_id.id, move=self.move)
        return self.dashboard_id.action_open()


class AxiSaveTemplateWizard(models.TransientModel):
    _name = 'axi.save.template.wizard'
    _description = 'Insight Dashboard: save as template'

    dashboard_id = fields.Many2one('axi.dashboard', required=True)
    name = fields.Char(required=True)

    def action_save(self):
        self.ensure_one()
        self.env['axi.template'].save_from_dashboard(self.dashboard_id.id, self.name)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Template saved'), 'type': 'success',
                           'message': _('"%s" is available in New from Template.', self.name),
                           'next': {'type': 'ir.actions.act_window_close'}}}


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    axi_ai_provider = fields.Selection([('openai', 'OpenAI'), ('anthropic', 'Anthropic'),
                                        ('gemini', 'Google Gemini'), ('compatible', 'OpenAI-compatible')],
                                       string='AI Provider', config_parameter='axs_insight_dashboard.ai_provider')
    axi_ai_api_key = fields.Char(string='API Key', config_parameter='axs_insight_dashboard.ai_api_key')
    axi_ai_model = fields.Char(string='AI Model', config_parameter='axs_insight_dashboard.ai_model',
                               help='Empty uses a default model of the provider.')
    axi_ai_base_url = fields.Char(string='API Address', config_parameter='axs_insight_dashboard.ai_base_url',
                                  help='Needed for OpenAI-compatible providers, for example '
                                       'http://localhost:11434/v1. Empty uses the provider default.')
    axi_ai_language = fields.Selection(LANGUAGES, string='Summary Language',
                                       config_parameter='axs_insight_dashboard.ai_language', default='en')
