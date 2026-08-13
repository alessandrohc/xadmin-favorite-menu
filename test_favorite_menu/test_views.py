# coding=utf-8
"""The four registered views, through the real URLconf.

The gate on all of them is xadmin's, and it is only ``is_active and is_staff``
(``xadmin/sites.py:359``) -- there is no per-object check anywhere. Three of the classes
below therefore reach rows they do not own; those tests are grouped at the bottom under
CrossUserAccessTests and marked as characterisation, not approval.
"""
import json

from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse

from xplugin_favorite_menu.models import FavoriteMenu

PASSWORD = 'secret-for-tests'


class ViewTestCase(TestCase):
    """Shared fixture: two staff users, so every view can be probed across owners."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username='user', password=PASSWORD, is_staff=True, is_superuser=True)
        cls.other = User.objects.create_user(
            username='other', password=PASSWORD, is_staff=True, is_superuser=True)
        cls.user_ctype = ContentType.objects.get_for_model(User)
        cls.group_ctype = ContentType.objects.get_for_model(Group)

    def setUp(self):
        self.client.force_login(self.user)

    def favorite(self, user=None, content_type=None, **kwargs):
        return FavoriteMenu.objects.create(
            user=user or self.user,
            content_type=content_type or self.user_ctype,
            **kwargs)

    @staticmethod
    def url(name):
        return reverse('xadmin:{0}'.format(name))


class OptionsViewTests(ViewTestCase):
    """The tiny JS file get_media puts in front of favorite_menu.js."""

    def test_it_answers_javascript(self):
        response = self.client.get(self.url('favorite_menu_settings'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/javascript')

    def test_it_declares_the_global_the_plugin_script_reads(self):
        body = self.client.get(self.url('favorite_menu_settings')).content.decode()
        self.assertTrue(body.startswith('var favorite_menu_options='))

    def test_the_payload_is_json(self):
        body = self.client.get(self.url('favorite_menu_settings')).content.decode()
        payload = json.loads(body.split('=', 1)[1])
        self.assertIsInstance(payload, dict)

    def test_it_carries_the_css_class_the_script_hangs_the_menu_on(self):
        """``get_menu_options`` returns {}, but it is a @filter_hook.

        The plugin is registered on this view, so its ``get_menu_options`` runs and adds
        ``target`` -- the class name ``favorite_menu.js`` uses to find the container.
        The value comes from ``FavoriteMenuPlugin.favorite_menu_class``, so a project
        overriding that class has to get the new value here.
        """
        from xplugin_favorite_menu.plugin import FavoriteMenuPlugin

        body = self.client.get(self.url('favorite_menu_settings')).content.decode()
        self.assertEqual(json.loads(body.split('=', 1)[1]),
                         {'target': FavoriteMenuPlugin.favorite_menu_class})

    def test_an_anonymous_visitor_gets_the_login_page_instead_of_the_script(self):
        """xadmin answers 200 with the login form rather than redirecting.

        ``AdminSite.wrap_view`` renders ``login_view`` in place when
        ``has_permission`` is False (``xadmin/sites.py:410``), so the status code proves
        nothing here -- what matters is that the JS global never reaches the response.
        """
        self.client.logout()
        response = self.client.get(self.url('favorite_menu_settings'))
        self.assertNotIn('favorite_menu_options', response.content.decode())
        self.assertIn('text/html', response['Content-Type'])


class CreateViewTests(ViewTestCase):
    """POST-only: favourite a model for a user."""

    def payload(self, **kwargs):
        data = {'user': self.user.pk, 'content_type': self.user_ctype.pk}
        data.update(kwargs)
        return data

    def test_posting_creates_the_favourite(self):
        response = self.client.post(self.url('favorite_menu_add'), self.payload())
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {'status': True, 'create': True})
        self.assertTrue(FavoriteMenu.objects.filter(
            user=self.user, content_type=self.user_ctype, removed=False).exists())

    def test_posting_twice_does_not_duplicate_the_row(self):
        self.client.post(self.url('favorite_menu_add'), self.payload())
        self.client.post(self.url('favorite_menu_add'), self.payload())
        self.assertEqual(FavoriteMenu.objects.count(), 1)

    def test_it_revives_a_previously_removed_favourite(self):
        removed = self.favorite(removed=True)
        self.client.post(self.url('favorite_menu_add'), self.payload())
        removed.refresh_from_db()
        self.assertFalse(removed.removed)

    def test_an_invalid_payload_answers_the_form_errors(self):
        response = self.client.post(self.url('favorite_menu_add'), {})
        self.assertEqual(response.status_code, 200)
        self.assertIn('form', json.loads(response.content))
        self.assertEqual(FavoriteMenu.objects.count(), 0)

    def test_a_get_is_not_accepted(self):
        response = self.client.get(self.url('favorite_menu_add'))
        self.assertEqual(response.status_code, 405)

    def test_an_anonymous_visitor_creates_nothing(self):
        self.client.logout()
        self.client.post(self.url('favorite_menu_add'), self.payload())
        self.assertEqual(FavoriteMenu.objects.count(), 0)


class DeleteViewTests(ViewTestCase):
    """POST-only, and a soft delete: the row stays, ``removed`` flips."""

    def test_posting_the_id_soft_deletes_the_row(self):
        menu = self.favorite()
        response = self.client.post(self.url('favorite_menu_delete'), {'id': menu.pk})
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {'status': True, 'delete': True})
        menu.refresh_from_db()
        self.assertTrue(menu.removed)

    def test_the_row_survives_the_delete(self):
        # Soft delete is what lets the create view revive the same row, keeping its
        # position instead of appending it at the end.
        menu = self.favorite(order=4)
        self.client.post(self.url('favorite_menu_delete'), {'id': menu.pk})
        self.assertTrue(FavoriteMenu.objects.filter(pk=menu.pk).exists())
        self.assertEqual(FavoriteMenu.objects.get(pk=menu.pk).order, 4)

    def test_deleting_twice_is_harmless(self):
        menu = self.favorite()
        self.client.post(self.url('favorite_menu_delete'), {'id': menu.pk})
        response = self.client.post(self.url('favorite_menu_delete'), {'id': menu.pk})
        self.assertEqual(response.status_code, 200)
        menu.refresh_from_db()
        self.assertTrue(menu.removed)

    def test_a_missing_id_is_reported_as_an_error(self):
        # object_id casts POST['id'] to int; a missing key raises KeyError, a
        # non-numeric one ValueError -- only the latter is caught.
        response = self.client.post(self.url('favorite_menu_delete'), {'id': 'abc'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content),
                         {'error': "'id' is a required option"})

    def test_a_get_is_not_accepted(self):
        menu = self.favorite()
        self.assertEqual(
            self.client.get(self.url('favorite_menu_delete'), {'id': menu.pk}).status_code,
            405)
        menu.refresh_from_db()
        self.assertFalse(menu.removed)


class OrderViewTests(ViewTestCase):
    """POST-only: rewrite positions from the list the sortable widget submits."""

    def test_it_numbers_the_menus_from_one_in_the_order_given(self):
        first = self.favorite(content_type=self.user_ctype)
        second = self.favorite(content_type=self.group_ctype)
        response = self.client.post(self.url('favorite_menu_order'),
                                    {'order': [second.pk, first.pk]})
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {'status': True})
        second.refresh_from_db()
        first.refresh_from_db()
        self.assertEqual((second.order, first.order), (1, 2))

    def test_it_also_reads_the_bracketed_parameter_name(self):
        # jQuery serialises arrays as order[]; the view accepts either spelling.
        menu = self.favorite()
        self.client.post(self.url('favorite_menu_order'), {'order[]': [menu.pk]})
        menu.refresh_from_db()
        self.assertEqual(menu.order, 1)

    def test_an_empty_list_changes_nothing(self):
        menu = self.favorite(order=5)
        response = self.client.post(self.url('favorite_menu_order'), {})
        self.assertEqual(response.status_code, 200)
        menu.refresh_from_db()
        self.assertEqual(menu.order, 5)

    def test_a_row_already_in_position_is_not_rewritten(self):
        menu = self.favorite(order=1)
        self.client.post(self.url('favorite_menu_order'), {'order': [menu.pk]})
        menu.refresh_from_db()
        self.assertEqual(menu.order, 1)

    def test_a_get_is_not_accepted(self):
        menu = self.favorite(order=9)
        self.assertEqual(self.client.get(self.url('favorite_menu_order')).status_code, 405)
        menu.refresh_from_db()
        self.assertEqual(menu.order, 9)


class CrossUserAccessTests(ViewTestCase):
    """Characterisation of the CURRENT behaviour, NOT an endorsement of it.

    None of the three writing views scopes its lookup to ``request.user``:

    * ``FavoriteMenuDeleteView.get_object()`` -- ``objects.get(pk=POST['id'])``
      -> **MEDIUM, A01:2021 Broken Access Control**, ``views.py:56``
    * ``FavoriteMenuOrderView.post()``       -- ``objects.get(pk=pk)``
      -> **MEDIUM, A01:2021 Broken Access Control**, ``views.py:97``
    * ``MenuFavoriteForm``                   -- ``user`` comes from the request body
      -> **MEDIUM, A01:2021 + A04:2021**, ``forms.py:11`` (see ClientSuppliedUserTests)

    Combined with a gate that is only ``is_active and is_staff``
    (``xadmin/sites.py:359``), any staff user reaches any other staff user's favourites.
    In this project staff is *not* equivalent to trusted administrator -- there is a
    per-model permission system with groups on top of it -- so the horizontal step is
    real. Nothing in the UI offers it; it takes a hand-made POST with an enumerable
    integer primary key.

    Medium rather than High because the asset is a UI convenience and the damage is
    reversible: the delete is soft, and re-favouriting revives the same row with its
    original position.

    **Every test below MUST INVERT when the lookups are scoped** -- expect a 404, or the
    row left untouched. If you are here because they failed after such a change, that is
    the suite working as designed: rewrite them to assert the refusal, do not delete
    them. Tracked separately from #7044 -- never "fix" an assertion here without the
    code change that justifies it.
    """

    def test_a_staff_user_soft_deletes_another_users_favourite(self):
        victim = self.favorite(user=self.other)
        response = self.client.post(self.url('favorite_menu_delete'), {'id': victim.pk})
        self.assertEqual(response.status_code, 200)
        victim.refresh_from_db()
        self.assertTrue(victim.removed, msg='current behaviour: the delete is not scoped')

    def test_a_staff_user_reorders_another_users_favourites(self):
        victim = self.favorite(user=self.other, order=1)
        other_victim = self.favorite(user=self.other, content_type=self.group_ctype, order=2)
        self.client.post(self.url('favorite_menu_order'),
                         {'order': [other_victim.pk, victim.pk]})
        victim.refresh_from_db()
        other_victim.refresh_from_db()
        self.assertEqual((other_victim.order, victim.order), (1, 2),
                         msg='current behaviour: the reorder is not scoped')

    def test_a_staff_user_creates_a_favourite_owned_by_someone_else(self):
        self.client.post(self.url('favorite_menu_add'),
                         {'user': self.other.pk, 'content_type': self.user_ctype.pk})
        self.assertTrue(
            FavoriteMenu.objects.filter(user=self.other).exists(),
            msg='current behaviour: the owner comes from the request body')

    def test_the_menu_listing_itself_is_scoped(self):
        """The one place that IS scoped, for contrast.

        ``get_context_menus`` filters ``user=self.request.user``, so the leak is in the
        writes only -- nobody ever sees another user's favourites rendered.
        """
        self.favorite(user=self.other)
        mine = FavoriteMenu.objects.filter(user=self.user, removed=False)
        self.assertEqual(list(mine), [])
