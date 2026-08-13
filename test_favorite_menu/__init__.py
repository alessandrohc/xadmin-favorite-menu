# coding=utf-8
"""Test suite for xadmin-favorite-menu, and the host project it stands in for.

The package cannot be exercised on its own: it needs an xadmin site with the plugin
registered, a model registered on that site to favourite, and Django's
``HttpRequest.is_ajax`` back. This app supplies all three -- ``adminx.py`` performs the
registration the host normally performs, ``middleware.py`` restores the method, and
``settings.py`` carries the three xadmin shims.

Ships in the sdist only, never in the wheel.
"""
