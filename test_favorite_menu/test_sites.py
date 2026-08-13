# coding=utf-8
"""``sites.register()``: the four routes and the plugin bindings it installs.

The host project calls it explicitly rather than relying on an import side effect
(``plus_base/publique/adminx/__init__.py:123``), and so does this suite's adminx -- so by
the time these tests run, registration has already happened once against the real site.
"""
from django.test import SimpleTestCase
from django.urls import NoReverseMatch, reverse
from xadmin.views import CommAdminView

from xplugin_favorite_menu.plugin import FavoriteMenuPlugin
from xplugin_favorite_menu.sites import register
from xplugin_favorite_menu.views import (
    FavoriteMenuCreateView,
    FavoriteMenuDeleteView,
    FavoriteMenuOptionsView,
    FavoriteMenuOrderView,
)

ROUTES = {
    'favorite_menu_add': '/admin/favorite-menu/add',
    'favorite_menu_delete': '/admin/favorite-menu/delete',
    'favorite_menu_order': '/admin/favorite-menu/order/',
    'favorite_menu_settings': '/admin/favorite-menu/settings.js',
}


class RegisteredRoutesTests(SimpleTestCase):
    """The four routes exist under the names the rest of the package reverses.

    ``get_media`` and both templates build URLs from these names, so a rename here breaks
    rendering rather than routing -- silently, and only on pages that render the menu.
    """

    def test_every_route_reverses(self):
        for name, path in ROUTES.items():
            with self.subTest(route=name):
                self.assertEqual(reverse('xadmin:{0}'.format(name)), path)

    def test_the_settings_route_is_named_as_a_javascript_file(self):
        """get_media puts this URL in the js list, so the extension is load-bearing.

        It is registered with a `$`-anchored regex ending in `settings\\.js`, which is
        what lets the browser treat the response as a script.
        """
        self.assertTrue(reverse('xadmin:favorite_menu_settings').endswith('.js'))

    def test_no_route_is_registered_under_another_name(self):
        with self.assertRaises(NoReverseMatch):
            reverse('xadmin:favorite_menu')


class RegisteredPluginTests(SimpleTestCase):
    """The plugin is bound to CommAdminView and to three of the four views."""

    def _plugins_for(self, view_class):
        import xadmin.sites

        return xadmin.sites.site._registry_plugins.get(view_class, [])

    def test_it_runs_on_every_admin_page_through_comm_admin_view(self):
        # CommAdminView is the base of every rendered admin view, which is how the
        # navbar menu and the toolbar button reach all of them.
        self.assertIn(FavoriteMenuPlugin, self._plugins_for(CommAdminView))

    def test_it_is_bound_to_the_three_views_that_need_its_hooks(self):
        for view_class in (FavoriteMenuCreateView,
                           FavoriteMenuDeleteView,
                           FavoriteMenuOptionsView):
            with self.subTest(view=view_class.__name__):
                self.assertIn(FavoriteMenuPlugin, self._plugins_for(view_class))

    def test_the_order_view_is_deliberately_left_without_the_plugin(self):
        """register() binds the plugin to add/delete/options but not to order.

        Recorded as-is: the order view uses no @filter_hook, so the binding would be
        inert. A future release adding a hook there has to add the registration too.
        """
        self.assertNotIn(FavoriteMenuPlugin, self._plugins_for(FavoriteMenuOrderView))


class RegisterArgumentTests(SimpleTestCase):
    """``register()`` honours an explicit site and defaults to the global one."""

    def test_it_accepts_an_explicit_site(self):
        """A project running a second xadmin site can register the plugin on it.

        A throwaway site proves the parameter is honoured without touching the global
        one the rest of the suite depends on.
        """
        from xadmin.sites import AdminSite

        other = AdminSite(name='other')
        register(site=other)

        self.assertIn(FavoriteMenuPlugin, other._registry_plugins.get(CommAdminView, []))
        self.assertIn('favorite_menu_add',
                      [url.name for url in other._registry_views])

    def test_it_defaults_to_the_global_site(self):
        import xadmin.sites

        register()
        self.assertIn(FavoriteMenuPlugin,
                      xadmin.sites.site._registry_plugins.get(CommAdminView, []))
