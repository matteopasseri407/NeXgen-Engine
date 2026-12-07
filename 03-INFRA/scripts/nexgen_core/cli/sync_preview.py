"""Preview the hidden guard and pull modes without running either writer."""
from __future__ import annotations

import json

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def preview(args, plan, validate) -> int:
    """Use the sync plan for guard; describe pull's unchecked network step."""
    if args.mode == "pull":
        refused = validate(args)
        if refused is not None:
            return refused
        message = t("Would fetch and update the data repository; upstream state is not checked.")
        if args.json:
            machine_out.emit({"ok": True, "changed": False, "dry_run": True, "mode": "pull", "message": message})
        else:
            print(message)
        return 0
    if not args.json:
        return plan(args)
    code, out, err = machine_out.run_quietly(lambda: plan(args))
    try:
        result = json.loads(out)
    except ValueError:
        machine_out.emit(machine_out.failure(machine_out.first_line(err, out), t("Check the plan and retry.")))
        return code or 1
    result.update({"changed": False, "dry_run": True, "mode": args.mode})
    machine_out.emit(result)
    return code
