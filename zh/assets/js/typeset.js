/*!
 * Sumi "Copy with formatting". Turns the article into HTML with inline
 * styles, which survives a paste into editors that drop style sheets and
 * class names: WeChat Official Accounts, Zhihu, Feishu, Notion, Word, mail.
 * The copy always uses the light palette. sumi.js loads this file on demand.
 */
(function () {
  'use strict';

  var S = window.sumi || {};
  var doc = document;
  // Single quotes only: these go inside style="…" attributes.
  var SANS = "system-ui,-apple-system,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif";
  var MONO = "Menlo,Consolas,'Liberation Mono','Courier New',monospace";
  var P = {
    fg: '#1d1c1a', fg2: '#4a4741', fg3: '#6c6861', line: '#e6e4df', line2: '#d4d1ca',
    link: '#2b5d8e', inline: '#f0eeea', mark: '#f8edca', bg: '#ffffff'
  };
  var KIND = { note: '#2f6aa3', tip: '#2a7047', important: '#7445a6', warning: '#97600b', caution: '#ad3327', quote: '#75716a' };
  var ADMON = {
    tip: 'tip', hint: 'tip', success: 'tip', check: 'tip', done: 'tip',
    important: 'important', question: 'important', help: 'important', faq: 'important', example: 'important',
    abstract: 'important', summary: 'important', tldr: 'important',
    warning: 'warning', attention: 'warning',
    caution: 'caution', danger: 'caution', error: 'caution', failure: 'caution', fail: 'caution', missing: 'caution', bug: 'caution',
    quote: 'quote', cite: 'quote', note: 'note', info: 'note', todo: 'note'
  };

  // Pygments token classes and their light colours (the same as sumi.css).
  var TOK = {};
  function tok(classes, style) { classes.split(' ').forEach(function (c) { TOK[c] = style; }); }
  tok('c ch cm c1 cs cpf', 'color:#6f6b63;font-style:italic;');
  tok('cp k kd kn kp kr ow nt', 'color:#b23a26;');
  tok('kc nb bp', 'color:#1d6b66;');
  tok('kt nc nn ne', 'color:#7a3b74;');
  tok('s sa sb sc dl s1 s2 sh sx ss', 'color:#4b7224;');
  tok('sd gp', 'color:#6f6b63;');
  tok('se si sr nd ni nl na', 'color:#985f0c;');
  tok('m mb mf mh mi mo il no', 'color:#985f0c;');
  tok('nf fm', 'color:#2b5d8e;');
  tok('nv vc vg vi vm', 'color:#9a3c5c;');
  tok('o', 'color:#5b574f;');
  tok('p go', 'color:#4a4741;');
  tok('gd', 'color:#ad3327;background:#f9e7e5;');
  tok('gi', 'color:#2a7047;background:#e6f2ea;');
  tok('gh gu', 'color:#2b5d8e;font-weight:600;');
  tok('ge', 'font-style:italic;');
  tok('gs', 'font-weight:700;');

  var SKIP = [
    '.headerlink', '.footnote-backref', '.sumi-copy', '.sumi-code-lang', '.sumi-code-title', '.sumi-table-tools',
    '.sumi-diagram-tools', '.sumi-tablist', '.sumi-tab-label', '.sumi-untranslated', '.sumi-chart-option',
    '.sumi-chart-source', '.sumi-markmap-data', '.sumi-when-dark', '.sumi-feedback', '.linenos', '.linenodiv',
    'script', 'style', 'template', 'noscript', 'button', 'svg.sumi-icon', '[aria-hidden="true"]',
    'img[src$="#only-dark"]'
  ].join(',');

  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; });
  }
  function abs(u) { try { return new URL(u, location.href).href; } catch (e) { return u; } }
  function hex(c) { return [1, 3, 5].map(function (i) { return parseInt(c.slice(i, i + 2), 16); }); }
  // `p` of colour `a` over colour `b`, like color-mix() in sumi.css.
  function mix(a, b, p) {
    var x = hex(a), y = hex(b);
    return '#' + x.map(function (v, i) { return ('0' + Math.round(v * p + y[i] * (1 - p)).toString(16)).slice(-2); }).join('');
  }
  function has(el, cls) { return el.classList && el.classList.contains(cls); }
  function hidden(el) {
    if (has(el, 'sumi-tab') || el.closest('details')) return false;
    var cs = getComputedStyle(el);
    return cs.display === 'none' || cs.visibility === 'hidden';
  }
  function kindOf(el) {
    var m = /sumi-callout--(\w+)/.exec(el.className);
    if (m) return m[1];
    for (var i = 0; i < el.classList.length; i++) if (ADMON[el.classList[i]]) return ADMON[el.classList[i]];
    return null;
  }

  var STYLE = {
    h1: 'margin:1.6em 0 .7em;font-size:24px;line-height:1.3;font-weight:700;color:' + P.fg + ';',
    h2: 'margin:2em 0 .75em;font-size:21px;line-height:1.35;font-weight:700;color:' + P.fg + ';',
    h3: 'margin:1.7em 0 .6em;font-size:18px;line-height:1.4;font-weight:650;color:' + P.fg + ';',
    h4: 'margin:1.5em 0 .5em;font-size:16px;line-height:1.5;font-weight:650;color:' + P.fg + ';',
    h5: 'margin:1.4em 0 .5em;font-size:15px;line-height:1.5;font-weight:650;color:' + P.fg2 + ';',
    h6: 'margin:1.4em 0 .5em;font-size:14px;line-height:1.5;font-weight:650;color:' + P.fg2 + ';',
    p: 'margin:0 0 1em;',
    li: 'margin:.3em 0;',
    ul: 'margin:0 0 1em;padding-left:1.5em;list-style-type:disc;',
    ol: 'margin:0 0 1em;padding-left:1.6em;list-style-type:decimal;',
    blockquote: 'margin:0 0 1em;padding:.1em 0 .1em 1em;border-left:3px solid ' + P.line2 + ';color:' + P.fg2 + ';',
    hr: 'margin:2em 0;border:0;border-top:1px solid ' + P.line + ';height:0;',
    a: 'color:' + P.link + ';text-decoration:underline;text-decoration-color:' + mix(P.link, P.bg, 0.4) + ';text-underline-offset:3px;',
    code: 'padding:.12em .36em;border-radius:4px;background:' + P.inline + ';color:' + P.fg + ';font-family:' + MONO + ';font-size:.88em;word-break:break-word;',
    kbd: 'display:inline-block;padding:0 .4em;border:1px solid ' + P.line2 + ';border-bottom-width:2px;border-radius:4px;background:' + P.bg + ';color:' + P.fg + ';font-family:' + MONO + ';font-size:.82em;line-height:1.5;',
    mark: 'padding:0 .15em;border-radius:3px;background:' + P.mark + ';color:inherit;',
    chip: 'display:inline-block;padding:0 .45em;border:1px solid ' + P.line2 + ';border-radius:4px;color:' + P.fg2 + ';font-size:12px;line-height:1.6;vertical-align:.08em;',
    caption: 'margin:.6em 0 0;color:' + P.fg3 + ';font-size:13px;line-height:1.6;text-align:center;',
    img: 'display:block;max-width:100%;height:auto;margin:0 auto;border-radius:6px;',
    th: 'padding:8px 12px;border:1px solid ' + P.line + ';border-bottom-color:' + P.line2 + ';color:' + P.fg + ';font-weight:600;text-align:left;vertical-align:bottom;',
    td: 'padding:8px 12px;border:1px solid ' + P.line + ';vertical-align:top;'
  };
  var INLINE = {
    strong: 'font-weight:700;color:' + P.fg + ';', b: 'font-weight:700;', em: 'font-style:italic;', i: 'font-style:italic;',
    del: 'text-decoration:line-through;color:' + P.fg3 + ';', s: 'text-decoration:line-through;color:' + P.fg3 + ';',
    ins: 'text-decoration:underline;', u: 'text-decoration:underline;', small: 'font-size:.85em;',
    sub: '', sup: '', q: '', cite: 'font-style:italic;', abbr: '', dfn: 'font-style:italic;', time: '', var: 'font-style:italic;'
  };

  function Typeset() {
    this.jobs = [];
  }

  // An inline-styled copy of `el`'s children.
  Typeset.prototype.kids = function (el, ctx) {
    var out = '';
    for (var n = el.firstChild; n; n = n.nextSibling) out += this.node(n, ctx);
    return out;
  };

  Typeset.prototype.node = function (n, ctx) {
    if (n.nodeType === 3) return esc(n.nodeValue);
    if (n.nodeType !== 1) return '';
    var el = n, tag = el.tagName.toLowerCase();
    if (el.matches(SKIP) || hidden(el)) return '';
    var self = this;

    // Sumi components first.
    if (has(el, 'sumi-code') || has(el, 'highlight') || has(el, 'codehilite')) return this.code(el);
    if (has(el, 'sumi-callout') || has(el, 'admonition')) return this.callout(el, ctx);
    if (has(el, 'sumi-tabs')) {
      return el.querySelectorAll(':scope > .sumi-tab').length ? Array.prototype.map.call(el.querySelectorAll(':scope > .sumi-tab'), function (tb) {
        return '<p style="margin:1.2em 0 .5em;font-size:14px;font-weight:650;color:' + P.fg2 + ';">' + esc(tb.dataset.label || '') + '</p>' + self.kids(tb, ctx);
      }).join('') : this.kids(el, ctx);
    }
    if (has(el, 'sumi-filetree')) return this.filetree(el);
    if (has(el, 'sumi-fields')) return this.fields(el, ctx);
    if (has(el, 'sumi-math')) return this.math(el);
    if (has(el, 'sumi-markmap')) {
      // A mind map reads well as the outline it was written as.
      var outline = el.querySelector('.sumi-markmap-outline');
      return outline ? '<section style="margin:0 0 1em;">' + this.kids(outline, ctx) + '</section>' : '';
    }
    if (has(el, 'sumi-diagram') || has(el, 'sumi-chart')) return this.picture(el);
    if (tag === 'ul' && has(el, 'sumi-cards')) return this.cards(el, ctx);
    if (tag === 'ul' && has(el, 'sumi-gallery')) return this.gallery(el);
    if (has(el, 'sumi-chip') || has(el, 'badge') || has(el, 'sumi-update-tag')) {
      return '<span style="' + STYLE.chip + '">' + esc(el.textContent.trim()) + '</span>';
    }

    if (/^h[1-6]$/.test(tag)) return '<' + tag + ' style="' + STYLE[tag] + '">' + this.kids(el, ctx) + '</' + tag + '>';
    switch (tag) {
      case 'p':
        if (!el.textContent.trim() && !el.querySelector('img')) return '';
        return '<p style="' + (ctx.li ? 'margin:.4em 0;' : STYLE.p) + (ctx.lead ? 'font-weight:650;color:' + P.fg + ';' : '') + '">' + this.kids(el, {}) + '</p>';
      case 'ul': case 'ol': {
        var steps = has(el, 'sumi-steps');
        var start = el.getAttribute('start');
        var items = Array.prototype.map.call(el.children, function (li) {
          if (li.tagName !== 'LI') return '';
          var first = steps && li.firstElementChild && li.firstElementChild.tagName === 'P' ? li.firstElementChild : null;
          var body = '';
          for (var c = li.firstChild; c; c = c.nextSibling) body += self.node(c, { li: true, lead: c === first });
          return '<li style="' + STYLE.li + '">' + body + '</li>';
        }).join('');
        var style = STYLE[tag] + (el.closest('li') ? 'margin:.3em 0;' : '');
        if (el.querySelector(':scope > li > input[type="checkbox"], :scope > li.task-list-item')) style += 'list-style-type:none;padding-left:.4em;';
        return '<' + tag + (start ? ' start="' + esc(start) + '"' : '') + ' style="' + style + '">' + items + '</' + tag + '>';
      }
      case 'li': return '<li style="' + STYLE.li + '">' + this.kids(el, { li: true }) + '</li>';
      case 'input':
        return el.type === 'checkbox' ? (el.checked ? '☑' : '☐') + ' ' : '';
      case 'blockquote': return '<blockquote style="' + STYLE.blockquote + '">' + this.kids(el, ctx) + '</blockquote>';
      case 'hr': return '<hr style="' + STYLE.hr + '">';
      case 'br': return '<br>';
      case 'a': {
        var href = el.getAttribute('href');
        if (!href) return this.kids(el, ctx);
        return '<a href="' + esc(abs(href)) + '" style="' + STYLE.a + '">' + this.kids(el, ctx) + '</a>';
      }
      case 'code': return '<code style="' + STYLE.code + (el.closest('a') ? 'color:inherit;' : '') + '">' + esc(el.textContent) + '</code>';
      case 'kbd': return '<kbd style="' + STYLE.kbd + '">' + esc(el.textContent) + '</kbd>';
      case 'mark': return '<mark style="' + STYLE.mark + '">' + this.kids(el, ctx) + '</mark>';
      case 'img': return this.img(el, !this.alone(el));
      case 'figure': {
        var cap = el.querySelector(':scope > figcaption');
        var inner = '';
        for (var f = el.firstChild; f; f = f.nextSibling) if (f !== cap) inner += this.node(f, ctx);
        return '<section style="margin:1.4em 0;text-align:center;">' + inner + (cap ? '<p style="' + STYLE.caption + '">' + this.kids(cap, {}) + '</p>' : '') + '</section>';
      }
      case 'table': return this.table(el);
      case 'dl': {
        var tl = has(el, 'sumi-timeline');
        return '<section style="margin:0 0 1em;">' + Array.prototype.map.call(el.children, function (d) {
          if (d.tagName === 'DT') {
            return '<p style="margin:1em 0 .25em;font-weight:650;color:' + (tl ? P.fg2 : P.fg) + ';' + (tl ? 'font-size:14px;' : '') + '">' + self.kids(d, {}) + '</p>';
          }
          if (d.tagName === 'DD') {
            return '<section style="margin:0 0 .8em;padding-left:' + (tl ? '14px;border-left:2px solid ' + P.line2 : '1.5em') + ';">' + self.kids(d, {}) + '</section>';
          }
          return '';
        }).join('') + '</section>';
      }
      case 'details': return this.callout(el, ctx);
      case 'summary': return '';
      case 'video': case 'audio': case 'iframe': case 'object': case 'embed': {
        var src = el.currentSrc || el.src || el.getAttribute('data') || (el.querySelector('source') || {}).src;
        return src ? '<p style="' + STYLE.p + '"><a href="' + esc(abs(src)) + '" style="' + STYLE.a + '">' + esc(el.title || abs(src)) + '</a></p>' : '';
      }
      case 'svg': return this.picture(el);
      case 'canvas': case 'form': case 'select': case 'textarea': case 'dialog': return '';
      case 'pre': return this.code(el);
    }
    if (INLINE.hasOwnProperty(tag)) {
      return '<' + tag + (INLINE[tag] ? ' style="' + INLINE[tag] + '"' : '') + '>' + this.kids(el, ctx) + '</' + tag + '>';
    }
    // div, section, span and anything else: keep what is inside.
    return this.kids(el, ctx);
  };

  // An image with nothing but whitespace around it in its block.
  Typeset.prototype.alone = function (img) {
    var p = img.parentElement;
    while (p && p.tagName === 'A') p = p.parentElement;
    if (!p || p.tagName === 'FIGURE' || p.tagName === 'LI') return true;
    return (p.textContent || '').trim() === '' && p.querySelectorAll('img').length === 1;
  };

  Typeset.prototype.img = function (img, inline) {
    var src = img.currentSrc || img.src;
    if (!src) return '';
    var w = img.naturalWidth && img.width ? ' width="' + Math.round(Math.min(img.width, img.naturalWidth)) + '"' : '';
    var style = inline ? 'display:inline-block;max-width:100%;height:auto;vertical-align:middle;' : STYLE.img;
    return '<img src="' + esc(abs(src.replace(/#only-light$/, ''))) + '" alt="' + esc(img.alt || '') + '"' + w + ' style="' + style + '">';
  };

  Typeset.prototype.box = function (color, title, body) {
    return '<section style="margin:0 0 1.2em;padding:12px 16px;border:1px solid ' + mix(color, P.line, 0.22) +
      ';border-left:3px solid ' + color + ';border-radius:6px;background:' + mix(color, P.bg, 0.05) + ';font-size:15px;line-height:1.7;">' +
      (title ? '<p style="margin:0 0 .3em;color:' + color + ';font-weight:650;font-size:14.5px;">' + title + '</p>' : '') +
      body.replace(/(margin:0 0 1(\.\d+)?em;)(?![\s\S]*margin:0 0 1(\.\d+)?em;)/, 'margin:0;') + '</section>';
  };

  Typeset.prototype.callout = function (el, ctx) {
    var kind = kindOf(el);
    var color = KIND[kind] || (el.tagName === 'DETAILS' ? P.fg2 : KIND.note);
    var titleEl = el.querySelector(':scope > .sumi-callout-title, :scope > .admonition-title, :scope > summary');
    var title = titleEl ? this.kids(titleEl, {}).trim() : '';
    var body = '';
    for (var n = el.firstChild; n; n = n.nextSibling) if (n !== titleEl) body += this.node(n, ctx);
    return this.box(color, title, body);
  };

  // A Pygments block: spaces become &nbsp; and newlines <br>, so editors
  // that rewrap or collapse whitespace keep the layout.
  Typeset.prototype.code = function (el) {
    var title = el.dataset && el.dataset.title || (el.querySelector('.sumi-code-title') || {}).textContent || '';
    var pre = el.tagName === 'PRE' ? el : el.querySelector('td.code pre') || el.querySelector('pre');
    if (!pre) return '';
    var html = '';
    var walk = function (node) {
      for (var n = node.firstChild; n; n = n.nextSibling) {
        if (n.nodeType === 3) {
          html += esc(n.nodeValue).replace(/\t/g, '    ').replace(/ /g, '&nbsp;').replace(/\r?\n/g, '<br>');
        } else if (n.nodeType === 1) {
          if (n.matches('.linenos, .sumi-copy, .sumi-code-lang, button')) continue;
          var style = '';
          for (var i = 0; i < n.classList.length; i++) if (TOK[n.classList[i]]) style += TOK[n.classList[i]];
          if (has(n, 'hll')) style += 'background:' + P.mark + ';';
          if (style) html += '<span style="' + style + '">';
          walk(n);
          if (style) html += '</span>';
        }
      }
    };
    walk(pre.querySelector('code') || pre);
    html = html.replace(/(<br>)+((<\/span>)*)$/, '$2');
    return '<section style="margin:0 0 1.2em;border:1px solid ' + P.line + ';border-radius:8px;background:' + P.bg + ';overflow:hidden;">' +
      (title.trim() ? '<section style="padding:6px 14px;border-bottom:1px solid ' + P.line + ';color:' + P.fg3 + ';font-family:' + MONO + ';font-size:12px;line-height:1.6;">' + esc(title.trim()) + '</section>' : '') +
      '<pre style="margin:0;padding:0;border:0;background:' + P.bg + ';"><code style="display:block;padding:12px 16px;overflow-x:auto;white-space:nowrap;background:' + P.bg +
      ';color:' + P.fg + ';font-family:' + MONO + ';font-size:13px;line-height:1.7;">' + html + '</code></pre></section>';
  };

  Typeset.prototype.table = function (table) {
    var self = this;
    var cap = table.querySelector(':scope > caption');
    var rows = Array.prototype.map.call(table.rows, function (tr) {
      return '<tr>' + Array.prototype.map.call(tr.cells, function (c) {
        var tag = c.tagName.toLowerCase();
        var align = c.style.textAlign || c.getAttribute('align');
        var span = (c.colSpan > 1 ? ' colspan="' + c.colSpan + '"' : '') + (c.rowSpan > 1 ? ' rowspan="' + c.rowSpan + '"' : '');
        return '<' + tag + span + ' style="' + STYLE[tag] + (align ? 'text-align:' + align + ';' : '') + '">' + self.kids(c, {}) + '</' + tag + '>';
      }).join('') + '</tr>';
    }).join('');
    return '<section style="margin:0 0 1.2em;overflow-x:auto;">' +
      '<table style="width:100%;border-collapse:collapse;font-size:14px;line-height:1.6;color:' + P.fg + ';"><tbody>' + rows + '</tbody></table>' +
      (cap ? '<p style="' + STYLE.caption + '">' + this.kids(cap, {}) + '</p>' : '') + '</section>';
  };

  // A file tree goes back to box-drawing lines in a code block.
  Typeset.prototype.filetree = function (el) {
    var lines = [];
    var walk = function (ul, prefix) {
      var items = Array.prototype.filter.call(ul.children, function (li) { return li.tagName === 'LI'; });
      items.forEach(function (li, i) {
        var last = i === items.length - 1;
        var name = li.querySelector('.sumi-ft-name');
        var note = li.querySelector('.sumi-ft-row .sumi-ft-note');
        var row = name && name.closest('li') === li ? name.textContent : '';
        var top = !prefix && ul.parentElement === el;
        lines.push([(top ? '' : prefix + (last ? '└── ' : '├── ')) + row, note && note.closest('li') === li ? note.textContent : '']);
        var sub = li.querySelector(':scope > details > ul, :scope > ul');
        if (sub) walk(sub, top ? ' ' : prefix + (last ? '    ' : '│   '));
      });
    };
    var ul = el.querySelector(':scope > ul');
    if (!ul) return '';
    walk(ul, '');
    var width = Math.max.apply(null, lines.map(function (l) { return l[0].length; }));
    var pre = doc.createElement('pre');
    pre.textContent = lines.map(function (l) {
      return l[1] ? l[0] + new Array(width - l[0].length + 3).join(' ') + '# ' + l[1] : l[0];
    }).join('\n').replace(/^ /gm, '');
    return this.code(pre);
  };

  Typeset.prototype.fields = function (el, ctx) {
    var self = this;
    return '<section style="margin:0 0 1.2em;border-top:1px solid ' + P.line + ';">' + Array.prototype.map.call(el.querySelectorAll('.sumi-field'), function (f) {
      var name = f.querySelector('.sumi-field-name');
      var chips = Array.prototype.map.call(f.querySelectorAll('.sumi-field-head .sumi-chip'), function (c) {
        return '<span style="' + STYLE.chip + '">' + esc(c.textContent.trim()) + '</span>';
      }).join(' ');
      var body = f.querySelector('.sumi-field-body');
      return '<section style="padding:.8em 0;border-bottom:1px solid ' + P.line + ';">' +
        '<p style="margin:0 0 .35em;">' + (name ? self.kids(name, {}).replace(/font-size:\.88em;/, 'font-size:.92em;font-weight:600;') : '') + ' ' + chips + '</p>' +
        (body ? self.kids(body, ctx).replace(/<div>/g, '').replace(/<\/div>/g, '') : '') + '</section>';
    }).join('') + '</section>';
  };

  Typeset.prototype.cards = function (ul) {
    var self = this;
    return '<ul style="' + STYLE.ul + '">' + Array.prototype.map.call(ul.children, function (li) {
      var lead = li.querySelector(':scope > a, :scope > strong, :scope > p > a');
      var rest = '';
      for (var n = li.firstChild; n; n = n.nextSibling) if (n !== lead && !(lead && n.contains && n.contains(lead))) rest += self.node(n, { li: true });
      return '<li style="' + STYLE.li + '">' + (lead ? '<strong style="' + INLINE.strong + '">' + self.node(lead, {}) + '</strong>' : '') +
        (rest.trim() ? (lead ? '<br>' : '') + '<span style="color:' + P.fg2 + ';">' + rest.trim() + '</span>' : '') + '</li>';
    }).join('') + '</ul>';
  };

  Typeset.prototype.gallery = function (ul) {
    var self = this;
    return Array.prototype.map.call(ul.children, function (li) {
      var img = li.querySelector('img');
      var cap = li.textContent.trim();
      return '<section style="margin:1.2em 0;text-align:center;">' + (img ? self.img(img, false) : '') +
        (cap ? '<p style="' + STYLE.caption + '">' + esc(cap) + '</p>' : '') + '</section>';
    }).join('');
  };

  Typeset.prototype.math = function (el) {
    var tex = el.querySelector('annotation[encoding="application/x-tex"]');
    var src = (tex ? tex.textContent : el.dataset.source || el.textContent).trim();
    if (has(el, 'math-display')) {
      var pre = doc.createElement('pre');
      pre.textContent = src;
      return this.code(pre);
    }
    return '<code style="' + STYLE.code + '">' + esc(src) + '</code>';
  };

  /* ── Diagrams and charts become pictures ─────────────────────────────── */
  // Redrawn in the light palette, then rasterised: editors keep an <img>,
  // but drop the <style> element an SVG diagram depends on.
  Typeset.prototype.picture = function (el) {
    var fig = el.closest('figure') || el;
    var cap = fig.querySelector(':scope > figcaption');
    var token = '\u0000' + this.jobs.length + '\u0000';
    var job;
    var mermaidEl = fig.querySelector('pre.mermaid, .mermaid');
    if (mermaidEl && S.lib && S.lib.mermaid) {
      job = drawMermaid(mermaidEl.dataset.source || mermaidEl.textContent);
    } else if (has(fig, 'sumi-chart') && S.lib && S.lib.echarts) {
      job = drawChart(fig);
    } else {
      var svg = el.tagName.toLowerCase() === 'svg' ? el : fig.querySelector('svg:not(.sumi-icon)');
      job = svg ? snapshot(svg) : Promise.reject();
    }
    this.jobs.push(job.then(function (r) {
      return '<section style="margin:1.4em 0;text-align:center;"><img src="' + r.src + '" width="' + Math.round(r.w) + '" alt="' +
        esc(cap ? cap.textContent.trim() : '') + '" style="' + STYLE.img + '">' + (cap ? '<p style="' + STYLE.caption + '">' + esc(cap.textContent.trim()) + '</p>' : '') + '</section>';
    }, function () { return ''; }));
    return token;
  };

  // The light accent a site set with `theme.accent`, if any.
  function lightAccent() {
    var m = null;
    Array.prototype.some.call(doc.querySelectorAll('style'), function (st) {
      m = /:root\{--sumi-accent:([^;}]+)/.exec(st.textContent);
      return m;
    });
    return m ? m[1].trim() : null;
  }
  function rasterise(svgText, w, h) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () {
        var k = 2;
        var c = doc.createElement('canvas');
        c.width = Math.ceil(w * k); c.height = Math.ceil(h * k);
        var g = c.getContext('2d');
        g.fillStyle = P.bg; g.fillRect(0, 0, c.width, c.height);
        g.drawImage(img, 0, 0, c.width, c.height);
        try { resolve({ src: c.toDataURL('image/png'), w: w, h: h }); } catch (e) { reject(e); }
      };
      img.onerror = reject;
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svgText);
    });
  }
  function sized(svgText) {
    var svg = new DOMParser().parseFromString(svgText, 'image/svg+xml').documentElement;
    var vb = (svg.getAttribute('viewBox') || '').split(/[\s,]+/).map(Number);
    var w = vb[2] || parseFloat(svg.getAttribute('width')) || 600;
    var h = vb[3] || parseFloat(svg.getAttribute('height')) || 400;
    var scale = Math.min(1, 680 / w);
    w *= scale; h *= scale;
    svg.setAttribute('width', w); svg.setAttribute('height', h);
    svg.removeAttribute('style');
    if (!svg.getAttribute('xmlns')) svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    return { text: new XMLSerializer().serializeToString(svg), w: w, h: h };
  }
  function snapshot(svg) {
    var copy = svg.cloneNode(true);
    var box = svg.getBoundingClientRect();
    if (!copy.getAttribute('viewBox') && box.width) copy.setAttribute('viewBox', '0 0 ' + box.width + ' ' + box.height);
    var s = sized(new XMLSerializer().serializeToString(copy));
    return rasterise(s.text, s.w, s.h);
  }
  var drawn = 0;
  function drawMermaid(source) {
    return S.lib.mermaid(function (mermaid) {
      mermaid.initialize({
        startOnLoad: false, securityLevel: 'strict', theme: 'base', htmlLabels: false, fontFamily: SANS,
        flowchart: { htmlLabels: false },
        themeVariables: {
          darkMode: false, fontSize: '14px', fontFamily: SANS, background: P.bg, primaryColor: '#f1efea', primaryBorderColor: P.line2,
          primaryTextColor: P.fg, lineColor: P.fg3, secondaryColor: '#eae8e2', tertiaryColor: P.bg,
          noteBkgColor: '#fbf3dc', noteTextColor: P.fg
        }
      });
      return mermaid.render('sumi-typeset-' + (drawn++), source);
    }).then(function (r) {
      var s = sized(r.svg);
      return rasterise(s.text, s.w, s.h);
    });
  }
  function drawChart(fig) {
    return S.lib.echarts().then(function (echarts) {
      var box = fig.querySelector('.sumi-chart-canvas');
      var option = JSON.parse(fig.querySelector('.sumi-chart-option').textContent);
      var w = Math.min(box && box.clientWidth || 680, 680);
      var h = box && parseInt(box.style.height, 10) || 360;
      var host = doc.createElement('div');
      host.style.cssText = 'position:fixed;left:-10000px;top:0;width:' + w + 'px;height:' + h + 'px;';
      doc.body.appendChild(host);
      var palette = ['#2f5d93', '#9a6512', '#4b6b2f', '#7a3b74', '#1f6f6a', '#c4432b', '#75716a'];
      var accent = lightAccent();
      if (accent) palette = [accent].concat(palette.filter(function (c) { return c !== accent.toLowerCase(); }));
      var chart = echarts.init(host, null, { renderer: 'canvas', width: w, height: h });
      try {
        chart.setOption(Object.assign({ color: palette, backgroundColor: P.bg, animation: false, textStyle: { fontFamily: SANS } }, option));
        return { src: chart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: P.bg }), w: w, h: h };
      } finally {
        chart.dispose();
        host.remove();
      }
    });
  }

  /* ── Entry point ─────────────────────────────────────────────────────── */
  // Resolves to {html, text} for the article `el`. The page title is left
  // out: editors keep the title in a field of its own.
  window.sumiTypeset = function (el) {
    var ts = new Typeset();
    var body = '';
    var first = el.querySelector(':scope > h1');
    for (var n = el.firstChild; n; n = n.nextSibling) if (n !== first) body += ts.node(n, {});
    return Promise.all(ts.jobs).then(function (parts) {
      body = body.replace(/\u0000(\d+)\u0000/g, function (m, i) { return parts[+i]; });
      var html = '<section style="font-family:' + SANS + ';font-size:16px;line-height:1.75;color:' + P.fg + ';word-break:break-word;overflow-wrap:break-word;">' + body + '</section>';
      // The plain-text flavour: the same content, as the browser would copy it.
      var probe = doc.createElement('div');
      probe.style.cssText = 'position:fixed;left:-10000px;top:0;width:680px;white-space:normal;';
      probe.innerHTML = html;
      doc.body.appendChild(probe);
      var text = probe.innerText.replace(/\u00a0/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
      probe.remove();
      return { html: '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>' + html + '</body></html>', text: text };
    });
  };
})();
