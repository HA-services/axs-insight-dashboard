import base64
import datetime
import io
import json
import logging
import re

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import html2plaintext

from . import tools

_logger = logging.getLogger(__name__)

TYPES = [
    ('tile', 'Statistic Tile'), ('kpi', 'KPI with Target'), ('line', 'Line Chart'), ('area', 'Area Chart'),
    ('bar', 'Bar Chart'), ('hbar', 'Horizontal Bar Chart'), ('stacked', 'Stacked Bar Chart'),
    ('pie', 'Pie Chart'), ('doughnut', 'Doughnut Chart'), ('radar', 'Radar Chart'), ('funnel', 'Funnel'),
    ('list', 'List'), ('todo', 'To-Do List'), ('view', 'Odoo View'), ('iframe', 'Web Page'), ('text', 'Text'),
]
CHARTS = ('line', 'area', 'bar', 'hbar', 'stacked', 'pie', 'doughnut', 'radar', 'funnel')
VALUE_TYPES = ('tile', 'kpi')
DATA_TYPES = VALUE_TYPES + CHARTS + ('list',)
SOURCES = [('model', 'Odoo Records'), ('sql', 'SQL Query'), ('api', 'External API'), ('file', 'CSV or Excel File')]
AGGREGATES = [('count', 'Count'), ('sum', 'Sum'), ('avg', 'Average'), ('min', 'Minimum'), ('max', 'Maximum')]
INTERVALS = [('day', 'Day'), ('week', 'Week'), ('month', 'Month'), ('quarter', 'Quarter'), ('year', 'Year')]
ICONS = {
    # key: (label, Font Awesome, Material Symbols)
    'chart-bar': ('Bar chart', 'fa-bar-chart', 'bar_chart'), 'chart-line': ('Line chart', 'fa-line-chart', 'show_chart'),
    'chart-pie': ('Pie chart', 'fa-pie-chart', 'pie_chart'), 'money': ('Money', 'fa-money', 'payments'),
    'coins': ('Coins', 'fa-database', 'account_balance'), 'cart': ('Cart', 'fa-shopping-cart', 'shopping_cart'),
    'bag': ('Bag', 'fa-shopping-bag', 'shopping_bag'), 'invoice': ('Invoice', 'fa-file-text-o', 'receipt_long'),
    'bank': ('Bank', 'fa-university', 'account_balance'), 'card': ('Card', 'fa-credit-card', 'credit_card'),
    'users': ('People', 'fa-users', 'group'), 'user': ('Person', 'fa-user', 'person'),
    'handshake': ('Deal', 'fa-handshake-o', 'handshake'), 'star': ('Star', 'fa-star', 'star'),
    'trophy': ('Trophy', 'fa-trophy', 'trophy'), 'flag': ('Flag', 'fa-flag', 'flag'),
    'target': ('Target', 'fa-bullseye', 'my_location'), 'rocket': ('Rocket', 'fa-rocket', 'rocket_launch'),
    'truck': ('Truck', 'fa-truck', 'local_shipping'), 'box': ('Box', 'fa-archive', 'inventory_2'),
    'cubes': ('Stock', 'fa-cubes', 'widgets'), 'industry': ('Factory', 'fa-industry', 'factory'),
    'wrench': ('Tools', 'fa-wrench', 'build'), 'calendar': ('Calendar', 'fa-calendar', 'calendar_today'),
    'clock': ('Clock', 'fa-clock-o', 'schedule'), 'check': ('Done', 'fa-check-circle', 'check_circle'),
    'tasks': ('Tasks', 'fa-tasks', 'checklist'), 'list': ('List', 'fa-list', 'format_list_bulleted'),
    'envelope': ('Email', 'fa-envelope', 'mail'), 'phone': ('Phone', 'fa-phone', 'phone'),
    'comments': ('Chat', 'fa-comments', 'forum'), 'bell': ('Alert', 'fa-bell', 'notifications'),
    'warning': ('Warning', 'fa-exclamation-triangle', 'warning'), 'globe': ('Globe', 'fa-globe', 'public'),
    'building': ('Company', 'fa-building', 'business'), 'home': ('Home', 'fa-home', 'home'),
    'tag': ('Tag', 'fa-tag', 'sell'), 'percent': ('Percent', 'fa-percent', 'percent'),
    'arrow-up': ('Growth', 'fa-arrow-up', 'north_east'), 'arrow-down': ('Decline', 'fa-arrow-down', 'south_east'),
    'heart': ('Heart', 'fa-heart', 'favorite'), 'graduation': ('Training', 'fa-graduation-cap', 'school'),
    'briefcase': ('Work', 'fa-briefcase', 'work'), 'plane': ('Travel', 'fa-plane', 'flight'),
    'cog': ('Settings', 'fa-cog', 'settings'), 'lightbulb': ('Idea', 'fa-lightbulb-o', 'lightbulb'),
}
TILE_STYLES = [('card', 'Card'), ('accent', 'Accent Border'), ('filled', 'Filled'), ('icon_top', 'Large Icon'),
               ('minimal', 'Minimal'), ('gradient', 'Gradient')]
KPI_STYLES = [('bar', 'Progress Bar'), ('ring', 'Ring'), ('gauge', 'Gauge'), ('bullet', 'Bullet'),
              ('number', 'Number and Percentage')]
MAX_ROWS = 1000
LAYOUT_KEYS = {'sequence', 'width', 'height'}
SQL_TIMEOUT_MS = 15000


