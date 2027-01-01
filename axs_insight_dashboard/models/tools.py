"""Helpers shared by the dashboard engine: version differences, grouping, periods, parsing."""
import base64
import calendar
import csv
import datetime
import io
import re
from dateutil.relativedelta import relativedelta

import pytz

from odoo import _, release
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval

MAJOR = release.version_info[0]

NUMERIC = ('integer', 'float', 'monetary')
GROUPABLE = ('many2one', 'selection', 'char', 'boolean', 'date', 'datetime', 'integer')
INTERVALS = ('day', 'week', 'month', 'quarter', 'year')


# ---------------------------------------------------------------- access and values

def check_read(model):
    """Raise when the current user cannot read the model."""
    if hasattr(model, 'check_access') and MAJOR >= 18:
        model.check_access('read')
    else:
        model.check_access_rights('read')


def can(model, operation='read'):
    if MAJOR >= 18:
        return model.has_access(operation)
    return model.check_access_rights(operation, raise_exception=False)


def get_param(env, key, default=''):
    Param = env['ir.config_parameter'].sudo()
    if hasattr(Param, 'get_str'):
        value = Param.get_str(key)
        return value if value not in (None, False) else default
    return Param.get_param(key, default)


def set_param(env, key, value):
    Param = env['ir.config_parameter'].sudo()
    if hasattr(Param, 'set_str'):
        return Param.set_str(key, value)
    return Param.set_param(key, value)


def positive(operator, value):
    """Whether a search on a boolean computed field asks for True (Odoo 19+ passes 'in' lists)."""
    values = value if isinstance(value, (list, tuple, set, frozenset)) else [value]
    truthy = any(bool(v) for v in values)
    if operator in ('=', 'in'):
        return truthy
    if operator in ('!=', 'not in'):
        return not truthy
    return True


def binary_bytes(value):
    """Bytes of a binary field value (base64 text or, on Odoo 20, a binary value object)."""
    if not value:
        return b''
    content = getattr(value, 'content', None)
    if content is not None:
        return content
    if isinstance(value, str):
        value = value.encode()
    return base64.b64decode(value)


def parse_domain(text, env=None):
    """A domain from its text, refusing anything that is not a list."""
    self = env['base'] if env else None  # noqa: F841 (language of the messages)
    if not text or text.strip() in ('', '[]'):
        return []
    from odoo.tools import safe_eval as safe
    context = {'uid': env.uid if env else False, 'context_today': datetime.date.today,
               'datetime': safe.datetime, 'relativedelta': safe.dateutil.relativedelta.relativedelta,
               'time': safe.time}
    if env:
        context['company_id'] = env.company.id
        context['company_ids'] = env.companies.ids
    try:
        domain = safe_eval(text, context)
    except Exception as error:
        raise UserError(_('The filter is not valid: %s', error)) from error
    if not isinstance(domain, (list, tuple)):
        raise UserError(_('The filter must be a list of conditions.'))
    return list(domain)


def check_domain(model, domain):
    """Raise a clear error when the domain cannot be used on the model."""
    self = model  # noqa: F841 (language of the messages)
    try:
        model.search(domain, limit=1)
    except Exception as error:
        raise UserError(_('The filter cannot be used on %(model)s: %(error)s', model=model._description,
                          error=error)) from error


def parse_amount(text, env=None):
    """A number from text such as 1200, 1,200.50, 50k, 2.5m, 1b, 3l (lakh) or 2cr (crore)."""
    self = env['base'] if env else None  # noqa: F841 (language of the messages)
    if text in (None, False, ''):
        return False
    if isinstance(text, (int, float)):
        return float(text)
    value = str(text).strip().lower().replace(' ', '').replace(',', '')
    factors = {'k': 1e3, 'm': 1e6, 'b': 1e9, 'g': 1e9, 'l': 1e5, 'lakh': 1e5, 'cr': 1e7, 'crore': 1e7}
    match = re.fullmatch(r'(-?\d+(?:\.\d+)?)(k|m|b|g|l|lakh|cr|crore)?', value)
    if not match:
        raise UserError(_('"%s" is not a number. Use for example 1200, 50k, 2.5m, 3l or 2cr.', text))
    number = float(match.group(1))
    return number * factors.get(match.group(2), 1)


def to_number(value):
    if value in (None, False, ''):
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(' ', '')
    if re.fullmatch(r'-?[\d.]+,\d+', text) and text.count(',') == 1:
        text = text.replace('.', '').replace(',', '.')
    text = text.replace(',', '')
    try:
        return float(text)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- periods

