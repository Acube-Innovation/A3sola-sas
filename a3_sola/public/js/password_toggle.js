/* Show / hide toggle on every password field.
 *
 * Adds an eye button inside each <input type="password"> under `root`. The button switches
 * the field between hidden and shown text, says which in its label and aria-pressed, and
 * keeps the caret where it was. Safe to call again: a field is wired once.
 * Pages call it on load; a dialog that adds a password field calls
 * window.a3sPasswordToggle(dialogBody).
 */
(function () {
	"use strict";

	var EYE = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" ' +
		'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
		'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>' +
		'<path class="a3s-pw__slash" d="M3 3l18 18"/></svg>';

	function wire(input) {
		if (input.dataset.pwToggle) return;
		input.dataset.pwToggle = "1";
		var wrap = document.createElement("span");
		wrap.className = "a3s-pw";
		input.parentNode.insertBefore(wrap, input);
		wrap.appendChild(input);

		var btn = document.createElement("button");
		btn.type = "button";
		btn.className = "a3s-pw__toggle";
		btn.innerHTML = EYE;
		wrap.appendChild(btn);

		function set(shown) {
			input.type = shown ? "text" : "password";
			btn.setAttribute("aria-pressed", shown ? "true" : "false");
			btn.setAttribute("aria-label", shown ? "Hide password" : "Show password");
			btn.title = shown ? "Hide password" : "Show password";
			wrap.classList.toggle("is-shown", shown);
		}
		set(false);
		// Keep focus in the field, so typing carries on after a click on the eye.
		btn.addEventListener("mousedown", function (e) { e.preventDefault(); });
		btn.addEventListener("click", function () {
			var start = input.selectionStart, end = input.selectionEnd;
			set(input.type === "password");
			if (document.activeElement === input && start !== null) {
				try { input.setSelectionRange(start, end); } catch (err) { /* not a text field */ }
			}
		});
		// A submitted form never leaves a password on screen.
		if (input.form) input.form.addEventListener("submit", function () { set(false); });
	}

	function wireAll(root) {
		(root || document).querySelectorAll('input[type="password"]').forEach(wire);
	}

	window.a3sPasswordToggle = wireAll;
	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", function () { wireAll(document); });
	} else {
		wireAll(document);
	}
})();
