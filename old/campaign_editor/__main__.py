# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
import multiprocessing
import sys

from .devmode import take_arg

multiprocessing.freeze_support()              # a process the deep Check started does its piece and nothing else
take_arg(sys.argv)                  # --dev: the live-edit mode (devmode.py), the word taken out
if len(sys.argv) > 1:
    from .cli import main
    sys.exit(main())
else:
    from .gui import main
    main()
