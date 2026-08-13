# coding=utf-8
"""The distribution's own metadata.

Packaging bugs stay invisible until an install goes wrong somewhere else, so the
contract is pinned here. Everything in MetadataTests is RED until the pyproject.toml
lands: the package still shipped a bare setup.py that declared no dependencies, no
minimum Python and a url pointing at the repository this fork no longer follows.
"""
import pathlib
import re
import unittest

from django.test import SimpleTestCase

try:  # tomllib is stdlib from 3.11; tomli covers 3.10 (see optional deps)
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - depends on the interpreter
    try:
        import tomli as tomllib
    except ModuleNotFoundError:  # pragma: no cover
        tomllib = None

ROOT = pathlib.Path(__file__).resolve().parent.parent


@unittest.skipIf(tomllib is None, 'no TOML reader available')
class MetadataTests(SimpleTestCase):
    """The pyproject contract, field by field.

    Read from the file rather than from installed metadata on purpose: this is the source
    of truth a release is cut from, and several of these fields have no runtime effect at
    all -- they only matter when someone installs the distribution.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open(ROOT / 'pyproject.toml', 'rb') as handle:
            cls.pyproject = tomllib.load(handle)
        cls.project = cls.pyproject['project']

    def test_declares_a_pep_517_build_backend(self):
        self.assertEqual(self.pyproject['build-system']['build-backend'],
                         'setuptools.build_meta')

    def test_the_build_requires_a_setuptools_that_understands_pep_639(self):
        """The SPDX ``license`` string needs setuptools>=77.

        An older setuptools accepts the key and silently writes the deprecated ``License:``
        metadata instead, which is the kind of packaging bug that only surfaces when a
        release is cut.

        KNOWN BRITTLENESS, left in deliberately and flagged by the #7044 review: the regex
        below matches two digits only, so it will stop matching at ``setuptools>=100``.
        Whoever bumps the floor past 99 has to replace this with a parsed version
        comparison rather than widen the pattern.
        """
        requires = ' '.join(self.pyproject['build-system']['requires'])
        self.assertRegex(requires, r'setuptools>=7[7-9]|setuptools>=[89]\d')

    def test_name_and_version(self):
        self.assertEqual(self.project['name'], 'xadmin-favorite-menu')
        self.assertRegex(self.project['version'], r'^\d+\.\d+\.\d+$')

    def test_the_version_moved_past_the_forked_release(self):
        """The fork starts from upstream's v1.5.0, so the release cut here is above it.

        Anything at or below 1.5.0 would collide with a tag that already exists in the
        upstream history this fork carries.
        """
        parts = tuple(int(item) for item in self.project['version'].split('.'))
        self.assertGreater(parts, (1, 5, 0))

    def test_states_the_minimum_python(self):
        self.assertEqual(self.project['requires-python'], '>=3.10')

    def test_django_is_declared_and_bounded_on_both_ends(self):
        """setup.py declared nothing at all, and django is imported at module level.

        models.py, forms.py, plugin.py and views.py all import from django directly, so
        a clean install without it raised ImportError during django.setup().
        """
        requirements = ' '.join(self.project['dependencies'])
        self.assertIn('django>=4.2,<6.0', requirements)

    def test_django_is_the_only_declared_dependency(self):
        """Nothing else is imported that is not stdlib, django or xadmin.

        Pinned so a later release does not quietly acquire one -- this package is 400
        lines and should stay installable on its own.
        """
        self.assertEqual(len(self.project['dependencies']), 1,
                         msg=self.project['dependencies'])

    def test_xadmin_is_not_a_declared_dependency(self):
        """Deliberate: the xadmin on PyPI is a different, dead project (0.6.1).

        The real one is the fork installed from git under the same dist name, 3.6.25.
        Declaring it would make a clean `pip install` resolve to the dead package or
        fail outright, so the requirement is documented in the README and enforced
        where it is real -- the test suite, which imports the fork.
        """
        offenders = [item for item in self.project['dependencies']
                     if re.match(r'^\s*xadmin', item, re.I)]
        self.assertEqual(offenders, [])

    def test_classifiers_cover_the_tested_matrix(self):
        classifiers = self.project['classifiers']
        for version in ('4.2', '5.0', '5.1', '5.2'):
            with self.subTest(django=version):
                self.assertIn('Framework :: Django :: {0}'.format(version), classifiers)
        for version in ('3.10', '3.11', '3.12', '3.13', '3.14'):
            with self.subTest(python=version):
                self.assertIn('Programming Language :: Python :: {0}'.format(version),
                              classifiers)

    def test_the_licence_is_declared_and_shipped(self):
        self.assertEqual(self.project['license'], 'MIT')
        self.assertEqual(self.project['license-files'], ['LICENSE'])
        self.assertTrue((ROOT / 'LICENSE').is_file())

    def test_the_spdx_expression_is_not_doubled_by_a_classifier(self):
        """setuptools>=77 (PEP 639) refuses to build if both are present.

        The failure is at build time only -- the metadata looks fine in the file and the
        suite passes -- so it surfaces when a release is being cut. It is what broke
        django-tabular-permissions v3.1.0.
        """
        offenders = [item for item in self.project['classifiers']
                     if item.startswith('License ::')]
        self.assertEqual(offenders, [],
                         msg='remove the classifier or the license expression, not both')

    def test_the_readme_points_at_the_file_that_exists(self):
        self.assertEqual(self.project['readme'], 'README.md')
        self.assertTrue((ROOT / self.project['readme']).is_file())

    def test_the_urls_point_at_this_fork_only(self):
        """No pull request is going upstream, so no metadata points there.

        This is the packaging half of cutting the fork loose; test_no_upstream_reference
        below covers the rest of the tree.
        """
        urls = self.project['urls']
        self.assertIn('alessandrohc', urls['Homepage'])
        self.assertEqual(urls['Homepage'], urls['Source'])

    def test_the_templatetags_subpackage_is_declared(self):
        """``packages=['xplugin_favorite_menu']`` in setup.py missed it.

        It reached the wheel anyway, as *package data* swept in by the MANIFEST.in
        recursive-include -- so ``{% load menus %}`` worked by accident. Declaring the
        subpackage makes it a package again, which is what a wheel built without the
        MANIFEST would need.
        """
        include = self.pyproject['tool']['setuptools']['packages']['find']['include']
        self.assertIn('xplugin_favorite_menu*', include)

    def test_the_suite_is_not_shipped_as_a_package(self):
        # It goes in the sdist through MANIFEST.in, never in the wheel.
        include = self.pyproject['tool']['setuptools']['packages']['find']['include']
        self.assertNotIn('test_favorite_menu*', include)

    def test_package_data_is_switched_on(self):
        # Templates, the JS, the CSS and the compiled catalogues reach the wheel
        # through this.
        self.assertTrue(self.pyproject['tool']['setuptools']['include-package-data'])


class UpstreamDetachmentTests(SimpleTestCase):
    """The fork keeps upstream's history and its copyright, and nothing else.

    The MIT licence requires the original notice to stay, so LICENSE is exempt by
    design -- the assertion below is that it is the *only* place upstream is named.
    """

    EXEMPT = {'LICENSE'}

    # Assembled instead of written out so this module does not match its own scan --
    # otherwise the needle lives in the haystack and the test can never pass.
    UPSTREAM = 'alex' + 'silva'

    def _tracked_text_files(self):
        for path in sorted(ROOT.rglob('*')):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT)
            parts = set(relative.parts)
            if parts & {'.git', '__pycache__', 'build', 'dist', '.eggs'}:
                continue
            if relative.suffix in {'.mo', '.png', '.jpg', '.gif', '.whl'}:
                continue
            if any(part.endswith('.egg-info') for part in relative.parts):
                continue
            try:
                yield relative, path.read_text(encoding='utf-8')
            except UnicodeDecodeError:  # pragma: no cover - binary we did not list
                continue

    def test_no_file_but_the_licence_names_the_upstream_repository(self):
        # Case-folded, because a url differing only in capitalisation is the same
        # reference. Note the needle must not be spelled out anywhere in this module,
        # in any case -- see UPSTREAM above.
        offenders = [str(relative) for relative, text in self._tracked_text_files()
                     if self.UPSTREAM in text.lower() and str(relative) not in self.EXEMPT]
        self.assertEqual(offenders, [])

    def test_the_licence_still_carries_the_original_copyright(self):
        """Required by the MIT terms -- removing it would make the fork unlicensed.

        The fork's own copyright line is added alongside, never instead.
        """
        licence = (ROOT / 'LICENSE').read_text(encoding='utf-8')
        self.assertIn('MIT License', licence)
        self.assertIn('Alex Sandro', licence)

    def test_the_fork_states_its_own_maintainer(self):
        licence = (ROOT / 'LICENSE').read_text(encoding='utf-8')
        self.assertIn('Alessandro Hecht', licence)


class LegacyBuildTests(SimpleTestCase):
    """No setup.py, no setup.cfg -- the PEP 517 build is the only build.

    A leftover setup.py is not inert: pip prefers it in some paths, so the two could
    disagree about the version being shipped.
    """

    def test_setup_py_is_gone(self):
        self.assertFalse((ROOT / 'setup.py').exists())

    def test_no_setup_cfg_metadata(self):
        self.assertFalse((ROOT / 'setup.cfg').exists())


class SuiteLocationTests(SimpleTestCase):
    """The suite lives outside the installable package.

    Anything under the package directory lands in the wheel and can be collected by a
    consumer's own test runner -- which is how a sibling package's broken assertEquals
    reached other people's suites.
    """

    def test_the_package_ships_no_tests_of_its_own(self):
        """Anything under the package directory lands in the wheel.

        A tests.py in there is collected by a consumer's runner, which is how
        xadmin-notification's broken assertEquals reached other people's suites.
        """
        package = ROOT / 'xplugin_favorite_menu'
        self.assertFalse((package / 'tests.py').exists())
        self.assertFalse((package / 'tests').exists())

    def test_the_suite_lives_outside_the_package(self):
        self.assertTrue((ROOT / 'test_favorite_menu' / '__init__.py').is_file())
        self.assertTrue((ROOT / 'runtests.py').is_file())


class MigrationsTests(SimpleTestCase):
    """The database contract: no migrations here, and the app label is fixed.

    The host project owns the migrations and keys them by app label. A migrations package
    or a renamed label appearing here would compete with that and put a production table
    at risk.
    """

    def test_the_package_ships_no_migrations(self):
        """The host project owns them, and that is the database contract.

        ``plus_base/settings/publique.py`` points MIGRATION_MODULES at a module it
        generates per instance, keyed by the app label ``xplugin_favorite_menu``. A
        migrations package appearing here would compete with it and put the production
        table at risk.
        """
        self.assertFalse((ROOT / 'xplugin_favorite_menu' / 'migrations').exists())

    def test_the_app_label_is_the_directory_name(self):
        """No AppConfig, so Django derives the label from the package name.

        The production table is named from that label, so the package must not grow an
        AppConfig with a different one.
        """
        from django.apps import apps

        config = apps.get_app_config('xplugin_favorite_menu')
        self.assertEqual(config.label, 'xplugin_favorite_menu')
        self.assertEqual(config.name, 'xplugin_favorite_menu')


class ManifestTests(SimpleTestCase):
    """Every path MANIFEST.in names has to exist."""

    def _entries(self):
        for line in (ROOT / 'MANIFEST.in').read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#'):
                yield line.split()

    def test_included_files_exist(self):
        missing = [parts[1] for parts in self._entries()
                   if parts[0] == 'include' and not (ROOT / parts[1]).exists()]
        self.assertEqual(missing, [],
                         msg='MANIFEST.in includes missing files: {0}'.format(missing))

    def test_recursive_includes_point_at_real_directories(self):
        missing = [parts[1] for parts in self._entries()
                   if parts[0] == 'recursive-include' and not (ROOT / parts[1]).is_dir()]
        self.assertEqual(missing, [],
                         msg='MANIFEST.in walks missing dirs: {0}'.format(missing))

    def test_the_assets_the_plugin_serves_are_included(self):
        walked = [parts[1] for parts in self._entries()
                  if parts[0] == 'recursive-include']
        for directory in ('xplugin_favorite_menu/locale',
                          'xplugin_favorite_menu/static',
                          'xplugin_favorite_menu/templates'):
            with self.subTest(directory=directory):
                self.assertIn(directory, walked)

    def test_the_suite_ships_in_the_sdist(self):
        # So the distribution can be verified from source.
        entries = [' '.join(parts) for parts in self._entries()]
        self.assertIn('include runtests.py', entries)
        self.assertTrue(any('test_favorite_menu' in item for item in entries))
