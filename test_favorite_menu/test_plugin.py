# coding=utf-8
"""FavoriteMenuPlugin: it runs on every admin page, so what it refuses to do matters.

The plugin is bound to ``CommAdminView``, the base of every rendered admin view. Three
extension points let the host project steer it, and all three are optional -- the
package must work without them and defer when they exist:

* ``admin_view.favorite_menu``            -- switch the plugin off for a view
* ``admin_view.favorite_menu_permission`` -- gate the toolbar button
* ``admin_view.favorite_menu_filter``     -- narrow the rendered listing

The host uses all three (``plus_base/publique/adminx/__init__.py:178-204``).
"""
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.forms import Media
from django.test import RequestFactory, TestCase

from xplugin_favorite_menu.models import FavoriteMenu
from xplugin_favorite_menu.plugin import FavoriteMenuPlugin


def admin_site():
    """The real site, not a stub.

    ``has_admin_site_registry`` calls ``admin_site.get_registry``, so a fake would have
    to reimplement the registry the tests are actually asking about -- whether User is
    registered (it is, by xadmin's auth plugin) and whether FavoriteMenu is (it is not).
    """
    import xadmin.sites

    return xadmin.sites.site


def make_view(view_class, user, params=None, model=User, **attrs):
    """A view instance without xadmin's setup chain.

    __new__ keeps the class identity the plugin registration depends on while skipping
    setup(), which wants a plugin manager, a form and a resolved URL.
    """
    view = view_class.__new__(view_class)
    view.request = RequestFactory().get('/admin/', params or {})
    view.request.user = user
    view.user = user
    view.request_method = 'get'
    view.args = ()
    view.kwargs = {}
    view.admin_site = admin_site()
    view.model = model
    view.opts = model._meta
    view.get_admin_url = lambda name, *a, **kw: '/admin/{0}/'.format(name)
    view.get_model_icon = lambda model_class: 'fa fa-cube'
    for name, value in attrs.items():
        setattr(view, name, value)
    return view


