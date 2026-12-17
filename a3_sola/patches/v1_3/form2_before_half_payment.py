# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Form 2 and its fee no longer wait for half the project value: Form 1 lapses thirty days
after its fee, and a bank loan paid late let it. Form 2 now follows the Form 1 fee, and its
fee follows Form 2 (seed_stages.NEXT_AFTER_FORM1).

- Template rows that still start them at 50% payment start them after those tasks instead.
- A job whose Form 1 fee is paid but whose Form 2 still waits for the half starts Form 2 now,
  and its fee too where Form 2 is already done."""

import frappe

from a3_sola.api import stages, tasks
from a3_sola.setup.install import install_custom_fields
from a3_sola.setup.seed_stages import NEXT_AFTER_FORM1


def execute():
	# Starting a task reads custom fields (Company.a3s_dealer_settings) that after_migrate adds only after patches.
	install_custom_fields()
	for code, (before,) in NEXT_AFTER_FORM1.items():
		frappe.db.sql(
			"""update `tabInstallation Stage Template Detail`
			set start_trigger=%s, start_after_task=%s
			where stage_code=%s and start_trigger=%s""",
			(stages.AFTER_TASK, before, code, stages.HALF_PAYMENT),
		)
	frappe.clear_cache(doctype="Installation Stage Template")

	waiting = frappe.get_all(
		"Installation Stage Log",
		filters={"parenttype": "Solar Installation", "stage_code": ("in", list(NEXT_AFTER_FORM1)), "status": "Pending"},
		pluck="parent",
		distinct=True,
	)
	for name in waiting:
		# The Form 1 fee first, then Form 2: each starts what follows it once it is done.
		for before in ("F1PAY", "FRM2"):
			inst = frappe.get_doc("Solar Installation", name)
			row = next((r for r in inst.stages if r.stage_code == before), None)
			if row is not None and row.status in stages.DONE:
				tasks._start_next(inst, before)