PRESETS = [
    ('today', 'Today'), ('yesterday', 'Yesterday'), ('tomorrow', 'Tomorrow'),
    ('this_week', 'This Week'), ('last_week', 'Last Week'), ('next_week', 'Next Week'),
    ('this_month', 'This Month'), ('last_month', 'Last Month'), ('next_month', 'Next Month'),
    ('this_quarter', 'This Quarter'), ('last_quarter', 'Last Quarter'), ('next_quarter', 'Next Quarter'),
    ('this_year', 'This Year'), ('last_year', 'Last Year'), ('next_year', 'Next Year'),
    ('week_to_date', 'Week to Date'), ('month_to_date', 'Month to Date'),
    ('quarter_to_date', 'Quarter to Date'), ('year_to_date', 'Year to Date'),
    ('last_year_to_date', 'Last Year to Date'),
    ('last_7_days', 'Last 7 Days'), ('last_14_days', 'Last 14 Days'), ('last_30_days', 'Last 30 Days'),
    ('last_60_days', 'Last 60 Days'), ('last_90_days', 'Last 90 Days'), ('last_180_days', 'Last 180 Days'),
    ('last_365_days', 'Last 365 Days'), ('last_12_months', 'Last 12 Months'),
    ('next_7_days', 'Next 7 Days'), ('next_30_days', 'Next 30 Days'), ('next_90_days', 'Next 90 Days'),
]
PRESET_KEYS = [key for key, _label in PRESETS]


def user_today(env):
    tz = pytz.timezone(env.context.get('tz') or env.user.tz or 'UTC')
    return datetime.datetime.now(pytz.utc).astimezone(tz).date(), tz


