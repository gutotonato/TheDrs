mergeInto(LibraryManager.library, {
  DrsKeys: function(i){ return window.drsControl.keys(i); },
  DrsLook: function(i,h,w,a,b){ return window.drsControl.look(i,h,w,a,b); },
  DrsHud: function(h,w,a,m,s,v){ window.drsControl.hud(h,w,a,m,s,v); },
  DrsMenuActive: function () { return document.getElementById('command') ? 1 : 0; },
  DrsMenuEvent: function (value) {
    var detail = UTF8ToString(value);
    if (detail === 'return') { window.location.assign('/'); return; }
    window.dispatchEvent(new CustomEvent('thedrs', {detail: detail}));
  }
});
