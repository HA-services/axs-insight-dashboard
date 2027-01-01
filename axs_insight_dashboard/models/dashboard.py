import base64
import io
import json
import secrets
import zipfile

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from . import tools

THEMES = [('light', 'Light'), ('dark', 'Dark'), ('custom', 'Custom')]
NUMBER_FORMATS = [('short', 'Short (1.2K, 3.4M)'), ('indian', 'Indian (1.2 L, 3.4 Cr)'),
                  ('exact', 'Exact (1,234,567.89)'), ('colombian', 'Colombian (1.234.567,89)')]
PALETTES = {
    'ocean': '#2563eb,#0ea5e9,#14b8a6,#6366f1,#f59e0b,#ef4444',
    'forest': '#15803d,#65a30d,#0d9488,#ca8a04,#b45309,#4d7c0f',
    'sunset': '#ea580c,#f59e0b,#e11d48,#db2777,#9333ea,#facc15',
    'corporate': '#1e3a8a,#475569,#0f766e,#b91c1c,#a16207,#7c3aed',
    'pastel': '#93c5fd,#86efac,#fcd34d,#f9a8d4,#c4b5fd,#fdba74',
    'mono': '#0f172a,#334155,#64748b,#94a3b8,#cbd5e1,#e2e8f0',
}
PALETTE_CHOICES = [('ocean', 'Ocean'), ('forest', 'Forest'), ('sunset', 'Sunset'), ('corporate', 'Corporate'),
                   ('pastel', 'Pastel'), ('mono', 'Monochrome'), ('custom', 'Custom')]
EXPORT_VERSION = 1