def _quarter_start(day):
    return day.replace(month=3 * ((day.month - 1) // 3) + 1, day=1)


def preset_range(env, preset, today=None):
    """First day and day after the last day of a preset, in the user's time zone."""
    if today is None:
        today = user_today(env)[0]
    week_start = today - datetime.timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    quarter_start = _quarter_start(today)
    year_start = today.replace(month=1, day=1)
    one = datetime.timedelta(days=1)
    ranges = {
        'today': (today, today + one),
        'yesterday': (today - one, today),
        'tomorrow': (today + one, today + 2 * one),
        'this_week': (week_start, week_start + 7 * one),
        'last_week': (week_start - 7 * one, week_start),
        'next_week': (week_start + 7 * one, week_start + 14 * one),
        'this_month': (month_start, month_start + relativedelta(months=1)),
        'last_month': (month_start - relativedelta(months=1), month_start),
        'next_month': (month_start + relativedelta(months=1), month_start + relativedelta(months=2)),
        'this_quarter': (quarter_start, quarter_start + relativedelta(months=3)),
        'last_quarter': (quarter_start - relativedelta(months=3), quarter_start),
        'next_quarter': (quarter_start + relativedelta(months=3), quarter_start + relativedelta(months=6)),
        'this_year': (year_start, year_start + relativedelta(years=1)),
        'last_year': (year_start - relativedelta(years=1), year_start),
        'next_year': (year_start + relativedelta(years=1), year_start + relativedelta(years=2)),
        'week_to_date': (week_start, today + one),
        'month_to_date': (month_start, today + one),
        'quarter_to_date': (quarter_start, today + one),
        'year_to_date': (year_start, today + one),
        'last_year_to_date': (year_start - relativedelta(years=1), today + one - relativedelta(years=1)),
        'last_12_months': (month_start - relativedelta(months=11), month_start + relativedelta(months=1)),
    }
    match = re.fullmatch(r'(last|next)_(\d+)_days', preset or '')
    if match:
        days = int(match.group(2))
        if match.group(1) == 'last':
            return today - (days - 1) * one, today + one
        return today, today + days * one
    if preset not in ranges:
        return None
    return ranges[preset]


def period(env, spec):
    """(start, end) dates of a period spec {'preset': ..., 'start': 'YYYY-MM-DD', 'end': ...}, or None."""
    if not spec:
        return None
    preset = spec.get('preset')
    if preset == 'custom':
        start = spec.get('start') and datetime.date.fromisoformat(str(spec['start'])[:10])
        end = spec.get('end') and datetime.date.fromisoformat(str(spec['end'])[:10]) + datetime.timedelta(days=1)
        if not start and not end:
            return None
        return start or datetime.date(1900, 1, 1), end or datetime.date(9999, 1, 1)
    if not preset or preset == 'all':
        return None
    return preset_range(env, preset)


def previous_range(start, end, mode):
    if mode == 'previous_year':
        return start - relativedelta(years=1), end - relativedelta(years=1)
    length = end - start
    # whole months compare with whole months
    if start.day == 1 and end.day == 1:
        months = (end.year - start.year) * 12 + end.month - start.month
        return start - relativedelta(months=months), start
    return start - length, start


def date_domain(env, model, fname, start, end):
    """Domain on a date or datetime field for [start, end[ given in the user's time zone."""
    field = model._fields[fname]
    if field.type == 'datetime':
        tz = pytz.timezone(env.context.get('tz') or env.user.tz or 'UTC')

        def utc(day):
            local = tz.localize(datetime.datetime.combine(day, datetime.time.min))
            return local.astimezone(pytz.utc).replace(tzinfo=None).strftime('%Y-%m-%d %H:%M:%S')
        return [(fname, '>=', utc(start)), (fname, '<', utc(end))]
    return [(fname, '>=', start.isoformat()), (fname, '<', end.isoformat())]


def interval_end(start, interval):
    return start + {
        'day': relativedelta(days=1), 'week': relativedelta(weeks=1), 'month': relativedelta(months=1),
        'quarter': relativedelta(months=3), 'year': relativedelta(years=1)}[interval]


# ---------------------------------------------------------------- grouping

def _format_period(env, value, interval):
    from odoo.tools.misc import format_date
    self = env['base']  # noqa: F841 (language of the labels)
    day = value.date() if isinstance(value, datetime.datetime) else value
    if interval == 'day':
        return format_date(env, day, date_format='d MMM yyyy')
    if interval == 'week':
        return _('W%(week)02d %(year)s', week=day.isocalendar()[1], year=day.isocalendar()[0])
    if interval == 'month':
        return format_date(env, day, date_format='MMM yyyy')
    if interval == 'quarter':
        return _('Q%(quarter)s %(year)s', quarter=(day.month - 1) // 3 + 1, year=day.year)
    return str(day.year)


def selection_labels(model, fname):
    field = model._fields[fname]
    selection = field.selection
    if callable(selection):
        selection = selection(model)
    elif isinstance(selection, str):
        selection = getattr(model, selection)()
    descriptions = dict(field._description_selection(model.env)) if hasattr(field, '_description_selection') \
        else {}
    return {key: descriptions.get(key, label) for key, label in selection}


class Group:
    """One group of a grouped query: its keys (value, label, domain) and aggregates."""
    __slots__ = ('keys', 'values')

    def __init__(self, keys, values):
        self.keys = keys
        self.values = values


def read_groups(model, domain, groupby, aggregates, order=None, limit=None):
    """Grouped aggregates on any version.

    ``groupby`` is a list of (field name, interval or None); ``aggregates`` a list of specs such as
    ``'__count'`` or ``'amount_total:sum'``. ``order`` is ``'value desc'``, ``'value asc'`` or None; it applies to
    the first aggregate. Returns a list of :class:`Group`.
    """
    env = model.env
    self = model  # noqa: F841 (language of the labels)
    specs = ['%s:%s' % (f, i) if i else f for f, i in groupby]
    fields = {f: model._fields[f] for f, _i in groupby}
    labels = {f: selection_labels(model, f) for f, fld in fields.items() if fld.type == 'selection'}
    direction = (order or '').split(' ')[-1] if order else None
    agg0 = aggregates[0]
    if MAJOR >= 17:
        db_order = None
        if direction in ('asc', 'desc'):
            db_order = '%s %s' % (agg0, direction)
        rows = model._read_group(domain, specs, aggregates, order=db_order, limit=limit)
        groups = []
        for row in rows:
            keys = []
            for (fname, interval), value in zip(groupby, row[:len(groupby)]):
                keys.append(_key(env, model, fields[fname], fname, interval, value, labels))
            values = [v or 0 for v in row[len(groupby):]]
            groups.append(Group(keys, values))
        return groups
    # Odoo 16
    agg_fields, keys_of = [], []
    for agg in aggregates:
        if agg == '__count':
            keys_of.append('__count')
        else:
            agg_fields.append(agg)
            keys_of.append(agg.split(':')[0])
    # Odoo 16 cannot order groups by their count: groups are sorted and limited here
    rows = model.read_group(domain, agg_fields or ['__count'], specs, lazy=False,
                            limit=None if direction in ('asc', 'desc') else limit)
    groups = []
    for row in rows:
        keys = []
        for (fname, interval), spec in zip(groupby, specs):
            field = fields[fname]
            value = row.get(spec)
            if field.type in ('date', 'datetime') and interval:
                rng = (row.get('__range') or {}).get(spec)
                if rng:
                    start = datetime.datetime.strptime(rng['from'][:19], '%Y-%m-%d %H:%M:%S' if field.type ==
                                                        'datetime' else '%Y-%m-%d')
                    keys.append((rng['from'], value or '', [(fname, '>=', rng['from']), (fname, '<', rng['to'])],
                                 start))
                else:
                    keys.append((False, _('None'), [(fname, '=', False)], None))
                continue
            keys.append(_key(env, model, field, fname, interval, value, labels))
        values = [row.get(k) or 0 for k in keys_of]
        groups.append(Group(keys, values))
    if direction in ('asc', 'desc'):
        groups.sort(key=lambda g: g.values[0], reverse=direction == 'desc')
        if limit:
            groups = groups[:limit]
    return groups


def _key(env, model, field, fname, interval, value, labels):
    """(raw value, label, domain, sort value) of a group key."""
    self = model  # noqa: F841 (language of the labels)
    none = _('None')
    if field.type == 'many2one':
        if MAJOR >= 17:
            record = value
            if not record:
                return (False, none, [(fname, '=', False)], '')
            return (record.id, record.display_name, [(fname, '=', record.id)], record.display_name)
        if not value:
            return (False, none, [(fname, '=', False)], '')
        return (value[0], str(value[1]), [(fname, '=', value[0])], str(value[1]))
    if field.type in ('date', 'datetime'):
        if not value:
            return (False, none, [(fname, '=', False)], None)
        interval = interval or 'month'
        start = value.date() if isinstance(value, datetime.datetime) else value
        end = interval_end(start, interval)
        if field.type == 'datetime':
            domain = date_domain(env, model, fname, start, end)
        else:
            domain = [(fname, '>=', start.isoformat()), (fname, '<', end.isoformat())]
        return (start.isoformat(), _format_period(env, start, interval), domain, start)
    if field.type == 'selection':
        if not value:
            return (False, none, [(fname, '=', False)], '')
        return (value, labels[fname].get(value, value), [(fname, '=', value)], labels[fname].get(value, value))
    if field.type == 'boolean':
        return (bool(value), _('Yes') if value else _('No'), [(fname, '=', bool(value))], bool(value))
    if value in (False, None, ''):
        return (False, none, [(fname, '=', False)], '')
    return (value, str(value), [(fname, '=', value)], value)


# ---------------------------------------------------------------- files

def read_csv(content, delimiter=None):
    text = content.decode('utf-8-sig', errors='replace')
    if not delimiter:
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=',;\t|').delimiter
        except csv.Error:
            delimiter = ','
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in row)]


