# coding=utf-8
"""Minimal settings for the xadmin-favorite-menu suite.

Three things here are load-bearing.

**MIGRATION_MODULES maps the app to None.** The package ships no ``migrations`` package
at all: the host project owns them, pointing MIGRATION_MODULES at a module it generates
per instance (``plus_base/settings/publique.py``). Mapping to None here tells Django the
app has no migrations, so the runner creates ``FavoriteMenu``'s table from the model.

**The app label has to stay ``xplugin_favorite_menu``.** It is the host project's
database contract -- the production table is named from it -- so the suite installs the
app under its own label rather than aliasing it.

**Three xadmin shims, applied here and nowhere else.** All three are xadmin's gaps on
modern Django and modern Python, not this package's; ``test_compat.py`` asserts the
package itself is clean. Two are below, because they have to run before
``xadmin.sites``/``xadmin.views`` are imported; ``is_ajax`` is middleware, further down.
"""
import functools
from pathlib import Path

from django import forms

# ---------------------------------------------------------------------------
# Django >= 5.0 compat shim for xadmin -- test-only, on purpose. See #7093.
# xadmin/views/dashboard.py builds property(_get_choices,
# forms.ChoiceField._set_choices); Django 5.0 turned ChoiceField.choices into a
# real property and dropped that pair, so importing xadmin.views raises
# AttributeError inside autodiscover() and django.setup() never finishes.
# The setter Django now exposes is reused rather than reimplemented.
# ---------------------------------------------------------------------------
if not hasattr(forms.ChoiceField, '_set_choices'):
    forms.ChoiceField._set_choices = forms.ChoiceField.choices.fset

# ---------------------------------------------------------------------------
# Python >= 3.14 compat shim for xadmin -- test-only, on purpose. See #7093.
#
# xadmin stores Django's url helpers as plain class attributes:
#     AdminRoute.path = re_path        (xadmin/sites.py:31)
#     AdminUrl.path   = re_path        (xadmin/sites.py:48)
#     AdminPath.path  = path           (xadmin/sites.py:85)
# Both helpers are functools.partial objects. Python 3.14 turned partial into a
# method descriptor, so `self.path(route, view, **options)` at sites.py:71 now
# binds and passes `self` as the first positional argument -- Django's _path()
# then receives the instance as `route` and raises
#     TypeError: _path() got multiple values for argument 'kwargs'
# ...while importing site.urls, so it is a boot failure, not a runtime one.
# Python 3.13 and older warned about it (FutureWarning) and worked.
#
# staticmethod() is the whole fix, and it is what xadmin should carry itself.
# ---------------------------------------------------------------------------
# Applied unconditionally: staticmethod(partial) behaves exactly like the bare
# partial on 3.13 and older, so there is no version predicate to get wrong.
from xadmin import sites as _xadmin_sites  # noqa: E402  (after the shim above)

for _klass in (_xadmin_sites.AdminRoute, _xadmin_sites.AdminUrl, _xadmin_sites.AdminPath):
    _helper = _klass.__dict__.get('path')
    if isinstance(_helper, functools.partial):
        _klass.path = staticmethod(_helper)

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = 'xadmin-favorite-menu-test-only-not-a-secret'
DEBUG = False
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.admin',

    # xadmin's own requirements, not this package's.
    'crispy_forms',
    'crispy_bootstrap4',
    'reversion',
    'import_export',
    'formtools',

    'xadmin',
    'xplugin_favorite_menu',
    'test_favorite_menu',
]

MIDDLEWARE = [
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    # Restores HttpRequest.is_ajax() for xadmin's benefit, not this package's.
    'test_favorite_menu.middleware.RequestToolsMiddleware',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

ROOT_URLCONF = 'test_favorite_menu.urls'

STATIC_URL = '/static/'

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

CRISPY_TEMPLATE_PACK = 'bootstrap4'
CRISPY_ALLOWED_TEMPLATE_PACKS = ('bootstrap4',)

# See the module docstring: the host project owns this app's migrations.
MIGRATION_MODULES = {'xplugin_favorite_menu': None}
