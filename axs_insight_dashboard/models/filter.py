import json

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from . import tools

FILTER_TYPES = ('many2one', 'selection', 'boolean', 'char', 'many2many')


class AxiFilter(models.Model):
    _name = 'axi.filter'
    _description = 'Insight Dashboard Filter'
    _order = 'sequence, id'

    dashboard_id = fields.Many2one('axi.dashboard', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, translate=True)
    model_id = fields.Many2one('ir.model', required=True, ondelete='cascade', domain="[('transient', '=', False)]")
    field_id = fields.Many2one('ir.model.fields', required=True, ondelete='cascade',
                               domain="[('model_id', '=', model_id), ('store', '=', True), "
                                      "('ttype', 'in', ('many2one', 'selection', 'boolean', 'char', 'many2many'))]")
    multiple = fields.Boolean(string='Several Values', default=True)
    default_value = fields.Text(default='[]', help='Values chosen when the dashboard opens, as a JSON list.')
    apply_all = fields.Boolean(string='Apply to Other Models', default=True,
                               help='Also filter items of other models that have a field with the same name '
                                    'and the same type.')

    @api.onchange('field_id')
    def _onchange_field_id(self):
        if self.field_id and not self.name:
            self.name = self.field_id.field_description

    @api.constrains('field_id', 'model_id', 'default_value')
    def _check_field(self):
        for flt in self:
            if flt.field_id.model_id != flt.model_id:
                raise ValidationError(_('The field of the filter %s must belong to its model.', flt.name))
            if flt.field_id.ttype not in FILTER_TYPES:
                raise ValidationError(_('The filter %s cannot use this kind of field.', flt.name))
            try:
                value = json.loads(flt.default_value or '[]')
            except ValueError as error:
                raise ValidationError(_('The default value of %s must be a JSON list.', flt.name)) from error
            if not isinstance(value, list):
                raise ValidationError(_('The default value of %s must be a JSON list.', flt.name))

    def _field_for(self, model):
        """Name of the field of ``model`` this filter applies to, or False."""
        self.ensure_one()
        fname = self.field_id.name
        if model._name == self.model_id.model:
            return fname if fname in model._fields else False
        if not self.apply_all or fname not in model._fields:
            return False
        field = model._fields[fname]
        if field.type != self.field_id.ttype or not field.store:
            return False
        if field.type in ('many2one', 'many2many') and field.comodel_name != self.field_id.relation:
            return False
        return fname

    def _domain(self, fname, values):
        kind = self.field_id.ttype
        if kind == 'boolean':
            wanted = {str(v).lower() in ('1', 'true', 'yes') for v in values}
            if len(wanted) != 1:
                return []
            return [(fname, '=', wanted.pop())]
        if kind in ('many2one', 'many2many'):
            ids = [int(v) for v in values if str(v).lstrip('-').isdigit()]
            return [(fname, 'in', ids)] if ids else []
        return [(fname, 'in', [str(v) for v in values])]

    def _default_values(self):
        try:
            value = json.loads(self.default_value or '[]')
        except ValueError:
            return []
        return value if isinstance(value, list) else []

    def _client_config(self):
        self.ensure_one()
        kind = self.field_id.ttype
        config = {'id': self.id, 'name': self.name, 'type': kind, 'multiple': self.multiple, 'options': [],
                  'remote': False}
        model = self.env[self.model_id.model] if self.model_id.model in self.env else None
        if model is None:
            return config
        if kind == 'selection':
            labels = tools.selection_labels(model, self.field_id.name)
            config['options'] = [{'id': key, 'name': label} for key, label in labels.items()]
        elif kind == 'boolean':
            config['options'] = [{'id': 'true', 'name': _('Yes')}, {'id': 'false', 'name': _('No')}]
        elif kind in ('many2one', 'many2many'):
            config['remote'] = True
            chosen = [int(v) for v in self._default_values() if str(v).isdigit()]
            comodel = self.env[self.field_id.relation] if self.field_id.relation in self.env else None
            if comodel is not None and tools.can(comodel, 'read'):
                config['options'] = self._options(comodel, '', 20)
                known = {o['id'] for o in config['options']}
                extra = comodel.browse([i for i in chosen if i not in known]).exists()
                config['options'] += [{'id': r.id, 'name': r.display_name} for r in extra]
        elif kind == 'char':
            groups = tools.read_groups(model, [], [(self.field_id.name, None)], ['__count'],
                                       order='value desc', limit=50)
            config['options'] = [{'id': g.keys[0][0], 'name': g.keys[0][1]} for g in groups if g.keys[0][0]]
        return config

    def _options(self, comodel, search, limit):
        if tools.MAJOR >= 18:
            found = comodel.name_search(search or '', limit=limit)
        else:
            found = comodel.name_search(search or '', limit=limit)
        return [{'id': rid, 'name': name} for rid, name in found]

    def search_options(self, search=''):
        """Values of a many2one filter matching the text typed by the user."""
        self.ensure_one()
        comodel = self.env[self.field_id.relation] if self.field_id.relation in self.env else None
        if comodel is None or not tools.can(comodel, 'read'):
            return []
        return self._options(comodel, search, 20)

    def _export_data(self):
        return {'key': self.id, 'name': self.name, 'model': self.model_id.model, 'field': self.field_id.name,
                'multiple': self.multiple, 'apply_all': self.apply_all, 'default_value': self.default_value}

    @api.model
    def _import_data(self, dashboard, data, warnings):
        field = self.env['ir.model.fields']._get(data.get('model') or '', data.get('field') or '')
        if not field:
            warnings.append(_('Filter %s was skipped: its field was not found.', data.get('name') or ''))
            return False
        default = data.get('default_value') or '[]'
        if field.ttype in ('many2one', 'many2many'):
            default = '[]'  # record ids differ between databases
        return self.create({'dashboard_id': dashboard.id, 'name': data.get('name') or field.field_description,
                            'model_id': field.model_id.id, 'field_id': field.id,
                            'multiple': bool(data.get('multiple', True)), 'apply_all': bool(data.get('apply_all', True)),
                            'default_value': default})