class PluginTestCase(TestCase):
    """Shared fixture: a staff user, a ContentType, and a plugin on a real view."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='user', is_staff=True)
        cls.user_ctype = ContentType.objects.get_for_model(User)

    def plugin(self, **kwargs):
        from xadmin.views import CommAdminView

        kwargs.setdefault('user', self.user)
        return FavoriteMenuPlugin(make_view(CommAdminView, **kwargs))

    def favorite(self, user=None, content_type=None, **kwargs):
        return FavoriteMenu.objects.create(
            user=user or self.user,
            content_type=content_type or self.user_ctype,
            **kwargs)


class InitRequestTests(PluginTestCase):
    """Whether the plugin runs at all for this view and this request."""

    def test_it_runs_by_default(self):
        self.assertTrue(self.plugin().init_request())

    def test_a_view_can_switch_it_off(self):
        # plus_editor_froala does exactly this on its iframe views
        # (plus_editor_froala/xadmin_site/xplugins.py:63).
        self.assertFalse(self.plugin(favorite_menu=False).init_request())

    def test_a_request_can_switch_it_off_with_the_query_parameter(self):
        params = {FavoriteMenuPlugin.favorite_menu_init_option: '0'}
        self.assertFalse(self.plugin(params=params).init_request())

    def test_the_query_parameter_can_switch_it_on_explicitly(self):
        params = {FavoriteMenuPlugin.favorite_menu_init_option: '1'}
        self.assertTrue(self.plugin(params=params).init_request())

    def test_an_unparsable_query_parameter_falls_back_to_enabled(self):
        # BooleanField.to_python raises for nothing, but the guard is there; a junk
        # value is truthy, which is the safe default for a UI affordance.
        params = {FavoriteMenuPlugin.favorite_menu_init_option: 'maybe'}
        self.assertTrue(self.plugin(params=params).init_request())


class ValidContextTests(PluginTestCase):
    """``has_valid_context`` decides whether the toolbar button and its JS load."""

    def test_a_changelist_of_a_model_is_a_valid_context(self):
        self.assertTrue(self.plugin().has_valid_context)

    def test_an_inline_edit_of_an_existing_object_is_not(self):
        # org_obj is set by xadmin on the edit views of a related object; favouriting
        # there would attach the menu to the wrong thing.
        self.assertFalse(self.plugin(org_obj=object()).has_valid_context)

    def test_the_host_permission_hook_can_veto_it(self):
        view_kwargs = {'favorite_menu_permission': lambda: False}
        self.assertFalse(self.plugin(**view_kwargs).has_valid_context)

    def test_the_host_permission_hook_can_allow_it(self):
        view_kwargs = {'favorite_menu_permission': lambda: True}
        self.assertTrue(self.plugin(**view_kwargs).has_valid_context)


class ToolbarButtonTests(PluginTestCase):
    """``block_top_toolbar`` -- the star button on a changelist."""

    def _render(self, plugin):
        nodes = []
        plugin.block_top_toolbar({}, nodes)
        return nodes

    def test_it_renders_the_button(self):
        nodes = self._render(self.plugin())
        self.assertEqual(len(nodes), 1)
        self.assertIn('id="btn-favorite-menu"', nodes[0])

    def test_the_button_points_at_the_add_route_when_nothing_is_favourited(self):
        self.assertIn('favorite_menu_add', self._render(self.plugin())[0])

    def test_the_button_points_at_the_delete_route_once_favourited(self):
        self.favorite()
        self.assertIn('favorite_menu_delete', self._render(self.plugin())[0])

    def test_a_removed_favourite_does_not_count_as_favourited(self):
        self.favorite(removed=True)
        self.assertIn('favorite_menu_add', self._render(self.plugin())[0])

    def test_it_renders_nothing_in_an_invalid_context(self):
        self.assertEqual(self._render(self.plugin(org_obj=object())), [])

    def test_it_is_inserted_at_the_front_of_the_toolbar(self):
        # nodes.insert(0, ...) -- plus_base relies on the position
        # (plus_base/xreview/xadmin_site/plugin_review_mode.py:123).
        nodes = ['existing']
        self.plugin().block_top_toolbar({}, nodes)
        self.assertEqual(nodes[1], 'existing')


class MenuRenderingTests(PluginTestCase):
    """``block_menu_nav_top`` / ``block_top_navmenu`` -- the listing itself."""

    def _render(self, plugin, block):
        nodes = []
        getattr(plugin, 'block_{0}'.format(block))({}, nodes)
        return nodes

    def test_both_blocks_render_by_default(self):
        # The shipped default is ("nav_top", "top_navmenu"); the host narrows it to
        # top_navmenu only (plus_base/publique/adminx/__init__.py:178).
        self.assertEqual(FavoriteMenuPlugin.favorite_menu_render_blocks,
                         ('nav_top', 'top_navmenu'))

    def test_the_navbar_block_lists_a_favourited_model(self):
        self.favorite()
        nodes = self._render(self.plugin(), 'top_navmenu')
        self.assertEqual(len(nodes), 1)
        self.assertIn('/admin/auth/user/', nodes[0])

    def test_the_side_menu_block_lists_it_too(self):
        self.favorite()
        nodes = self._render(self.plugin(), 'menu_nav_top')
        self.assertIn('/admin/auth/user/', nodes[0])

    def test_a_block_left_out_of_the_configuration_renders_nothing(self):
        self.favorite()
        plugin = self.plugin()
        plugin.favorite_menu_render_blocks = ('top_navmenu',)
        self.assertEqual(self._render(plugin, 'menu_nav_top'), [])

    def test_a_removed_favourite_is_not_listed(self):
        self.favorite(removed=True)
        nodes = self._render(self.plugin(), 'top_navmenu')
        self.assertNotIn('/admin/auth/user/', nodes[0])

    def test_another_users_favourite_is_not_listed(self):
        other = User.objects.create_user(username='other', is_staff=True)
        self.favorite(user=other)
        nodes = self._render(self.plugin(), 'top_navmenu')
        self.assertNotIn('/admin/auth/user/', nodes[0])

    def test_the_host_filter_hook_narrows_the_listing(self):
        """The hook is how the host hides menus the user may not open.

        plus_base filters by the per-model menu permission
        (``favorite_menu_filter``); the package must call it when present and pass the
        queryset through untouched when not.
        """
        self.favorite()
        plugin = self.plugin(favorite_menu_filter=lambda qs, ctx: qs.none())
        self.assertNotIn('/admin/auth/user/', self._render(plugin, 'top_navmenu')[0])

    def test_the_filter_hook_receives_the_queryset_and_the_context(self):
        seen = {}

        def spy(queryset, context):
            seen['model'] = queryset.model
            seen['context'] = context
            return queryset

        self.favorite()
        self._render(self.plugin(favorite_menu_filter=spy), 'top_navmenu')
        self.assertEqual(seen['model'], FavoriteMenu)
        self.assertIn('context', seen)

    def test_a_favourite_of_a_model_absent_from_the_admin_is_skipped(self):
        """``has_admin_site_registry`` guards every item.

        A model can be unregistered after someone favourited it -- rendering its link
        would raise NoReverseMatch on the changelist that no longer exists.
        """
        self.favorite(content_type=ContentType.objects.get_for_model(FavoriteMenu))
        nodes = self._render(self.plugin(), 'top_navmenu')
        self.assertNotIn('favoritemenu', nodes[0].lower())

    def test_a_stale_content_type_row_does_not_break_the_render(self):
        # The model class is gone but the ContentType row survives -- model_class()
        # returns None and the template's first condition drops the item.
        stale = ContentType.objects.create(app_label='ghost', model='ghost')
        self.favorite(content_type=stale)
        self.assertNotIn('ghost', self._render(self.plugin(), 'top_navmenu')[0])


class MediaTests(PluginTestCase):
    """``get_media`` -- the CSS and the three scripts."""

    def test_the_settings_route_is_always_included(self):
        media = self.plugin().get_media(Media())
        self.assertIn('/admin/favorite-menu/settings.js', str(media))

    def test_the_action_script_only_loads_in_a_valid_context(self):
        self.assertIn('favorite_menu/js/favorite_menu.js',
                      str(self.plugin().get_media(Media())))
        self.assertNotIn('favorite_menu/js/favorite_menu.js',
                         str(self.plugin(org_obj=object()).get_media(Media())))

    def test_the_sort_script_loads_everywhere(self):
        # Reordering happens in the navbar listing, which renders on pages that have no
        # model of their own.
        for plugin in (self.plugin(), self.plugin(org_obj=object())):
            self.assertIn('favorite_menu/js/favorite_menu_sort.js',
                          str(plugin.get_media(Media())))

    def test_the_stylesheet_is_declared_for_screen(self):
        media = self.plugin().get_media(Media())
        self.assertIn('favorite_menu/css/styles.css', str(media))

    def test_it_extends_the_media_it_is_given(self):
        media = self.plugin().get_media(Media(js=['existing.js']))
        self.assertIn('existing.js', str(media))


class MenuOptionsHookTests(PluginTestCase):
    """``get_menu_options`` -- what FavoriteMenuOptionsView serves as JSON."""

    def test_it_publishes_the_container_class(self):
        options = self.plugin().get_menu_options({})
        self.assertEqual(options['target'], FavoriteMenuPlugin.favorite_menu_class)

    def test_it_keeps_what_another_plugin_already_put_there(self):
        options = self.plugin().get_menu_options({'other': 1})
        self.assertEqual(options['other'], 1)


class ExtraBodyTests(PluginTestCase):
    """``block_extrabody`` -- the bootstrap script for the star button.

    Characterisation of the CURRENT behaviour, NOT an endorsement of it. The node is an
    inline ``<script>``, so the package forces the host to either weaken its CSP or lose
    the feature.

    Classified by the security review as **MEDIUM -- A05:2021 Security
    Misconfiguration**, at ``plugin.py:126``. Note what the finding is *not*: the payload
    is ``json.dumps`` of integer primary keys straight from the ORM, so there is no
    injection through it today. The defect is architectural -- it is the pressure on the
    policy, not the content.

    **The real-world consequence is undetermined and must not be asserted here.** The
    host's CSP is global middleware resolving a nonce + ``strict-dynamic`` policy at
    request time from a database singleton, with an opt-out by
    ``CSP_EXCLUDE_URL_PREFIXES``. So either the admin is outside the policy and this
    script runs, or it is inside and an un-nonced inline script is *blocked* -- in which
    case the star button already fails to bind in a modern browser. Which one holds needs
    checking against a running deployment; both lead to the same fix (move the bootstrap
    into ``favorite_menu.js`` and pass the ids through ``data-*``).

    **All three tests below track the inline form** and have to be rewritten when that fix
    lands -- not only the one asserting ``<script``, but also the two reading the payload
    out of the node. Tracked separately from #7044.
    """

    def _render(self, plugin):
        nodes = []
        plugin.block_extrabody({}, nodes)
        return nodes

    def test_it_emits_an_inline_script(self):
        nodes = self._render(self.plugin())
        self.assertEqual(len(nodes), 1)
        self.assertIn('<script', nodes[0],
                      msg='current behaviour: inline script, not a CSP-safe asset')

    def test_it_carries_the_ids_needed_to_create_the_favourite(self):
        node = self._render(self.plugin())[0]
        self.assertIn('"user": {0}'.format(self.user.pk), node)
        self.assertIn('"content_type": {0}'.format(self.user_ctype.pk), node)

    def test_once_favourited_it_carries_the_row_id_instead(self):
        menu = self.favorite()
        node = self._render(self.plugin())[0]
        self.assertIn('"id": {0}'.format(menu.pk), node)
        self.assertNotIn('content_type', node)

    def test_it_emits_nothing_in_an_invalid_context(self):
        self.assertEqual(self._render(self.plugin(org_obj=object())), [])
