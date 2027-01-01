from odoo import _, api, fields, models
from odoo.exceptions import UserError

STATUSES = [('todo', 'To Do'), ('progress', 'In Progress'), ('waiting', 'Waiting'), ('done', 'Done'),
            ('cancel', 'Cancelled')]


class AxiTodo(models.Model):
    _name = 'axi.todo'
    _description = 'Insight Dashboard Task'
    _order = 'sequence, deadline, id'

    item_id = fields.Many2one('axi.item', required=True, ondelete='cascade', index=True,
                              domain="[('type', '=', 'todo')]")
    dashboard_id = fields.Many2one(related='item_id.dashboard_id', store=True)
    name = fields.Char(required=True)
    description = fields.Text()
    status = fields.Selection(STATUSES, default='todo', required=True, index=True)
    sequence = fields.Integer(default=10)
    deadline = fields.Date()
    user_ids = fields.Many2many('res.users', 'axi_todo_user_rel', 'todo_id', 'user_id', string='Assigned To')
    visibility = fields.Selection([('public', 'Everyone with the dashboard'), ('personal', 'Only me')],
                                  default='public', required=True)
    is_overdue = fields.Boolean(compute='_compute_is_overdue')

    @api.depends('deadline', 'status')
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for task in self:
            task.is_overdue = bool(task.deadline and task.deadline < today and task.status not in ('done', 'cancel'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            item = self.env['axi.item'].browse(vals.get('item_id'))
            if item and item.type != 'todo':
                raise UserError(_('Tasks can only be added to to-do items.'))
        tasks = super().create(vals_list)
        for task in tasks:
            task._notify_assigned(task.user_ids)
        return tasks

    def write(self, vals):
        before = {task.id: task.user_ids for task in self} if 'user_ids' in vals else {}
        result = super().write(vals)
        for task in self:
            if task.id in before:
                task._notify_assigned(task.user_ids - before[task.id])
        return result

    def _notify_assigned(self, users):
        users = users - self.env.user
        template = self.env.ref('axs_insight_dashboard.mail_template_todo_assigned', raise_if_not_found=False)
        if not users or not template:
            return
        for user in users:
            template.with_context(lang=user.lang).sudo().send_mail(
                self.id, email_values={'recipient_ids': [(6, 0, user.partner_id.ids)]}, force_send=False)

    def _client(self):
        self.ensure_one()
        return {
            'id': self.id, 'name': self.name, 'status': self.status, 'description': self.description or '',
            'deadline': self.deadline and self.deadline.isoformat() or False,
            'overdue': self.is_overdue, 'visibility': self.visibility,
            'users': [{'id': u.id, 'name': u.name} for u in self.user_ids],
            'mine': self.create_uid == self.env.user or self.env.user in self.user_ids,
        }

    @api.model
    def add_task(self, item_id, name, visibility='public'):
        name = (name or '').strip()
        if not name:
            raise UserError(_('Write the task.'))
        item = self.env['axi.item'].browse(item_id).exists()
        if not item:
            raise UserError(_('The to-do item was not found.'))
        last = self.search([('item_id', '=', item.id)], order='sequence desc', limit=1)
        task = self.create({'item_id': item.id, 'name': name[:250],
                            'visibility': visibility if visibility in ('public', 'personal') else 'public',
                            'sequence': (last.sequence or 0) + 1})
        return task._client()

    @api.model
    def move_task(self, task_id, status, ordered_ids):
        """A task dropped in a column: its new status, then the order of the tasks of that column."""
        task = self.browse(task_id).exists()
        if not task:
            raise UserError(_('The task was not found.'))
        if status:
            if status not in dict(STATUSES):
                raise UserError(_('Unknown status.'))
            if task.status != status:
                task.status = status
        tasks = self.browse([i for i in ordered_ids if isinstance(i, int)]).exists()
        by_id = {t.id: t for t in tasks}
        for sequence, tid in enumerate(ordered_ids):
            other = by_id.get(tid)
            if other and other.sequence != sequence + 1:
                other.sequence = sequence + 1
        return True

    def set_status(self, status):
        if status not in dict(STATUSES):
            raise UserError(_('Unknown status.'))
        self.write({'status': status})
        return True
