"""AI assistance: dashboard and item generation from a description, prompt improvement and data summaries.

Every answer of the provider is treated as untrusted data: models, fields, types and filters are checked
against the database before anything is created, with the rights of the current user.
"""
import json
import logging
import re

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import tools
from .item import CHARTS, ICONS, TYPES, _plain, _readable

_logger = logging.getLogger(__name__)

PROVIDERS = [('openai', 'OpenAI'), ('anthropic', 'Anthropic'), ('gemini', 'Google Gemini'),
             ('compatible', 'OpenAI-compatible (Mistral, Groq, Ollama and others)')]
DEFAULT_URLS = {'openai': 'https://api.openai.com/v1', 'anthropic': 'https://api.anthropic.com/v1',
                'gemini': 'https://generativelanguage.googleapis.com/v1beta', 'compatible': ''}
DEFAULT_MODELS = {'openai': 'gpt-4o-mini', 'anthropic': 'claude-haiku-4-5', 'gemini': 'gemini-2.0-flash',
                  'compatible': ''}
LANGUAGES = [('en', 'English'), ('fr', 'French'), ('es', 'Spanish'), ('de', 'German'), ('it', 'Italian'),
             ('hi', 'Hindi'), ('ar', 'Arabic'), ('zh', 'Chinese')]
SIZES = {'small': (6, 8), 'medium': (10, 12), 'large': (15, 20)}
PARAM = 'axs_insight_dashboard.%s'
KEYWORDS = {
    'sale.order': ['sale', 'sales', 'quotation', 'quotations', 'order', 'orders', 'revenue', 'selling'],
    'sale.order.line': ['product sales', 'sold', 'lines'],
    'crm.lead': ['crm', 'lead', 'leads', 'opportunity', 'opportunities', 'pipeline', 'deal', 'deals'],
    'account.move': ['invoice', 'invoices', 'invoicing', 'bill', 'bills', 'accounting', 'receivable', 'payable'],
    'account.payment': ['payment', 'payments', 'cash'],
    'purchase.order': ['purchase', 'purchases', 'purchasing', 'vendor', 'vendors', 'supplier', 'suppliers', 'rfq'],
    'stock.picking': ['delivery', 'deliveries', 'receipt', 'receipts', 'transfer', 'transfers', 'shipping'],
    'stock.quant': ['stock', 'inventory', 'warehouse', 'on hand'],
    'product.product': ['product', 'products', 'catalog'],
    'hr.employee': ['employee', 'employees', 'staff', 'hr', 'people', 'headcount'],
    'hr.leave': ['leave', 'leaves', 'time off', 'absence', 'holidays'],
    'project.task': ['task', 'tasks', 'project', 'projects'],
    'mrp.production': ['manufacturing', 'production', 'mrp', 'work order'],
    'pos.order': ['pos', 'point of sale', 'shop', 'store'],
    'res.partner': ['contact', 'contacts', 'customer', 'customers', 'partner', 'partners', 'country'],
    'mail.activity': ['activity', 'activities', 'todo', 'follow-up'],
    'helpdesk.ticket': ['ticket', 'tickets', 'support', 'helpdesk'],
}


