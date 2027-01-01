{
    'name': 'AXSync Insight Dashboard',
    'version': '16.0.1.0.0',
    'summary': 'Dashboards with tiles, KPIs, charts, lists and to-dos from any Odoo data, SQL, APIs or files, '
               'with drill-down, filters, alerts, sharing, PDF and Excel export and an optional AI assistant.',
    'description': 'Build dashboards for any Odoo data: statistic tiles, KPIs with targets, line, area, bar, pie, '
                   'doughnut, radar and funnel charts, lists, to-do lists, Odoo views, web pages and text, with '
                   'drill-down, header filters, periods, comparisons, goal alerts, public links, PDF, Excel and '
                   'JSON export, templates and an AI assistant.',
    'category': 'Productivity',
    'author': 'AXSync',
    'website': 'https://axsync.com',
    'support': 'hunain@axsync.com',
    'license': 'OPL-1',
    'price': 90.0,
    'currency': 'USD',
    'depends': ['mail'],
    'external_dependencies': {'python': ['xlsxwriter']},
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'report/report.xml',
        'views/wizard_views.xml',
        'views/item_views.xml',
        'views/dashboard_views.xml',
        'views/settings_views.xml',
        'views/share_templates.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'axs_insight_dashboard/static/src/scss/charts.scss',
            'axs_insight_dashboard/static/src/scss/dashboard.scss',
            'axs_insight_dashboard/static/src/js/charts.js',
            'axs_insight_dashboard/static/src/js/dashboard.js',
            'axs_insight_dashboard/static/src/js/item_preview.js',
            'axs_insight_dashboard/static/src/js/add_to_dashboard.js',
            'axs_insight_dashboard/static/src/xml/dashboard.xml',
            'axs_insight_dashboard/static/src/xml/item_preview.xml',
            'axs_insight_dashboard/static/src/xml/add_to_dashboard.xml',
        ],
        'axs_insight_dashboard.assets_share': [
            'axs_insight_dashboard/static/src/scss/charts.scss',
            'axs_insight_dashboard/static/src/share/share.scss',
            'axs_insight_dashboard/static/src/js/charts.js',
            'axs_insight_dashboard/static/src/share/share.js',
        ],
    },
    'images': ['static/description/banner.png'],
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': True,
}
