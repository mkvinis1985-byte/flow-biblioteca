/* Painel da flow-biblioteca — JS puro, sem build.
   Lê catalogo.json (direto do ramo main) e docs/derivados.json (cor e data, gerados pelo workflow). */
(function () {
  'use strict';

  // ---- ajustes ----
  var META = { clipes: 150, dias: 30, inicio: null }; // inicio: 'AAAA-MM-DD'; null = data do primeiro clipe
  var ULTIMOS = 3;                                     // "usado há pouco" = últimos 3 episódios de cada canal
  var REPO_PADRAO = 'mkvinis1985-byte/flow-biblioteca';

  var REPO = (function () {
    var m = location.hostname.match(/^([^.]+)\.github\.io$/);
    var seg = location.pathname.split('/').filter(Boolean)[0];
    return m && seg ? m[1] + '/' + seg : REPO_PADRAO;
  })();
  var LOCAL = !/\.github\.io$/.test(location.hostname);

  var $ = function (id) { return document.getElementById(id); };
  var itens = [], ultimos = {}, hoje = new Date();

  function h(tag, attrs) {
    var el = document.createElement(tag), i, k, c;
    for (k in (attrs || {})) {
      if (attrs[k] == null || attrs[k] === false) continue;
      if (k === 'text') el.textContent = attrs[k];
      else if (k.slice(0, 2) === 'on') el.addEventListener(k.slice(2), attrs[k]);
      else el.setAttribute(k, attrs[k] === true ? '' : attrs[k]);
    }
    for (i = 2; i < arguments.length; i++) {
      c = arguments[i];
      if (c == null || c === false) continue;
      el.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    }
    return el;
  }

  function norm(s) {
    return String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  // ---- leitura do formato atual (só interpreta, não muda nada) ----
  var RE_USO = /^\s*([A-Za-z]{2,5})[\s\-_]+([A-Za-z]{0,4}\d+)\b[\s\-_:]*([\s\S]*)$/;

  function usoParse(txt) {
    var m = RE_USO.exec(String(txt));
    if (!m) return { bruto: String(txt), canal: '?', ep: '', num: 0, short: false, sid: '', abertura: false, chave: '' };
    var resto = m[3], ms = /^(?:shorts?\b[\s\-_]*)?(S\d+)\b/i.exec(resto);
    var short = /\bshorts?\b/i.test(resto) || /^S\d+\b/i.test(resto);
    var u = {
      bruto: String(txt), canal: m[1].toUpperCase(), ep: m[2].toUpperCase(),
      num: parseInt(m[2].replace(/\D/g, ''), 10), short: short,
      sid: short && ms ? ms[1].toUpperCase() : '', abertura: norm(resto).indexOf('abertura') >= 0
    };
    u.chave = u.canal + ' ' + u.ep;
    return u;
  }

  function canalCod(c) { return String(c || '').split('(')[0].trim() || '?'; }

  function modelo(g) {
    var s = String(g || ''), m;
    if ((m = /Veo\s*[\d.]+(\s*Lite)?/i.exec(s))) return m[0];
    if ((m = /Omni(\s*[\d.]+)?\s*Flash/i.exec(s))) return m[0];
    if (/Nano Banana/i.test(s)) return 'Nano Banana';
    s = s.replace(/^Google Flow\s*[·(\-]?\s*/i, '').replace(/\)\s*$/, '').trim();
    return s || 'Flow (sem modelo)';
  }

  function rotulo(r) {
    var s = String(r || '').trim();
    if (!s) return 'Sem rótulo';
    return /^s[oó] se/i.test(s) ? 'Só se parecer real' : 'Obrigatório';
  }

  function urlAnexo(it) {
    return 'https://github.com/' + REPO + '/releases/download/' +
      encodeURIComponent(it.release) + '/' + encodeURIComponent(it.arquivo);
  }

  function dias(d) { return d ? Math.floor((hoje - new Date(d + 'T00:00:00')) / 864e5) : null; }

  function preparar(cat, der) {
    var out = [];
    [['clipes', 'c'], ['imagens', 'i']].forEach(function (par) {
      (cat[par[0]] || []).forEach(function (it) {
        var d = der[it.id] || {};
        var cor = norm(it.cor || d.cor);
        var o = {
          raw: it, id: it.id, tipo: par[1], formato: it.formato || '?',
          canal: canalCod(it.canal_origem), modelo: modelo(it.gerador), conta: it.conta || '',
          rotulo: rotulo(it.rotulo_obrigatorio), tags: it.tags || [],
          cor: /^(pb|p&b|bw|preto)/.test(cor) ? 'pb' : (cor === 'cor' ? 'cor' : '?'),
          data: String(it.data || d.data || '').slice(0, 10),
          usos: (it.usado_em || []).map(usoParse),
          naoUsar: it.NAO_USAR || '', obs: it.obs || '',
          thumb: 'thumbs/' + encodeURIComponent(it.id) + '.jpg', url: urlAnexo(it)
        };
        o.texto = norm([it.id, it.descricao, it.prompt, it.contexto, o.tags.join(' '), it.epoca, it.pais,
          (it.usado_em || []).join(' ')].join(' '));
        o.emShort = o.usos.some(function (u) { return u.short; });
        out.push(o);
      });
    });
    // últimos N episódios de cada canal, pelo número do episódio
    var eps = {};
    out.forEach(function (o) {
      o.usos.forEach(function (u) { if (u.ep) (eps[u.canal] = eps[u.canal] || {})[u.ep] = u.num; });
    });
    ultimos = {};
    Object.keys(eps).forEach(function (c) {
      ultimos[c] = Object.keys(eps[c]).sort(function (a, b) { return eps[c][b] - eps[c][a]; }).slice(0, ULTIMOS);
    });
    out.forEach(function (o) {
      var rec = [];
      o.usos.forEach(function (u) {
        u.recente = !!u.ep && (ultimos[u.canal] || []).indexOf(u.ep) >= 0;
        if (u.recente && rec.indexOf(u.chave) < 0) rec.push(u.chave);
      });
      o.recentes = rec;
    });
    return out;
  }

  // ---- contadores ----
  function contadores() {
    var clipes = itens.filter(function (o) { return o.tipo === 'c'; });
    var semana = itens.filter(function (o) { var d = dias(o.data); return d != null && d < 7; }).length;
    var nunca = itens.filter(function (o) { return !o.usos.length; }).length;
    var datas = clipes.map(function (o) { return o.data; }).filter(Boolean).sort();
    var inicio = META.inicio || datas[0] || '';
    var naMeta = inicio ? clipes.filter(function (o) { return !o.data || o.data >= inicio; }).length : clipes.length;
    var dia = inicio ? Math.min(META.dias, Math.max(1, dias(inicio) + 1)) : null;
    var pct = Math.min(100, Math.round(100 * naMeta / META.clipes));
    var esperado = dia ? Math.min(100, 100 * dia / META.dias) : null;

    function cont(n, rot, cls) { return h('div', { class: 'cont' + (cls ? ' ' + cls : '') }, h('b', { text: String(n) }), h('span', { text: rot })); }
    var barra = h('div', { class: 'barra', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': META.clipes, 'aria-valuenow': naMeta },
      h('i', { style: 'width:' + pct + '%' }),
      esperado != null ? h('u', { style: 'left:' + esperado + '%', title: 'Onde a meta deveria estar hoje' }) : null);
    var txt = h('div', { class: 'meta-texto' },
      h('span', null, h('strong', { text: naMeta + ' de ' + META.clipes + ' clipes' }), ' (' + pct + '%)'),
      h('span', { text: dia ? 'dia ' + dia + ' de ' + META.dias + (naMeta < META.clipes ? ', faltam ' + (META.clipes - naMeta) : ', meta batida') : 'meta de ' + META.dias + ' dias' }));
    var box = $('contadores');
    box.textContent = '';
    box.appendChild(cont(clipes.length, 'clipes'));
    box.appendChild(cont(itens.length - clipes.length, 'imagens'));
    box.appendChild(cont(semana, 'novos nesta semana'));
    box.appendChild(cont(nunca, 'nunca usados', 'destaque'));
    box.appendChild(h('div', { class: 'meta' }, txt, barra));
  }

  // ---- filtros ----
  var F = ['tipo', 'canal', 'tag', 'cor', 'formato', 'rotulo', 'modelo', 'conta', 'data', 'uso', 'ordem'];

  function opcoes(id, lista, primeiro) {
    var sel = $('f-' + id);
    sel.textContent = '';
    if (primeiro) sel.appendChild(h('option', { value: '', text: primeiro }));
    lista.forEach(function (o) { sel.appendChild(h('option', { value: o[0], text: o[1] })); });
  }

  function contar(fn) {
    var m = {};
    itens.forEach(function (o) { [].concat(fn(o)).forEach(function (v) { if (v) m[v] = (m[v] || 0) + 1; }); });
    return Object.keys(m).map(function (k) { return [k, m[k]]; });
  }
  function porQtd(a, b) { return b[1] - a[1] || a[0].localeCompare(b[0]); }
  function comQtd(l) { return l.map(function (x) { return [x[0], x[0] + ' (' + x[1] + ')']; }); }

  function montarFiltros() {
    opcoes('tipo', [['c', 'Clipes'], ['i', 'Imagens']], 'Todos');
    opcoes('canal', comQtd(contar(function (o) { return o.canal; }).sort(porQtd)), 'Todos');
    opcoes('tag', comQtd(contar(function (o) { return o.tags; }).sort(porQtd)), 'Todos');
    opcoes('cor', [['cor', 'Cor'], ['pb', 'P&B'], ['?', 'Não analisado']], 'Todas');
    opcoes('formato', [['16:9', '16:9 horizontal'], ['9:16', '9:16 vertical']], 'Todos');
    opcoes('rotulo', comQtd(contar(function (o) { return o.rotulo; }).sort(porQtd)), 'Todos');
    opcoes('modelo', comQtd(contar(function (o) { return o.modelo; }).sort(porQtd)), 'Todos');
    var contas = contar(function (o) { return o.conta; }).sort(porQtd);
    $('l-conta').hidden = !contas.length;
    opcoes('conta', comQtd(contas), 'Todas');
    var ds = contar(function (o) { return o.data; }).sort(function (a, b) { return b[0].localeCompare(a[0]); });
    opcoes('data', [['d7', 'Últimos 7 dias'], ['d30', 'Últimos 30 dias']].concat(
      ds.map(function (x) { return [x[0], x[0].split('-').reverse().join('/') + ' (' + x[1] + ')']; })), 'Qualquer data');
    opcoes('uso', [['nunca', 'Nunca usados'], ['livre', 'Fora dos últimos 3 episódios'],
      ['recente', 'Usados nos últimos 3 episódios'], ['semshort', 'Nunca usados em Short'], ['short', 'Já usados em Short'],
      ['aviso', 'Com aviso de auditoria']], 'Qualquer');
    opcoes('ordem', [['novo', 'Mais novos primeiro'], ['menos', 'Menos usados primeiro'], ['mais', 'Mais usados primeiro'], ['id', 'Por id']]);
    F.forEach(function (f) { $('f-' + f).addEventListener('change', desenhar); });
    $('busca').addEventListener('input', function () { clearTimeout(montarFiltros.t); montarFiltros.t = setTimeout(desenhar, 120); });
    $('limpar').addEventListener('click', function () {
      F.forEach(function (f) { $('f-' + f).selectedIndex = 0; });
      $('busca').value = '';
      desenhar();
    });
    $('abre-filtros').addEventListener('click', function () {
      var aberto = $('campos').classList.toggle('aberto');
      this.setAttribute('aria-expanded', aberto);
    });
  }

  function filtrar() {
    var v = {};
    F.forEach(function (f) { v[f] = $('f-' + f).value; $('f-' + f).classList.toggle('ativo', f !== 'ordem' && !!v[f]); });
    var termos = norm($('busca').value).split(/\s+/).filter(Boolean);
    var lista = itens.filter(function (o) {
      if (v.tipo && o.tipo !== v.tipo) return false;
      if (v.canal && o.canal !== v.canal) return false;
      if (v.tag && o.tags.indexOf(v.tag) < 0) return false;
      if (v.cor && o.cor !== v.cor) return false;
      if (v.formato && o.formato !== v.formato) return false;
      if (v.rotulo && o.rotulo !== v.rotulo) return false;
      if (v.modelo && o.modelo !== v.modelo) return false;
      if (v.conta && o.conta !== v.conta) return false;
      if (v.data) {
        var d = dias(o.data);
        if (v.data === 'd7' ? !(d != null && d < 7) : v.data === 'd30' ? !(d != null && d < 30) : o.data !== v.data) return false;
      }
      if (v.uso === 'nunca' && o.usos.length) return false;
      if (v.uso === 'livre' && o.recentes.length) return false;
      if (v.uso === 'recente' && !o.recentes.length) return false;
      if (v.uso === 'semshort' && o.emShort) return false;
      if (v.uso === 'short' && !o.emShort) return false;
      if (v.uso === 'aviso' && !(o.naoUsar || o.obs)) return false;
      for (var i = 0; i < termos.length; i++) if (o.texto.indexOf(termos[i]) < 0) return false;
      return true;
    });
    var ord = v.ordem || 'novo';
    lista.sort(function (a, b) {
      if (ord === 'id') return a.id.localeCompare(b.id);
      if (ord === 'menos') return a.usos.length - b.usos.length || b.data.localeCompare(a.data);
      if (ord === 'mais') return b.usos.length - a.usos.length;
      return b.data.localeCompare(a.data) || 0;
    });
    return lista;
  }

  // ---- cartões ----
  function copiar(id) {
    function ok() { avisar('Id copiado: ' + id); }
    function reserva() {
      var t = h('textarea', { style: 'position:fixed;opacity:0' });
      t.value = id; document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); ok(); } catch (e) { avisar('Não deu para copiar. Id: ' + id); }
      t.remove();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(id).then(ok, reserva);
    else reserva();
  }
  function avisar(txt) {
    var a = $('aviso-copia');
    a.textContent = txt; a.hidden = false;
    clearTimeout(avisar.t); avisar.t = setTimeout(function () { a.hidden = true; }, 1800);
  }

  function rotuloUso(u) {
    if (!u.ep) return u.bruto;
    return u.chave + (u.short ? ' Short' + (u.sid ? ' ' + u.sid : '') : '') + (u.abertura ? ' abertura' : '');
  }
  function chipsUso(o) {
    var box = h('div', { class: 'usos' });
    if (!o.usos.length) { box.appendChild(h('span', { class: 'uso nunca', text: 'Nunca usado' })); return box; }
    var visto = {};
    o.usos.forEach(function (u) {
      var r = rotuloUso(u);
      if (visto[r]) return;
      visto[r] = 1;
      box.appendChild(h('span', { class: 'uso' + (u.recente ? ' r' : ''), text: r, title: u.bruto }));
    });
    return box;
  }

  var tocando = null;
  function parar() { if (tocando) { tocando.remove(); tocando = null; } }
  function tocar(midia, o) {
    if (tocando && tocando.parentNode === midia) return;
    parar();
    var v = h('video', { src: o.url, muted: true, loop: true, playsinline: true, preload: 'auto', poster: o.thumb });
    v.muted = true;
    midia.appendChild(v);
    tocando = v;
    var p = v.play();
    if (p && p.catch) p.catch(function () {});
  }

  function cartao(o) {
    var midia = h('button', { class: 'midia', type: 'button',
      'aria-label': (o.tipo === 'c' ? 'Tocar clipe ' : 'Abrir imagem ') + o.id });
    midia.appendChild(h('img', { src: o.thumb, alt: o.raw.descricao || o.id, loading: 'lazy', decoding: 'async' }));
    midia.appendChild(h('span', { class: 'selo', text: o.tipo === 'c' ? 'Clipe ' + (o.raw.dur ? o.raw.dur + ' s' : '') : 'Imagem' }));
    var d = dias(o.data);
    if (d != null && d < 7) midia.appendChild(h('span', { class: 'novo', text: 'Novo' }));
    if (o.naoUsar) midia.appendChild(h('span', { class: 'nao-usar', text: 'Não usar' }));
    if (o.recentes.length) midia.appendChild(h('span', { class: 'fita', text: 'Usado há pouco: ' + o.recentes.join(', ') }));

    if (o.tipo === 'c') {
      midia.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') tocar(midia, o); });
      midia.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') parar(); });
      midia.addEventListener('click', function () {
        if (tocando && tocando.parentNode === midia) {
          if (window.matchMedia('(hover: hover)').matches) abrirFicha(o); else parar();
        } else tocar(midia, o);
      });
    } else {
      midia.addEventListener('click', function () { abrirFicha(o); });
    }

    var dados = [o.formato, o.cor === 'pb' ? 'P&B' : o.cor === 'cor' ? 'Cor' : null, o.canal, o.modelo]
      .filter(Boolean).join(', ');
    return h('article', { class: 'item' + (o.recentes.length ? ' recente' : '') + (o.formato === '9:16' ? ' vertical' : '') },
      midia,
      h('div', { class: 'corpo' },
        h('div', { class: 'id-linha' },
          h('span', { class: 'id', text: o.id, title: o.id }),
          h('button', { class: 'copiar', type: 'button', text: 'Copiar id', onclick: function () { copiar(o.id); } })),
        h('p', { class: 'desc', text: o.raw.descricao || '', onclick: function () { abrirFicha(o); } }),
        h('div', { class: 'dados', text: dados }),
        chipsUso(o),
        h('button', { class: 'mais', type: 'button', text: 'Ver detalhes', onclick: function () { abrirFicha(o); } })));
  }

  function desenhar() {
    parar();
    var lista = filtrar(), g = $('grade');
    g.textContent = '';
    $('resultado').textContent = lista.length === itens.length
      ? 'Mostrando todos os ' + itens.length + ' itens'
      : 'Mostrando ' + lista.length + ' de ' + itens.length + ' itens';
    if (!lista.length) {
      g.appendChild(h('p', { class: 'vazio', text: 'Nenhum item com esses filtros. Limpe os filtros ou tente outra palavra.' }));
      return;
    }
    var frag = document.createDocumentFragment();
    lista.forEach(function (o) { frag.appendChild(cartao(o)); });
    g.appendChild(frag);
  }

  // ---- ficha ----
  function abrirFicha(o) {
    parar();
    var dlg = $('ficha'), it = o.raw;
    dlg.textContent = '';
    var midia = o.tipo === 'c'
      ? h('video', { src: o.url, controls: true, autoplay: true, muted: true, loop: true, playsinline: true, poster: o.thumb })
      : h('img', { src: o.url, alt: it.descricao || o.id });
    var dl = h('dl');
    function linha(rot, val) {
      if (val == null || val === '' || (val.nodeType == null && !String(val).trim())) return;
      dl.appendChild(h('dt', { text: rot }));
      dl.appendChild(val.nodeType ? h('dd', null, val) : h('dd', { text: String(val) }));
    }
    var tags = h('div', { class: 'tags' });
    o.tags.forEach(function (t) {
      tags.appendChild(h('button', { class: 'tag', type: 'button', text: t, title: 'Filtrar por este tema', onclick: function () {
        $('f-tag').value = t; dlg.close(); desenhar(); window.scrollTo(0, $('grade').offsetTop - 140);
      } }));
    });
    var usos = h('div', { class: 'usos' });
    if (!o.usos.length) usos.appendChild(h('span', { class: 'uso nunca', text: 'Nunca usado' }));
    o.usos.forEach(function (u) { usos.appendChild(h('span', { class: 'uso' + (u.recente ? ' r' : ''), text: u.bruto })); });

    linha('Descrição', it.descricao);
    linha('Usado em', usos);
    linha('Temas', o.tags.length ? tags : '');
    linha('Prompt', it.prompt !== it.descricao ? it.prompt : '');
    linha('Contexto', it.contexto);
    linha('Época e país', [it.epoca, it.pais].filter(Boolean).join(', '));
    linha('Rostos', it.rostos);
    linha('Rótulo IA', it.rotulo_obrigatorio);
    linha('Origem', [it.canal_origem, it.ep_origem].filter(Boolean).join(', '));
    linha('Gerador', it.gerador);
    linha('Conta', it.conta);
    linha('Formato', [it.formato, it.res, it.dur ? it.dur + ' s' : '', o.cor === 'pb' ? 'P&B' : o.cor === 'cor' ? 'cor' : ''].filter(Boolean).join(', '));
    linha('Entrada', o.data ? o.data.split('-').reverse().join('/') : '');
    linha('Arquivo', h('a', { href: o.url, text: it.arquivo + ' (' + it.release + ')', rel: 'noopener' }));

    dlg.appendChild(h('div', { class: 'ficha-midia' }, midia));
    dlg.appendChild(h('div', { class: 'ficha-corpo' },
      h('div', { class: 'ficha-topo' },
        h('span', { class: 'id', text: o.id }),
        h('button', { class: 'copiar', type: 'button', text: 'Copiar id', onclick: function () { copiar(o.id); } }),
        h('button', { class: 'fechar', type: 'button', text: 'Fechar', onclick: function () { dlg.close(); } })),
      o.naoUsar ? h('p', { class: 'alerta', text: 'Não usar: ' + o.naoUsar }) : null,
      o.obs ? h('p', { class: 'alerta', text: o.obs }) : null,
      o.recentes.length ? h('p', { class: 'alerta', text: 'Usado nos últimos ' + ULTIMOS + ' episódios: ' + o.recentes.join(', ') + '. Evite repetir em seguida.' }) : null,
      dl));
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', '');
  }

  // ---- carga ----
  function json(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error(url + ' respondeu ' + r.status);
      return r.json();
    });
  }
  function catalogo() {
    var raw = 'https://raw.githubusercontent.com/' + REPO + '/main/catalogo.json';
    return LOCAL ? json('../catalogo.json').catch(function () { return json(raw); }) : json(raw);
  }

  function iniciar() {
    var dlg = $('ficha');
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
    dlg.addEventListener('close', function () { dlg.textContent = ''; });
    Promise.all([catalogo(), json('derivados.json').catch(function () { return { itens: {} }; })]).then(function (r) {
      itens = preparar(r[0], r[1].itens || {});
      contadores();
      montarFiltros();
      desenhar();
    }).catch(function (e) {
      $('grade').appendChild(h('p', { class: 'vazio', text: 'Não foi possível ler o catálogo (' + e.message + '). Recarregue a página em alguns minutos.' }));
    });
  }
  iniciar();
})();
