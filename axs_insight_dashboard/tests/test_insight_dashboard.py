import base64
import datetime
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.axs_insight_dashboard.models import tools


def _groups_field(env):
    return 'group_ids' if 'group_ids' in env['res.users']._fields else 'groups_id'


class MockServer:
    """A local HTTP server answering JSON, recording the requests it receives."""

    def __init__(self, answer):
        self.answer = answer
        self.requests = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self):
                length = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(length).decode() if length else ''
                owner.requests.append({'path': self.path, 'headers': dict(self.headers), 'body': body,
                                       'method': self.command})
                status, data = owner.answer(self.path, body, dict(self.headers))
                payload = json.dumps(data).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = _reply
            do_POST = _reply

            def log_message(self, *args):
                pass

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


class InsightCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tz='UTC', tracking_disable=True))
        env = cls.env
        groups = _groups_field(env)
        cls.group_user = env.ref('axs_insight_dashboard.group_axi_user')
        cls.group_manager = env.ref('axs_insight_dashboard.group_axi_manager')
        Users = env['res.users'].with_context(no_reset_password=True)
        cls.manager = Users.create({'name': 'Maya Manager', 'login': 'axi_manager', 'email': 'maya@example.com',
                                    groups: [(6, 0, [env.ref('base.group_user').id, cls.group_manager.id])]})
        cls.user_a = Users.create({'name': 'Adam User', 'login': 'axi_a', 'email': 'adam@example.com',
                                   groups: [(6, 0, [env.ref('base.group_user').id])]})
        cls.user_b = Users.create({'name': 'Bella User', 'login': 'axi_b', 'email': 'bella@example.com',
                                   groups: [(6, 0, [env.ref('base.group_user').id])]})
        cls.Model = env['ir.model']
        cls.partner_model = cls.Model._get('res.partner')
        cls.rate_model = cls.Model._get('res.currency.rate')
        cls.today = tools.user_today(env)[0]
        cls.country_a = env.ref('base.be')
        cls.country_b = env.ref('base.fr')
        cls.country_c = env.ref('base.de')
        tag = 'AXI %s' % id(cls)
        cls.tag = tag
        partners = []
        for index in range(6):
            partners.append({'name': '%s A%d' % (tag, index), 'country_id': cls.country_a.id, 'employee': index < 2,
                             'color': 1})
        for index in range(3):
            partners.append({'name': '%s B%d' % (tag, index), 'country_id': cls.country_b.id, 'employee': True,
                             'color': 2})
        partners.append({'name': '%s C0' % tag, 'country_id': cls.country_c.id, 'employee': False, 'color': 3})
        cls.partners = env['res.partner'].create(partners)
        cls.currency = env.ref('base.EUR')
        cls.currency.active = True
        month_start = cls.today.replace(day=1)
        rates = [(month_start, 1.5), (month_start + datetime.timedelta(days=1), 2.5),
                 (month_start - relativedelta(months=1), 4.0), (month_start - relativedelta(months=1, days=-2), 1.0)]
        env['res.currency.rate'].search([('currency_id', '=', cls.currency.id)]).unlink()
        cls.rates = env['res.currency.rate'].create([{
            'currency_id': cls.currency.id, 'name': day, 'rate': rate, 'company_id': env.company.id}
            for day, rate in rates])
        cls.dashboard = env['axi.dashboard'].create({'name': 'Test Dashboard'})

    def F(self, model, name):
        return self.env['ir.model.fields']._get(model, name)

    def item(self, **values):
        base = {'dashboard_id': self.dashboard.id, 'name': values.get('name', 'Item'), 'source': 'model'}
        base.update(values)
        return self.env['axi.item'].create(base)

    def partner_item(self, **values):
        values.setdefault('model_id', self.partner_model.id)
        values.setdefault('domain', repr([('name', 'like', self.tag)]))
        return self.item(**values)

    def payload(self, item, state=None, drill=None, page=0):
        state = item.dashboard_id._clean_state(state or {'period': {'preset': 'all'}})
        return item._payload(state, drill or [], page)