class AxiDashboard(models.Model):
    _name = 'axi.dashboard'
    _description = 'Insight Dashboard'
    _inherit = ['mail.thread']
    _order = 'sequence, name, id'

    name = fields.Char(required=True, translate=True, tracking=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(translate=True)
    company_id = fields.Many2one('res.company', string='Company',
                                 help='Leave empty to show the dashboard in every company.')
    user_id = fields.Many2one('res.users', string='Owner', default=lambda self: self.env.user, required=True,
                              tracking=True)
    visibility = fields.Selection([('private', 'Owner and editors'), ('groups', 'Selected groups'),
                                   ('all', 'All dashboard users')], default='all', required=True, tracking=True)
    viewer_group_ids = fields.Many2many('res.groups', 'axi_dashboard_viewer_group_rel', 'dashboard_id', 'group_id',
                                        string='Viewer Groups', help='Groups that can open the dashboard.')
    editor_group_ids = fields.Many2many('res.groups', 'axi_dashboard_editor_group_rel', 'dashboard_id', 'group_id',
                                        string='Editor Groups', help='Groups that can change the dashboard.')
    editor_user_ids = fields.Many2many('res.users', 'axi_dashboard_editor_user_rel', 'dashboard_id', 'user_id',
                                       string='Editors')
    favorite_user_ids = fields.Many2many('res.users', 'axi_dashboard_favorite_rel', 'dashboard_id', 'user_id',
                                         string='Favorite of', copy=False)
    is_favorite = fields.Boolean(compute='_compute_is_favorite', inverse='_inverse_is_favorite', string='Favorite')
    can_edit = fields.Boolean(compute='_compute_can_edit', search='_search_can_edit')
    item_ids = fields.One2many('axi.item', 'dashboard_id', string='Items', copy=True)
    item_count = fields.Integer(compute='_compute_item_count')
    filter_ids = fields.One2many('axi.filter', 'dashboard_id', string='Filters', copy=True)

    theme = fields.Selection(THEMES, default='light', required=True)
    background_color = fields.Char(default='#f4f6fa')
    card_color = fields.Char(default='#ffffff')
    text_color = fields.Char(default='#1f2937')
    palette = fields.Selection(PALETTE_CHOICES, default='ocean', required=True)
    palette_colors = fields.Char(default=PALETTES['ocean'], help='Six colors separated by commas.')
    number_format = fields.Selection(NUMBER_FORMATS, default='short', required=True)
    date_preset = fields.Selection([('all', 'All Time')] + tools.PRESETS + [('custom', 'Custom Range')],
                                   string='Default Period', default='all', required=True)
    date_start = fields.Date(string='From')
    date_end = fields.Date(string='To')
    refresh_interval = fields.Integer(string='Auto Refresh (seconds)', default=0,
                                      help='Reload the data of the dashboard at this interval. 0 turns it off.')

    menu_parent_id = fields.Many2one('ir.ui.menu', string='Menu Under',
                                     help='Show the dashboard as a menu under this menu. Leave empty for a new '
                                          'app in the main menu.')
    show_in_menu = fields.Boolean(string='Show in Menu')
    menu_sequence = fields.Integer(default=50)
    menu_icon = fields.Binary(string='App Icon', help='Icon of the app when the dashboard is a main menu.')
    menu_id = fields.Many2one('ir.ui.menu', readonly=True, copy=False)
    action_id = fields.Many2one('ir.actions.client', readonly=True, copy=False)

    share_active = fields.Boolean(string='Public Link', copy=False, tracking=True)
    share_token = fields.Char(copy=False, readonly=True, groups='base.group_user')
    share_user_id = fields.Many2one('res.users', string='Show Data As', copy=False,
                                    help='The public page shows the data this user can see. Defaults to the owner.')
    share_expiry = fields.Date(string='Link Expires', copy=False)
    share_url = fields.Char(compute='_compute_share_url', string='Public URL')
    embed_code = fields.Text(compute='_compute_share_url', string='Embed Code')

    _refresh_positive = models.Constraint(
        'CHECK(refresh_interval >= 0)',
        'The refresh interval cannot be negative.',
    )

    # ------------------------------------------------------------------ computes

    @api.depends('favorite_user_ids')
    @api.depends_context('uid')
    def _compute_is_favorite(self):
        for dashboard in self:
            dashboard.is_favorite = self.env.user in dashboard.favorite_user_ids

    def _inverse_is_favorite(self):
        for dashboard in self:
            # any reader may mark a dashboard as favorite; only the favorite list changes
            command = [(4 if dashboard.is_favorite else 3, self.env.uid)]
            dashboard.sudo().favorite_user_ids = command

    @api.depends_context('uid')
    def _compute_can_edit(self):
        for dashboard in self:
            dashboard.can_edit = dashboard._is_editor()

    def _search_can_edit(self, operator, value):
        user = self.env.user
        if user.has_group('axs_insight_dashboard.group_axi_manager'):
            domain = []
        else:
            domain = ['|', '|', ('user_id', '=', user.id), ('editor_user_ids', 'in', [user.id]),
                      ('editor_group_ids', 'in', user.all_group_ids.ids)]
        if tools.positive(operator, value):
            return domain
        return [('id', 'not in', self.search(domain).ids)] if domain else [('id', '=', 0)]

    def _compute_item_count(self):
        counts = dict(tools_count(self.env['axi.item'], [('dashboard_id', 'in', self.ids)], 'dashboard_id'))
        for dashboard in self:
            dashboard.item_count = counts.get(dashboard.id, 0)

    @api.depends('share_active', 'share_token')
    def _compute_share_url(self):
        base = tools.get_param(self.env, 'web.base.url', '')
        for dashboard in self:
            token = dashboard.sudo().share_token
            if dashboard.share_active and token:
                url = '%s/axi/share/%s' % (base, token)
                dashboard.share_url = url
                dashboard.embed_code = ('<iframe src="%s?embed=1" style="width: 100%%; height: 800px; border: 0;" '
                                        'loading="lazy"></iframe>' % url)
            else:
                dashboard.share_url = False
                dashboard.embed_code = False

    # ------------------------------------------------------------------ access

    def _is_editor(self):
        self.ensure_one()
        user = self.env.user
        if self.env.su or user.has_group('axs_insight_dashboard.group_axi_manager'):
            return True
        return bool(self.user_id == user or user in self.editor_user_ids
                    or (self.editor_group_ids & user.all_group_ids))

    def _check_editor(self):
        for dashboard in self:
            if not dashboard._is_editor():
                raise AccessError(_('You cannot change the dashboard "%s".', dashboard.name))

    # ------------------------------------------------------------------ crud

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('palette') and vals['palette'] != 'custom' and not vals.get('palette_colors'):
                vals['palette_colors'] = PALETTES[vals['palette']]
        dashboards = super().create(vals_list)
        dashboards.filtered('show_in_menu')._sync_menu()
        return dashboards

    def write(self, vals):
        protected = set(vals) - {'is_favorite', 'favorite_user_ids'}
        if protected and not self.env.su:
            self._check_editor()
        if vals.get('palette') and vals['palette'] != 'custom' and 'palette_colors' not in vals:
            vals['palette_colors'] = PALETTES[vals['palette']]
        result = super().write(vals)
        if {'show_in_menu', 'menu_parent_id', 'menu_sequence', 'name', 'menu_icon', 'visibility',
                'viewer_group_ids', 'active'} & set(vals):
            self._sync_menu()
        return result

    def unlink(self):
        self._check_editor()
        menus = self.mapped('menu_id')
        actions = self.mapped('action_id')
        result = super().unlink()
        menus.sudo().unlink()
        actions.sudo().unlink()
        return result

    def copy(self, default=None):
        default = dict(default or {})
        dashboards = self.env['axi.dashboard']
        for dashboard in self:
            values = dict(default)
            values.setdefault('name', _('%s (copy)', dashboard.name))
            values.setdefault('user_id', self.env.uid)
            dashboards |= super(AxiDashboard, dashboard).copy(values)
        return dashboards

    @api.onchange('palette')
    def _onchange_palette(self):
        if self.palette and self.palette != 'custom':
            self.palette_colors = PALETTES[self.palette]

    @api.onchange('theme')
    def _onchange_theme(self):
        if self.theme == 'dark':
            self.update({'background_color': '#0f172a', 'card_color': '#1e293b', 'text_color': '#e2e8f0'})
        elif self.theme == 'light':
            self.update({'background_color': '#f4f6fa', 'card_color': '#ffffff', 'text_color': '#1f2937'})

    @api.constrains('palette_colors')
    def _check_palette(self):
        import re
        for dashboard in self:
            colors = [c.strip() for c in (dashboard.palette_colors or '').split(',') if c.strip()]
            if not colors or any(not re.fullmatch(r'#[0-9a-fA-F]{6}', c) for c in colors):
                raise UserError(_('Use colors such as #2563eb separated by commas.'))

    @api.constrains('date_preset', 'date_start', 'date_end')
    def _check_dates(self):
        for dashboard in self:
            if dashboard.date_start and dashboard.date_end and dashboard.date_start > dashboard.date_end:
                raise UserError(_('The period of %s ends before it starts.', dashboard.name))

    # ------------------------------------------------------------------ menu

    def _sync_menu(self):
        for dashboard in self.sudo():
            if not dashboard.show_in_menu or not dashboard.active:
                dashboard.menu_id.unlink()
                continue
            if not dashboard.action_id:
                dashboard.action_id = self.env['ir.actions.client'].create({
                    'name': dashboard.name, 'tag': 'axi_dashboard', 'params': {'dashboard_id': dashboard.id}})
            else:
                dashboard.action_id.write({'name': dashboard.name, 'params': {'dashboard_id': dashboard.id}})
            groups = self.env.ref('axs_insight_dashboard.group_axi_user')
            if dashboard.visibility == 'groups' and dashboard.viewer_group_ids:
                groups = dashboard.viewer_group_ids
            values = {
                'name': dashboard.name,
                'parent_id': dashboard.menu_parent_id.id or False,
                'sequence': dashboard.menu_sequence,
                'action': 'ir.actions.client,%d' % dashboard.action_id.id,
                'group_ids': [(6, 0, groups.ids)],
            }
            if not dashboard.menu_parent_id:
                if dashboard.menu_icon:
                    values['web_icon_data'] = dashboard.menu_icon
                else:
                    values['web_icon'] = 'axs_insight_dashboard,static/description/icon.png'
            if dashboard.menu_id:
                dashboard.menu_id.write(values)
            else:
                dashboard.menu_id = self.env['ir.ui.menu'].create(values)

    # ------------------------------------------------------------------ actions

    def action_open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client', 'tag': 'axi_dashboard', 'name': self.name,
            'params': {'dashboard_id': self.id},
        }

    def action_copy(self):
        self.ensure_one()
        copy = self.copy()
        return copy.action_open()

    def action_share_regenerate(self):
        self._check_editor()
        for dashboard in self.sudo():
            dashboard.share_token = secrets.token_urlsafe(24)
        return True

    @api.onchange('share_active')
    def _onchange_share_active(self):
        if self.share_active and not self.share_user_id:
            self.share_user_id = self.user_id

    def _ensure_token(self):
        for dashboard in self.sudo().filtered(lambda d: d.share_active and not d.share_token):
            dashboard.share_token = secrets.token_urlsafe(24)

    @api.model
    def palette_from_logo(self, dashboard_id=None):
        """Six colors from the company logo, darkest first."""
        from PIL import Image
        logo = tools.binary_bytes(self.env.company.logo)
        if not logo:
            raise UserError(_('The company has no logo.'))
        image = Image.open(io.BytesIO(logo)).convert('RGBA')
        image.thumbnail((96, 96))
        counts = {}
        for r, g, b, a in image.getdata():
            if a < 128:
                continue
            if max(r, g, b) > 240 and min(r, g, b) > 225:
                continue  # background white
            key = (r // 24 * 24, g // 24 * 24, b // 24 * 24)
            counts[key] = counts.get(key, 0) + 1
        picked = []
        for color, _count in sorted(counts.items(), key=lambda kv: -kv[1]):
            if all(sum(abs(a - b) for a, b in zip(color, p)) > 90 for p in picked):
                picked.append(color)
            if len(picked) == 6:
                break
        if not picked:
            raise UserError(_('No colors could be read from the company logo.'))
        base = list(picked)
        while len(picked) < 6:
            r, g, b = base[len(picked) % len(base)]
            factor = 0.55 + 0.15 * (len(picked) // len(base))
            picked.append((int(r + (255 - r) * factor), int(g + (255 - g) * factor), int(b + (255 - b) * factor)))
        colors = ','.join('#%02x%02x%02x' % tuple(min(255, c) for c in color) for color in picked)
        if dashboard_id:
            dashboard = self.browse(dashboard_id)
            dashboard.write({'palette': 'custom', 'palette_colors': colors})
        return colors

    def action_palette_from_logo(self):
        self.ensure_one()
        self.palette_from_logo(self.id)
        return True

    # ------------------------------------------------------------------ client

    def _palette(self):
        return [c.strip() for c in (self.palette_colors or PALETTES['ocean']).split(',') if c.strip()]

    def _config(self):
        self.ensure_one()
        self._ensure_token()
        filters = []
        for flt in self.filter_ids:
            filters.append(flt._client_config())
        return {
            'id': self.id, 'name': self.name, 'description': self.description or '',
            'can_edit': self._is_editor(), 'is_favorite': self.is_favorite,
            'theme': self.theme, 'colors': {'background': self.background_color or '#f4f6fa',
                                            'card': self.card_color or '#ffffff',
                                            'text': self.text_color or '#1f2937'},
            'palette': self._palette(), 'number_format': self.number_format,
            'date_preset': self.date_preset,
            'date_start': self.date_start and self.date_start.isoformat() or False,
            'date_end': self.date_end and self.date_end.isoformat() or False,
            'refresh_interval': self.refresh_interval,
            'filters': filters,
            'share_url': self.share_url or False,
            'currency': {'symbol': self.env.company.currency_id.symbol,
                         'position': self.env.company.currency_id.position},
        }

    @api.model
    def get_dashboard(self, dashboard_id=False, state=None):
        """Everything the dashboard screen needs in one call: the list of dashboards, the configuration and
        the data of the chosen one, with the filters remembered for the user."""
        dashboards = self.search([])
        dashboard = self.browse(dashboard_id).exists() if dashboard_id else self.browse()
        if dashboard and dashboard not in dashboards:
            raise AccessError(_('You cannot open this dashboard.'))
        if not dashboard:
            favorites = dashboards.filtered('is_favorite')
            dashboard = (favorites or dashboards)[:1]
        listing = [{'id': d.id, 'name': d.name, 'favorite': d.is_favorite} for d in dashboards]
        result = {
            'dashboards': listing,
            'presets': [{'key': k, 'label': _(label)} for k, label in tools.PRESETS],
            'is_manager': self.env.user.has_group('axs_insight_dashboard.group_axi_manager'),
            'can_create': tools.can(self, 'create'),
            'ai': bool(self.env['axi.ai'].sudo()._provider_ready()),
        }
        if not dashboard:
            result['dashboard'] = False
            return result
        config = dashboard._config()
        saved = self.env['axi.user.state'].sudo().search(
            [('user_id', '=', self.env.uid), ('dashboard_id', '=', dashboard.id)], limit=1)
        if state is None:
            state = saved and json.loads(saved.state or '{}') or {}
        state = dashboard._clean_state(state)
        result.update({'dashboard': config, 'state': state,
                       'items': dashboard.item_ids._client_payloads(state)})
        return result

    def _clean_state(self, state):
        """Period and filter values, defaulting to the dashboard's settings."""
        state = dict(state or {})
        period = state.get('period') or {'preset': self.date_preset,
                                         'start': self.date_start and self.date_start.isoformat() or False,
                                         'end': self.date_end and self.date_end.isoformat() or False}
        if period.get('preset') not in tools.PRESET_KEYS + ['all', 'custom']:
            period = {'preset': 'all'}
        values = {}
        valid = {str(f.id) for f in self.filter_ids}
        for key, value in (state.get('filters') or {}).items():
            if str(key) in valid and value:
                values[str(key)] = value if isinstance(value, list) else [value]
        if not state.get('filters'):
            for flt in self.filter_ids:
                default = flt._default_values()
                if default:
                    values[str(flt.id)] = default
        return {'period': period, 'filters': values}

    def get_items(self, item_ids, state, drills=None, pages=None):
        """Data of some items of the dashboard for the given period, filters, drill paths and list pages."""
        self.ensure_one()
        state = self._clean_state(state)
        items = self.env['axi.item'].browse(item_ids).exists().filtered(lambda i: i.dashboard_id == self)
        return items._client_payloads(state, drills=drills or {}, pages=pages or {})

    def save_state(self, state):
        """Remember the period and filters of the user for this dashboard."""
        self.ensure_one()
        state = self._clean_state(state)
        State = self.env['axi.user.state'].sudo()
        saved = State.search([('user_id', '=', self.env.uid), ('dashboard_id', '=', self.id)], limit=1)
        if saved:
            saved.state = json.dumps(state)
        else:
            State.create({'user_id': self.env.uid, 'dashboard_id': self.id, 'state': json.dumps(state)})
        return True

    def save_default_state(self, state):
        """Make the current period and filters the defaults of the dashboard."""
        self.ensure_one()
        self._check_editor()
        state = self._clean_state(state)
        period = state['period']
        self.write({'date_preset': period.get('preset') or 'all',
                    'date_start': period.get('start') or False, 'date_end': period.get('end') or False})
        for flt in self.filter_ids:
            flt.default_value = json.dumps(state['filters'].get(str(flt.id)) or [])
        return True

    def save_layout(self, layout):
        """Order and sizes of the items: a list of {id, width, height}."""
        self.ensure_one()
        self._check_editor()
        items = {item.id: item for item in self.item_ids}
        for sequence, entry in enumerate(layout):
            item = items.get(entry.get('id'))
            if not item:
                continue
            values = {'sequence': (sequence + 1) * 10}
            if str(entry.get('width')) in dict(self.env['axi.item']._fields['width'].selection):
                values['width'] = str(entry['width'])
            if str(entry.get('height')) in dict(self.env['axi.item']._fields['height'].selection):
                values['height'] = str(entry['height'])
            item.write(values)
        return True

    @api.model
    def last_created(self):
        return self.search([('create_uid', '=', self.env.uid)], order='id desc', limit=1).id

    def toggle_favorite(self):
        """Readers may mark a dashboard as favorite: only their own entry of the favorite list changes."""
        self.ensure_one()
        favorite = self.env.user in self.favorite_user_ids
        self.sudo().favorite_user_ids = [(3 if favorite else 4, self.env.uid)]
        return not favorite

    # ------------------------------------------------------------------ export and import

    def _export_data(self, with_files=False):
        self.ensure_one()
        files = {}
        data = {
            'format': 'axs_insight_dashboard', 'version': EXPORT_VERSION,
            'dashboard': {
                'name': self.name, 'description': self.description or '', 'theme': self.theme,
                'background_color': self.background_color, 'card_color': self.card_color,
                'text_color': self.text_color, 'palette': self.palette, 'palette_colors': self.palette_colors,
                'number_format': self.number_format, 'date_preset': self.date_preset,
                'date_start': self.date_start and self.date_start.isoformat() or False,
                'date_end': self.date_end and self.date_end.isoformat() or False,
                'refresh_interval': self.refresh_interval, 'visibility': self.visibility,
                'viewer_groups': _xmlids(self.viewer_group_ids), 'editor_groups': _xmlids(self.editor_group_ids),
            },
            'filters': [f._export_data() for f in self.filter_ids],
            'items': [i._export_data(files if with_files else None) for i in self.item_ids],
        }
        return data, files

    def action_export_json(self):
        self.ensure_one()
        data, _files = self._export_data()
        content = json.dumps(data, indent=2, ensure_ascii=False).encode()
        return self._download(content, '%s.json' % self._file_name(), 'application/json')

    def action_export_zip(self):
        self.ensure_one()
        data, files = self._export_data(with_files=True)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('dashboard.json', json.dumps(data, indent=2, ensure_ascii=False))
            for name, content in files.items():
                archive.writestr('files/%s' % name, content)
        return self._download(buffer.getvalue(), '%s.zip' % self._file_name(), 'application/zip')

    def _file_name(self):
        import re
        return re.sub(r'[^\w-]+', '_', self.name or 'dashboard').strip('_') or 'dashboard'

    def _download(self, content, name, mimetype):
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': content, 'mimetype': mimetype,
            'res_model': self._name, 'res_id': self.id,
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%d?download=true' % attachment.id,
                'target': 'self'}

    @api.model
    def _import_data(self, data, files=None, name=None):
        """Create a dashboard from exported data; returns (dashboard, list of warnings)."""
        if not isinstance(data, dict) or data.get('format') != 'axs_insight_dashboard':
            raise UserError(_('This file is not an exported AXSync dashboard.'))
        if int(data.get('version') or 0) > EXPORT_VERSION:
            raise UserError(_('This file was exported by a newer version of the module.'))
        head = data.get('dashboard') or {}
        warnings = []
        values = {key: head.get(key) for key in (
            'description', 'theme', 'background_color', 'card_color', 'text_color', 'palette', 'palette_colors',
            'number_format', 'date_preset', 'refresh_interval', 'visibility') if head.get(key) not in (None, '')}
        for key in ('date_start', 'date_end'):
            if head.get(key):
                values[key] = head[key]
        if values.get('theme') not in dict(THEMES):
            values.pop('theme', None)
        if values.get('palette') not in dict(PALETTE_CHOICES):
            values.pop('palette', None)
        if values.get('number_format') not in dict(NUMBER_FORMATS):
            values.pop('number_format', None)
        if values.get('date_preset') not in tools.PRESET_KEYS + ['all', 'custom']:
            values.pop('date_preset', None)
        if values.get('visibility') not in ('private', 'groups', 'all'):
            values.pop('visibility', None)
        values['name'] = name or head.get('name') or _('Imported Dashboard')
        values['viewer_group_ids'] = [(6, 0, _refs(self.env, head.get('viewer_groups'), warnings))]
        values['editor_group_ids'] = [(6, 0, _refs(self.env, head.get('editor_groups'), warnings))]
        dashboard = self.create(values)
        filters = {}
        for entry in data.get('filters') or []:
            flt = self.env['axi.filter']._import_data(dashboard, entry, warnings)
            if flt:
                filters[entry.get('key')] = flt
        for entry in data.get('items') or []:
            self.env['axi.item']._import_data(dashboard, entry, files or {}, warnings)
        return dashboard, warnings

    # ------------------------------------------------------------------ pdf

    def export_pdf(self, cards, title=None):
        """PDF of the dashboard from card images drawn in the browser: [{name, width, image}]."""
        self.ensure_one()
        clean = []
        for card in cards[:80]:
            image = card.get('image') or ''
            if not image.startswith('data:image/png;base64,'):
                continue
            width = str(card.get('width') or '12')
            clean.append({'name': card.get('name') or '', 'image': image,
                          'width': width if width in ('2', '3', '4', '6', '8', '12') else '12'})
        if not clean:
            raise UserError(_('There is nothing to print.'))
        data = {'title': title or self.name, 'cards': clean,
                'printed': fields.Datetime.context_timestamp(self, fields.Datetime.now()).strftime('%Y-%m-%d %H:%M')}
        pdf, _kind = self.env['ir.actions.report']._render_qweb_pdf(
            'axs_insight_dashboard.action_report_dashboard', self.ids, data=data)
        name = '%s.pdf' % (self._file_name() if not title else title)
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': pdf, 'mimetype': 'application/pdf', 'res_model': self._name, 'res_id': self.id})
        return '/web/content/%d?download=true' % attachment.id


def _xmlids(records):
    if not records:
        return []
    data = records.sudo().get_external_id()
    return [data[r.id] for r in records if data.get(r.id)]


def _refs(env, xmlids, warnings):
    ids = []
    for xmlid in xmlids or []:
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            ids.append(record.id)
        else:
            warnings.append(_('Group %s was not found.', xmlid))
    return ids


def tools_count(model, domain, fname):
    """(value id, count) pairs of a many2one grouping, on every version."""
    groups = tools.read_groups(model, domain, [(fname, None)], ['__count'])
    return [(g.keys[0][0], g.values[0]) for g in groups]


class AxiUserState(models.Model):
    _name = 'axi.user.state'
    _description = 'Insight Dashboard: remembered filters'

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade', index=True)
    dashboard_id = fields.Many2one('axi.dashboard', required=True, ondelete='cascade', index=True)
    state = fields.Text()

    _user_dashboard_unique = models.Constraint(
        'UNIQUE(user_id, dashboard_id)',
        'Filters are remembered once per dashboard.',
    )
