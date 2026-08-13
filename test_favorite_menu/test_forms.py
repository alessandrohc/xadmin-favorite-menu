# coding=utf-8
"""MenuFavoriteForm: the get-or-revive save, and the field set it exposes.

The form is the only writer of new rows, and it is fed straight from the request body by
``FavoriteMenuCreateView`` -- so which fields it accepts is a security question, not a
cosmetic one. See ClientSuppliedUserTests at the bottom.
"""
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from xplugin_favorite_menu.forms import MenuFavoriteForm
from xplugin_favorite_menu.models import FavoriteMenu


class FieldSetTests(TestCase):
    """Which fields the form accepts -- the form's whole attack surface.

    ``FavoriteMenuCreateView`` feeds this form straight from ``request.POST``, so every
    field here is client-writable. That is why the set is pinned rather than assumed.
    """

    def test_order_is_excluded(self):
        # Position is assigned by FavoriteMenuOrderView, never submitted on create.
        self.assertNotIn('order', MenuFavoriteForm().fields)

    def test_removed_is_absent_because_the_model_field_is_not_editable(self):
        self.assertNotIn('removed', MenuFavoriteForm().fields)

    def test_it_accepts_exactly_the_content_type_and_the_user(self):
        self.assertEqual(set(MenuFavoriteForm().fields), {'content_type', 'user'})


class SaveTests(TestCase):
    """The get-or-revive save, which is the only reason save() is overridden.

    ``(user, content_type)`` carries no unique constraint in the database, so nothing but
    this method stops a favourite / unfavourite cycle from piling up duplicate rows.
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='user', is_staff=True)
        cls.ctype = ContentType.objects.get_for_model(User)

    def data(self, **kwargs):
        payload = {'user': self.user.pk, 'content_type': self.ctype.pk}
        payload.update(kwargs)
        return payload

    def save_valid(self, data, commit=True):
        """save() reads self.cleaned_data, so is_valid() has to run first.

        Plain ModelForm behaviour -- the override does not change it -- but worth a
        helper so no test calls save() on an unvalidated form by accident.
        """
        form = MenuFavoriteForm(data=data)
        self.assertTrue(form.is_valid(), msg=form.errors)
        return form.save(commit=commit)

    def test_it_creates_the_row_when_there_is_none(self):
        form = MenuFavoriteForm(data=self.data())
        self.assertTrue(form.is_valid(), msg=form.errors)
        menu = form.save()
        self.assertEqual(FavoriteMenu.objects.count(), 1)
        self.assertEqual(menu.user, self.user)
        self.assertFalse(menu.removed)

    def test_favouriting_again_revives_the_soft_deleted_row(self):
        """The reason save() is overridden: (user, content_type) has no unique
        constraint, so a plain ModelForm would pile up a second row on every
        favourite / unfavourite cycle.
        """
        existing = FavoriteMenu.objects.create(
            user=self.user, content_type=self.ctype, removed=True, order=7)

        form = MenuFavoriteForm(data=self.data())
        self.assertTrue(form.is_valid(), msg=form.errors)
        menu = form.save()

        self.assertEqual(FavoriteMenu.objects.count(), 1)
        self.assertEqual(menu.pk, existing.pk)
        self.assertFalse(menu.removed)

    def test_reviving_keeps_the_position_the_row_already_had(self):
        existing = FavoriteMenu.objects.create(
            user=self.user, content_type=self.ctype, removed=True, order=7)
        self.save_valid(self.data())
        existing.refresh_from_db()
        self.assertEqual(existing.order, 7)

    def test_a_second_favourite_of_a_live_row_is_a_no_op(self):
        existing = FavoriteMenu.objects.create(user=self.user, content_type=self.ctype)
        menu = self.save_valid(self.data())
        self.assertEqual(menu.pk, existing.pk)
        self.assertEqual(FavoriteMenu.objects.count(), 1)

    def test_commit_false_leaves_the_database_untouched(self):
        form = MenuFavoriteForm(data=self.data())
        self.assertTrue(form.is_valid(), msg=form.errors)
        form.save(commit=False)
        self.assertEqual(FavoriteMenu.objects.count(), 0)

    def test_commit_false_on_a_revive_does_not_write_either(self):
        FavoriteMenu.objects.create(
            user=self.user, content_type=self.ctype, removed=True)
        form = MenuFavoriteForm(data=self.data())
        self.assertTrue(form.is_valid(), msg=form.errors)
        form.save(commit=False)
        self.assertTrue(FavoriteMenu.objects.get().removed)

    def test_another_content_type_gets_its_own_row(self):
        FavoriteMenu.objects.create(user=self.user, content_type=self.ctype)
        group_ctype = ContentType.objects.get_for_model(Group)
        self.save_valid(self.data(content_type=group_ctype.pk))
        self.assertEqual(FavoriteMenu.objects.count(), 2)

    def test_both_fields_are_required(self):
        self.assertFalse(MenuFavoriteForm(data={'user': self.user.pk}).is_valid())
        self.assertFalse(MenuFavoriteForm(data={'content_type': self.ctype.pk}).is_valid())


class ClientSuppliedUserTests(TestCase):
    """Characterisation of the CURRENT behaviour, NOT an endorsement of it.

    ``user`` is a form field, and ``FavoriteMenuCreateView`` builds the form straight
    from ``request.POST`` without touching it -- so the row's owner is whoever the
    request body says, not whoever is logged in. Any staff user can therefore create a
    favourite in another user's name, injecting an entry into that user's admin navbar.

    Classified by the security review as **MEDIUM -- A01:2021 Broken Access Control +
    A04:2021 Insecure Design**, at ``forms.py:11`` (the ``exclude`` tuple). Medium rather
    than High because the asset is a UI preference: ``content_type`` is a ModelChoiceField
    over real ContentTypes, so no arbitrary content can be injected, and the templates
    drop items whose model is not registered on the admin site.

    **Both tests below MUST INVERT when the fix lands** -- dropping ``user`` from the form
    and taking it from ``request.user``. If you are here because they failed after such a
    change, that is the suite working: rewrite them to assert the refusal, do not delete
    them. Tracked separately from #7044.
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='user', is_staff=True)
        cls.victim = User.objects.create_user(username='victim', is_staff=True)

    def test_the_form_lets_the_caller_name_any_user(self):
        form = MenuFavoriteForm(data={
            'user': self.victim.pk,
            'content_type': ContentType.objects.get_for_model(User).pk,
        })
        self.assertTrue(form.is_valid(), msg=form.errors)
        self.assertEqual(form.save().user, self.victim)

    def test_the_queryset_of_the_user_field_is_every_user(self):
        # Nothing narrows it -- not to staff, not to the request's own user.
        self.assertEqual(
            set(MenuFavoriteForm().fields['user'].queryset),
            set(User.objects.all()))