def xlsx_sheets(content):
    """Names of the sheets of an XLSX file, in workbook order, with their part names."""
    import zipfile
    from xml.etree import ElementTree
    main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        book = ElementTree.fromstring(archive.read('xl/workbook.xml'))
        rels = ElementTree.fromstring(archive.read('xl/_rels/workbook.xml.rels'))
    targets = {r.get('Id'): r.get('Target') for r in rels}
    sheets = []
    for sheet in book.iter('{%s}sheet' % main):
        target = targets.get(sheet.get('{%s}id' % rel), '')
        target = target.lstrip('/')
        if not target.startswith('xl/'):
            target = 'xl/' + target
        sheets.append((sheet.get('name'), target))
    return sheets


def read_xlsx(content, sheet=None, env=None):
    """Rows of a sheet of an XLSX file (the first one by default), without third-party libraries."""
    self = env['base'] if env else None  # noqa: F841 (language of the messages)
    import zipfile
    from xml.etree import ElementTree
    ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    try:
        sheets = xlsx_sheets(content)
    except (KeyError, zipfile.BadZipFile) as error:
        raise UserError(_('The file is not a valid XLSX file.')) from error
    if not sheets:
        return []
    part = sheets[0][1]
    if sheet:
        found = [p for n, p in sheets if n == sheet]
        if not found:
            raise UserError(_('The file has no sheet named "%s".', sheet))
        part = found[0]
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        shared = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            root = ElementTree.fromstring(archive.read('xl/sharedStrings.xml'))
            for item in root.findall('s:si', ns):
                shared.append(''.join(t.text or '' for t in item.iter('{%s}t' % ns['s'])))
        root = ElementTree.fromstring(archive.read(part))
    rows = []
    for row in root.iter('{%s}row' % ns['s']):
        values = {}
        for cell in row.findall('s:c', ns):
            ref = cell.get('r', '')
            col = 0
            for ch in ''.join(ch for ch in ref if ch.isalpha()):
                col = col * 26 + (ord(ch.upper()) - 64)
            kind = cell.get('t')
            node = cell.find('s:v', ns)
            if kind == 'inlineStr':
                text = ''.join(t.text or '' for t in cell.iter('{%s}t' % ns['s']))
            elif node is None:
                text = ''
            elif kind == 's':
                text = shared[int(node.text)]
            elif kind in ('str', 'b', 'e'):
                text = node.text or ''
            else:
                try:
                    number = float(node.text)
                    text = int(number) if number.is_integer() and 'E' not in node.text and '.' not in node.text \
                        else number
                except (TypeError, ValueError):
                    text = node.text or ''
            values[col - 1] = text
        if values:
            rows.append([values.get(i, '') for i in range(max(values) + 1)])
    return rows


def days_in_month(day):
    return calendar.monthrange(day.year, day.month)[1]
