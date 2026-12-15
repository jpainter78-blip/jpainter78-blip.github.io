/* On-site forms: progressive reveal (like the old Paperform flow), client-side checks, honeypot timing. No dependencies.
   Without JavaScript the whole form is visible and still submits normally; the server validates again. */
(function () {
  var form = document.querySelector('.pf-form');
  if (!form) return;
  document.documentElement.classList.add('pf-js');
  var loaded = form.querySelector('input[name=loaded_at]');
  if (loaded) loaded.value = String(Date.now());
  var steps = [].slice.call(form.querySelectorAll('.pf-step'));
  var submitRow = form.querySelector('.pf-submit-row');
  var err = form.querySelector('.pf-error');

  function answered(step) {
    var t = step.getAttribute('data-type');
    if (t === 'checkbox' || t === 'radio') {
      var picked = step.querySelector('input[type=' + t + ']:checked');
      if (!picked) return false;
      if (picked.value === '__other__') { var o = step.querySelector('.pf-other-text'); return !!(o && o.value.trim()); }
      return true;
    }
    var el = step.querySelector('input,textarea');
    return !!(el && el.value.trim());
  }
  function refresh() {
    var i = 0;
    while (i < steps.length && answered(steps[i])) i++;
    var visible = Math.min(steps.length, i + 1);
    steps.forEach(function (s, idx) { s.classList.toggle('pf-pending', idx >= visible); });
    if (submitRow) submitRow.classList.toggle('pf-pending', visible < steps.length);
  }
  function focusNext(from) {
    var idx = steps.indexOf(from), nxt = steps[idx + 1];
    if (nxt && !nxt.classList.contains('pf-pending')) { var f = nxt.querySelector('input,textarea'); if (f) f.focus(); }
    else if (idx === steps.length - 1 && submitRow) { var b = submitRow.querySelector('button'); if (b) b.focus(); }
  }
  form.addEventListener('change', function (e) {
    refresh();
    var step = e.target.closest && e.target.closest('.pf-step');
    var t = step && step.getAttribute('data-type');
    if (step && (t === 'text' || t === 'email' || t === 'tel') && answered(step)) { /* leave focus alone on blur */ }
  });
  form.addEventListener('input', function (e) {
    if (e.target.classList && e.target.classList.contains('pf-other-text')) {
      var r = e.target.closest('.pf-other').querySelector('input[value=__other__]'); if (r && e.target.value) r.checked = true;
      refresh();
    }
  });
  form.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && e.target.tagName === 'INPUT' && e.target.type !== 'submit') {
      var step = e.target.closest('.pf-step');
      if (step && steps.indexOf(step) < steps.length - 1) { e.preventDefault(); refresh(); focusNext(step); }
    }
  });
  form.addEventListener('submit', function (e) {
    err.hidden = true; err.textContent = '';
    for (var i = 0; i < steps.length; i++) {
      var s = steps[i];
      if (s.getAttribute('data-required') === '1' && !answered(s)) {
        e.preventDefault();
        err.textContent = 'Please complete: ' + (s.querySelector('legend,label').textContent.replace('*', '').trim());
        err.hidden = false; s.classList.remove('pf-pending');
        var f = s.querySelector('input,textarea'); if (f) f.focus();
        return;
      }
    }
    var b = form.querySelector('.pf-submit'); if (b) { b.disabled = true; b.textContent = 'Submitting...'; }
  });
  refresh();
})();
