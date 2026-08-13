# coding=utf-8
"""The registration the suite needs, discovered by xadmin's autodiscover.

``sites.register()`` is not called by the package on import -- the host project calls it
explicitly (``plus_base/publique/adminx/__init__.py:123``), so the suite does the same
thing in the same place. Without it there is no plugin on ``CommAdminView`` and none of
the four routes exist.

No model is registered here on purpose. xadmin's own ``auth`` plugin already registers
``User``, ``Group`` and ``Permission`` on the site, which is all the suite needs to
reverse ``xadmin:<app_label>_<model>_changelist`` and to have a model that
``has_admin_site_registry`` answers True for.
"""
import xplugin_favorite_menu.sites

xplugin_favorite_menu.sites.register()