@tagged('post_install', '-at_install', 'axs_insight_dashboard')
class TestEngine(InsightCase):

    def test_periods_and_amounts(self):
        day = datetime.date(2026, 5, 20)  # a Wednesday
        self.assertEqual(tools.preset_range(self.env, 'this_month', day),
                         (datetime.date(2026, 5, 1), datetime.date(2026, 6, 1)))
        self.assertEqual(tools.preset_range(self.env, 'last_quarter', day),
                         (datetime.date(2026, 1, 1), datetime.date(2026, 4, 1)))
        self.assertEqual(tools.preset_range(self.env, 'this_week', day),
                         (datetime.date(2026, 5, 18), datetime.date(2026, 5, 25)))
        self.assertEqual(tools.preset_range(self.env, 'last_7_days', day),
                         (datetime.date(2026, 5, 14), datetime.date(2026, 5, 21)))
        self.assertEqual(tools.preset_range(self.env, 'year_to_date', day),
                         (datetime.date(2026, 1, 1), datetime.date(2026, 5, 21)))
        self.assertEqual(tools.preset_range(self.env, 'last_year_to_date', day),
                         (datetime.date(2025, 1, 1), datetime.date(2025, 5, 21)))
        self.assertEqual(tools.preset_range(self.env, 'last_12_months', day),
                         (datetime.date(2025, 6, 1), datetime.date(2026, 6, 1)))
        self.assertGreaterEqual(len(tools.PRESETS), 25)
        for key in tools.PRESET_KEYS:
            start, end = tools.preset_range(self.env, key, day)
            self.assertLess(start, end, key)
        self.assertEqual(tools.previous_range(datetime.date(2026, 5, 1), datetime.date(2026, 6, 1),
                                              'previous_period'),
                         (datetime.date(2026, 4, 1), datetime.date(2026, 5, 1)))
        self.assertEqual(tools.previous_range(datetime.date(2026, 5, 1), datetime.date(2026, 6, 1),
                                              'previous_year'),
                         (datetime.date(2025, 5, 1), datetime.date(2025, 6, 1)))
        self.assertEqual(tools.parse_amount('50k'), 50000)
        self.assertEqual(tools.parse_amount('2.5m'), 2500000)
        self.assertEqual(tools.parse_amount('3l'), 300000)
        self.assertEqual(tools.parse_amount('2cr'), 20000000)
        self.assertEqual(tools.parse_amount('1,250.5'), 1250.5)
        with self.assertRaises(UserError):
            tools.parse_amount('lots', self.env)
        # a datetime period is converted to UTC from the user's time zone
        domain = tools.date_domain(self.env(context={'tz': 'Asia/Karachi'}), self.env['res.partner'], 'create_date',
                                   datetime.date(2026, 5, 1), datetime.date(2026, 5, 2))
        self.assertEqual(domain, [('create_date', '>=', '2026-04-30 19:00:00'),
                                  ('create_date', '<', '2026-05-01 19:00:00')])

    def test_tiles_period_and_comparison(self):
        rate = self.F('res.currency.rate', 'rate')
        date = self.F('res.currency.rate', 'name')
        domain = repr([('currency_id', '=', self.currency.id)])
        tile = self.item(type='tile', model_id=self.rate_model.id, aggregate='sum', measure_field_id=rate.id,
                         date_field_id=date.id, domain=domain, compare='previous_period')
        data = self.payload(tile, {'period': {'preset': 'this_month'}})['data']
        self.assertAlmostEqual(data['value'], 4.0)
        # the month is in progress: it is compared with as many days of last month (rates on day 1 and day 3)
        self.assertAlmostEqual(data['previous'], 4.0 + (1.0 if self.today.day >= 3 else 0.0))
        data = self.payload(tile, {'period': {'preset': 'last_month'}})['data']
        self.assertAlmostEqual(data['value'], 5.0)
        self.assertAlmostEqual(data['previous'], 0.0)
        self.assertAlmostEqual(self.payload(tile)['data']['value'], 9.0)
        self.assertIsNone(self.payload(tile)['data']['previous'])
        tile.write({'aggregate': 'avg', 'compare': 'previous_year', 'multiplier': 10})
        data = self.payload(tile, {'period': {'preset': 'this_month'}})['data']
        self.assertAlmostEqual(data['value'], 20.0)
        self.assertEqual(data['previous'], 0.0)
        # a closed period compares whole periods
        self.assertEqual(tools.previous_range(datetime.date(2026, 4, 1), datetime.date(2026, 5, 1),
                                              'previous_period'), (datetime.date(2026, 3, 1),
                                                                   datetime.date(2026, 4, 1)))
        tile.write({'aggregate': 'count', 'multiplier': 1, 'period_mode': 'own', 'own_period': 'last_month'})
        self.assertEqual(self.payload(tile, {'period': {'preset': 'this_month'}})['data']['value'], 2)
        start = (self.today.replace(day=1)).isoformat()
        custom = {'period': {'preset': 'custom', 'start': start, 'end': start}}
        tile.period_mode = 'dashboard'
        self.assertEqual(self.payload(tile, custom)['data']['value'], 1)
        kpi = self.item(type='kpi', model_id=self.rate_model.id, aggregate='count', domain=domain,
                        target_text='8', kpi_style='ring')
        data = self.payload(kpi)['data']
        self.assertEqual((data['value'], data['target']), (4, 8))
        self.assertEqual(kpi.target, 8)
        with self.assertRaises(UserError):
            kpi.target_text = 'many'

    def test_charts_grouping_sort_limit_others(self):
        country = self.F('res.partner', 'country_id')
        bar = self.partner_item(type='bar', group_field_id=country.id, sort='value_desc', limit=2, show_others=True)
        data = self.payload(bar)['data']
        self.assertEqual(data['labels'], [self.country_a.name, self.country_b.name, 'Others'])
        self.assertEqual(data['series'][0]['values'], [6, 3, 1])
        Partner = self.env['res.partner']
        base = [('name', 'like', self.tag)]
        for label, domain, value in zip(data['labels'], data['domains'], data['series'][0]['values']):
            self.assertEqual(Partner.search_count(base + domain), value, label)
        bar.write({'sort': 'label_asc', 'limit': 0})
        self.assertEqual(self.payload(bar)['data']['labels'], sorted([self.country_a.name, self.country_b.name,
                                                                      self.country_c.name]))
        stacked = self.partner_item(type='stacked', group_field_id=country.id,
                                    subgroup_field_id=self.F('res.partner', 'employee').id, sort='value_desc')
        data = self.payload(stacked)['data']
        self.assertEqual(len(data['series']), 2)
        by_name = {s['name']: s['values'] for s in data['series']}
        self.assertEqual(by_name['Yes'][0] + by_name['No'][0], 6)
        self.assertEqual(data['total'], 10)
        self.assertEqual(len(data['series_domains']), 2)
        pie = self.partner_item(type='pie', group_field_id=self.F('res.partner', 'employee').id, aggregate='sum',
                                measure_field_id=self.F('res.partner', 'color').id)
        data = self.payload(pie)['data']
        self.assertEqual(dict(zip(data['labels'], data['series'][0]['values'])), {'Yes': 8, 'No': 7})
        line = self.partner_item(type='line', group_field_id=self.F('res.partner', 'create_date').id,
                                 group_interval='month', cumulative=True)
        data = self.payload(line)['data']
        self.assertEqual(data['series'][0]['values'][-1], 10)
        self.assertTrue(data['labels'][0])
        self.assertEqual(Partner.search_count(base + data['domains'][-1]), 10)
        # a field of the chart that no longer belongs to the model is refused
        with self.assertRaises(ValidationError):
            self.partner_item(type='bar', group_field_id=self.F('res.currency.rate', 'rate').id)
        with self.assertRaises(ValidationError):
            self.partner_item(type='bar')

    def test_drill_down_and_open_records(self):
        country = self.F('res.partner', 'country_id')
        item = self.partner_item(type='bar', group_field_id=country.id, sort='value_desc')
        self.env['axi.item.drill'].create({'item_id': item.id, 'field_id': self.F('res.partner', 'employee').id})
        data = self.payload(item)['data']
        self.assertTrue(data['drill']['can_drill'])
        step = {'domain': data['domains'][0], 'label': data['labels'][0]}
        data = self.payload(item, drill=[step])['data']
        self.assertEqual(data['drill']['depth'], 1)
        self.assertFalse(data['drill']['can_drill'])
        self.assertEqual(dict(zip(data['labels'], data['series'][0]['values'])), {'Yes': 2, 'No': 4})
        yes = data['labels'].index('Yes')
        action = item.open_records({'period': {'preset': 'all'}}, data['domains'][yes], [step])
        self.assertEqual(action['res_model'], 'res.partner')
        self.assertEqual(self.env['res.partner'].search_count(action['domain']), 2)
        with self.assertRaises(UserError):
            item.open_records({}, ['bad'], [])
        item.click_action = 'none'
        self.assertFalse(item.open_records({}, [], []))

    def test_lists(self):
        columns = [(0, 0, {'field_id': self.F('res.partner', 'name').id}),
                   (0, 0, {'field_id': self.F('res.partner', 'country_id').id, 'label': 'Land'}),
                   (0, 0, {'field_id': self.F('res.partner', 'color').id})]
        listing = self.partner_item(type='list', column_ids=columns, page_size=4,
                                    order_field_id=self.F('res.partner', 'name').id, order_desc=False)
        data = self.payload(listing)['data']
        self.assertEqual([c['label'] for c in data['columns']][1], 'Land')
        self.assertTrue(data['columns'][2]['number'])
        self.assertEqual((data['total'], len(data['rows'])), (10, 4))
        self.assertEqual(data['rows'][0]['cells'][0]['text'], '%s A0' % self.tag)
        self.assertEqual(data['rows'][0]['cells'][1]['text'], self.country_a.name)
        last = self.payload(listing, page=2)['data']
        self.assertEqual((last['page'], len(last['rows'])), (2, 2))
        self.assertEqual(self.payload(listing, page=99)['data']['page'], 2)
        grouped = self.partner_item(type='list', group_field_id=self.F('res.partner', 'country_id').id,
                                    sort='value_desc')
        data = self.payload(grouped)['data']
        self.assertTrue(data['grouped'])
        self.assertEqual(data['rows'][0]['cells'][1]['value'], 6)

    def test_header_filters(self):
        company_field = self.F('res.partner', 'company_id')
        country = self.F('res.partner', 'country_id')
        flt = self.env['axi.filter'].create({'dashboard_id': self.dashboard.id, 'model_id': self.partner_model.id,
                                             'field_id': country.id, 'name': 'Country'})
        company_filter = self.env['axi.filter'].create({
            'dashboard_id': self.dashboard.id, 'model_id': self.partner_model.id, 'field_id': company_field.id,
            'name': 'Company'})
        tile = self.partner_item(type='tile')
        rates = self.item(type='tile', model_id=self.rate_model.id, domain=repr([('currency_id', '=', self.currency.id)]))
        state = {'period': {'preset': 'all'}, 'filters': {str(flt.id): [self.country_b.id]}}
        self.assertEqual(self.payload(tile, state)['data']['value'], 3)
        # the country filter does not apply to currency rates, the company filter does (same field)
        self.assertEqual(self.payload(rates, state)['data']['value'], 4)
        other = self.env['res.company'].create({'name': 'Other Co'})
        state = {'period': {'preset': 'all'}, 'filters': {str(company_filter.id): [other.id]}}
        self.assertEqual(self.payload(rates, state)['data']['value'], 0)
        company_filter.apply_all = False
        self.assertEqual(self.payload(rates, state)['data']['value'], 4)
        config = flt._client_config()
        self.assertTrue(config['remote'])
        self.assertTrue(flt.search_options(self.country_b.name[:4]))
        selection = self.env['axi.filter'].create({
            'dashboard_id': self.dashboard.id, 'model_id': self.partner_model.id,
            'field_id': self.F('res.partner', 'type').id, 'name': 'Type', 'default_value': '["contact"]'})
        self.assertIn('contact', [o['id'] for o in selection._client_config()['options']])
        cleaned = self.dashboard._clean_state({})
        self.assertEqual(cleaned['filters'], {str(selection.id): ['contact']})
        with self.assertRaises(ValidationError):
            selection.default_value = 'not json'

    def test_sql_source(self):
        query = ("SELECT to_char(name, 'YYYY-MM') AS month, SUM(rate) AS total, COUNT(*) AS lines "
                 "FROM res_currency_rate WHERE currency_id = %d AND name >= %%(date_start)s "
                 "AND name < %%(date_end)s GROUP BY 1 ORDER BY 1" % self.currency.id)
        chart = self.item(type='bar', source='sql', sql_query=query, value_columns='total')
        data = self.payload(chart, {'period': {'preset': 'this_month'}})['data']
        self.assertEqual(data['series'][0]['values'], [4.0])
        data = self.payload(chart)['data']
        self.assertEqual(len(data['labels']), 2)
        tile = self.item(type='tile', source='sql', sql_query="SELECT 42 AS answer")
        self.assertEqual(self.payload(tile)['data']['value'], 42)
        listing = self.item(type='list', source='sql', sql_query="SELECT name, rate FROM res_currency_rate "
                                                                 "WHERE currency_id = %d ORDER BY name" % self.currency.id)
        data = self.payload(listing)['data']
        self.assertEqual(data['total'], 4)
        self.assertTrue(data['columns'][1]['number'])
        for bad in ("UPDATE res_partner SET name = 'x'", "SELECT 1; DELETE FROM res_partner",
                    "WITH x AS (DELETE FROM res_partner RETURNING id) SELECT count(*) FROM x", "SHOW ALL"):
            with self.assertRaises(ValidationError, msg=bad):
                self.item(type='tile', source='sql', sql_query=bad)
        # the query runs read-only: a function that writes fails and the transaction stays usable
        writer = self.item(type='tile', source='sql', sql_query="SELECT nextval('res_partner_id_seq')")
        payload = self.payload(writer)
        self.assertIn('read-only', payload['error'])
        self.assertEqual(self.env['res.partner'].search_count([('name', 'like', self.tag)]), 10)
        broken = self.item(type='tile', source='sql', sql_query="SELECT missing_column FROM res_partner")
        self.assertTrue(self.payload(broken)['error'])
        self.env['res.partner'].create({'name': 'still writable'})

    def test_api_source(self):
        def answer(path, body, headers):
            if headers.get('Authorization') != 'Bearer s3cret':
                return 401, {'error': 'no'}
            return 200, {'data': {'items': [{'region': 'North', 'sales': 120, 'orders': 4},
                                            {'region': 'South', 'sales': 80.5, 'orders': 2}]}}
        with MockServer(answer) as server:
            item = self.env['axi.item'].with_user(self.manager).create({
                'dashboard_id': self.dashboard.id, 'name': 'API', 'type': 'bar', 'source': 'api',
                'api_url': server.url + '/sales', 'api_path': 'data.items',
                'api_headers': '{"Authorization": "Bearer s3cret"}', 'value_columns': 'sales'})
            data = self.payload(item)['data']
            self.assertEqual(data['labels'], ['North', 'South'])
            self.assertEqual(data['series'][0]['values'], [120, 80.5])
            self.assertEqual(server.requests[0]['method'], 'GET')
            item.sudo().api_path = 'data.missing'
            self.assertIn('not found', self.payload(item)['error'])
            item.sudo().api_headers = '{}'
            self.assertIn('could not be read', self.payload(item)['error'])
            item.sudo().write({'api_method': 'post', 'api_body': '{"year": 2026}', 'api_path': 'data.items',
                               'api_headers': '{"Authorization": "Bearer s3cret"}', 'type': 'tile',
                               'value_columns': 'orders'})
            self.assertEqual(self.payload(item)['data']['value'], 4)
            self.assertEqual(json.loads(server.requests[-1]['body']), {'year': 2026})
        # only managers read the headers
        with self.assertRaises(AccessError):
            item.with_user(self.user_a).read(['api_headers'])

    def test_file_sources(self):
        import xlsxwriter
        csv_data = 'Region;Sales;Orders\nNorth;1.200,50;3\nSouth;300;1\n'.encode()
        item = self.item(type='bar', source='file', file_data=base64.b64encode(csv_data).decode(), file_name='sales.csv')
        data = self.payload(item)['data']
        self.assertEqual(data['labels'], ['North', 'South'])
        self.assertEqual([s['name'] for s in data['series']], ['Sales', 'Orders'])
        self.assertEqual(data['series'][0]['values'], [1200.5, 300])
        self.assertEqual((item.sync_rows, item.sync_error), (3, False))
        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer)
        book.add_worksheet('Summary').write_row(0, 0, ['Nothing'])
        sheet = book.add_worksheet('Data')
        for row, values in enumerate([['Month', 'Revenue'], ['Jan', 10], ['Feb', 20.5], ['Mar', 30]]):
            sheet.write_row(row, 0, values)
        book.close()
        item.write({'file_data': base64.b64encode(buffer.getvalue()).decode(), 'file_name': 'book.xlsx', 'file_sheet': 'Data',
                    'type': 'line'})
        self.assertEqual(item.file_sheets(), ['Summary', 'Data'])
        data = self.payload(item)['data']
        self.assertEqual(data['series'][0]['values'], [10, 20.5, 30])
        item.file_sheet = 'Nope'
        self.assertTrue(item.sync_error)
        self.assertIn('Nope', self.payload(item)['error'])
        item.write({'file_sheet': False, 'label_column': 'Missing'})
        self.assertIn('Missing', self.payload(item)['error'])

    def test_alerts(self):
        domain = repr([('currency_id', '=', self.currency.id)])
        kpi = self.item(type='kpi', model_id=self.rate_model.id, domain=domain, target_text='10', alert_active=True,
                        alert_operator='below', alert_user_ids=[(6, 0, self.user_a.ids)])
        Mail = self.env['mail.mail']
        before = Mail.search_count([])
        self.env['axi.item']._cron_check_alerts()
        self.assertEqual(kpi.alert_state, 'alert')
        self.assertEqual(kpi.alert_last_value, 4)
        mails = Mail.search([], order='id desc', limit=1)
        self.assertEqual(Mail.search_count([]), before + 1)
        self.assertIn(self.user_a.partner_id, mails.recipient_ids)
        self.env['axi.item']._cron_check_alerts()
        self.assertEqual(Mail.search_count([]), before + 1, 'one e-mail until the value is back to normal')
        kpi.write({'alert_value_text': '3'})
        self.env['axi.item']._cron_check_alerts()
        self.assertEqual(kpi.alert_state, 'ok')
        kpi.write({'alert_operator': 'above'})
        kpi.action_check_alert()
        self.assertEqual((kpi.alert_state, Mail.search_count([])), ('alert', before + 2))

    def test_todo(self):
        todo = self.item(type='todo', name='Follow-ups')
        Todo = self.env['axi.todo']
        first = Todo.add_task(todo.id, 'Call the bank')
        second = Todo.add_task(todo.id, 'Send the report')
        self.assertEqual(len(todo.todo_ids), 2)
        Todo.move_task(second['id'], 'progress', [second['id'], first['id']])
        tasks = {t.id: t for t in todo.todo_ids}
        self.assertEqual(tasks[second['id']].status, 'progress')
        self.assertLess(tasks[second['id']].sequence, tasks[first['id']].sequence)
        with self.assertRaises(UserError):
            Todo.add_task(todo.id, '  ')
        with self.assertRaises(UserError):
            Todo.create({'item_id': self.partner_item(type='tile').id, 'name': 'x'})
        Mail = self.env['mail.mail']
        before = Mail.search_count([])
        tasks[first['id']].write({'user_ids': [(6, 0, self.user_a.ids)], 'deadline': self.today - relativedelta(days=1)})
        self.assertEqual(Mail.search_count([]), before + 1)
        self.assertTrue(tasks[first['id']].is_overdue)
        personal = Todo.with_user(self.user_b).create({'item_id': todo.id, 'name': 'Private', 'visibility': 'personal'})
        self.assertNotIn(personal, Todo.with_user(self.user_a).search([('item_id', '=', todo.id)]))
        self.assertIn(personal, Todo.with_user(self.user_b).search([('item_id', '=', todo.id)]))
        data = self.payload(todo)['data']
        self.assertEqual(len(data['statuses']), 5)
        tasks[first['id']].set_status('done')
        self.assertEqual(tasks[first['id']].status, 'done')


