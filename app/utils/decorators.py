"""Role-based access control.

Every role area is protected twice: ``restrict_blueprint`` guards all routes in a
blueprint (so a forgotten decorator cannot open a hole) and ``role_required``
can be used on individual views that live outside those blueprints.
"""
from functools import wraps

from flask import abort
from flask_login import current_user

from app.extensions import login_manager
from app.models import Role


def _check(roles):
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if current_user.role not in roles:
        abort(403)
    return None


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            denied = _check(roles)
            return denied if denied is not None else view(*args, **kwargs)
        return wrapped
    return decorator


def restrict_blueprint(bp, *roles):
    @bp.before_request
    def _guard():
        return _check(roles)


student_required = role_required(Role.STUDENT)
expert_required = role_required(Role.EXPERT)
admin_required = role_required(Role.ADMIN)
