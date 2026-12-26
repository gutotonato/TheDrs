mergeInto(LibraryManager.library, {
  DrsMenuActive: function () { return document.getElementById('command') ? 1 : 0; },
  DrsMenuEvent: function (value) {
    var detail = UTF8ToString(value);
    if (detail === 'return') { window.location.assign('/'); return; }
    window.dispatchEvent(new CustomEvent('thedrs', {detail: detail}));
  }
});