@tagged('post_install', '-at_install', 'axs_insight_dashboard')
class TestAccess(InsightCase):

    def test_visibility_and_editing(self):
        Dashboard = self.env['axi.dashboard']
        private = Dashboard.with_user(self.user_a).create({'name': 'Adam private', 'visibility': 'private'})
        self.assertNotIn(private, Dashboard.with_user(self.user_b).search([]))
        self.assertIn(private, Dashboard.with_user(self.manager).search([]))
        private.with_user(self.user_a).write({'visibility': 'groups',
                                             'viewer_group_ids': [(6, 0, self.group_manager.ids)]})
        self.assertNotIn(private, Dashboard.with_user(self.user_b).search([]))
        private.with_user(self.user_a).visibility = 'all'
        shared = private.with_user(self.user_b)
        self.assertEqual(shared.search([('id', '=', private.id)]), shared)
        self.assertFalse(shared.can_edit)
        with self.assertRaises(AccessError):
            shared.write({'name': 'Hacked'})
        with self.assertRaises(AccessError):
            shared.save_layout([])
        with self.assertRaises(AccessError):
            self.env['axi.item'].with_user(self.user_b).create({
                'dashboard_id': private.id, 'name': 'x', 'type': 'tile', 'model_id': self.partner_model.id})
        self.assertTrue(shared.toggle_favorite())
        self.assertIn(self.user_b, private.favorite_user_ids)
        self.assertFalse(shared.toggle_favorite())
        private.with_user(self.user_a).editor_user_ids = [(6, 0, self.user_b.ids)]
        self.assertTrue(private.with_user(self.user_b).can_edit)
        self.assertIn(private, Dashboard.with_user(self.user_b).search([('can_edit', '=', True)]))
        private.with_user(self.user_b).name = 'Edited by Bella'
        # viewers see only the records their own rights allow
        item = self.env['axi.item'].with_user(self.user_a).create({
            'dashboard_id': private.id, 'name': 'Users', 'type': 'tile',
            'model_id': self.Model._get('res.groups').id})
        portal = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Portal', 'login': 'axi_portal', _groups_field(self.env): [(6, 0, [self.env.ref('base.group_portal').id])]})
        with self.assertRaises(AccessError):
            self.env['axi.dashboard'].with_user(portal).search([])
        chart = self.env['axi.item'].with_user(self.user_a).create({
            'dashboard_id': private.id, 'name': 'Partners by country', 'type': 'bar',
            'model_id': self.partner_model.id, 'aggregate': 'sum', 'measure_field_id': self.F('res.partner', 'color').id,
            'group_field_id': self.F('res.partner', 'country_id').id,
            'date_field_id': self.F('res.partner', 'create_date').id,
            'drill_ids': [(0, 0, {'field_id': self.F('res.partner', 'employee').id})],
            'column_ids': [(0, 0, {'field_id': self.F('res.partner', 'name').id})]})
        self.env['axi.filter'].with_user(self.user_a).create({
            'dashboard_id': private.id, 'name': 'Country', 'model_id': self.partner_model.id,
            'field_id': self.F('res.partner', 'country_id').id})
        self.env.invalidate_all()
        result = Dashboard.with_user(self.user_b).get_dashboard(private.id)
        self.assertEqual(result['dashboard']['id'], private.id)
        self.assertIn(item.id, [i['id'] for i in result['items']])
        payload = next(i for i in result['items'] if i['id'] == chart.id)
        self.assertFalse(payload['error'])
        self.assertTrue(payload['data']['labels'])
        data, _files = private.with_user(self.user_b)._export_data()
        self.assertEqual(data['items'][-1]['group_by'], 'country_id')
        Dashboard.with_user(self.user_b).browse(private.id).save_state({'period': {'preset': 'last_month'}})
        again = Dashboard.with_user(self.user_b).get_dashboard(private.id)
        self.assertEqual(again['state']['period']['preset'], 'last_month')
        self.assertEqual(Dashboard.with_user(self.user_a).get_dashboard(private.id)['state']['period']['preset'], 'all')

    def test_sql_and_api_for_managers_only(self):
        mine = self.env['axi.dashboard'].with_user(self.user_a).create({'name': 'Mine'})
        with self.assertRaises(AccessError):
            self.env['axi.item'].with_user(self.user_a).create({
                'dashboard_id': mine.id, 'name': 'SQL', 'type': 'tile', 'source': 'sql', 'sql_query': 'SELECT 1'})
        sql = self.env['axi.item'].with_user(self.manager).create({
            'dashboard_id': mine.id, 'name': 'SQL', 'type': 'tile', 'source': 'sql', 'sql_query': 'SELECT 1'})
        with self.assertRaises(AccessError):
            sql.with_user(self.user_a).write({'sql_query': 'SELECT 2'})
        with self.assertRaises(AccessError):
            sql.with_user(self.user_a).write({'name': 'Renamed'})
        mine.with_user(self.user_a).save_layout([{'id': sql.id, 'width': '6', 'height': '2'}])
        self.assertEqual((sql.width, sql.height), ('6', '2'))
        preview = self.env['axi.item'].with_user(self.user_a).preview(
            {'type': 'tile', 'source': 'sql', 'dashboard_id': mine.id}, False)
        self.assertTrue(preview['error'])

    def test_company_rule(self):
        other = self.env['res.company'].create({'name': 'Branch'})
        dashboard = self.env['axi.dashboard'].create({'name': 'Branch board', 'company_id': other.id})
        self.assertNotIn(dashboard, self.env['axi.dashboard'].with_user(self.user_a).search([]))
        self.user_a.write({'company_ids': [(4, other.id)]})
        self.assertIn(dashboard, self.env['axi.dashboard'].with_user(self.user_a).with_context(
            allowed_company_ids=[self.env.company.id, other.id]).search([]))


