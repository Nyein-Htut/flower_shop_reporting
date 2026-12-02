# =====================================================================
#  EXPENSE PAGE — BACKEND PATCH FOR app.py
#  Two paste locations (marked PART 1 / PART 2). No new imports needed.
# =====================================================================


# ---------------------------------------------------------------------
# PART 1 — paste the 3 models right AFTER the `Wrapper` class and
#          BEFORE `def ensure_schema():`  (so db.create_all() sees them
#          and creates the new tables automatically on next startup)
# ---------------------------------------------------------------------
EXPENSE_COLORS = ['#8b5cf6', '#10b981', '#64748b', '#d4a017',
                  '#ea7a2b', '#db2777', '#2563eb', '#65a30d']


class ExpenseCategory(db.Model):
    """Main expense category. Managed by the manager (Chinese + Burmese name)."""
    __tablename__ = 'expense_categories'
    id = db.Column(db.Integer, primary_key=True)
    name_zh = db.Column(db.String(100), nullable=False, default='')
    name_my = db.Column(db.String(100), nullable=False, default='')
    color = db.Column(db.String(20), default='#a8a29e')

    subs = db.relationship(
        'ExpenseSubCategory', backref='category',
        cascade='all, delete-orphan', lazy='selectin',
        order_by='ExpenseSubCategory.id'
    )


class ExpenseSubCategory(db.Model):
    __tablename__ = 'expense_sub_categories'
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('expense_categories.id'), nullable=False)
    name_zh = db.Column(db.String(100), nullable=False, default='')
    name_my = db.Column(db.String(100), nullable=False, default='')


class Expense(db.Model):
    __tablename__ = 'expenses'
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String(50), nullable=False, index=True,
                     default=lambda: get_myanmar_now().strftime('%Y-%m-%d'))
    amount = db.Column(db.Integer, nullable=False, default=0)
    category_id = db.Column(db.Integer, db.ForeignKey('expense_categories.id', ondelete='SET NULL'), nullable=True)
    sub_category_id = db.Column(db.Integer, db.ForeignKey('expense_sub_categories.id', ondelete='SET NULL'), nullable=True)
    remarks = db.Column(db.Text, default='')
    created_by = db.Column(db.String(20), default='')   # 'manager' / 'staff'

    category = db.relationship('ExpenseCategory', lazy='joined')
    sub_category = db.relationship('ExpenseSubCategory', lazy='joined')


# ---------------------------------------------------------------------
# PART 2 — paste everything below just ABOVE the `@app.route('/health')`
# ---------------------------------------------------------------------
# ==========================================
# EXPENSES (manager: Chinese, staff: Burmese)
# ==========================================
def _json_err(msg, code=400):
    return jsonify({'success': False, 'error': msg}), code


def _exp_commit(tag):
    try:
        db.session.commit()
        return None
    except Exception as e:
        db.session.rollback()
        print(tag, e)
        return _json_err('Save failed', 500)


def _exp_name(zh, my, staff):
    return (my or zh or '') if staff else (zh or my or '')


def _cat_dict(c):
    return {
        'id': c.id, 'name_zh': c.name_zh, 'name_my': c.name_my or '',
        'color': c.color or '#a8a29e',
        'subs': [{'id': s.id, 'name_zh': s.name_zh, 'name_my': s.name_my or ''} for s in c.subs],
    }


def _expense_dict(e, staff):
    c, s = e.category, e.sub_category
    return {
        'id': e.id, 'date': e.date, 'amount': e.amount or 0, 'remarks': e.remarks or '',
        'category_id': e.category_id, 'sub_category_id': e.sub_category_id,
        'category_name': _exp_name(c.name_zh, c.name_my, staff) if c else '',
        'sub_name': _exp_name(s.name_zh, s.name_my, staff) if s else '',
        'color': (c.color if c and c.color else '#a8a29e'),
    }


