# coding=utf-8
"""The one model: its defaults, its ordering, and the two lookups built on it."""
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from xplugin_favorite_menu.models import FavoriteMenu


class FavoriteMenuTests(TestCase):
    """The field contract the host project's database depends on.

    Every assertion here is a column or a default that a production table already has --
    the app owns no migrations, so a change in this class is a change the host has to
    migrate for.
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='user', is_staff=True)
        cls.user_ctype = ContentType.objects.get_for_model(User)

    def favorite(self, **kwargs):
        kwargs.setdefault('user', self.user)
        kwargs.setdefault('content_type', self.user_ctype)
        return FavoriteMenu.objects.create(**kwargs)

    def test_a_new_menu_starts_first_and_present(self):
        menu = self.favorite()
        self.assertEqual(menu.order, 0)
        self.assertFalse(menu.removed)

    def test_removed_is_not_editable(self):
        # The field is a soft-delete marker the views flip, never a form input --
        # which is why MenuFavoriteForm does not have to exclude it.
        self.assertFalse(FavoriteMenu._meta.get_field('removed').editable)

    def test_str_is_the_user_and_the_position(self):
        menu = self.favorite(order=3)
        self.assertEqual(str(menu), '{0}/3'.format(self.user))

    def test_the_default_ordering_is_by_position(self):
        third = self.favorite(order=3)
        first = self.favorite(order=1, content_type=ContentType.objects.get_for_model(Group))
        self.assertEqual(list(FavoriteMenu.objects.all()), [first, third])

    def test_deleting_the_user_takes_the_menu_with_it(self):
        user = User.objects.create_user(username='temporary')
        self.favorite(user=user)
        user.delete()
        self.assertFalse(FavoriteMenu.objects.filter(user_id=user.pk).exists())

    def test_deleting_the_content_type_takes_the_menu_with_it(self):
        ctype = ContentType.objects.create(app_label='gone', model='gone')
        self.favorite(content_type=ctype)
        ctype.delete()
        self.assertFalse(FavoriteMenu.objects.filter(content_type_id=ctype.pk).exists())


class GetMenuForModelTests(TestCase):
    """``Manager.get_menu_for_model`` is what the plugin asks on every admin page."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='user', is_staff=True)
        cls.other = User.objects.create_user(username='other', is_staff=True)
        cls.for_user = FavoriteMenu.objects.create(
            user=cls.user, content_type=ContentType.objects.get_for_model(User))
        cls.for_group = FavoriteMenu.objects.create(
            user=cls.user, content_type=ContentType.objects.get_for_model(Group))
        cls.for_other = FavoriteMenu.objects.create(
            user=cls.other, content_type=ContentType.objects.get_for_model(User))

    def test_it_resolves_the_content_type_from_the_model_class(self):
        result = FavoriteMenu.objects.get_menu_for_model(User, self.user)
        self.assertEqual(list(result), [self.for_user])

    def test_it_is_scoped_to_the_user(self):
        result = FavoriteMenu.objects.get_menu_for_model(User, self.other)
        self.assertEqual(list(result), [self.for_other])

    def test_extra_filters_are_forwarded(self):
        # The plugin always passes removed=False; nothing else uses the kwargs.
        self.for_user.removed = True
        self.for_user.save()
        self.assertEqual(
            list(FavoriteMenu.objects.get_menu_for_model(User, self.user, removed=False)),
            [])

    def test_a_model_without_a_menu_yields_nothing(self):
        result = FavoriteMenu.objects.get_menu_for_model(ContentType, self.user)
        self.assertEqual(list(result), [])


class GetContentUrlTests(TestCase):
    """The link every rendered menu item points at."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='user', is_staff=True)

    def favorite_for(self, model):
        return FavoriteMenu.objects.create(
            user=self.user, content_type=ContentType.objects.get_for_model(model))

    def test_it_reverses_the_xadmin_changelist_of_the_content_type(self):
        self.assertEqual(self.favorite_for(User).get_content_url(), '/admin/auth/user/')

    def test_it_reverses_for_any_registered_model(self):
        self.assertEqual(self.favorite_for(Group).get_content_url(), '/admin/auth/group/')

    def test_the_app_name_argument_selects_the_namespace_instance(self):
        # The templates pass admin_site.app_name; with a single site it resolves to the
        # same URL, and passing a namespace that does not exist still falls back to it.
        menu = self.favorite_for(User)
        self.assertEqual(menu.get_content_url('xadmin'), menu.get_content_url())