@tagged('post_install', '-at_install', 'axs_insight_dashboard')
class TestTools(InsightCase):

    def test_export_import(self):
        country = self.F('res.partner', 'country_id')
        chart = self.partner_item(type='bar', group_field_id=country.id, color='#123456', icon='users')
        self.env['axi.item.drill'].create({'item_id': chart.id, 'field_id': self.F('res.partner', 'employee').id})
        self.partner_item(type='list', column_ids=[(0, 0, {'field_id': self.F('res.partner', 'name').id})])
        self.item(type='line', source='file', file_data=base64.b64encode(b'a,b\nx,1\ny,2\n').decode(), file_name='d.csv')
        self.env['axi.filter'].create({'dashboard_id': self.dashboard.id, 'model_id': self.partner_model.id,
                                       'field_id': country.id, 'name': 'Country'})
        data, _files = self.dashboard._export_data()
        json.dumps(data)
        copy, warnings = self.env['axi.dashboard']._import_data(data, name='Copy')
        self.assertEqual(len(copy.item_ids), 3)
        new_chart = copy.item_ids.filtered(lambda i: i.type == 'bar')
        self.assertEqual((new_chart.group_field_id, new_chart.color, len(new_chart.drill_ids)),
                         (country, '#123456', 1))
        self.assertEqual(len(copy.filter_ids), 1)
        self.assertEqual(self.payload(new_chart)['data']['series'][0]['values'],
                         self.payload(chart)['data']['series'][0]['values'])
        # the file goes with the archive, not with the plain JSON file
        self.assertFalse(copy.item_ids.filtered(lambda i: i.source == 'file').file_data)
        action = self.dashboard.action_export_zip()
        attachment = self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        wizard = self.env['axi.import.wizard'].create({'file': base64.b64encode(attachment.raw).decode(), 'name': 'From zip'})
        wizard.action_import()
        imported = wizard.dashboard_id
        self.assertEqual(tools.binary_bytes(imported.item_ids.filtered(lambda i: i.source == 'file').file_data),
                         b'a,b\nx,1\ny,2\n')
        data['items'].append({'name': 'Ghost', 'type': 'tile', 'source': 'model', 'model': 'no.such.model'})
        _dashboard, warnings = self.env['axi.dashboard']._import_data(data)
        self.assertTrue(any('no.such.model' in w for w in warnings))
        with self.assertRaises(UserError):
            self.env['axi.dashboard']._import_data({'format': 'other'})
        json_action = self.dashboard.action_export_json()
        self.assertTrue(json_action['url'].startswith('/web/content/'))

    def test_templates_and_quick_build(self):
        Template = self.env['axi.template']
        self.assertEqual(Template.search_count([('builtin', '=', True)]), 8)
        contacts = Template.search([('code', '=', 'contacts')])
        self.assertTrue(contacts.available)
        self.assertIn(contacts, Template.search([('available', '=', True)]))
        dashboard, warnings = contacts.create_dashboard('Contacts board')
        self.assertEqual(len(dashboard.item_ids), 5)
        self.assertEqual(len(dashboard.filter_ids), 1)
        payloads = dashboard.item_ids._client_payloads(dashboard._clean_state({}))
        self.assertFalse([p for p in payloads if p['error']])
        saved = Template.browse(Template.save_from_dashboard(self.dashboard.id, 'Mine'))
        self.assertEqual(saved.required_models, '')
        copy, _w = saved.create_dashboard()
        self.assertEqual(copy.name, 'Mine')
        wizard = self.env['axi.build.wizard'].create({'use_ai': False, 'model_ids': [(6, 0, self.partner_model.ids)],
                                                      'size': 'small', 'name': 'Partners'})
        action = wizard.action_generate()
        built = self.env['axi.dashboard'].browse(action['params']['dashboard_id'])
        self.assertEqual(built.name, 'Partners')
        self.assertGreaterEqual(len(built.item_ids), 6)
        payloads = built.item_ids._client_payloads(built._clean_state({}))
        self.assertFalse([p for p in payloads if p['error']], payloads)
        self.assertIn('tile', built.item_ids.mapped('type'))
        self.assertTrue(set(built.item_ids.mapped('type')) & {'bar', 'pie', 'line', 'area', 'doughnut'})
        guessed = self.env['axi.ai'].guess_models('customers by country and contacts created per month')
        self.assertIn(self.partner_model.id, guessed)

    def test_ai_providers(self):
        spec = {'name': 'Partner Insights', 'items': [
            {'name': 'Contacts', 'type': 'tile', 'model': 'res.partner', 'aggregate': 'count', 'icon': 'users'},
            {'name': 'By Country', 'type': 'bar', 'model': 'res.partner', 'aggregate': 'count',
             'group_by': 'country_id', 'domain': [['name', 'like', self.tag]]},
            {'name': 'Bad filter', 'type': 'pie', 'model': 'res.partner', 'group_by': 'country_id',
             'domain': [['no_field', '=', 1]]},
            {'name': 'Made up', 'type': 'bar', 'model': 'res.partner', 'group_by': 'no_such_field'},
            {'name': 'Web', 'type': 'iframe', 'model': 'res.partner'},
        ]}
        summary_text = 'Contacts grew.\n\n- **Belgium** leads with 6\n- France follows'

        def answer(path, body, headers):
            request = json.loads(body)
            wants_json = 'JSON object' in json.dumps(request)
            text = json.dumps(spec) if wants_json else summary_text
            if path.endswith('/messages'):
                return 200, {'content': [{'type': 'text', 'text': text}]}
            if ':generateContent' in path:
                return 200, {'candidates': [{'content': {'parts': [{'text': text}]}}]}
            return 200, {'choices': [{'message': {'content': '```json\n%s\n```' % text if wants_json else text}}]}
        Param = self.env['ir.config_parameter'].sudo()
        set_param = lambda key, value: tools.set_param(self.env, key, value)  # noqa: E731
        self.assertFalse(self.env['axi.ai']._provider_ready())
        with self.assertRaises(UserError):
            self.env['axi.ai'].summarize(self.dashboard.id)
        with MockServer(answer) as server:
            for provider in ('openai', 'anthropic', 'gemini', 'compatible'):
                set_param('axs_insight_dashboard.ai_provider', provider)
                set_param('axs_insight_dashboard.ai_api_key', 'key-%s' % provider)
                set_param('axs_insight_dashboard.ai_base_url', server.url + '/v1')
                set_param('axs_insight_dashboard.ai_model', 'test-model')
                self.assertTrue(self.env['axi.ai']._provider_ready())
                dashboard, warnings = self.env['axi.ai'].generate('contacts by country', [], 10)
                self.assertEqual(dashboard.name, 'Partner Insights', provider)
                types = sorted(dashboard.item_ids.mapped('type'))
                self.assertEqual(types, ['bar', 'bar', 'pie', 'tile'], '%s %s' % (provider, warnings))
                bad = dashboard.item_ids.filtered(lambda i: i.name == 'Bad filter')
                self.assertEqual(bad.domain, '[]')
                self.assertTrue(any('iframe' in w or 'not generated' in w for w in warnings))
                self.assertTrue(any('Bad filter' in w for w in warnings))
                request = server.requests[-1]
                if provider == 'anthropic':
                    self.assertEqual(request['headers'].get('x-api-key'), 'key-anthropic')
                    self.assertTrue(request['path'].endswith('/v1/messages'))
                elif provider == 'gemini':
                    self.assertEqual(request['headers'].get('x-goog-api-key'), 'key-gemini')
                    self.assertIn('/models/test-model:generateContent', request['path'])
                else:
                    self.assertEqual(request['headers'].get('authorization') or request['headers'].get('Authorization'),
                                     'Bearer key-%s' % provider)
                    self.assertTrue(request['path'].endswith('/v1/chat/completions'))
                result = self.env['axi.ai'].summarize(dashboard.id, {}, 'detailed', 'fr')
                self.assertIn('<li><b>Belgium</b> leads with 6</li>', result['html'])
                facts = json.loads(server.requests[-1]['body'])
                self.assertIn('French', json.dumps(facts))
            improved = self.env['axi.ai'].improve_prompt('sales', [])
            self.assertTrue(improved)
            summary = self.env['axi.ai.summary'].search([], limit=1)
            html = self.env['ir.actions.report']._render_qweb_html(
                'axs_insight_dashboard.action_report_ai_summary', summary.ids)[0]
            self.assertIn(b'Belgium', html)
            wizard = self.env['axi.build.wizard'].create({'prompt': 'contacts', 'use_ai': True, 'mode': 'items',
                                                          'dashboard_id': self.dashboard.id, 'item_count': 2})
            wizard.action_generate()
            self.assertEqual(len(self.dashboard.item_ids), 2)

        def refuse(path, body, headers):
            return 401, {'error': {'message': 'Invalid key'}}
        with MockServer(refuse) as server:
            set_param('axs_insight_dashboard.ai_base_url', server.url)
            with self.assertRaisesRegex(UserError, 'Invalid key'):
                self.env['axi.ai'].generate('contacts', self.partner_model.ids, 5)

    def test_exports_and_sharing_tools(self):
        import xlsxwriter  # noqa: F401 (needed by the export)
        chart = self.partner_item(type='bar', group_field_id=self.F('res.partner', 'country_id').id)
        url = chart.export_xlsx({'period': {'preset': 'all'}})
        attachment = self.env['ir.attachment'].browse(int(url.split('/')[3].split('?')[0]))
        rows = tools.read_xlsx(attachment.raw)
        # blank rows are skipped by the reader: title, header, then the data
        self.assertEqual(rows[1][0], 'Label')
        self.assertEqual(sum(r[1] for r in rows[2:]), 10)
        listing = self.partner_item(type='list', page_size=3)
        url = listing.export_xlsx({})
        rows = tools.read_xlsx(self.env['ir.attachment'].browse(int(url.split('/')[3].split('?')[0])).raw)
        self.assertEqual(len(rows) - 2, 10, 'every record, not only the first page')
        png = ('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk'
               '+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
        url = self.dashboard.export_pdf([{'name': 'Chart', 'width': '6', 'image': png}])
        self.assertTrue(url.startswith('/web/content/'))
        with self.assertRaises(UserError):
            self.dashboard.export_pdf([{'name': 'Bad', 'image': 'javascript:alert(1)'}])
        Channel = self.env['discuss.channel' if 'discuss.channel' in self.env else 'mail.channel']
        channel = Channel.create({'name': 'axi-test', 'channel_type': 'channel'})
        message = self.env['mail.message'].browse(chart.post_to_channel(channel.id, png, 'Look'))
        self.assertEqual(message.attachment_ids.mimetype, 'image/png')
        self.assertIn('Look', message.body)
        self.assertIsInstance(self.env['axi.item'].channel_choices(), list)
        # palette from the logo
        from PIL import Image
        image = Image.new('RGB', (40, 20), (200, 30, 30))
        for x in range(20, 40):
            for y in range(20):
                image.putpixel((x, y), (20, 60, 200))
        buffer = io.BytesIO()
        image.save(buffer, 'PNG')
        self.env.company.logo = base64.b64encode(buffer.getvalue()).decode()
        colors = self.env['axi.dashboard'].palette_from_logo(self.dashboard.id).split(',')
        self.assertEqual(len(colors), 6)
        self.assertEqual(self.dashboard.palette, 'custom')
        # menu
        self.dashboard.write({'show_in_menu': True})
        menu = self.dashboard.menu_id
        self.assertTrue(menu and self.dashboard.action_id.tag == 'axi_dashboard')
        self.assertEqual(self.dashboard.action_id.params, {'dashboard_id': self.dashboard.id})
        self.dashboard.show_in_menu = False
        self.assertFalse(menu.exists())
        # add a standard view
        action = self.env.ref('base.action_partner_form')
        item_id = self.env['axi.item'].create_from_action(self.dashboard.id, 'Partners', action.id, 'kanban',
                                                          [('is_company', '=', True)], {'group_by': ['country_id'],
                                                                                        'search_default_x': 1})
        data = self.payload(self.env['axi.item'].browse(item_id))['data']
        self.assertEqual((data['res_model'], data['view_mode'], data['group_by']), ('res.partner', 'kanban',
                                                                                    ['country_id']))
        self.assertEqual(data['domain'], [['is_company', '=', True]])
        # copy, move and preview
        target = self.env['axi.dashboard'].create({'name': 'Target'})
        chart.copy_to(target.id)
        self.assertEqual(len(target.item_ids), 1)
        chart.copy_to(target.id, move=True)
        self.assertEqual((len(target.item_ids), chart.dashboard_id), (2, target))
        preview = self.env['axi.item'].preview({'type': 'pie', 'sort': 'value_desc'}, chart.id)
        self.assertEqual(preview['type'], 'pie')
        self.assertEqual(preview['data']['labels'][0], self.country_a.name)
        preview = self.env['axi.item'].preview({'type': 'bar', 'model_id': self.partner_model.id,
                                                'dashboard_id': target.id}, False)
        self.assertTrue(preview['error'])
        copy = self.dashboard.copy()
        self.assertEqual(len(copy.item_ids), len(self.dashboard.item_ids))

    def test_scale(self):
        self.env['res.partner'].create([{'name': '%s bulk %d' % (self.tag, i), 'country_id': (
            self.country_a, self.country_b, self.country_c)[i % 3].id, 'color': i % 7} for i in range(3000)])
        chart = self.partner_item(type='bar', group_field_id=self.F('res.partner', 'country_id').id,
                                  aggregate='sum', measure_field_id=self.F('res.partner', 'color').id)
        listing = self.partner_item(type='list')
        data = self.payload(chart)['data']
        self.assertEqual(sum(data['series'][0]['values']), sum(i % 7 for i in range(3000)) + 15)
        self.assertEqual(self.payload(listing)['data']['total'], 3010)
        self.assertEqual(len(self.payload(listing)['data']['rows']), 10)


@tagged('post_install', '-at_install', 'axs_insight_dashboard')
class TestShare(HttpCase):

    def test_public_page(self):
        admin = self.env.ref('base.user_admin')
        dashboard = self.env['axi.dashboard'].create({'name': 'Public board', 'share_active': True,
                                                      'user_id': admin.id})
        self.env['axi.item'].create({'dashboard_id': dashboard.id, 'name': 'Companies', 'type': 'tile',
                                     'model_id': self.env['ir.model']._get('res.partner').id,
                                     'domain': "[('is_company', '=', True)]"})
        self.env['axi.item'].create({'dashboard_id': dashboard.id, 'name': 'Countries', 'type': 'bar',
                                     'model_id': self.env['ir.model']._get('res.partner').id,
                                     'group_field_id': self.env['ir.model.fields']._get('res.partner', 'country_id').id})
        self.env['axi.item'].create({'dashboard_id': dashboard.id, 'name': 'Tasks', 'type': 'todo'})
        dashboard._ensure_token()
        token = dashboard.sudo().share_token
        self.assertTrue(dashboard.share_url.endswith('/axi/share/%s' % token))
        self.assertIn('<iframe', dashboard.embed_code)
        response = self.url_open('/axi/share/%s' % token)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Public board', response.text)
        self.assertNotIn('X-Frame-Options', response.headers)
        data = self.url_open('/axi/share/%s/data?period=%s' % (token, json.dumps({'preset': 'this_year'}))).json()
        self.assertEqual(sorted(i['name'] for i in data['items']), ['Companies', 'Countries'])
        chart = next(i for i in data['items'] if i['name'] == 'Countries')
        self.assertNotIn('domains', chart['data'])
        self.assertNotIn('records_domain', chart['data'])
        self.assertFalse(chart['clickable'])
        self.assertEqual(data['state']['period']['preset'], 'this_year')
        self.assertEqual(self.url_open('/axi/share/wrong-token-0123456789').status_code, 404)
        dashboard.share_expiry = fields.Date.today() - relativedelta(days=1)
        self.assertEqual(self.url_open('/axi/share/%s' % token).status_code, 404)
        dashboard.write({'share_expiry': False, 'share_active': False})
        self.assertEqual(self.url_open('/axi/share/%s/data' % token).status_code, 404)
        dashboard.share_active = True
        dashboard.action_share_regenerate()
        self.assertEqual(self.url_open('/axi/share/%s' % token).status_code, 404)
        # never as an inactive user (such as the system user)
        dashboard.share_user_id = self.env.ref('base.user_root')
        self.assertEqual(self.url_open('/axi/share/%s' % dashboard.sudo().share_token).status_code, 404)
