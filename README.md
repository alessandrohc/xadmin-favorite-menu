# xadmin-favorite-menu

Pin xadmin changelists as favourites and reach them from the admin navbar.

A star button appears on every changelist. Clicking it stores the model's `ContentType`
against the current user; the favourites are then rendered as a dropdown in the top
navigation bar (and/or in the side menu), draggable to reorder.

One model, four AJAX endpoints, one admin plugin. Originally written by Alex Sandro;
this repository is the maintained fork and does not track any other.

## Install

```shell
pip install git+https://github.com/alessandrohc/xadmin-favorite-menu.git@v1.6.0
```

```python
INSTALLED_APPS = [
    ...
    'xadmin',
    'xplugin_favorite_menu',
]
```

The app label has to stay `xplugin_favorite_menu` — the table is named from it. There is
no `AppConfig`, so Django derives the label from the package name; do not add one with a
different `label`.

Then register the plugin and its routes, from your own `adminx.py`:

```python
import xplugin_favorite_menu.sites

xplugin_favorite_menu.sites.register()          # or register(site=my_site)
```

Registration is **not** an import side effect, on purpose — the host decides when it
happens, and on which site.

## What the host project has to provide

| Requirement | Why |
| --- | --- |
| **The `fabricadigital` xadmin fork**, 3.6.25 or newer | The plugin subclasses `BaseAdminPlugin` and the views subclass `BaseAdminView`. Not a declared dependency: the `xadmin` on PyPI is an unrelated project abandoned at 0.6.1, so declaring it would resolve to the wrong package. The suite imports the real fork. |
| **Migrations for this app** | The package ships none. Point `MIGRATION_MODULES['xplugin_favorite_menu']` at a module you generate per instance. |
| **`HttpRequest.is_ajax()`** | Not used by this package, but xadmin calls it on every admin view (`xadmin/plugins/ajax.py`). Django removed it in 4.0, so the host must restore it in middleware. |
| **`html5sortable`** | Drag-to-reorder in `favorite_menu_sort.js`. Ships with xadmin's static bundle, not with this package. |
| **The `djangojs` catalogue at `/jsi18n/`** | `favorite_menu.js` calls `gettext()` for its one error message. |

## Endpoints

All four are registered on the admin site and gated by xadmin's own check — active **and**
staff (`AdminSite.has_permission`). None of them applies a per-object check.

| Name | Route | Method | Does |
| --- | --- | --- | --- |
| `favorite_menu_add` | `favorite-menu/add` | POST | Creates the favourite, or revives a removed one |
| `favorite_menu_delete` | `favorite-menu/delete` | POST | Soft delete: flips `removed`, keeps the row and its position |
| `favorite_menu_order` | `favorite-menu/order/` | POST | Renumbers from `order` / `order[]` starting at 1 |
| `favorite_menu_settings` | `favorite-menu/settings.js` | GET | Serves `var favorite_menu_options={...}` as `application/javascript` |

Delete is soft so that re-favouriting restores the original position instead of appending
the item at the end.

## Plugin options

Set them on the admin view (or on a `CommAdminView` global setting class).

| Option | Default | Purpose |
| --- | --- | --- |
| `favorite_menu` | `True` | Switch the plugin off for a view |
| `favorite_menu_render_blocks` | `("nav_top", "top_navmenu")` | Which blocks render the listing |
| `favorite_menu_class` | `"favorite_menu_box"` | Container class; published to the browser through `favorite_menu_settings` and used by the sortable |
| `favorite_menu_init_option` | `"fv.menu"` | Query parameter that disables the plugin per request (`?fv.menu=0`) |
| `favorite_menu_render_using` | `None` | Template engine passed to `render_to_string` |
| `favorite_menu_nav_top_template` | `xadmin/favorite_menu/menus_nav_top.html` | Side-menu listing |
| `favorite_menu_top_navmenu_template` | `xadmin/favorite_menu/menus_top_navmenu.html` | Navbar dropdown |

The toolbar button is always `xadmin/favorite_menu/menus_btn_top_toolbar.html`; override it
through the template loader.

## Host hooks

Optional methods the plugin calls on the admin view when they exist.

