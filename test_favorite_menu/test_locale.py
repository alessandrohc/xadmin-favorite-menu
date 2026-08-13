# coding=utf-8
"""The pt_BR catalogues: shipped, compiled, in sync, and actually used.

Two catalogues, because the package translates on both sides: ``django`` for the model
metadata and the templates, ``djangojs`` for the one message ``favorite_menu.js`` shows
when the AJAX call fails.
"""
import gettext
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from django.test import SimpleTestCase
from django.utils import translation

LOCALE = (
    pathlib.Path(__file__).resolve().parent.parent
    / 'xplugin_favorite_menu'
    / 'locale'
    / 'pt_BR'
    / 'LC_MESSAGES'
)

DOMAINS = ('django', 'djangojs')


def catalog(path):
    with open(path, 'rb') as handle:
        return gettext.GNUTranslations(handle)


class ShippedCatalogTests(SimpleTestCase):
    """What is on disk: both domains present, translated, and not silently fuzzy.

    Read straight from the files rather than through Django, so a catalogue that never
    reaches the translation machinery still gets checked.
    """

    def test_both_domains_ship_source_and_compiled(self):
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                self.assertTrue((LOCALE / '{0}.po'.format(domain)).is_file())
                self.assertTrue((LOCALE / '{0}.mo'.format(domain)).is_file())

    def test_every_message_is_translated(self):
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                untranslated = [
                    msgid
                    for msgid, msgstr in catalog(
                        LOCALE / '{0}.mo'.format(domain))._catalog.items()
                    if msgid and not msgstr
                ]
                self.assertEqual(untranslated, [])

    def test_the_plural_rule_is_declared(self):
        # Nothing in the package pluralises today, but a missing rule makes ngettext
        # fall back to the English one the moment something does.
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                info = catalog(LOCALE / '{0}.mo'.format(domain)).info()
                self.assertIn('nplurals=2', info.get('plural-forms', ''))

    def test_no_content_entry_is_left_fuzzy(self):
        """msgfmt drops fuzzy entries, so a fuzzy string silently shows in English.

        The header block is exempt: msginit writes it fuzzy and gettext keeps reading
        it, which is why only entries with a msgid are checked here.
        """
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                lines = (LOCALE / '{0}.po'.format(domain)).read_text(
                    encoding='utf-8').splitlines()
                offenders = []
                for index, line in enumerate(lines):
                    if not (line.startswith('#,') and 'fuzzy' in line):
                        continue
                    # The header is the entry whose msgid is the empty string.
                    following = [item for item in lines[index + 1:index + 4]
                                 if item.startswith('msgid')]
                    if following and following[0] != 'msgid ""':
                        offenders.append(index + 1)
                self.assertEqual(offenders, [])

    def test_the_language_header_is_empty_and_that_is_harmless(self):
        """Recorded rather than asserted as correct.

        Both catalogues were generated with an empty ``Language:`` header. Django does
        not read it -- it resolves the locale from the directory name, ``pt_BR`` -- so
        the translation works either way, as ActiveTranslationTests proves. Worth
        pinning so nobody "fixes" it expecting a behaviour change.

        **Unlike the characterisation tests elsewhere in this suite, this one is not
        waiting to be inverted.** CrossUserAccessTests, ClientSuppliedUserTests and
        ExtraBodyTests each pin a defect and must flip when it is fixed; this pins
        something genuinely harmless. Filling the header in would be tidy and would
        change nothing, and then this assertion -- not the behaviour -- is what needs
        updating.
        """
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                info = catalog(LOCALE / '{0}.mo'.format(domain)).info()
                self.assertEqual(info.get('language'), '')


@unittest.skipIf(shutil.which('msgfmt') is None, 'gettext tools not installed')
class CompiledInSyncTests(SimpleTestCase):
    """Compared message by message, never byte by byte.

    msgfmt writes its own headers and strips POT-Creation-Date, so two correct builds
    differ as files.
    """

    def _assert_in_sync(self, domain):
        with tempfile.TemporaryDirectory() as tmp:
            fresh = pathlib.Path(tmp) / 'fresh.mo'
            subprocess.run(
                ['msgfmt', '--check', '-o', str(fresh),
                 str(LOCALE / '{0}.po'.format(domain))],
                check=True)
            committed = catalog(LOCALE / '{0}.mo'.format(domain))._catalog
            rebuilt = catalog(fresh)._catalog
        self.assertEqual(set(committed), set(rebuilt))
        differing = {
            key: (committed[key], rebuilt[key])
            for key in set(committed) & set(rebuilt)
            if key and committed[key] != rebuilt[key]
        }
        self.assertEqual(differing, {})

    def test_the_committed_django_mo_matches_a_fresh_build(self):
        self._assert_in_sync('django')

    def test_the_committed_djangojs_mo_matches_a_fresh_build(self):
        self._assert_in_sync('djangojs')


class ActiveTranslationTests(SimpleTestCase):
    """The catalogue reaching Django's machinery, not just sitting on disk."""

    def test_the_model_name_is_translated(self):
        from xplugin_favorite_menu.models import FavoriteMenu

        with translation.override('pt-br'):
            self.assertEqual(str(FavoriteMenu._meta.verbose_name),
                             'Menu favorito (plugin)')

    def test_english_is_the_source_language(self):
        from xplugin_favorite_menu.models import FavoriteMenu

        with translation.override('en'):
            self.assertEqual(str(FavoriteMenu._meta.verbose_name),
                             'Favorite Menu (plugin)')

    def test_the_field_labels_are_translated(self):
        from xplugin_favorite_menu.models import FavoriteMenu

        expected = {'order': 'Ordem', 'content_type': 'Conteúdo',
                    'user': 'Usuário', 'removed': 'Removido'}
        with translation.override('pt-br'):
            for name, label in expected.items():
                with self.subTest(field=name):
                    self.assertEqual(
                        str(FavoriteMenu._meta.get_field(name).verbose_name), label)

    def test_the_javascript_message_is_in_the_djangojs_domain(self):
        """It has to be djangojs, not django.

        Django serves only the djangojs domain at /jsi18n/, so a message compiled into
        the wrong catalogue reaches the browser untranslated.
        """
        self.assertIn('failed to create/delete menu.',
                      catalog(LOCALE / 'djangojs.mo')._catalog)
        self.assertNotIn('failed to create/delete menu.',
                         catalog(LOCALE / 'django.mo')._catalog)