class AxiAi(models.AbstractModel):
    _name = 'axi.ai'
    _description = 'Insight Dashboard AI'

    # ------------------------------------------------------------------ provider

    def _param(self, key, default=''):
        return tools.get_param(self.env, PARAM % key, default)

    def _provider_ready(self):
        provider = self._param('ai_provider')
        if provider not in dict(PROVIDERS):
            return False
        if provider == 'compatible':
            return bool(self._param('ai_base_url') and self._param('ai_model'))
        return bool(self._param('ai_api_key'))

    def _complete(self, system, prompt, want_json=False):
        """Text answered by the configured provider."""
        import requests
        if not self._provider_ready():
            raise UserError(_('Set up an AI provider in Settings > Insight Dashboard first.'))
        provider = self._param('ai_provider')
        key = self._param('ai_api_key')
        base = (self._param('ai_base_url') or DEFAULT_URLS[provider]).rstrip('/')
        model = self._param('ai_model') or DEFAULT_MODELS[provider]
        timeout = int(self._param('ai_timeout', '60') or 60)
        try:
            if provider == 'anthropic':
                response = requests.post('%s/messages' % base, timeout=timeout, headers={
                    'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
                    json={'model': model, 'max_tokens': 4096, 'system': system,
                          'messages': [{'role': 'user', 'content': prompt}]})
                response.raise_for_status()
                answer = response.json()
                text = ''.join(part.get('text', '') for part in answer.get('content') or []
                               if part.get('type', 'text') == 'text')
            elif provider == 'gemini':
                body = {'systemInstruction': {'parts': [{'text': system}]},
                        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}]}
                if want_json:
                    body['generationConfig'] = {'responseMimeType': 'application/json'}
                response = requests.post('%s/models/%s:generateContent' % (base, model), timeout=timeout,
                                         headers={'x-goog-api-key': key, 'content-type': 'application/json'},
                                         json=body)
                response.raise_for_status()
                answer = response.json()
                parts = ((answer.get('candidates') or [{}])[0].get('content') or {}).get('parts') or []
                text = ''.join(part.get('text', '') for part in parts)
            else:
                headers = {'content-type': 'application/json'}
                if key:
                    headers['authorization'] = 'Bearer %s' % key
                body = {'model': model, 'messages': [{'role': 'system', 'content': system},
                                                     {'role': 'user', 'content': prompt}],
                        'temperature': 0.2}
                if want_json:
                    body['response_format'] = {'type': 'json_object'}
                response = requests.post('%s/chat/completions' % base, timeout=timeout, headers=headers, json=body)
                response.raise_for_status()
                answer = response.json()
                text = ((answer.get('choices') or [{}])[0].get('message') or {}).get('content') or ''
        except requests.HTTPError as error:
            detail = ''
            try:
                detail = error.response.json().get('error')
                detail = detail.get('message') if isinstance(detail, dict) else detail
            except (ValueError, AttributeError):
                detail = error.response.text[:200] if error.response is not None else ''
            raise UserError(_('The AI provider refused the request: %s', detail or error)) from None
        except (requests.RequestException, ValueError) as error:
            raise UserError(_('The AI provider could not be reached: %s', error)) from None
        text = (text or '').strip()
        if not text:
            raise UserError(_('The AI provider returned an empty answer.'))
        return text

    def _json(self, text):
        """The JSON object inside an answer, tolerating code fences and text around it."""
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
        try:
            return json.loads(text)
        except ValueError:
            match = re.search(r'\{.*\}', text, flags=re.S)
            if match:
                try:
                    return json.loads(match.group(0))
                except ValueError:
                    pass
        raise UserError(_('The AI answer could not be read. Try again or simplify the description.'))

    # ------------------------------------------------------------------ models and fields

    @api.model
    def guess_models(self, prompt, limit=4):
        """Models that match the words of a description, among the models the user can read."""
        text = ' %s ' % re.sub(r'[^\w\s.-]', ' ', (prompt or '').lower())
        scores = {}
        for model_name, words in KEYWORDS.items():
            if model_name not in self.env:
                continue
            score = sum(2 for w in words if ' %s ' % w in text or ' %ss ' % w in text)
            if score:
                scores[model_name] = score
        for record in self.env['ir.model'].sudo().search([('transient', '=', False)]):
            if record.model in scores or record.model.startswith(('ir.', 'base.', 'bus.', 'axi.')):
                continue
            name = (record.name or '').lower()
            if name and len(name) > 3 and ' %s ' % name in text:
                scores[record.model] = scores.get(record.model, 0) + 1
        ranked = sorted(scores, key=lambda m: -scores[m])
        result = [m for m in ranked if m in self.env and tools.can(self.env[m], 'read')][:limit]
        return self.env['ir.model'].search([('model', 'in', result)]).ids

    def _catalog(self, model_names):
        """Fields of the models described for the AI: measures, groupings and dates."""
        catalog = []
        for name in model_names:
            model = self.env[name]
            measures, groups, dates = [], [], []
            for fname, field in sorted(model._fields.items()):
                if not field.store or fname.startswith('_') or fname in ('id', 'create_uid', 'write_uid',
                                                                         'message_main_attachment_id'):
                    continue
                if not _readable(model, fname):
                    continue
                label = '%s (%s)' % (fname, field.string)
                if field.type in tools.NUMERIC and fname not in ('sequence', 'color'):
                    measures.append(label)
                elif field.type in ('many2one', 'selection', 'boolean'):
                    groups.append(label)
                elif field.type in ('date', 'datetime'):
                    dates.append(label)
            catalog.append({'model': name, 'description': model._description,
                            'measures': measures[:25], 'group_by': groups[:30], 'dates': dates[:10],
                            'records': model.search_count([]) if tools.can(model, 'read') else 0})
        return catalog

    def _system_prompt(self, count):
        types = ', '.join(k for k, _label in TYPES if k not in ('todo', 'view', 'iframe', 'text'))
        return (
            'You design Odoo dashboards. Answer with one JSON object only, no text around it: '
            '{"name": "dashboard title", "items": [item, ...]}. Each item is an object with: '
            '"name" (short title), "type" (one of: %s), "model" (one of the given models), '
            '"aggregate" (count, sum, avg, min or max), "measure" (a numeric field, needed unless aggregate is '
            'count), "group_by" (a field, needed for charts and grouped lists), "interval" (day, week, month, '
            'quarter or year, for date groupings), "series_by" (optional second grouping for line, area, bar and '
            'stacked charts), "date_field" (date field used by the period filter), "domain" (optional Odoo domain '
            'as a JSON list, for example [["state", "=", "sale"]]), "target" (optional number for kpi), '
            '"compare" (none, previous_period or previous_year, for tile and kpi), "width" (3, 4, 6, 8 or 12) '
            'and "icon" (one of: %s). Use only the fields listed. Start with 3 to 4 tile or kpi items, then '
            'charts, then at most one list. Create %s items.' % (types, ', '.join(ICONS), count))

    # ------------------------------------------------------------------ generation

    @api.model
    def improve_prompt(self, prompt, model_ids=None):
        if not (prompt or '').strip():
            raise UserError(_('Describe the dashboard first.'))
        names = self.env['ir.model'].browse(model_ids or []).mapped('model')
        system = ('You rewrite short requests for business dashboards into one precise paragraph: which '
                  'figures, groupings, periods and comparisons to show. Answer with the paragraph only.')
        text = prompt
        if names:
            text += '\nData available: %s' % ', '.join(names)
        return self._complete(system, text)[:2000]

    @api.model
    def generate(self, prompt, model_ids, count, dashboard=None, name=None, use_ai=True, allowed_types=None):
        """Create a dashboard (or add items to ``dashboard``); returns (dashboard, warnings)."""
        models_ = self.env['ir.model'].browse(model_ids or []).exists()
        names = [m.model for m in models_ if m.model in self.env and tools.can(self.env[m.model], 'read')]
        if not names:
            names = self.env['ir.model'].browse(self.guess_models(prompt)).mapped('model')
        if not names:
            raise UserError(_('Choose at least one model you can read.'))
        warnings = []
        if use_ai:
            user_prompt = json.dumps({'request': prompt or '', 'models': self._catalog(names)}, ensure_ascii=False)
            spec = self._json(self._complete(self._system_prompt(count), user_prompt, want_json=True))
            items = spec.get('items') if isinstance(spec, dict) else None
            if not isinstance(items, list) or not items:
                raise UserError(_('The AI answer contained no items.'))
            title = name or (isinstance(spec.get('name'), str) and spec['name'][:80]) or _('New Dashboard')
        else:
            items = []
            for model_name in names:
                items += self._auto_items(model_name, max(3, count // len(names)))
            items = items[:count]
            title = name or _('%s Overview', self.env[names[0]]._description)
        if allowed_types:
            items = [i for i in items if i.get('type') in allowed_types] or items
        if dashboard is None:
            dashboard = self.env['axi.dashboard'].create({'name': title})
        created = self._create_items(dashboard, items[:max(count, 1)], names, warnings)
        if not created:
            raise UserError(_('No valid item could be created. %s', ' '.join(warnings[:3])))
        return dashboard, warnings

    def _create_items(self, dashboard, specs, allowed, warnings):
        Item = self.env['axi.item']
        Fields = self.env['ir.model.fields']
        last = max(dashboard.item_ids.mapped('sequence') or [0])
        created = Item
        valid_types = dict(TYPES)
        for index, spec in enumerate(specs):
            if not isinstance(spec, dict):
                continue
            title = str(spec.get('name') or _('Item %s', index + 1))[:80]
            kind = spec.get('type') if spec.get('type') in valid_types else 'bar'
            if kind in ('todo', 'view', 'iframe', 'text'):
                warnings.append(_('%s was skipped: this type is not generated.', title))
                continue
            model_name = spec.get('model') if spec.get('model') in allowed else allowed[0]
            model = self.env[model_name]

            def field(name, kinds):
                name = str(name or '').split(' ')[0]
                fld = model._fields.get(name)
                if not fld or not fld.store or fld.type not in kinds:
                    return Fields
                return Fields._get(model_name, name)
            measure = field(spec.get('measure'), tools.NUMERIC)
            aggregate = spec.get('aggregate') if spec.get('aggregate') in ('count', 'sum', 'avg', 'min', 'max') \
                else 'count'
            if aggregate != 'count' and not measure:
                aggregate = 'count'
            group = field(spec.get('group_by'), tools.GROUPABLE)
            if kind in CHARTS and not group:
                group = field(self._first_group(model), tools.GROUPABLE)
                if not group:
                    warnings.append(_('%s was skipped: no field to group by.', title))
                    continue
            if kind == 'list' and spec.get('group_by') and not group:
                group = Fields
            series = field(spec.get('series_by'), tools.GROUPABLE) if kind in (
                'line', 'area', 'bar', 'stacked', 'hbar') else Fields
            date_field = field(spec.get('date_field'), ('date', 'datetime'))
            values = {
                'dashboard_id': dashboard.id, 'name': title, 'type': kind, 'source': 'model',
                'model_id': self.env['ir.model']._get(model_name).id, 'aggregate': aggregate,
                'measure_field_id': measure.id if aggregate != 'count' else False,
                'group_field_id': group.id if kind in CHARTS or (kind == 'list' and group) else False,
                'group_interval': spec.get('interval') if spec.get('interval') in tools.INTERVALS else 'month',
                'subgroup_field_id': series.id or False,
                'date_field_id': date_field.id or False, 'sequence': last + 10 * (index + 1),
            }
            if group and model._fields[group.name].type in ('date', 'datetime'):
                values['limit'] = 0
            if not date_field:
                default = Item.new({'model_id': values['model_id']})._default_date_field()
                values['date_field_id'] = default.id or False
            width = str(spec.get('width') or '')
            if width in ('2', '3', '4', '6', '8', '12'):
                values['width'] = width
            else:
                values['width'] = {'tile': '3', 'kpi': '3', 'list': '12'}.get(kind, '6')
            values['height'] = {'tile': '1', 'kpi': '2'}.get(kind, '3')
            if spec.get('icon') in ICONS:
                values['icon'] = spec['icon']
            if spec.get('compare') in ('previous_period', 'previous_year') and kind in ('tile', 'kpi'):
                values['compare'] = spec['compare']
            if kind == 'kpi' and spec.get('target') not in (None, ''):
                try:
                    tools.parse_amount(spec['target'])
                    values['target_text'] = str(spec['target'])
                except UserError:
                    pass
            if measure and model._fields[measure.name].type == 'monetary':
                values['unit'] = 'monetary'
            domain = spec.get('domain')
            if domain:
                values['domain'] = self._safe_domain(model, domain, title, warnings)
            try:
                with self.env.cr.savepoint():
                    created |= Item.create(values)
            except Exception as error:  # an invalid combination is skipped, the others are kept
                warnings.append(_('%(item)s was skipped: %(error)s', item=title,
                                  error=getattr(error, 'args', [error])[0]))
        return created

    def _safe_domain(self, model, domain, title, warnings):
        if isinstance(domain, str):
            try:
                domain = json.loads(domain)
            except ValueError:
                try:
                    domain = tools.parse_domain(domain)
                except UserError:
                    domain = None
        ok = isinstance(domain, list)
        if ok:
            for leaf in domain:
                if leaf in ('&', '|', '!'):
                    continue
                if not (isinstance(leaf, (list, tuple)) and len(leaf) == 3 and isinstance(leaf[0], str)
                        and leaf[0].split('.')[0] in model._fields
                        and leaf[1] in ('=', '!=', '>', '>=', '<', '<=', 'in', 'not in', 'ilike', 'not ilike',
                                        'like', '=like', '=ilike', 'child_of', 'parent_of')):
                    ok = False
                    break
        if ok:
            try:
                with self.env.cr.savepoint():
                    model.search_count([tuple(leaf) if isinstance(leaf, list) else leaf for leaf in domain])
            except Exception:
                ok = False
        if not ok:
            warnings.append(_('%s: the suggested filter was not valid and was removed.', title))
            return '[]'
        return repr([tuple(leaf) if isinstance(leaf, list) else leaf for leaf in domain])

    def _first_group(self, model):
        for name in ('stage_id', 'state', 'user_id', 'team_id', 'partner_id', 'categ_id', 'company_id'):
            if name in model._fields and model._fields[name].store:
                return name
        for name, field in model._fields.items():
            if field.store and field.type in ('many2one', 'selection') and not name.startswith(('create_',
                                                                                              'write_')):
                return name
        return False

    def _auto_items(self, model_name, count):
        """A sensible set of items for a model, without AI."""
        model = self.env[model_name]
        fields_ = model._fields
        label = model._description
        date = next((n for n in ('date_order', 'date', 'invoice_date', 'scheduled_date', 'date_deadline',
                                 'create_date') if n in fields_ and fields_[n].store), False)
        money = [n for n in ('amount_total', 'amount_untaxed', 'expected_revenue', 'price_subtotal',
                             'amount_residual', 'list_price', 'quantity', 'product_uom_qty')
                 if n in fields_ and fields_[n].store and fields_[n].type in tools.NUMERIC]
        groups = [n for n in ('stage_id', 'state', 'user_id', 'team_id', 'partner_id', 'categ_id', 'country_id',
                              'company_id', 'product_id', 'department_id', 'type', 'priority')
                  if n in fields_ and fields_[n].store and fields_[n].type in ('many2one', 'selection')]
        items = [{'name': _('%s', label), 'type': 'tile', 'model': model_name, 'aggregate': 'count',
                  'icon': 'list', 'date_field': date, 'compare': 'previous_period' if date else 'none'}]
        for name in money[:2]:
            items.append({'name': fields_[name].string, 'type': 'tile', 'model': model_name, 'aggregate': 'sum',
                          'measure': name, 'icon': 'money', 'date_field': date,
                          'compare': 'previous_period' if date else 'none'})
        if money:
            items.append({'name': _('Average %s', fields_[money[0]].string), 'type': 'tile', 'model': model_name,
                          'aggregate': 'avg', 'measure': money[0], 'icon': 'chart-line', 'date_field': date})
        measure = {'aggregate': 'sum', 'measure': money[0]} if money else {'aggregate': 'count'}
        if date:
            items.append(dict(measure, name=_('%s by Month', label), type='area' if money else 'line',
                              model=model_name, group_by=date, interval='month', date_field=date, width='8'))
        chart_types = ['pie', 'bar', 'doughnut', 'hbar', 'funnel', 'bar']
        for index, name in enumerate(groups[:5]):
            kind = 'funnel' if name == 'stage_id' else chart_types[index % len(chart_types)]
            items.append(dict(measure, name=_('%(label)s by %(field)s', label=label, field=fields_[name].string),
                              type=kind, model=model_name, group_by=name, date_field=date,
                              width='4' if kind in ('pie', 'doughnut', 'funnel') else '6'))
        if date and len(groups) >= 1:
            items.append(dict(measure, name=_('%(label)s by %(field)s and Month', label=label,
                                              field=fields_[groups[0]].string),
                              type='stacked', model=model_name, group_by=date, interval='month',
                              series_by=groups[0], date_field=date, width='12'))
        items.append({'name': _('Latest %s', label), 'type': 'list', 'model': model_name, 'aggregate': 'count',
                      'date_field': date, 'width': '12'})
        tiles = [i for i in items if i['type'] == 'tile'][:4]
        others = [i for i in items if i['type'] != 'tile']
        return (tiles + others)[:max(count, 4)]

    # ------------------------------------------------------------------ summaries

    @api.model
    def summarize(self, dashboard_id, state=None, level='brief', language='en'):
        dashboard = self.env['axi.dashboard'].browse(dashboard_id).exists()
        if not dashboard:
            raise UserError(_('The dashboard was not found.'))
        state = dashboard._clean_state(state or {})
        facts = self._facts(dashboard, state)
        if not facts:
            raise UserError(_('The dashboard shows no figures to summarize.'))
        lang = dict(LANGUAGES).get(language, 'English')
        if level == 'detailed':
            ask = ('Write a report in %s with a short overview, the main findings as bullet points, risks, and '
                   'three practical recommendations. Use only the figures given.' % lang)
        else:
            ask = ('Write a summary in %s of at most five sentences for a busy manager. Use only the figures '
                   'given.' % lang)
        system = ('You explain business dashboards in plain language. Never invent figures. Format the answer '
                  'in simple Markdown: paragraphs, "- " bullet points and **bold**.')
        period = state.get('period') or {}
        prompt = json.dumps({'dashboard': dashboard.name, 'period': period, 'figures': facts},
                            ensure_ascii=False) + '\n\n' + ask
        text = self._complete(system, prompt)
        summary = self.env['axi.ai.summary'].create({
            'dashboard_id': dashboard.id, 'level': level if level in ('brief', 'detailed') else 'brief',
            'language': language if language in dict(LANGUAGES) else 'en', 'body': _markdown(text),
            'period': self._period_label(period),
        })
        return {'id': summary.id, 'html': summary.body, 'pdf': '/report/pdf/%s/%d' % (
            'axs_insight_dashboard.report_ai_summary', summary.id)}

    def _period_label(self, period):
        preset = period.get('preset') or 'all'
        if preset == 'custom':
            return '%s - %s' % (period.get('start') or '', period.get('end') or '')
        labels = dict(tools.PRESETS)
        labels['all'] = 'All Time'
        return _(labels.get(preset, preset))

    def _facts(self, dashboard, state):
        facts = []
        for payload in dashboard.item_ids._client_payloads(state):
            if payload['error'] or payload['type'] in ('todo', 'view', 'iframe', 'text'):
                continue
            data = payload['data']
            fmt = payload['format']
            if payload['type'] in ('tile', 'kpi'):
                fact = {'item': payload['name'], 'value': _plain(data.get('value'), fmt)}
                if data.get('previous') is not None and 'previous' in data:
                    fact['previous_period'] = _plain(data['previous'], fmt)
                if data.get('target'):
                    fact['target'] = _plain(data['target'], fmt)
                facts.append(fact)
            elif payload['type'] == 'list':
                rows = data.get('rows') or []
                facts.append({'item': payload['name'], 'rows_shown': len(rows), 'total_rows': data.get('total')})
            else:
                points = []
                for serie in (data.get('series') or [])[:4]:
                    pairs = list(zip(data.get('labels') or [], serie['values']))[:15]
                    points.append({'series': serie['name'],
                                   'values': {label: _plain(value, fmt) for label, value in pairs}})
                facts.append({'item': payload['name'], 'chart': payload['type'], 'data': points})
        return facts


def _markdown(text):
    """Simple Markdown (paragraphs, bullet points, bold, headings) as safe HTML."""
    html = []
    bullets = []

    def inline(line):
        escaped = str(escape(line))
        return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', escaped)

    def flush():
        if bullets:
            html.append('<ul>%s</ul>' % ''.join('<li>%s</li>' % b for b in bullets))
            bullets.clear()
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        if re.match(r'^[-*] ', line):
            bullets.append(inline(line[2:]))
            continue
        flush()
        heading = re.match(r'^(#{1,4})\s+(.*)', line)
        if heading:
            html.append('<h4>%s</h4>' % inline(heading.group(2)))
        else:
            html.append('<p>%s</p>' % inline(line))
    flush()
    return Markup(''.join(html))


class AxiAiSummary(models.Model):
    _name = 'axi.ai.summary'
    _description = 'Insight Dashboard AI Summary'
    _order = 'create_date desc, id desc'

    dashboard_id = fields.Many2one('axi.dashboard', required=True, ondelete='cascade', index=True)
    user_id = fields.Many2one('res.users', default=lambda self: self.env.user, required=True)
    level = fields.Selection([('brief', 'Summary'), ('detailed', 'Detailed Report')], default='brief',
                             required=True)
    language = fields.Selection(LANGUAGES, default='en', required=True)
    period = fields.Char()
    body = fields.Html(sanitize=True)
