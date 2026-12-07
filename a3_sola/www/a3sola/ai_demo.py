# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The AI-assisted demo: six questions, then a walkthrough narrated for the visitor's business.

Everything runs in the browser (public/js/ai_demo.js). Nothing is sent to the server until the
visitor chooses "Talk to us", which carries their answers into the demo request form.
"""

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.page_meta_title = "AI-assisted demo · a3 sola"
	context.page_meta_description = (
		"Answer six quick questions and see a3 sola set up for your solar business: leads, "
		"proposals, PM Surya Ghar subsidy, projects, stock and accounts."
	)
	return context
