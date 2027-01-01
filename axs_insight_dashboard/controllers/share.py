import json

from odoo import fields, http
from odoo.http import request

PUBLIC_TYPES = ('tile', 'kpi', 'line', 'area', 'bar', 'hbar', 'stacked', 'pie', 'doughnut', 'radar', 'funnel',
                'list', 'iframe', 'text')


class AxiShare(http.Controller):

    def _dashboard(self, token):
        """The shared dashboard read with the rights of the user chosen to show the data, or None."""
        if not token or len(token) < 16:
            return None
        dashboard = request.env['axi.dashboard'].sudo().search(
            [('share_token', '=', token), ('share_active', '=', True)], limit=1)
        if not dashboard:
            return None
        if dashboard.share_expiry and dashboard.share_expiry < fields.Date.today():
            return None
        user = dashboard.share_user_id or dashboard.user_id
        if not user.active:
            return None
        return dashboard.with_user(user).with_context(tz=user.tz or 'UTC', lang=user.lang)

    @http.route('/axi/share/<string:token>', type='http', auth='public', methods=['GET'], sitemap=False)
    def share_page(self, token, embed=None, **kwargs):
        dashboard = self._dashboard(token)
        if dashboard is None:
            raise request.not_found()
        config = dashboard._config()
        config.pop('share_url', None)
        config['can_edit'] = False
        from ..models import tools
        from odoo import _
        config['presets'] = [{'key': 'all', 'label': _('All Time')}] + [
            {'key': key, 'label': _(label)} for key, label in tools.PRESETS]
        values = {'dashboard': dashboard.sudo(), 'embed': bool(embed), 'token': token,
                  'config': json.dumps(config)}
        response = request.render('axs_insight_dashboard.share_page', values)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Robots-Tag'] = 'noindex'
        return response

    @http.route('/axi/share/<string:token>/data', type='http', auth='public', methods=['GET'], sitemap=False)
    def share_data(self, token, period=None, **kwargs):
        dashboard = self._dashboard(token)
        if dashboard is None:
            return request.make_json_response({'error': 'not_found'}, status=404)
        state = {}
        if period:
            try:
                value = json.loads(period)
                if isinstance(value, dict):
                    state['period'] = {k: value.get(k) for k in ('preset', 'start', 'end')}
            except ValueError:
                pass
        # the default filters of the dashboard apply; visitors cannot change them or drill into records
        state = dashboard._clean_state(state)
        state['filters'] = dashboard._clean_state({})['filters']
        items = dashboard.item_ids.filtered(lambda i: i.type in PUBLIC_TYPES)
        payloads = []
        for payload in items._client_payloads(state):
            payload['clickable'] = False
            data = payload.get('data') or {}
            for key in ('records_domain', 'domains', 'series_domains'):
                data.pop(key, None)
            for row in data.get('rows') or []:
                row.pop('domain', None)
                row['id'] = False
            if isinstance(data.get('drill'), dict):
                data['drill']['can_drill'] = False
            payloads.append(payload)
        return request.make_json_response({'items': payloads, 'state': state})
