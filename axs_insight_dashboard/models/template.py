import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SALE = [('state', 'in', ['sale', 'done'])]
TEMPLATES = [
    {
        'code': 'sales', 'name': 'Sales Overview', 'icon': 'cart', 'models': ['sale.order'],
        'description': 'Quotations, orders and revenue by month, salesperson, team and customer.',
        'filters': [('sale.order', 'user_id'), ('sale.order', 'team_id')],
        'items': [
            {'name': 'Quotations', 'type': 'tile', 'model': 'sale.order', 'aggregate': 'count', 'icon': 'invoice',
             'domain': [('state', 'in', ['draft', 'sent'])], 'date_field': 'date_order'},
            {'name': 'Sales Orders', 'type': 'tile', 'model': 'sale.order', 'aggregate': 'count', 'icon': 'cart',
             'domain': SALE, 'date_field': 'date_order', 'compare': 'previous_period'},
            {'name': 'Revenue', 'type': 'tile', 'model': 'sale.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'icon': 'money', 'domain': SALE, 'date_field': 'date_order',
             'compare': 'previous_period'},
            {'name': 'Average Order', 'type': 'tile', 'model': 'sale.order', 'aggregate': 'avg',
             'measure': 'amount_untaxed', 'icon': 'chart-line', 'domain': SALE, 'date_field': 'date_order'},
            {'name': 'Revenue by Month', 'type': 'area', 'model': 'sale.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'group_by': 'date_order', 'interval': 'month', 'domain': SALE,
             'date_field': 'date_order', 'width': '8'},
            {'name': 'Revenue by Team', 'type': 'doughnut', 'model': 'sale.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'group_by': 'team_id', 'domain': SALE, 'date_field': 'date_order',
             'width': '4'},
            {'name': 'Revenue by Salesperson', 'type': 'bar', 'model': 'sale.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'group_by': 'user_id', 'domain': SALE, 'date_field': 'date_order',
             'width': '6'},
            {'name': 'Top Customers', 'type': 'hbar', 'model': 'sale.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'group_by': 'partner_id', 'domain': SALE, 'date_field': 'date_order',
             'width': '6'},
            {'name': 'Latest Orders', 'type': 'list', 'model': 'sale.order', 'aggregate': 'count',
             'date_field': 'date_order', 'width': '12'},
        ],
    },
    {
        'code': 'crm', 'name': 'CRM Pipeline', 'icon': 'handshake', 'models': ['crm.lead'],
        'description': 'Open opportunities, expected revenue and the pipeline by stage and salesperson.',
        'filters': [('crm.lead', 'user_id'), ('crm.lead', 'team_id')],
        'items': [
            {'name': 'Open Opportunities', 'type': 'tile', 'model': 'crm.lead', 'aggregate': 'count',
             'icon': 'handshake', 'domain': [('type', '=', 'opportunity')], 'date_field': 'create_date', 'width': '4'},
            {'name': 'Expected Revenue', 'type': 'tile', 'model': 'crm.lead', 'aggregate': 'sum',
             'measure': 'expected_revenue', 'icon': 'money', 'domain': [('type', '=', 'opportunity')],
             'date_field': 'create_date', 'width': '4'},
            {'name': 'Leads', 'type': 'tile', 'model': 'crm.lead', 'aggregate': 'count', 'icon': 'users',
             'domain': [('type', '=', 'lead')], 'date_field': 'create_date', 'compare': 'previous_period', 'width': '4'},
            {'name': 'Pipeline by Stage', 'type': 'funnel', 'model': 'crm.lead', 'aggregate': 'sum',
             'measure': 'expected_revenue', 'group_by': 'stage_id', 'domain': [('type', '=', 'opportunity')],
             'width': '6'},
            {'name': 'Opportunities by Salesperson', 'type': 'bar', 'model': 'crm.lead', 'aggregate': 'count',
             'group_by': 'user_id', 'domain': [('type', '=', 'opportunity')], 'width': '6'},
            {'name': 'New Opportunities by Month', 'type': 'line', 'model': 'crm.lead', 'aggregate': 'count',
             'group_by': 'create_date', 'interval': 'month', 'date_field': 'create_date', 'width': '12'},
        ],
    },
    {
        'code': 'invoicing', 'name': 'Invoicing', 'icon': 'invoice', 'models': ['account.move'],
        'description': 'Invoiced amounts, amounts due and customer invoices by month and customer.',
        'filters': [('account.move', 'partner_id')],
        'items': [
            {'name': 'Invoiced', 'type': 'tile', 'model': 'account.move', 'aggregate': 'sum',
             'measure': 'amount_untaxed_signed', 'icon': 'invoice',
             'domain': [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')], 'date_field': 'invoice_date',
             'compare': 'previous_period', 'width': '4'},
            {'name': 'Amount Due', 'type': 'tile', 'model': 'account.move', 'aggregate': 'sum',
             'measure': 'amount_residual_signed', 'icon': 'bank',
             'domain': [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')], 'width': '4'},
            {'name': 'Invoices', 'type': 'tile', 'model': 'account.move', 'aggregate': 'count', 'icon': 'list',
             'domain': [('move_type', '=', 'out_invoice')], 'date_field': 'invoice_date', 'width': '4'},
            {'name': 'Invoiced by Month', 'type': 'bar', 'model': 'account.move', 'aggregate': 'sum',
             'measure': 'amount_untaxed_signed', 'group_by': 'invoice_date', 'interval': 'month',
             'domain': [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')],
             'date_field': 'invoice_date', 'width': '8'},
            {'name': 'Payment Status', 'type': 'pie', 'model': 'account.move', 'aggregate': 'count',
             'group_by': 'payment_state', 'domain': [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')],
             'width': '4'},
            {'name': 'Top Customers', 'type': 'hbar', 'model': 'account.move', 'aggregate': 'sum',
             'measure': 'amount_untaxed_signed', 'group_by': 'partner_id',
             'domain': [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')],
             'date_field': 'invoice_date', 'width': '12'},
        ],
    },
    {
        'code': 'purchase', 'name': 'Purchases', 'icon': 'bag', 'models': ['purchase.order'],
        'description': 'Purchase orders and amounts by month, vendor and buyer.',
        'filters': [('purchase.order', 'partner_id')],
        'items': [
            {'name': 'Purchase Orders', 'type': 'tile', 'model': 'purchase.order', 'aggregate': 'count',
             'icon': 'bag', 'domain': [('state', 'in', ['purchase', 'done'])], 'date_field': 'date_order', 'width': '4'},
            {'name': 'Purchased', 'type': 'tile', 'model': 'purchase.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'icon': 'money', 'domain': [('state', 'in', ['purchase', 'done'])],
             'date_field': 'date_order', 'compare': 'previous_period', 'width': '4'},
            {'name': 'Requests for Quotation', 'type': 'tile', 'model': 'purchase.order', 'aggregate': 'count',
             'icon': 'invoice', 'domain': [('state', 'in', ['draft', 'sent'])], 'width': '4'},
            {'name': 'Purchased by Month', 'type': 'line', 'model': 'purchase.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'group_by': 'date_order', 'interval': 'month',
             'domain': [('state', 'in', ['purchase', 'done'])], 'date_field': 'date_order', 'width': '8'},
            {'name': 'Top Vendors', 'type': 'pie', 'model': 'purchase.order', 'aggregate': 'sum',
             'measure': 'amount_untaxed', 'group_by': 'partner_id', 'domain': [('state', 'in', ['purchase', 'done'])],
             'width': '4'},
        ],
    },
    {
        'code': 'inventory', 'name': 'Inventory Operations', 'icon': 'truck', 'models': ['stock.picking'],
        'description': 'Transfers to process, late transfers and activity by operation type.',
        'filters': [('stock.picking', 'picking_type_id')],
        'items': [
            {'name': 'Ready to Process', 'type': 'tile', 'model': 'stock.picking', 'aggregate': 'count',
             'icon': 'box', 'domain': [('state', '=', 'assigned')], 'width': '4'},
            {'name': 'Waiting', 'type': 'tile', 'model': 'stock.picking', 'aggregate': 'count', 'icon': 'clock',
             'domain': [('state', 'in', ['confirmed', 'waiting'])], 'width': '4'},
            {'name': 'Done', 'type': 'tile', 'model': 'stock.picking', 'aggregate': 'count', 'icon': 'check',
             'domain': [('state', '=', 'done')], 'date_field': 'date_done', 'compare': 'previous_period', 'width': '4'},
            {'name': 'Transfers by Operation Type', 'type': 'bar', 'model': 'stock.picking', 'aggregate': 'count',
             'group_by': 'picking_type_id', 'width': '6'},
            {'name': 'Transfers by Status', 'type': 'doughnut', 'model': 'stock.picking', 'aggregate': 'count',
             'group_by': 'state', 'width': '6'},
        ],
    },
    {
        'code': 'contacts', 'name': 'Contacts', 'icon': 'users', 'models': ['res.partner'],
        'description': 'Companies and people by country, salesperson and month of creation.',
        'filters': [('res.partner', 'country_id')],
        'items': [
            {'name': 'Companies', 'type': 'tile', 'model': 'res.partner', 'aggregate': 'count', 'icon': 'building',
             'domain': [('is_company', '=', True)], 'width': '4'},
            {'name': 'People', 'type': 'tile', 'model': 'res.partner', 'aggregate': 'count', 'icon': 'user',
             'domain': [('is_company', '=', False)], 'width': '4'},
            {'name': 'New Contacts', 'type': 'tile', 'model': 'res.partner', 'aggregate': 'count', 'icon': 'users',
             'date_field': 'create_date', 'compare': 'previous_period', 'width': '4'},
            {'name': 'Contacts by Country', 'type': 'hbar', 'model': 'res.partner', 'aggregate': 'count',
             'group_by': 'country_id', 'width': '6'},
            {'name': 'New Contacts by Month', 'type': 'line', 'model': 'res.partner', 'aggregate': 'count',
             'group_by': 'create_date', 'interval': 'month', 'date_field': 'create_date', 'width': '6'},
        ],
    },
    {
        'code': 'employees', 'name': 'Employees', 'icon': 'briefcase', 'models': ['hr.employee'],
        'description': 'Headcount by department and job position.',
        'filters': [('hr.employee', 'department_id')],
        'items': [
            {'name': 'Employees', 'type': 'tile', 'model': 'hr.employee', 'aggregate': 'count', 'icon': 'users'},
            {'name': 'Headcount by Department', 'type': 'bar', 'model': 'hr.employee', 'aggregate': 'count',
             'group_by': 'department_id', 'width': '6'},
            {'name': 'Headcount by Job', 'type': 'pie', 'model': 'hr.employee', 'aggregate': 'count',
             'group_by': 'job_id', 'width': '6'},
        ],
    },
    {
        'code': 'projects', 'name': 'Project Tasks', 'icon': 'tasks', 'models': ['project.task'],
        'description': 'Open tasks by project and stage.',
        'filters': [('project.task', 'project_id')],
        'items': [
            {'name': 'Tasks', 'type': 'tile', 'model': 'project.task', 'aggregate': 'count', 'icon': 'tasks'},
            {'name': 'Tasks by Stage', 'type': 'funnel', 'model': 'project.task', 'aggregate': 'count',
             'group_by': 'stage_id', 'width': '6'},
            {'name': 'Tasks by Project', 'type': 'bar', 'model': 'project.task', 'aggregate': 'count',
             'group_by': 'project_id', 'width': '6'},
        ],
    },
]


class AxiTemplate(models.Model):
    _name = 'axi.template'
    _description = 'Insight Dashboard Template'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(readonly=True, copy=False)
    sequence = fields.Integer(default=10)
    description = fields.Text(translate=True)
    icon = fields.Char(default='chart-bar')
    builtin = fields.Boolean(readonly=True)
    required_models = fields.Char(string='Required Models', help='Technical names separated by commas.')
    data = fields.Text(required=True)
    available = fields.Boolean(compute='_compute_available', search='_search_available')

    def _required(self):
        return [m.strip() for m in (self.required_models or '').split(',') if m.strip()]

    def _compute_available(self):
        for template in self:
            template.available = all(m in self.env for m in template._required())

    def _search_available(self, operator, value):
        ids = self.search([]).filtered('available').ids
        from . import tools
        return [('id', 'in' if tools.positive(operator, value) else 'not in', ids)]

    @api.model
    def _sync_builtin(self):
        """Create or refresh the templates shipped with the module."""
        for sequence, spec in enumerate(TEMPLATES):
            data = json.dumps({'kind': 'spec', 'items': spec['items'], 'filters': spec['filters']})
            values = {'name': spec['name'], 'description': spec['description'], 'icon': spec['icon'],
                      'required_models': ','.join(spec['models']), 'data': data, 'builtin': True,
                      'sequence': sequence + 1}
            existing = self.with_context(active_test=False).search([('code', '=', spec['code'])], limit=1)
            if existing:
                existing.write(values)
            else:
                self.create(dict(values, code=spec['code']))

    def create_dashboard(self, name=None):
        self.ensure_one()
        if not self.available:
            raise UserError(_('The template %s needs apps that are not installed.', self.name))
        data = json.loads(self.data)
        if data.get('kind') == 'spec':
            names = [m for m in self._required() if m in self.env]
            dashboard = self.env['axi.dashboard'].create({'name': name or self.name})
            warnings = []
            self.env['axi.ai']._create_items(dashboard, data.get('items') or [], names, warnings)
            for model_name, fname in data.get('filters') or []:
                field = self.env['ir.model.fields']._get(model_name, fname)
                if field:
                    self.env['axi.filter'].create({'dashboard_id': dashboard.id, 'name': field.field_description,
                                                   'model_id': field.model_id.id, 'field_id': field.id})
            return dashboard, warnings
        return self.env['axi.dashboard']._import_data(data, name=name or self.name)

    @api.model
    def save_from_dashboard(self, dashboard_id, name):
        dashboard = self.env['axi.dashboard'].browse(dashboard_id).exists()
        if not dashboard:
            raise UserError(_('The dashboard was not found.'))
        data, _files = dashboard._export_data()
        names = sorted({i['model'] for i in data['items'] if i.get('model')})
        return self.create({'name': name or dashboard.name, 'description': dashboard.description,
                            'required_models': ','.join(names), 'data': json.dumps(data)}).id
