const paths = {
  mask:'M5 20 4 10 6 5 10 2h4l4 3 2 5-1 10-4 2H9z M4 10l7 2h2l7-2M6 11l1 4h3l2-2 2 2h3l1-4M10 21v-3m4 3v-3M9 6h6',
  edit:'M4 15 16 3l5 5-12 12-6 1zM13 6l5 5',
  play:'M6 3v18l15-9z',
  forward:'m3 4 7 8-7 8m10-16 7 8-7 8',
  hero:'M3 21v-3l6-3v-2L7 9V6l2-3h6l2 3v3l-2 4v2l6 3v3zM7 7h10M9 15l3 3 3-3',
  rifle:'M1 14 8 10l2-2 5-2 2 2-5 4-3 1-6 5zM16 7l6-4M9 13l1 5-2 1-2-4m6-3 4 4 2-2-4-4M8 7l5-3',
  medal:'M5 3h5l3 5m6-5h-5l-3 5M5 3l3 7m11-7-3 7M12 8l6 4v6l-6 4-6-4v-6zM9 15l3-2 3 2-3 2z',
  aim:'M12 2v5m0 10v5M2 12h5m10 0h5M12 4a8 8 0 1 0 .01 0M12 11v2',
  gear:'M10 2h4l1 3 3-1 3 4-2 2v4l2 2-3 4-3-1-1 3h-4l-1-3-3 1-3-4 2-2v-4L3 8l3-4 3 1zM12 9a3 3 0 1 0 .01 0',
  exit:'M11 3H4v18h7m-1-9h12l-5-5m5 5-5 5',
  team:'M2 20v-3l5-3V12a4 4 0 1 1 5 0v2l5 3v3zM16 5a4 4 0 0 1 1 7v2l5 3v3',
  lock:'M6 10h12v10H6zM8 10V7a4 4 0 1 1 8 0v3m-4 4v2',
  globe:'M12 2a10 10 0 1 1-.01 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
  signal:'M4 20v-3m5 3v-8m5 8V8m5 12V3',
  left:'m15 5-7 7 7 7',right:'m9 5 7 7-7 7',
  rotate:'M4 8q-5 5 3 7t14-2q3-4-4-6m-9 5-2 4 4 3M11 4h2v5h-2z',
  bell:'M4 18h16l-2-4V9a6 6 0 0 0-12 0v5zM10 21h4M12 2v1',
  screen:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  sound:'M3 9h4l6-5v16l-6-5H3zM16 8q4 4 0 8m3-11q6 7 0 14',
  mute:'M3 9h4l6-5v16l-6-5H3zm13-1 6 7m0-7-6 7',
  mail:'M3 5h18v14H3zM3 6l9 7 9-7'
};
export function icon(key) {
  return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[key]+'"/></svg>';
}
export function paintIcons() {
  document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
}