@app.route('/expenses')
@login_required
def expenses_page():
    staff = session.get('role') == 'staff'
    view_mode, filter_value, selected_day, selected_month, selected_year = _parse_daily_filters('month')

    q = Expense.query
    if view_mode == 'day':
        q = q.filter(Expense.date == filter_value)
    else:
        q = q.filter(Expense.date.like(f"{filter_value}%"))
    rows = q.order_by(Expense.date.desc(), Expense.id.desc()).all()

    groups, entries_map = [], {}
    for e in rows:
        d = _expense_dict(e, staff)
        entries_map[e.id] = d
        if not groups or groups[-1]['date'] != e.date:
            groups.append({'date': e.date, 'date_display': _format_date_display(e.date),
                           'count': 0, 'total': 0, 'entries': []})
        g = groups[-1]
        g['entries'].append(d)
        g['count'] += 1
        g['total'] += d['amount']

    categories = [_cat_dict(c) for c in ExpenseCategory.query.order_by(ExpenseCategory.id).all()]
    years = {r[0][:4] for r in db.session.query(Expense.date).distinct().all() if r[0] and len(r[0]) >= 4}
    years.add(get_myanmar_now().strftime('%Y'))
    available_years = sorted(years, reverse=True)
    db.session.remove()

    return render_template(
        'expenses.html', active_page='expenses', readonly=staff,
        groups=groups, entries_map=entries_map, categories=categories,
        total_count=len(rows), total_amount=sum(g['total'] for g in groups),
        view_mode=view_mode, selected_day=selected_day,
        selected_month=selected_month, selected_year=selected_year,
        available_years=available_years
    )


# ---------- categories (manager only, except the read-only list) ----------
@app.route('/api/expense-categories', methods=['GET'])
@login_required
def exp_cats_list():
    data = [_cat_dict(c) for c in ExpenseCategory.query.order_by(ExpenseCategory.id).all()]
    return jsonify({'success': True, 'categories': data})


@app.route('/api/expense-categories', methods=['POST'])
@manager_required
def exp_cats_add():
    d = request.get_json(silent=True) or {}
    zh, my = (d.get('name_zh') or '').strip(), (d.get('name_my') or '').strip()
    if not zh:
        return _json_err('Name is required')
    if ExpenseCategory.query.filter(db.func.lower(ExpenseCategory.name_zh) == zh.lower()).first():
        return _json_err('Already exists', 409)
    color = EXPENSE_COLORS[ExpenseCategory.query.count() % len(EXPENSE_COLORS)]
    db.session.add(ExpenseCategory(name_zh=zh, name_my=my, color=color))
    return _exp_commit('EXPENSE CAT ADD ERROR:') or jsonify({'success': True})


@app.route('/api/expense-categories/<int:cid>', methods=['PUT'])
@manager_required
def exp_cats_edit(cid):
    c = ExpenseCategory.query.get_or_404(cid)
    d = request.get_json(silent=True) or {}
    zh, my = (d.get('name_zh') or '').strip(), (d.get('name_my') or '').strip()
    if not zh:
        return _json_err('Name is required')
    clash = ExpenseCategory.query.filter(db.func.lower(ExpenseCategory.name_zh) == zh.lower(),
                                         ExpenseCategory.id != cid).first()
    if clash:
        return _json_err('Already exists', 409)
    c.name_zh, c.name_my = zh, my
    return _exp_commit('EXPENSE CAT EDIT ERROR:') or jsonify({'success': True})


@app.route('/api/expense-categories/<int:cid>', methods=['DELETE'])
@manager_required
def exp_cats_delete(cid):
    c = ExpenseCategory.query.get_or_404(cid)
    if Expense.query.filter_by(category_id=cid).count():
        return _json_err('In use', 409)
    db.session.delete(c)
    return _exp_commit('EXPENSE CAT DELETE ERROR:') or jsonify({'success': True})


