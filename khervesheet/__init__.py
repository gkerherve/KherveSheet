"""KherveSheet — Excel-inspired spreadsheet workbench.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

APP_NAME = "KherveSheet"
#: The name people see (window, Dock, Start menu, About). APP_NAME stays the
#: internal identity: settings, data folders, the MCP server id and the
#: release file names keep using it so existing installs carry on.
DISPLAY_NAME = "kSheet"

from ._version import get_version  # noqa: E402

__version__ = get_version()