class AxiItem(models.Model):
    _name = 'axi.item'
    _description = 'Insight Dashboard Item'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    dashboard_id = fields.Many2one('axi.dashboard', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='dashboard_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    width = fields.Selection([('2', '1/6'), ('3', '1/4'), ('4', '1/3'), ('6', '1/2'), ('8', '2/3'), ('12', 'Full')],
                             default='4', required=True)
    height = fields.Selection([('1', 'Small'), ('2', 'Medium'), ('3', 'Large'), ('4', 'Extra Large')],
                              default='3', required=True)
    type = fields.Selection(TYPES, default='bar', required=True)
    description = fields.Char(translate=True, help='Shown as a tooltip next to the title.')

    source = fields.Selection(SOURCES, default='model', required=True, string='Data Source')
    model_id = fields.Many2one('ir.model', string='Model', ondelete='cascade',
                               domain="[('transient', '=', False)]")
    model_name = fields.Char(related='model_id.model', store=True, string='Model Name')
    domain = fields.Char(default='[]', string='Filter')
    date_field_id = fields.Many2one('ir.model.fields', string='Date Field', ondelete='set null',
                                    domain="[('model_id', '=', model_id), ('ttype', 'in', ('date', 'datetime')), "
                                           "('store', '=', True)]",
                                    help='Field used by the period of the dashboard.')
    period_mode = fields.Selection([('dashboard', 'Follow the dashboard'), ('own', 'Own period'),
                                    ('none', 'Ignore the period')], default='dashboard', required=True)
    own_period = fields.Selection(tools.PRESETS, string='Item Period', default='this_month')
    aggregate = fields.Selection(AGGREGATES, default='count', required=True)
    measure_field_id = fields.Many2one('ir.model.fields', string='Measure', ondelete='set null',
                                       domain="[('model_id', '=', model_id), "
                                              "('ttype', 'in', ('integer', 'float', 'monetary')), "
                                              "('store', '=', True)]")
    group_field_id = fields.Many2one('ir.model.fields', string='Group By', ondelete='set null',
                                     domain="[('model_id', '=', model_id), ('store', '=', True), ('ttype', 'in', "
                                            "('many2one', 'selection', 'char', 'boolean', 'date', 'datetime', "
                                            "'integer'))]")
    group_interval = fields.Selection(INTERVALS, default='month', string='Interval')
    subgroup_field_id = fields.Many2one('ir.model.fields', string='Series By', ondelete='set null',
                                        domain="[('model_id', '=', model_id), ('store', '=', True), ('ttype', 'in', "
                                               "('many2one', 'selection', 'char', 'boolean', 'date', 'datetime', "
                                               "'integer'))]")
    subgroup_interval = fields.Selection(INTERVALS, default='month', string='Series Interval')
    sort = fields.Selection([('natural', 'Natural order'), ('value_desc', 'Largest first'),
                             ('value_asc', 'Smallest first'), ('label_asc', 'Label A to Z'),
                             ('label_desc', 'Label Z to A')], default='natural', required=True)
    limit = fields.Integer(default=10, help='Number of groups shown. 0 shows all.')
    show_others = fields.Boolean(string='Group the Rest as Others')
    drill_ids = fields.One2many('axi.item.drill', 'item_id', string='Drill-Down Levels', copy=True)

    compare = fields.Selection([('none', 'None'), ('previous_period', 'Previous period'),
                                ('previous_year', 'Same period last year'), ('target', 'Target')],
                               default='none', required=True, string='Compare With')
    compare_display = fields.Selection([('percent', 'Change in %'), ('ratio', 'Ratio'),
                                        ('difference', 'Difference')], default='percent', required=True)
    lower_is_better = fields.Boolean(help='A decrease is shown in green.')
    target_text = fields.Char(string='Target', help='For example 12000, 50k, 2.5m, 3l (lakh) or 2cr (crore).')
    target = fields.Float(compute='_compute_target', store=True, string='Target Value')
    kpi_style = fields.Selection(KPI_STYLES, default='bar', required=True)
    tile_style = fields.Selection(TILE_STYLES, default='card', required=True)

    show_values = fields.Boolean(default=False, string='Show Values')
    show_legend = fields.Boolean(default=True, string='Show Legend')
    cumulative = fields.Boolean(help='Show running totals.')
    smooth = fields.Boolean(default=True, string='Smooth Lines')

    column_ids = fields.One2many('axi.item.column', 'item_id', string='Columns', copy=True)
    order_field_id = fields.Many2one('ir.model.fields', string='Order By', ondelete='set null',
                                     domain="[('model_id', '=', model_id), ('store', '=', True)]")
    order_desc = fields.Boolean(string='Descending', default=True)
    page_size = fields.Integer(default=10, string='Rows per Page')

    click_action = fields.Selection([('none', 'Nothing'), ('records', 'Open the records'),
                                     ('action', 'Open a menu action')], default='records', required=True,
                                    string='On Click')
    click_action_id = fields.Many2one('ir.actions.act_window', string='Action', ondelete='set null')

    color = fields.Char(help='Main color of the item, for example #2563eb. Empty uses the palette.')
    icon = fields.Selection([(key, value[0]) for key, value in ICONS.items()], default='chart-bar')
    icon_image = fields.Binary(string='Custom Icon', attachment=True)
    unit = fields.Selection([('none', 'Number'), ('monetary', 'Currency'), ('percent', 'Percentage'),
                             ('custom', 'Custom')], default='none', required=True)
    currency_id = fields.Many2one('res.currency', string='Currency')
    prefix = fields.Char()
    suffix = fields.Char()
    multiplier = fields.Float(default=1.0, help='Values are multiplied by this number, for example 0.001 to show '
                                                'thousands.')
    decimals = fields.Integer(default=-1, help='Digits after the decimal point. -1 chooses automatically.')
    number_format = fields.Selection([('dashboard', 'As the dashboard')] + [
        ('short', 'Short (1.2K)'), ('indian', 'Indian (1.2 L)'), ('exact', 'Exact'), ('colombian', 'Colombian')],
        default='dashboard', required=True)

    sql_query = fields.Text(string='SQL Query', help='A single SELECT query. You may use %(date_start)s, '
                                                     '%(date_end)s, %(uid)s and %(company_id)s.')
    api_url = fields.Char(string='API URL')
    api_method = fields.Selection([('get', 'GET'), ('post', 'POST')], default='get', string='Method')
    api_headers = fields.Text(string='Headers', groups='axs_insight_dashboard.group_axi_manager',
                              help='JSON object, for example {"Authorization": "Bearer ..."}. Only managers can '
                                   'read or change the headers.')
    api_body = fields.Text(string='Body', help='JSON body of a POST request.')
    api_path = fields.Char(string='Data Path', help='Path of the list in the answer, for example data.items.')
    file_data = fields.Binary(string='File', attachment=True)
    file_name = fields.Char()
    file_sheet = fields.Char(string='Sheet', help='Sheet of an Excel file. Empty uses the first sheet.')
    file_header = fields.Boolean(string='First Row is a Header', default=True)
    label_column = fields.Char(help='Column with the labels. Empty uses the first column.')
    value_columns = fields.Char(help='Columns with the values, separated by commas. Empty uses every numeric '
                                     'column.')
    sync_date = fields.Datetime(string='Last Read', readonly=True, copy=False)
    sync_rows = fields.Integer(string='Rows Read', readonly=True, copy=False)
    sync_error = fields.Char(string='Read Error', readonly=True, copy=False)

    iframe_url = fields.Char(string='Page URL')
    text_body = fields.Html(string='Text', translate=True)
    view_action_id = fields.Many2one('ir.actions.act_window', string='Odoo Action', ondelete='cascade')
    view_mode = fields.Selection([('list', 'List'), ('kanban', 'Kanban'), ('graph', 'Graph'), ('pivot', 'Pivot'),
                                  ('calendar', 'Calendar')], default='list', string='View')
    view_domain = fields.Text(string='View Filter', default='[]')
    view_context = fields.Text(string='View Context', default='{}')

    todo_layout = fields.Selection([('list', 'List'), ('kanban', 'Board')], default='list', string='To-Do Layout')
    todo_ids = fields.One2many('axi.todo', 'item_id', string='Tasks')

    alert_active = fields.Boolean(string='Goal Alert')
    alert_operator = fields.Selection([('below', 'Falls below'), ('above', 'Rises above')], default='below',
                                      string='Alert When')
    alert_value_text = fields.Char(string='Alert Value', help='Empty uses the target.')
    alert_user_ids = fields.Many2many('res.users', 'axi_item_alert_user_rel', 'item_id', 'user_id',
                                      string='Notify')
    alert_state = fields.Selection([('ok', 'Normal'), ('alert', 'Alert sent')], default='ok', readonly=True,
                                   copy=False)
    alert_date = fields.Datetime(readonly=True, copy=False)
    alert_last_value = fields.Float(readonly=True, copy=False)

    _limit_positive = models.Constraint(
        'CHECK("limit" >= 0)',
        'The number of groups cannot be negative.',
    )
    _page_size_positive = models.Constraint(
        'CHECK(page_size > 0 AND page_size <= 200)',
        'Rows per page must be between 1 and 200.',
    )

    # ------------------------------------------------------------------ computes and checks

    @api.depends('target_text')
    def _compute_target(self):
        for item in self:
            try:
                item.target = tools.parse_amount(item.target_text, self.env) or 0.0
            except UserError:
                item.target = 0.0

    @api.constrains('target_text', 'alert_value_text')
    def _check_amounts(self):
        for item in self:
            tools.parse_amount(item.target_text, self.env)
            tools.parse_amount(item.alert_value_text, self.env)

    @api.constrains('type', 'source', 'model_id', 'measure_field_id', 'aggregate', 'group_field_id',
                    'iframe_url', 'sql_query', 'api_url', 'view_action_id', 'domain', 'color')
    def _check_configuration(self):
        for item in self:
            if item.color and not re.fullmatch(r'#[0-9a-fA-F]{6}', item.color):
                raise ValidationError(_('Use a color such as #2563eb for %s.', item.name))
            if item.type == 'iframe':
                if not item.iframe_url or not re.match(r'https?://', item.iframe_url):
                    raise ValidationError(_('The web page of %s must start with http:// or https://.', item.name))
                continue
            if item.type == 'view' and not item.view_action_id:
                raise ValidationError(_('Choose the Odoo action shown by %s.', item.name))
            if item.type not in DATA_TYPES:
                continue
            if item.source == 'model':
                if not item.model_id:
                    raise ValidationError(_('Choose the model of %s.', item.name))
                if item.aggregate != 'count' and not item.measure_field_id:
                    raise ValidationError(_('Choose the measure of %s.', item.name))
                for field in (item.measure_field_id, item.group_field_id, item.subgroup_field_id,
                              item.date_field_id):
                    if field and field.model_id != item.model_id:
                        raise ValidationError(_('The fields of %s must belong to its model.', item.name))
                if item.type in CHARTS and not item.group_field_id:
                    raise ValidationError(_('Choose how %s is grouped.', item.name))
                tools.parse_domain(item.domain, self.env)
            elif item.source == 'sql':
                _check_sql(item.sql_query or '', self)
            elif item.source == 'api' and not re.match(r'https?://', item.api_url or ''):
                raise ValidationError(_('The API URL of %s must start with http:// or https://.', item.name))

    def _check_source_rights(self, vals_list):
        if self.env.su or self.env.user.has_group('axs_insight_dashboard.group_axi_manager'):
            return
        for vals in vals_list:
            if vals.get('source') in ('sql', 'api') or vals.get('sql_query') or vals.get('api_url'):
                raise AccessError(_('Only dashboard managers can use SQL queries and external APIs.'))
        # editors may still move and resize such items
        changed = set().union(*vals_list) - LAYOUT_KEYS if vals_list else set()
        if self and changed and any(item.source in ('sql', 'api') for item in self):
            raise AccessError(_('Only dashboard managers can change items that use SQL queries or external APIs.'))

    @api.onchange('model_id')
    def _onchange_model_id(self):
        for item in self:
            if item.measure_field_id.model_id != item.model_id:
                item.measure_field_id = False
            for name in ('group_field_id', 'subgroup_field_id', 'order_field_id'):
                if item[name].model_id != item.model_id:
                    item[name] = False
            if item.date_field_id.model_id != item.model_id:
                item.date_field_id = False
            if item.model_id and not item.date_field_id:
                item.date_field_id = item._default_date_field()

    def _default_date_field(self):
        Fields = self.env['ir.model.fields']
        for name in ('date_order', 'date', 'invoice_date', 'date_deadline', 'scheduled_date', 'date_start',
                     'create_date'):
            field = Fields.search([('model_id', '=', self.model_id.id), ('name', '=', name),
                                   ('ttype', 'in', ('date', 'datetime'))], limit=1)
            if field:
                return field
        return Fields

    @api.onchange('group_field_id')
    def _onchange_group_field_id(self):
        if self.group_field_id.ttype in ('date', 'datetime'):
            self.limit = 0

    @api.onchange('type')
    def _onchange_type(self):
        sizes = {'tile': ('3', '1'), 'kpi': ('3', '2'), 'list': ('6', '3'), 'todo': ('4', '3'),
                 'text': ('4', '2'), 'view': ('12', '3'), 'iframe': ('6', '3')}
        self.width, self.height = sizes.get(self.type, ('6', '3'))

    # ------------------------------------------------------------------ crud

    @api.model_create_multi
    def create(self, vals_list):
        self.browse()._check_source_rights(vals_list)
        dashboards = self.env['axi.dashboard'].browse({v.get('dashboard_id') for v in vals_list if
                                                       v.get('dashboard_id')})
        dashboards._check_editor()
        items = super().create(vals_list)
        items._after_file_change()
        return items

    def write(self, vals):
        self._check_source_rights([vals])
        self.mapped('dashboard_id')._check_editor()
        if vals.get('dashboard_id'):
            self.env['axi.dashboard'].browse(vals['dashboard_id'])._check_editor()
        alert_keys = {'alert_active', 'alert_operator', 'alert_value_text', 'target_text', 'domain', 'model_id',
                      'measure_field_id', 'aggregate'}
        if alert_keys & set(vals):
            vals = dict(vals, alert_state='ok')
        result = super().write(vals)
        if {'file_data', 'file_sheet', 'file_header'} & set(vals):
            self._after_file_change()
        return result

    def unlink(self):
        self.mapped('dashboard_id')._check_editor()
        return super().unlink()

    def _after_file_change(self):
        for item in self.filtered(lambda i: i.source == 'file'):
            try:
                rows = item._file_rows()
                item.sudo().write({'sync_date': fields.Datetime.now(), 'sync_rows': len(rows), 'sync_error': False})
            except UserError as error:
                item.sudo().write({'sync_date': fields.Datetime.now(), 'sync_rows': 0,
                                   'sync_error': str(error.args[0])[:250]})

    def copy_to(self, dashboard_id, move=False):
        """Copy (or move) the items to another dashboard."""
        target = self.env['axi.dashboard'].browse(dashboard_id).exists()
        if not target:
            raise UserError(_('The dashboard was not found.'))
        target._check_editor()
        if move:
            self.mapped('dashboard_id')._check_editor()
            self.write({'dashboard_id': target.id, 'sequence': 10000})
            return self.ids
        copies = self.browse()
        for item in self:
            copies |= item.copy({'dashboard_id': target.id, 'sequence': 10000})
        return copies.ids

    def duplicate(self):
        self.ensure_one()
        return self.copy({'name': _('%s (copy)', self.name), 'sequence': self.sequence + 1}).id

    @api.model
    def create_from_action(self, dashboard_id, name, action_id, view_mode, domain, context):
        """Add the current Odoo view (the "Add to Dashboard" menu of the search panel) as an item."""
        dashboard = self.env['axi.dashboard'].browse(dashboard_id).exists()
        action = self.env['ir.actions.act_window'].browse(action_id).exists()
        if not dashboard or not action:
            raise UserError(_('The dashboard or the action was not found.'))
        modes = dict(self._fields['view_mode'].selection)
        mode = {'tree': 'list'}.get(view_mode, view_mode)
        if mode not in modes:
            mode = 'list'
        context = {k: v for k, v in (context or {}).items() if not str(k).startswith('search_default_')}
        item = self.create({
            'dashboard_id': dashboard.id, 'name': name or action.name, 'type': 'view',
            'view_action_id': action.id, 'view_mode': mode, 'width': '12', 'height': '3',
            'view_domain': json.dumps(domain or []), 'view_context': json.dumps(context, default=str),
            'sequence': 10000,
        })
        return item.id

    # ------------------------------------------------------------------ payloads

    def _client_payloads(self, state, drills=None, pages=None):
        """The data of each item as the dashboard screen expects it."""
        drills = drills or {}
        pages = pages or {}
        payloads = []
        for item in self:
            payloads.append(item._payload(state, drills.get(str(item.id)) or drills.get(item.id) or [],
                                          int(pages.get(str(item.id)) or pages.get(item.id) or 0)))
        return payloads

    def _format_config(self):
        currency = self.currency_id or self.env.company.currency_id
        return {
            'unit': self.unit, 'prefix': self.prefix or '', 'suffix': self.suffix or '',
            'decimals': self.decimals, 'number_format': self.number_format,
            'currency': {'symbol': currency.symbol, 'position': currency.position,
                         'decimals': currency.decimal_places},
        }

    def _icon_classes(self):
        entry = ICONS.get(self.icon or 'chart-bar') or ICONS['chart-bar']
        return {'fa': entry[1], 'material': entry[2]}

    def _payload(self, state, drill=None, page=0):
        self.ensure_one()
        payload = {
            'id': self.id, 'name': self.name, 'type': self.type, 'source': self.source,
            'description': self.description or '', 'width': self.width, 'height': self.height,
            'color': self.color or False, 'icon': self._icon_classes(),
            'icon_image': self.icon_image and self._origin.id and '/web/image/axi.item/%d/icon_image' % self._origin.id
            or False,
            'tile_style': self.tile_style, 'kpi_style': self.kpi_style, 'format': self._format_config(),
            'options': {'show_values': self.show_values, 'show_legend': self.show_legend,
                        'smooth': self.smooth, 'cumulative': self.cumulative},
            'compare': self.compare, 'compare_display': self.compare_display,
            'lower_is_better': self.lower_is_better,
            'clickable': self.click_action != 'none' and self.type in DATA_TYPES,
            'error': False, 'data': {},
        }
        try:
            if self.type in DATA_TYPES:
                if self.source == 'model':
                    payload['data'] = self._model_data(state, drill or [], page)
                else:
                    payload['data'] = self._tabular_data(state, page)
            elif self.type == 'todo':
                payload['data'] = self._todo_data()
            elif self.type == 'iframe':
                payload['data'] = {'url': self.iframe_url}
            elif self.type == 'text':
                payload['data'] = {'html': self.text_body or ''}
            elif self.type == 'view':
                payload['data'] = self._view_data()
        except (AccessError,) as error:
            payload['error'] = _('You do not have access to this data.')
            _logger.info('Dashboard item %s: %s', self.id, error)
        except (UserError, ValidationError) as error:
            payload['error'] = str(error.args[0] if error.args else error)
        return payload

    PREVIEW_FIELDS = (
        'type', 'source', 'model_id', 'aggregate', 'measure_field_id', 'domain', 'date_field_id', 'period_mode',
        'own_period', 'group_field_id', 'group_interval', 'subgroup_field_id', 'subgroup_interval', 'sort', 'limit',
        'show_others', 'compare', 'compare_display', 'lower_is_better', 'target_text', 'kpi_style', 'tile_style',
        'show_values', 'show_legend', 'cumulative', 'smooth', 'color', 'icon', 'unit', 'currency_id', 'prefix',
        'suffix', 'multiplier', 'decimals', 'number_format', 'page_size', 'order_field_id', 'order_desc',
        'label_column', 'value_columns', 'file_sheet', 'file_header', 'name', 'dashboard_id', 'width', 'height')

    @api.model
    def preview(self, values, res_id=False):
        """Data of an item being edited, before it is saved. SQL and API settings are only read from the saved
        item, so the preview never runs a query that was not saved by a manager."""
        clean = {k: v for k, v in (values or {}).items() if k in self.PREVIEW_FIELDS}
        origin = self.browse(res_id).exists() if res_id else self.browse()
        if origin:
            origin.check_access_rule('read') if tools.MAJOR < 18 else origin.check_access('read')
        dashboard = self.env['axi.dashboard'].browse(clean.get('dashboard_id') or origin.dashboard_id.id).exists()
        if not dashboard:
            return {'type': clean.get('type'), 'error': _('Choose the dashboard.'), 'data': {}}
        source = clean.get('source') or origin.source or 'model'
        if source in ('sql', 'api') and source != origin.source:
            return {'type': clean.get('type'), 'error': _('Save the item to preview a SQL query or an API.'),
                    'data': {}}
        if 'domain' in clean:
            try:
                tools.parse_domain(clean['domain'], self.env)
            except UserError as error:
                return {'type': clean.get('type'), 'error': error.args[0], 'data': {}}
        record = self.new(clean, origin=origin) if origin else self.new(clean)
        if record.type not in DATA_TYPES:
            return {'type': record.type, 'error': False, 'data': {}}
        if record.source == 'model' and not record.model_id:
            return {'type': record.type, 'error': _('Choose the model.'), 'data': {}}
        if record.source == 'model' and record.type in CHARTS and not record.group_field_id:
            return {'type': record.type, 'error': _('Choose how the chart is grouped.'), 'data': {}}
        if record.source == 'model' and record.aggregate != 'count' and not record.measure_field_id:
            return {'type': record.type, 'error': _('Choose the measure.'), 'data': {}}
        payload = record._payload(dashboard._clean_state({}))
        payload.update({'palette': dashboard._palette(), 'number_format': dashboard.number_format})
        return payload

    # ------------------------------------------------------------------ model source

    def _model(self):
        if not self.model_name or self.model_name not in self.env:
            raise UserError(_('The model of this item is not installed.'))
        model = self.env[self.model_name]
        tools.check_read(model)
        return model

    def _period_domain(self, model, state, shift=None):
        """Domain of the period of the item, and its (start, end), or ([], None)."""
        if self.period_mode == 'none' or not self.date_field_id or self.date_field_id.name not in model._fields:
            return [], None
        if self.period_mode == 'own':
            rng = tools.preset_range(self.env, self.own_period)
        else:
            rng = tools.period(self.env, state.get('period'))
        if not rng:
            return [], None
        if shift:
            start, end = rng
            prev_start, prev_end = tools.previous_range(start, end, shift)
            tomorrow = tools.user_today(self.env)[0] + datetime.timedelta(days=1)
            if start < tomorrow < end:
                # a period in progress is compared with the same number of days of the previous one
                prev_end = (tomorrow - relativedelta(years=1)) if shift == 'previous_year' else \
                    prev_start + (tomorrow - start)
            rng = (prev_start, prev_end)
        return tools.date_domain(self.env, model, self.date_field_id.name, rng[0], rng[1]), rng

    def _filter_domain(self, model, state):
        """Domain of the header filters of the dashboard that apply to this item's model."""
        domain = []
        values = state.get('filters') or {}
        for flt in self.dashboard_id.filter_ids:
            chosen = values.get(str(flt.id))
            if not chosen:
                continue
            fname = flt._field_for(model)
            if fname:
                domain += flt._domain(fname, chosen)
        return domain

    def _base_domain(self, model, state, shift=None):
        domain = tools.parse_domain(self.domain, self.env)
        period, rng = self._period_domain(model, state, shift)
        return domain + period + self._filter_domain(model, state), rng

    def _aggregate_spec(self):
        if self.aggregate == 'count' or not self.measure_field_id:
            return '__count'
        return '%s:%s' % (self.measure_field_id.name, self.aggregate)

    def _aggregate(self, model, domain):
        spec = self._aggregate_spec()
        if spec == '__count':
            return float(model.search_count(domain))
        groups = tools.read_groups(model, domain, [], [spec])
        return float(groups[0].values[0] or 0) if groups else 0.0

    def _levels(self):
        """Grouping levels: the group by field of the item, then its drill-down levels."""
        levels = []
        if self.group_field_id:
            levels.append((self.group_field_id.name, self.group_interval))
        for drill in self.drill_ids:
            if drill.field_id:
                levels.append((drill.field_id.name, drill.interval))
        return levels

    def _model_data(self, state, drill, page):
        model = self._model()
        domain, rng = self._base_domain(model, state)
        levels = self._levels()
        drill = [d for d in drill if isinstance(d, dict)][:max(len(levels) - 1, 0)]
        for step in drill:
            domain += _clean_domain(step.get('domain'), self)
        mult = self.multiplier or 1.0
        if self.type in VALUE_TYPES:
            value = self._aggregate(model, domain) * mult
            data = {'value': value, 'target': self.target * mult if self.target else 0.0}
            if self.compare in ('previous_period', 'previous_year'):
                if rng:
                    prev_domain, _rng = self._base_domain(model, state, shift=self.compare)
                    data['previous'] = self._aggregate(model, prev_domain) * mult
                else:
                    data['previous'] = None
            data['records_domain'] = domain
            return data
        if self.type == 'list':
            if self.group_field_id:
                return self._grouped_list(model, domain, levels[len(drill):], drill, mult)
            return self._record_list(model, domain, page)
        level = levels[len(drill)] if len(levels) > len(drill) else levels[-1]
        data = self._chart(model, domain, level, mult)
        data['records_domain'] = domain
        data['drill'] = {
            'depth': len(drill), 'levels': len(levels),
            'path': [step.get('label') or '' for step in drill],
            'can_drill': len(drill) + 1 < len(levels),
        }
        return data

    def _chart(self, model, domain, level, mult):
        spec = self._aggregate_spec()
        order = {'value_desc': 'value desc', 'value_asc': 'value asc'}.get(self.sort)
        fname, interval = level
        field = model._fields.get(fname)
        if not field:
            raise UserError(_('The group by field of this item no longer exists.'))
        is_date = field.type in ('date', 'datetime')
        series_field = self.subgroup_field_id.name if self.subgroup_field_id and self.type in (
            'line', 'area', 'bar', 'hbar', 'stacked', 'radar') else False
        limit = self.limit or None
        if series_field and series_field in model._fields:
            groups = tools.read_groups(model, domain, [(fname, interval if is_date else None),
                                                      (series_field, self.subgroup_interval if model._fields[
                                                          series_field].type in ('date', 'datetime') else None)],
                                       [spec])
            return self._pivot(groups, mult, limit, is_date)
        recent = is_date and self.sort in ('natural', 'label_asc')
        groups = tools.read_groups(model, domain, [(fname, interval if is_date else None)], [spec],
                                   order=order, limit=None if self.show_others or recent else limit)
        groups = self._sorted(groups, is_date)
        others = None
        if recent and limit and len(groups) > limit:
            # a time series shows its most recent periods
            groups = groups[-limit:]
        elif limit and len(groups) > limit:
            rest = groups[limit:]
            groups = groups[:limit]
            if self.show_others:
                others = sum(g.values[0] for g in rest) if self.aggregate in ('count', 'sum') else None
        labels = [g.keys[0][1] for g in groups]
        values = [float(g.values[0] or 0) * mult for g in groups]
        domains = [g.keys[0][2] for g in groups]
        if others is not None:
            labels.append(_('Others'))
            values.append(float(others) * mult)
            domains.append(['!'] + _or([g.keys[0][2] for g in groups]) if groups else [])
        if self.cumulative and self.type in ('line', 'area'):
            running = 0.0
            for index, value in enumerate(values):
                running += value
                values[index] = running
        return {'labels': labels, 'series': [{'name': self._measure_label(), 'values': values}],
                'domains': domains, 'series_domains': [[]], 'total': sum(values)}

    def _sorted(self, groups, is_date):
        if self.sort == 'label_asc':
            return sorted(groups, key=lambda g: _sort_key(g.keys[0][3]))
        if self.sort == 'label_desc':
            return sorted(groups, key=lambda g: _sort_key(g.keys[0][3]), reverse=True)
        if self.sort == 'natural' and is_date:
            return sorted(groups, key=lambda g: _sort_key(g.keys[0][3]))
        return groups

    def _pivot(self, groups, mult, limit, is_date):
        labels, domains, series, series_domains = [], [], [], []
        index_of, series_index = {}, {}
        cells = {}
        for group in groups:
            key, s_key = group.keys[0], group.keys[1]
            if key[0] not in index_of:
                index_of[key[0]] = len(labels)
                labels.append(key)
            if s_key[0] not in series_index:
                series_index[s_key[0]] = len(series)
                series.append(s_key)
            cells[(index_of[key[0]], series_index[s_key[0]])] = float(group.values[0] or 0) * mult
        order = list(range(len(labels)))
        totals = [sum(cells.get((i, s), 0.0) for s in range(len(series))) for i in order]
        if self.sort == 'value_desc':
            order.sort(key=lambda i: -totals[i])
        elif self.sort == 'value_asc':
            order.sort(key=lambda i: totals[i])
        elif self.sort in ('label_asc', 'natural') and is_date or self.sort == 'label_asc':
            order.sort(key=lambda i: _sort_key(labels[i][3]))
        elif self.sort == 'label_desc':
            order.sort(key=lambda i: _sort_key(labels[i][3]), reverse=True)
        if limit:
            order = order[:limit]
        series_order = sorted(range(len(series)), key=lambda s: _sort_key(series[s][3]))[:12]
        result_series = []
        for s in series_order:
            values = [cells.get((i, s), 0.0) for i in order]
            if self.cumulative and self.type in ('line', 'area'):
                running = 0.0
                for index, value in enumerate(values):
                    running += value
                    values[index] = running
            result_series.append({'name': series[s][1], 'values': values})
            series_domains.append(series[s][2])
        return {'labels': [labels[i][1] for i in order], 'domains': [labels[i][2] for i in order],
                'series': result_series, 'series_domains': series_domains,
                'total': sum(sum(s['values']) for s in result_series)}

    def _measure_label(self):
        if self.aggregate == 'count' or not self.measure_field_id:
            return _('Count')
        return '%s (%s)' % (self.measure_field_id.field_description,
                            dict(AGGREGATES)[self.aggregate].lower())

    def _grouped_list(self, model, domain, levels, drill, mult):
        level = levels[0] if levels else self._levels()[-1]
        data = self._chart(model, domain, level, mult)
        rows = []
        for index, label in enumerate(data['labels']):
            rows.append({'id': False, 'domain': data['domains'][index],
                         'cells': [{'text': label}, {'value': data['series'][0]['values'][index], 'number': True}]})
        all_levels = self._levels()
        return {
            'grouped': True,
            'columns': [{'label': model._fields[level[0]].string, 'number': False},
                        {'label': self._measure_label(), 'number': True}],
            'rows': rows, 'total': len(rows), 'page': 0, 'page_size': len(rows) or 1,
            'records_domain': domain,
            'drill': {'depth': len(drill), 'levels': len(all_levels), 'path': [s.get('label') or '' for s in drill],
                      'can_drill': len(drill) + 1 < len(all_levels)},
        }

    def _list_names(self, model):
        """Fields shown by a list of records: the chosen columns, or a few common fields."""
        columns = [c for c in self.column_ids if c.field_id and c.field_id.name in model._fields]
        if columns:
            names = [c.field_id.name for c in columns]
        else:
            names = [model._rec_name] if model._rec_name in model._fields else ['id']
            names += [n for n in ('partner_id', 'user_id', 'date_order', 'date', 'state', 'amount_total')
                      if n in model._fields and n not in names][:4]
        return [n for n in names if _readable(model, n)], {c.field_id.name: c.label for c in columns if c.label}

    def _list_order(self, model):
        if self.order_field_id and self.order_field_id.name in model._fields:
            return '%s %s, id desc' % (self.order_field_id.name, 'desc' if self.order_desc else 'asc')
        return None

    def _record_list(self, model, domain, page):
        names, labels = self._list_names(model)
        order = self._list_order(model)
        size = self.page_size or 10
        total = model.search_count(domain)
        page = max(0, min(page, max(0, (total - 1) // size)))
        records = model.search(domain, order=order, limit=size, offset=page * size)
        rows = []
        values = records.read(names) if names else [{'id': r.id} for r in records]
        for record in values:
            cells = []
            for name in names:
                cells.append(_cell(self.env, model._fields[name], record.get(name), model))
            rows.append({'id': record['id'], 'cells': cells})
        return {
            'grouped': False,
            'columns': [{'label': labels.get(n) or model._fields[n].string,
                         'number': model._fields[n].type in tools.NUMERIC} for n in names],
            'rows': rows, 'total': total, 'page': page, 'page_size': size, 'records_domain': domain,
        }

    # ------------------------------------------------------------------ other sources

    def _tabular_data(self, state, page):
        columns, rows = self._rows(state)
        label_index, value_indexes = self._column_plan(columns, rows)
        mult = self.multiplier or 1.0
        if self.type in VALUE_TYPES:
            value = 0.0
            if rows and value_indexes:
                value = tools.to_number(rows[0][value_indexes[0]]) * mult
            return {'value': value, 'target': self.target * mult if self.target else 0.0, 'previous': None}
        if self.type == 'list':
            size = self.page_size or 10
            page = max(0, min(page, max(0, (len(rows) - 1) // size)))
            shown = rows[page * size:(page + 1) * size]
            numeric = set(value_indexes)
            return {
                'grouped': False,
                'columns': [{'label': str(c), 'number': i in numeric} for i, c in enumerate(columns)],
                'rows': [{'id': False, 'cells': [
                    {'value': tools.to_number(v) * mult, 'number': True} if i in numeric else {'text': _text(v)}
                    for i, v in enumerate(row)]} for row in shown],
                'total': len(rows), 'page': page, 'page_size': size,
            }
        rows = rows[:MAX_ROWS]
        labels = [_text(row[label_index]) if label_index is not None and label_index < len(row) else str(n + 1)
                  for n, row in enumerate(rows)]
        series = []
        for index in value_indexes[:12]:
            values = [tools.to_number(row[index] if index < len(row) else 0) * mult for row in rows]
            if self.cumulative and self.type in ('line', 'area'):
                running = 0.0
                for n, value in enumerate(values):
                    running += value
                    values[n] = running
            series.append({'name': str(columns[index]), 'values': values})
        if self.type in ('pie', 'doughnut', 'funnel') and series:
            series = series[:1]
        if self.sort in ('value_desc', 'value_asc') and series:
            order = sorted(range(len(labels)), key=lambda i: series[0]['values'][i],
                           reverse=self.sort == 'value_desc')
        elif self.sort in ('label_asc', 'label_desc'):
            order = sorted(range(len(labels)), key=lambda i: labels[i], reverse=self.sort == 'label_desc')
        else:
            order = list(range(len(labels)))
        if self.limit:
            order = order[:self.limit]
        return {'labels': [labels[i] for i in order],
                'series': [{'name': s['name'], 'values': [s['values'][i] for i in order]} for s in series],
                'domains': [], 'series_domains': [], 'total': sum(sum(s['values']) for s in series),
                'drill': {'depth': 0, 'levels': 0, 'path': [], 'can_drill': False}}

    def _column_plan(self, columns, rows):
        names = [str(c) for c in columns]
        find = lambda name: self._find_column(names, name)  # noqa: E731
        label_index = find(self.label_column) if self.label_column else (0 if names else None)
        if self.type in VALUE_TYPES and not self.label_column:
            label_index = None  # a single figure needs no label: the first numeric column is the value
        if self.value_columns:
            value_indexes = [find(n) for n in self.value_columns.split(',') if n.strip()]
        else:
            value_indexes = []
            for index in range(len(names)):
                if index == label_index:
                    continue
                sample = [row[index] for row in rows[:20] if index < len(row) and row[index] not in ('', None)]
                if sample and all(isinstance(v, (int, float)) and not isinstance(v, bool) or
                                  re.fullmatch(r'-?[\d.,\s]+', str(v)) for v in sample):
                    value_indexes.append(index)
        return label_index, value_indexes

    def _find_column(self, names, name):
        name = name.strip()
        if name in names:
            return names.index(name)
        if name.isdigit() and int(name) - 1 < len(names):
            return int(name) - 1
        raise UserError(_('Column "%(column)s" was not found. Columns: %(columns)s', column=name,
                          columns=', '.join(names)))

    def _rows(self, state):
        """(columns, rows) of a SQL, API or file source."""
        if self.source == 'sql':
            return self._sql_rows(state)
        if self.source == 'api':
            return self._api_rows()
        rows = self._file_rows()
        if not rows:
            return [], []
        width = max(len(r) for r in rows)
        rows = [list(r) + [''] * (width - len(r)) for r in rows]
        if self.file_header:
            return [str(c) or _('Column %s', i + 1) for i, c in enumerate(rows[0])], rows[1:]
        return [_('Column %s', i + 1) for i in range(width)], rows

    def _sql_rows(self, state):
        query = self.sql_query or ''
        _check_sql(query, self)
        params = None
        if '%(' in query:
            rng = tools.period(self.env, state.get('period')) if self.period_mode == 'dashboard' else (
                tools.preset_range(self.env, self.own_period) if self.period_mode == 'own' else None)
            params = {'uid': self.env.uid, 'company_id': self.env.company.id,
                      'date_start': rng and rng[0].isoformat() or '1900-01-01',
                      'date_end': rng and rng[1].isoformat() or '9999-12-31'}
        cr = self.env.cr
        error = None
        columns, rows = [], []
        cr.execute('SAVEPOINT axi_sql')
        try:
            cr.execute('SET LOCAL transaction_read_only = on')
            cr.execute('SET LOCAL statement_timeout = %s' % SQL_TIMEOUT_MS)
            try:
                cr.execute(query, params, log_exceptions=False)
                columns = [d[0] for d in (cr.description or [])]
                rows = [list(r) for r in cr.fetchmany(MAX_ROWS)]
            except Exception as exc:  # any database error of the user's query
                error = str(exc).strip().split('\n')[0]
        finally:
            # also ends the read-only mode and the time limit
            cr.execute('ROLLBACK TO SAVEPOINT axi_sql')
            cr.execute('RELEASE SAVEPOINT axi_sql')
        if error is not None:
            raise UserError(_('The SQL query failed: %s', error))
        return columns, rows

    def _api_rows(self):
        import requests
        item = self.sudo()
        headers = {'Accept': 'application/json'}
        if item.api_headers:
            try:
                extra = json.loads(item.api_headers)
            except ValueError as error:
                raise UserError(_('The API headers must be a JSON object.')) from error
            if not isinstance(extra, dict):
                raise UserError(_('The API headers must be a JSON object.'))
            headers.update({str(k): str(v) for k, v in extra.items()})
        try:
            if item.api_method == 'post':
                body = json.loads(item.api_body) if item.api_body else {}
                response = requests.post(item.api_url, json=body, headers=headers, timeout=15)
            else:
                response = requests.get(item.api_url, headers=headers, timeout=15)
            response.raise_for_status()
            data = response.json()
        except ValueError as error:
            raise UserError(_('The API did not answer with JSON.')) from error
        except requests.RequestException as error:
            raise UserError(_('The API could not be read: %s', error)) from None
        for part in [p for p in (item.api_path or '').split('.') if p]:
            if isinstance(data, dict) and part in data:
                data = data[part]
            elif isinstance(data, list) and part.isdigit() and int(part) < len(data):
                data = data[int(part)]
            else:
                raise UserError(_('The data path "%s" was not found in the answer.', item.api_path))
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise UserError(_('The answer of the API is not a list of records.'))
        columns = []
        for row in data[:MAX_ROWS]:
            if isinstance(row, dict):
                for key in row:
                    if key not in columns and not isinstance(row[key], (dict, list)):
                        columns.append(key)
        if columns:
            rows = [[row.get(c, '') if isinstance(row, dict) else '' for c in columns] for row in data[:MAX_ROWS]]
        else:
            columns = [_('Value')]
            rows = [[row] for row in data[:MAX_ROWS]]
        return columns, rows

    def _file_rows(self):
        content = tools.binary_bytes(self.file_data)
        if not content:
            raise UserError(_('Upload a CSV or Excel file.'))
        name = (self.file_name or '').lower()
        if name.endswith('.xlsx') or content[:2] == b'PK':
            return tools.read_xlsx(content, self.file_sheet or None, self.env)
        if name.endswith('.xls'):
            raise UserError(_('Save the file as XLSX or CSV.'))
        return tools.read_csv(content)

    def file_sheets(self):
        self.ensure_one()
        content = tools.binary_bytes(self.file_data)
        if not content or content[:2] != b'PK':
            return []
        return [name for name, _part in tools.xlsx_sheets(content)]

    # ------------------------------------------------------------------ other types

    def _todo_data(self):
        tasks = self.env['axi.todo'].search([('item_id', '=', self.id)])
        statuses = self.env['axi.todo']._fields['status'].selection
        return {
            'layout': self.todo_layout,
            'statuses': [{'key': k, 'label': v} for k, v in statuses],
            'tasks': [t._client() for t in tasks],
        }

    def _view_data(self):
        action = self.view_action_id.sudo()
        if not action or action.res_model not in self.env:
            raise UserError(_('The model of this view is not installed.'))
        if not tools.can(self.env[action.res_model], 'read'):
            raise AccessError(_('No access to the view.'))
        try:
            domain = json.loads(self.view_domain or '[]')
        except ValueError:
            domain = tools.parse_domain(self.view_domain, self.env)
        try:
            context = json.loads(self.view_context or '{}')
        except ValueError:
            context = {}
        modes = {mode: view_id for view_id, mode in action.views}
        wanted = 'tree' if self.view_mode == 'list' and tools.MAJOR <= 17 else self.view_mode
        group_by = context.get('group_by') or []
        if isinstance(group_by, str):
            group_by = [group_by]
        context = {k: v for k, v in context.items() if k not in ('group_by', 'orderedBy')}
        return {'action_id': action.id, 'res_model': action.res_model, 'view_mode': self.view_mode,
                'view_id': modes.get(wanted) or False, 'search_view_id': action.search_view_id.id or False,
                'form_view_id': modes.get('form') or False, 'domain': domain, 'context': context,
                'group_by': group_by}

    # ------------------------------------------------------------------ actions

    def open_records(self, state, domain=None, drill=None):
        """The Odoo action opened when the item or one of its groups is clicked."""
        self.ensure_one()
        if self.click_action == 'none' or self.source != 'model':
            return False
        model = self._model()
        if self.click_action == 'action' and self.click_action_id:
            action = self.click_action_id.sudo().read()[0]
            action_domain = tools.parse_domain(action.get('domain') or '[]', self.env)
            base, _rng = self._base_domain(model, state)
            for step in drill or []:
                base += _clean_domain(step.get('domain'), self)
            action['domain'] = action_domain + base + _clean_domain(domain, self)
            return action
        base, _rng = self._base_domain(model, state)
        for step in drill or []:
            base += _clean_domain(step.get('domain'), self)
        full = base + _clean_domain(domain, self)
        views = [(False, 'list'), (False, 'form')]
        if tools.MAJOR <= 17:
            views = [(False, 'tree'), (False, 'form')]
        return {'type': 'ir.actions.act_window', 'name': self.name, 'res_model': model._name,
                'views': views, 'domain': full, 'target': 'current', 'context': {'create': False}}

    def action_check_alert(self):
        """Check the goal alert now."""
        self._check_alerts(force=True)
        return True

    def export_xlsx(self, state, drill=None):
        """Download the data of the item as an Excel file."""
        self.ensure_one()
        import xlsxwriter
        payload = self._payload(self.dashboard_id._clean_state(state), drill or [], 0)
        if payload['error']:
            raise UserError(payload['error'])
        data = payload['data']
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {'in_memory': True})
        sheet = book.add_worksheet((self.name or 'Data')[:31].replace('/', '-'))
        bold = book.add_format({'bold': True, 'bg_color': '#e5e7eb'})
        number = book.add_format({'num_format': '#,##0.00'})
        sheet.write(0, 0, self.name, book.add_format({'bold': True, 'font_size': 14}))
        row = 2
        if self.type in VALUE_TYPES:
            sheet.write(row, 0, _('Value'), bold)
            sheet.write_number(row, 1, data.get('value') or 0, number)
            if data.get('previous') is not None and 'previous' in data:
                sheet.write(row + 1, 0, _('Previous'), bold)
                sheet.write_number(row + 1, 1, data['previous'] or 0, number)
            if data.get('target'):
                sheet.write(row + 2, 0, _('Target'), bold)
                sheet.write_number(row + 2, 1, data['target'], number)
        elif self.type == 'list':
            for col, column in enumerate(data.get('columns') or []):
                sheet.write(row, col, column['label'], bold)
            if self.source == 'model' and not data.get('grouped'):
                # every record, not only the page on screen
                model = self._model()
                records = model.search(data.get('records_domain') or [], order=self._list_order(model),
                                       limit=10000)
                lines = []
                for start in range(0, len(records), 500):
                    lines.extend(self._record_list_values(model, records[start:start + 500]))
            else:
                lines = data.get('rows') or []
            for line in lines:
                row += 1
                for col, cell in enumerate(line['cells']):
                    if cell.get('number'):
                        sheet.write_number(row, col, cell.get('value') or 0, number)
                    else:
                        sheet.write(row, col, cell.get('text') or '')
        else:
            sheet.write(row, 0, _('Label'), bold)
            for col, serie in enumerate(data.get('series') or []):
                sheet.write(row, col + 1, serie['name'], bold)
            for index, label in enumerate(data.get('labels') or []):
                sheet.write(row + 1 + index, 0, label)
                for col, serie in enumerate(data.get('series') or []):
                    sheet.write_number(row + 1 + index, col + 1, serie['values'][index] or 0, number)
        sheet.set_column(0, 0, 32)
        sheet.set_column(1, 12, 16)
        book.close()
        name = '%s.xlsx' % (re.sub(r'[^\w-]+', '_', self.name or 'item').strip('_') or 'item')
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': buffer.getvalue(), 'res_model': 'axi.dashboard', 'res_id': self.dashboard_id.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
        return '/web/content/%d?download=true' % attachment.id

    def _record_list_values(self, model, records):
        names, _labels = self._list_names(model)
        lines = []
        for record in records.read(names):
            lines.append({'cells': [_cell(self.env, model._fields[n], record.get(n), model) for n in names]})
        return lines

    def post_to_channel(self, channel_id, image, note=None):
        """Post a picture of the item to a Discuss channel."""
        self.ensure_one()
        Channel = self.env['discuss.channel' if 'discuss.channel' in self.env else 'mail.channel']
        channel = Channel.browse(int(channel_id)).exists()
        if not channel:
            raise UserError(_('The channel was not found.'))
        channel.check_access_rule('read') if tools.MAJOR < 18 else channel.check_access('read')
        if not image or not image.startswith('data:image/png;base64,'):
            raise UserError(_('The picture of the item is missing.'))
        raw = base64.b64decode(image.split(',', 1)[1])
        attachment = self.env['ir.attachment'].create({
            'name': '%s.png' % (self.name or 'item'), 'raw': raw, 'mimetype': 'image/png',
            'res_model': Channel._name, 'res_id': channel.id})
        from markupsafe import Markup, escape
        body = Markup('<p><b>%s</b> (%s)</p>') % (self.name, self.dashboard_id.name)
        if note:
            body += Markup('<p>%s</p>') % escape(note)
        message = channel.message_post(body=body, attachment_ids=attachment.ids, message_type='comment',
                                       subtype_xmlid='mail.mt_comment')
        return message.id

    @api.model
    def channel_choices(self):
        Channel = self.env['discuss.channel' if 'discuss.channel' in self.env else 'mail.channel']
        domain = [('channel_type', '=', 'channel')]
        if 'is_member' in Channel._fields:
            domain.append(('is_member', '=', True))
        return [{'id': c.id, 'name': c.name} for c in Channel.search(domain, limit=80)]

    # ------------------------------------------------------------------ alerts

    @api.model
    def _cron_check_alerts(self):
        self.search([('alert_active', '=', True)])._check_alerts()

    def _alert_threshold(self):
        value = tools.parse_amount(self.alert_value_text, self.env) if self.alert_value_text else False
        if value is False:
            value = self.target
        return value

    def _check_alerts(self, force=False):
        template = self.env.ref('axs_insight_dashboard.mail_template_goal_alert', raise_if_not_found=False)
        for item in self.filtered(lambda i: i.alert_active and i.type in VALUE_TYPES):
            if not item.alert_value_text and not item.target_text:
                continue
            threshold = item._alert_threshold()
            owner = item.dashboard_id.user_id
            scoped = item.with_user(owner).with_context(tz=owner.tz or 'UTC')
            payload = scoped._payload(scoped.dashboard_id._clean_state({}))
            if payload['error']:
                continue
            value = payload['data'].get('value') or 0.0
            breached = value < threshold if item.alert_operator == 'below' else value > threshold
            values = {'alert_last_value': value}
            if breached and (item.alert_state != 'alert' or force):
                recipients = item.alert_user_ids or owner
                if template:
                    for user in recipients:
                        template.with_context(axi_value=_plain(value, payload['format']),
                                              axi_threshold=_plain(threshold, payload['format']),
                                              lang=user.lang).send_mail(
                            item.id, email_values={'recipient_ids': [(6, 0, user.partner_id.ids)]},
                            force_send=False)
                values.update({'alert_state': 'alert', 'alert_date': fields.Datetime.now()})
            elif not breached and item.alert_state == 'alert':
                values['alert_state'] = 'ok'
            super(AxiItem, item.sudo()).write(values)

    # ------------------------------------------------------------------ export and import

    def _export_data(self, files=None):
        self.ensure_one()
        field_names = ('name', 'type', 'description', 'width', 'height', 'source', 'domain', 'period_mode',
                       'own_period', 'aggregate', 'group_interval', 'subgroup_interval', 'sort', 'limit',
                       'show_others', 'compare', 'compare_display', 'lower_is_better', 'target_text', 'kpi_style',
                       'tile_style', 'show_values', 'show_legend', 'cumulative', 'smooth', 'order_desc',
                       'page_size', 'click_action', 'color', 'icon', 'unit', 'prefix', 'suffix', 'multiplier',
                       'decimals', 'number_format', 'sql_query', 'api_url', 'api_method', 'api_body', 'api_path',
                       'file_name', 'file_sheet', 'file_header', 'label_column', 'value_columns', 'iframe_url',
                       'text_body', 'view_mode', 'view_domain', 'view_context', 'todo_layout', 'alert_active',
                       'alert_operator', 'alert_value_text', 'sequence')
        data = {name: self[name] if self[name] is not False else None for name in field_names}
        data['model'] = self.model_name or None
        for key, field in (('measure', self.measure_field_id), ('group_by', self.group_field_id),
                           ('series_by', self.subgroup_field_id), ('date_field', self.date_field_id),
                           ('order_by', self.order_field_id)):
            data[key] = field.name or None
        data['currency'] = self.currency_id.name or None
        data['drill'] = [{'field': d.field_id.name, 'interval': d.interval} for d in self.drill_ids if d.field_id]
        data['columns'] = [{'field': c.field_id.name, 'label': c.label or None} for c in self.column_ids
                           if c.field_id]
        data['click_action'] = self.click_action
        data['click_action_ref'] = _xmlid(self.click_action_id)
        data['view_action_ref'] = _xmlid(self.view_action_id)
        data['secrets'] = bool(self.sudo().api_headers)
        if files is not None and self.source == 'file' and self.file_data:
            key = '%d_%s' % (self.id, re.sub(r'[^\w.-]+', '_', self.file_name or 'data.csv'))
            files[key] = tools.binary_bytes(self.file_data)
            data['file'] = key
        if self.icon_image and files is not None:
            key = '%d_icon.png' % self.id
            files[key] = tools.binary_bytes(self.icon_image)
            data['icon_file'] = key
        if self.type == 'todo':
            data['tasks'] = [{'name': t.name, 'status': t.status, 'visibility': t.visibility,
                              'deadline': t.deadline and t.deadline.isoformat() or None,
                              'description': t.description or None} for t in self.todo_ids
                             if t.visibility == 'public']
        return data

    @api.model
    def _import_data(self, dashboard, data, files, warnings):
        name = data.get('name') or _('Item')
        values = {'dashboard_id': dashboard.id, 'name': name}
        selections = {fname: set(field.get_values(self.env))
                      for fname, field in self._fields.items() if field.type == 'selection'}
        plain = ('description', 'domain', 'limit', 'show_others', 'lower_is_better', 'target_text', 'show_values',
                 'show_legend', 'cumulative', 'smooth', 'order_desc', 'page_size', 'color', 'prefix', 'suffix',
                 'multiplier', 'decimals', 'sql_query', 'api_url', 'api_body', 'api_path', 'file_name', 'file_sheet',
                 'file_header', 'label_column', 'value_columns', 'iframe_url', 'text_body', 'view_domain',
                 'view_context', 'alert_active', 'alert_value_text', 'sequence')
        for key in plain:
            if data.get(key) is not None:
                values[key] = data[key]
        for key, options in selections.items():
            if options and data.get(key) in options:
                values[key] = data[key]
        if data.get('source') in ('sql', 'api') and not self.env.user.has_group(
                'axs_insight_dashboard.group_axi_manager'):
            warnings.append(_('%s uses a SQL query or an API and was skipped: only managers can import it.', name))
            return False
        if data.get('model'):
            model = self.env['ir.model']._get(data['model'])
            if not model:
                warnings.append(_('%(item)s was skipped: model %(model)s is not installed.', item=name,
                                  model=data['model']))
                return False
            values['model_id'] = model.id
            for key, fname in (('measure', 'measure_field_id'), ('group_by', 'group_field_id'),
                               ('series_by', 'subgroup_field_id'), ('date_field', 'date_field_id'),
                               ('order_by', 'order_field_id')):
                if data.get(key):
                    field = self.env['ir.model.fields']._get(data['model'], data[key])
                    if field:
                        values[fname] = field.id
                    else:
                        warnings.append(_('%(item)s: field %(field)s was not found.', item=name, field=data[key]))
            drills, columns = [], []
            for seq, entry in enumerate(data.get('drill') or []):
                field = self.env['ir.model.fields']._get(data['model'], entry.get('field') or '')
                if field:
                    drills.append((0, 0, {'sequence': seq, 'field_id': field.id,
                                          'interval': entry.get('interval') or 'month'}))
            for seq, entry in enumerate(data.get('columns') or []):
                field = self.env['ir.model.fields']._get(data['model'], entry.get('field') or '')
                if field:
                    columns.append((0, 0, {'sequence': seq, 'field_id': field.id, 'label': entry.get('label')}))
            values['drill_ids'] = drills
            values['column_ids'] = columns
        if data.get('currency'):
            currency = self.env['res.currency'].with_context(active_test=False).search(
                [('name', '=', data['currency'])], limit=1)
            values['currency_id'] = currency.id or False
        for key, fname in (('click_action_ref', 'click_action_id'), ('view_action_ref', 'view_action_id')):
            if data.get(key):
                action = self.env.ref(data[key], raise_if_not_found=False)
                if action and action._name == 'ir.actions.act_window':
                    values[fname] = action.id
                elif fname == 'view_action_id':
                    warnings.append(_('%s was skipped: its Odoo action was not found.', name))
                    return False
        if data.get('file') and files.get(data['file']):
            values['file_data'] = base64.b64encode(files[data['file']]).decode()
        if data.get('icon_file') and files.get(data['icon_file']):
            values['icon_image'] = base64.b64encode(files[data['icon_file']]).decode()
        if data.get('secrets'):
            warnings.append(_('%s: enter the API headers again, they are never exported.', name))
        try:
            with self.env.cr.savepoint():
                item = self.create(values)
        except (UserError, ValidationError) as error:
            warnings.append(_('%(item)s was skipped: %(error)s', item=name, error=error.args[0]))
            return False
        for task in data.get('tasks') or []:
            self.env['axi.todo'].create({'item_id': item.id, 'name': task.get('name') or _('Task'),
                                         'status': task.get('status') if task.get('status') in dict(
                                             self.env['axi.todo']._fields['status'].selection) else 'todo',
                                         'deadline': task.get('deadline') or False,
                                         'description': task.get('description') or False})
        return item


class AxiItemDrill(models.Model):
    _name = 'axi.item.drill'
    _description = 'Insight Dashboard Drill-Down Level'
    _order = 'sequence, id'

    item_id = fields.Many2one('axi.item', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    model_id = fields.Many2one(related='item_id.model_id')
    field_id = fields.Many2one('ir.model.fields', required=True, ondelete='cascade', string='Group By',
                               domain="[('model_id', '=', model_id), ('store', '=', True), ('ttype', 'in', "
                                      "('many2one', 'selection', 'char', 'boolean', 'date', 'datetime', 'integer'))]")
    interval = fields.Selection(INTERVALS, default='month')


class AxiItemColumn(models.Model):
    _name = 'axi.item.column'
    _description = 'Insight Dashboard List Column'
    _order = 'sequence, id'

    item_id = fields.Many2one('axi.item', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    model_id = fields.Many2one(related='item_id.model_id')
    field_id = fields.Many2one('ir.model.fields', required=True, ondelete='cascade', string='Field',
                               domain="[('model_id', '=', model_id)]")
    label = fields.Char(help='Empty uses the name of the field.')


# ---------------------------------------------------------------------- helpers

FORBIDDEN_SQL = re.compile(r'\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|vacuum|'
                           r'reindex|cluster|comment|lock|listen|notify|call|do|execute|prepare|set|reset|'
                           r'discard|refresh|security|import)\b', re.I)


def _check_sql(query, self=None):
    text = re.sub(r"'(?:[^']|'')*'", "''", query or '')
    text = re.sub(r'--[^\n]*|/\*.*?\*/', ' ', text, flags=re.S).strip().rstrip(';').strip()
    if not text:
        raise ValidationError(_('Write the SQL query.'))
    if ';' in text:
        raise ValidationError(_('Use a single SQL query.'))
    if not re.match(r'(select|with)\b', text, re.I):
        raise ValidationError(_('The SQL query must start with SELECT or WITH.'))
    match = FORBIDDEN_SQL.search(text)
    if match:
        raise ValidationError(_('The SQL query cannot contain "%s". Only reading queries are allowed.',
                                match.group(1).upper()))


def _clean_domain(domain, self=None):
    """A domain received from the browser: a list of conditions and operators only."""
    if not domain:
        return []
    if not isinstance(domain, list):
        raise UserError(_('Invalid filter.'))
    clean = []
    for leaf in domain:
        if leaf in ('&', '|', '!'):
            clean.append(leaf)
        elif isinstance(leaf, (list, tuple)) and len(leaf) == 3 and (
                isinstance(leaf[0], str) or (leaf[0] in (0, 1) and leaf[1] == '=' and leaf[2] == 1)):
            clean.append((leaf[0], leaf[1], leaf[2]))
        else:
            raise UserError(_('Invalid filter.'))
    return clean


def _sort_key(value):
    if value is None or value is False:
        return (0, '')
    if isinstance(value, (datetime.date, datetime.datetime)):
        return (1, value.isoformat())
    if isinstance(value, (int, float)):
        return (1, '%020.6f' % value)
    return (1, str(value).lower())


def _readable(model, fname):
    field = model._fields.get(fname)
    if not field:
        return False
    groups = getattr(field, 'groups', None)
    if not groups or model.env.su:
        return True
    if hasattr(model.env.user, 'has_groups'):
        return model.env.user.has_groups(groups)
    return model.user_has_groups(groups)


def _or(domains):
    """One domain matching any of the given domains."""
    parts = []
    for domain in domains:
        leaves = [leaf for leaf in domain if leaf not in ('&', '|', '!')]
        if not domain:
            parts.append([(1, '=', 1)])
        elif len(leaves) == len(domain) and len(domain) > 1:
            parts.append(['&'] * (len(domain) - 1) + list(domain))
        else:
            parts.append(list(domain))
    if not parts:
        return [(0, '=', 1)]
    return ['|'] * (len(parts) - 1) + [leaf for part in parts for leaf in part]


def _text(value):
    if value is None or value is False:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _cell(env, field, value, model):
    from odoo.tools.misc import format_date, format_datetime
    if field.type in tools.NUMERIC:
        return {'value': value or 0.0, 'number': True}
    if value is False or value is None:
        return {'text': ''}
    if field.type == 'many2one':
        return {'text': value[1] if isinstance(value, (list, tuple)) else str(value)}
    if field.type in ('one2many', 'many2many'):
        return {'text': _('%s records', len(value))}
    if field.type == 'selection':
        return {'text': tools.selection_labels(model, field.name).get(value, value)}
    if field.type == 'date':
        return {'text': format_date(env, value)}
    if field.type == 'datetime':
        return {'text': format_datetime(env, value, dt_format='short')}
    if field.type == 'boolean':
        return {'text': _('Yes') if value else _('No')}
    if field.type == 'html':
        return {'text': html2plaintext(value)[:200]}
    return {'text': str(value)[:200]}


def _xmlid(record):
    if not record:
        return None
    return record.sudo().get_external_id().get(record.id) or None


def _plain(value, fmt):
    """A value as text for e-mails and summaries."""
    decimals = fmt.get('decimals')
    decimals = 2 if decimals is None or decimals < 0 else decimals
    text = '{:,.{d}f}'.format(value or 0.0, d=decimals)
    if fmt.get('unit') == 'monetary':
        cur = fmt.get('currency') or {}
        text = ('%s %s' % (cur.get('symbol', ''), text)) if cur.get('position') == 'before' else \
            ('%s %s' % (text, cur.get('symbol', '')))
    elif fmt.get('unit') == 'percent':
        text += '%'
    return ('%s%s%s' % (fmt.get('prefix') or '', text, fmt.get('suffix') or '')).strip()