# ---------- sub-categories (manager only) ----------
@app.route('/api/expense-categories/<int:cid>/subs', methods=['POST'])
@manager_required
def exp_subs_add(cid):
    ExpenseCategory.query.get_or_404(cid)
    d = request.get_json(silent=True) or {}
    zh, my = (d.get('name_zh') or '').strip(), (d.get('name_my') or '').strip()
    if not zh:
        return _json_err('Name is required')
    if ExpenseSubCategory.query.filter(ExpenseSubCategory.category_id == cid,
                                       db.func.lower(ExpenseSubCategory.name_zh) == zh.lower()).first():
        return _json_err('Already exists', 409)
    db.session.add(ExpenseSubCategory(category_id=cid, name_zh=zh, name_my=my))
    return _exp_commit('EXPENSE SUB ADD ERROR:') or jsonify({'success': True})


@app.route('/api/expense-subs/<int:sid>', methods=['PUT'])
@manager_required
def exp_subs_edit(sid):
    s = ExpenseSubCategory.query.get_or_404(sid)
    d = request.get_json(silent=True) or {}
    zh, my = (d.get('name_zh') or '').strip(), (d.get('name_my') or '').strip()
    if not zh:
        return _json_err('Name is required')
    clash = ExpenseSubCategory.query.filter(ExpenseSubCategory.category_id == s.category_id,
                                            db.func.lower(ExpenseSubCategory.name_zh) == zh.lower(),
                                            ExpenseSubCategory.id != sid).first()
    if clash:
        return _json_err('Already exists', 409)
    s.name_zh, s.name_my = zh, my
    return _exp_commit('EXPENSE SUB EDIT ERROR:') or jsonify({'success': True})


@app.route('/api/expense-subs/<int:sid>', methods=['DELETE'])
@manager_required
def exp_subs_delete(sid):
    s = ExpenseSubCategory.query.get_or_404(sid)
    if Expense.query.filter_by(sub_category_id=sid).count():
        return _json_err('In use', 409)
    db.session.delete(s)
    return _exp_commit('EXPENSE SUB DELETE ERROR:') or jsonify({'success': True})


# ---------- expense entries (manager + staff) ----------
def _fill_expense(e):
    """Validates the JSON body and copies it onto Expense `e`. Returns an error response or None."""
    d = request.get_json(silent=True) or {}
    amount = _to_int(d.get('amount'))
    if amount <= 0:
        return _json_err('Amount required')
    cat = db.session.get(ExpenseCategory, _to_int(d.get('category_id')))
    if not cat:
        return _json_err('Category required')
    sub = None
    sid = _to_int(d.get('sub_category_id'))
    if sid:
        sub = db.session.get(ExpenseSubCategory, sid)
        if not sub or sub.category_id != cat.id:
            return _json_err('Invalid sub-category')
    date = (d.get('date') or '').strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        date = get_myanmar_now().strftime('%Y-%m-%d')

    e.amount = amount
    e.category_id = cat.id
    e.sub_category_id = sub.id if sub else None
    e.remarks = (d.get('remarks') or '').strip()
    e.date = date
    return None


@app.route('/api/expenses', methods=['POST'])
@login_required
def expenses_add():
    e = Expense(created_by=session.get('role') or '')
    err = _fill_expense(e)
    if err:
        return err
    db.session.add(e)
    return _exp_commit('EXPENSE ADD ERROR:') or jsonify({'success': True, 'id': e.id})


@app.route('/api/expenses/<int:eid>', methods=['PUT'])
@login_required
def expenses_edit(eid):
    e = Expense.query.get_or_404(eid)
    err = _fill_expense(e)
    if err:
        return err
    return _exp_commit('EXPENSE EDIT ERROR:') or jsonify({'success': True})


@app.route('/api/expenses/<int:eid>', methods=['DELETE'])
@login_required
def expenses_delete(eid):
    e = Expense.query.get_or_404(eid)
    db.session.delete(e)
    return _exp_commit('EXPENSE DELETE ERROR:') or jsonify({'success': True})
