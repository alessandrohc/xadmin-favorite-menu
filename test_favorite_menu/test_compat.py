# coding=utf-8
"""No dependency on Django or Python APIs that have been removed.

The point of these tests is that they read the shipped source rather than exercising
it: a code path only reached on an AJAX request, or only when a particular host hook
exists, would otherwise carry a removed API for years without anyone noticing. This is
the net that made the 4.2 -> 5.2 matrix cheap to trust.

The v1.3.1 branch of this package is the cautionary tale -- one ``ugettext_lazy`` import
in models.py, and django.setup() could not finish on Django 4.0+.
"""
import ast
import pathlib

from django.test import SimpleTestCase

import xplugin_favorite_menu

PACKAGE = pathlib.Path(xplugin_favorite_menu.__file__).parent


def sources():
    for path in sorted(PACKAGE.rglob('*.py')):
        yield path, path.read_text(encoding='utf-8')


class RemovedDjangoApiTests(SimpleTestCase):
    """Django APIs the package must not depend on, read out of the source.

    Ordered roughly by the release that removed them: 4.0 took the translation and
    encoding helpers, ``is_ajax`` and the url helper; 5.0 took ``timezone.utc``; 5.1 took
    ``index_together``.
    """

    def test_no_removed_translation_helpers(self):
        """ugettext* went in Django 4.0.

        This is the exact import that made v1.3.1 unbootable; v1.5.0 replaced it with
        gettext_lazy and this test keeps it replaced.
        """
        removed = ('ugettext', 'ugettext_lazy', 'ungettext', 'ungettext_lazy')
        offenders = [(str(path.relative_to(PACKAGE)), name)
                     for path, source in sources()
                     for name in removed if name in source]
        self.assertEqual(offenders, [])

    def test_no_removed_encoding_helpers(self):
        # smart_text/force_text went in Django 4.0.
        removed = ('smart_text', 'force_text')
        offenders = [(str(path.relative_to(PACKAGE)), name)
                     for path, source in sources()
                     for name in removed if name in source]
        self.assertEqual(offenders, [])

    def test_nothing_calls_request_is_ajax(self):
        """HttpRequest.is_ajax() was removed in Django 4.0.

        This package is clean, and the test exists to keep it that way: xadmin itself
        still calls the method in five places and only works because the host project
        restores it in middleware (mirrored in test_favorite_menu/middleware.py). It
        would be easy to copy that habit from the surrounding code.

        The walk is AST-based, so a docstring naming the method is not a hit.
        """
        offenders = []
        for path, source in sources():
            for node in ast.walk(ast.parse(source)):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == 'is_ajax'):
                    offenders.append('{0}:{1}'.format(
                        path.relative_to(PACKAGE), node.lineno))
        self.assertEqual(offenders, [])

    def test_urls_are_not_built_with_the_removed_conf_helper(self):
        # django.conf.urls.url was removed in Django 4.0. The package registers its
        # four routes as regex strings through site.register_view, so there is nothing
        # to import -- this pins that.
        offenders = [str(path.relative_to(PACKAGE)) for path, source in sources()
                     if 'from django.conf.urls import' in source]
        self.assertEqual(offenders, [])

    def test_no_signal_declares_providing_args(self):
        # Signal(providing_args=...) was removed in Django 4.0.
        offenders = [str(path.relative_to(PACKAGE)) for path, source in sources()
                     if 'providing_args' in source]
        self.assertEqual(offenders, [])

    def test_no_use_of_the_timezone_utc_alias(self):
        # django.utils.timezone.utc was removed in Django 5.0.
        offenders = [str(path.relative_to(PACKAGE)) for path, source in sources()
                     if 'timezone.utc' in source]
        self.assertEqual(offenders, [])

    def test_no_removed_model_meta_option(self):
        # index_together was removed in Django 5.1.
        offenders = [str(path.relative_to(PACKAGE)) for path, source in sources()
                     if 'index_together' in source]
        self.assertEqual(offenders, [])


class RemovedStdlibTests(SimpleTestCase):
    """Python-level removals, which break the import rather than a code path.

    A package that trips one of these does not fail a test -- it fails to import at all,
    which is why they are worth guarding even while the source is clean.
    """

    def test_no_stdlib_modules_removed_in_python_3_12(self):
        """distutils and friends went with PEP 594 / PEP 632.

        This is the failure mode that stops a package from importing at all on 3.12+,
        so it is worth a guard even when the current source is clean.
        """
        removed = ('distutils', 'telnetlib', 'imp', 'pipes', 'cgi',
                   'asynchat', 'asyncore')
        offenders = []
        for path, source in sources():
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.Import):
                    names = [alias.name.split('.')[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [(node.module or '').split('.')[0]]
                else:
                    continue
                for name in names:
                    if name in removed:
                        offenders.append('{0}:{1} {2}'.format(
                            path.relative_to(PACKAGE), node.lineno, name))
        self.assertEqual(offenders, [])

    def test_no_unittest_alias_python_3_12_removed(self):
        """assertEquals and friends are gone in Python 3.12.

        The sibling xadmin-notification shipped a tests.py inside its wheel using
        assertEquals, so a consumer's own runner collecting it raised AttributeError.
        This package ships no tests inside the package at all -- SuiteLocationTests in
        test_packaging.py pins that -- and this covers the rest.
        """
        removed = ('assertEquals', 'assertNotEquals', 'assertAlmostEquals',
                   'assertNotAlmostEquals', 'assertRegexpMatches',
                   'assertRaisesRegexp', 'failUnless', 'failIf', 'assert_')
        offenders = [(str(path.relative_to(PACKAGE)), name)
                     for path, source in sources()
                     for name in removed if name in source]
        self.assertEqual(offenders, [])

    def test_no_invalid_escape_sequence(self):
        """A SyntaxWarning on 3.12 that becomes a SyntaxError in a future release.

        The xadmin fork has one (``xadmin/plugins/export.py:188``); this package must
        not grow its own.
        """
        import warnings

        for path, source in sources():
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                compile(source, str(path), 'exec')
            offenders = [str(item.message) for item in caught
                         if item.category is SyntaxWarning]
            with self.subTest(module=str(path.relative_to(PACKAGE))):
                self.assertEqual(offenders, [])


class ImportTests(SimpleTestCase):
    """Every shipped module imports, and templatetags is a real package.

    The cheapest possible smoke test, and the first thing a packaging mistake breaks.
    """

    def test_every_module_imports(self):
        """Cheap, and it is what a packaging mistake breaks first."""
        import importlib

        for path, _source in sources():
            module = '.'.join(path.relative_to(PACKAGE.parent).with_suffix('').parts)
            with self.subTest(module=module):
                importlib.import_module(module)

    def test_the_templatetags_library_is_a_real_subpackage(self):
        """It has to be importable as a module, not just present as a data file.

        ``{% load menus %}`` resolves through the app's ``templatetags`` package, so if
        the wheel carried those files without ``__init__.py`` every template in the
        package would raise TemplateSyntaxError. test_packaging.py covers the wheel
        side; this covers the source side.
        """
        self.assertTrue((PACKAGE / 'templatetags' / '__init__.py').is_file())