| Hook | Signature | Effect |
| --- | --- | --- |
| `favorite_menu_permission` | `() -> bool` | Gates the toolbar button and its script. Falsy hides the affordance. |
| `favorite_menu_filter` | `(queryset, context) -> queryset` | Narrows the rendered listing — e.g. to models the user may open. |

The listing is always scoped to `request.user` before the hook sees it. Items whose model
is no longer registered on the admin site, or whose `ContentType` row outlived its model,
are dropped by the templates.

## Known limitations

Recorded, not fixed — each is tracked separately.

* **The three writing views are not scoped to the request's user.** `delete` and `order`
  look rows up by primary key alone, and the create form takes `user` from the request
  body. With a staff-only gate, one staff user can therefore reach another's favourites
  with a hand-made POST. Nothing in the UI offers it. `CrossUserAccessTests` and
  `ClientSuppliedUserTests` characterise the current behaviour and are written to invert
  when it is fixed.
* **`block_extrabody` emits an inline `<script>`.** A host running a strict CSP has to
  allow it or the star button does not bind.
* **The scripts read the CSRF token with `$.getCookie('csrftoken')`.** Under
  `CSRF_COOKIE_HTTPONLY=True` or `CSRF_USE_SESSIONS` that returns nothing and both POSTs
  fail. xadmin's own `$.getCSRFToken()` falls back to the form input and would work.
* **The `pt_BR` catalogues carry an empty `Language:` header.** Harmless — Django resolves
  the locale from the directory name — and pinned by `test_locale.py` so nobody expects a
  behaviour change from correcting it.

## Compatibility

Every cell below was run against the real xadmin fork — whole suite, 131 tests, no skips:

| | Django 4.2 | Django 5.1 | Django 5.2 |
| --- | --- | --- | --- |
| Python 3.10 | pass (4.2.30) | pass (5.1.15) | pass (5.2.17) |
| Python 3.14 | n/a | n/a | pass (5.2.17) |

`n/a` is Django's own limit: 4.2 and 5.1 do not support 3.14.

**Python 3.11, 3.12 and 3.13 were not measured** — no interpreter for them exists in the
build environment (Ubuntu 26.04 ships 3.10 and 3.14, with no apt candidate in between).
The classifiers claim them as the supported range between the two ends that *were* run;
treat them as interpolation, not evidence.

Three things this package needs from the environment are xadmin's gaps, not its own, and
the test settings supply all three. None ships in the package; the permanent home for all
of them is xadmin (#7093).

| Shim | Why |
| --- | --- |
| `ChoiceField._set_choices` | Django 5.0 made `choices` a real property and dropped the `_get_choices`/`_set_choices` pair that `xadmin/views/dashboard.py` builds on. Without it `import xadmin.views` raises inside `autodiscover()` and `django.setup()` never finishes. |
| `HttpRequest.is_ajax()` | Removed in Django 4.0, still called by `xadmin/plugins/ajax.py` on every admin view. |
| `staticmethod()` on `AdminRoute.path`, `AdminUrl.path`, `AdminPath.path` | Python 3.14 turned `functools.partial` into a method descriptor. Those three attributes hold `re_path`/`path`, which are partials, so `self.path(route, view, **options)` at `xadmin/sites.py:71` now passes the instance as the first argument and Django raises `TypeError: _path() got multiple values for argument 'kwargs'` — while importing `site.urls`, so it is a boot failure. Python 3.13 and older warned (`FutureWarning`) and worked. |

## Running the tests

xadmin is not a declared dependency, so point at the clone:

```shell
PYTHONPATH=../django-xadmin python runtests.py
PYTHONPATH=../django-xadmin python runtests.py test_favorite_menu.test_views
PYTHONPATH=../django-xadmin python runtests.py -v 3 --failfast
```

With coverage:

```shell
pip install -e ".[test]"
PYTHONPATH=../django-xadmin coverage run runtests.py && coverage report -m
```

The suite stands in for a host project: `test_favorite_menu/adminx.py` performs the
registration, and `test_favorite_menu/middleware.py` restores `is_ajax()`. Nothing under
`xplugin_favorite_menu/` is test-only, and the suite itself ships only in the sdist.

## Licence

MIT. The original author's copyright notice is preserved in `LICENSE`, as the terms
require, alongside the fork's.
