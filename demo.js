// Demonstração: filtra e soma os dados fictícios de dados.js, tudo no navegador do visitante.
(() => {
  const RAMOS = {
    comercio: { nome: "Comércio", registros: "Vendas", dims: { produto: "Produto", categoria: "Categoria", canal: "Canal" } },
    clinica: { nome: "Clínica", registros: "Atendimentos", dims: { servico: "Serviço", pagamento: "Pagamento", situacao: "Situação" } },
    oficina: { nome: "Oficina", registros: "Ordens de serviço", dims: { servico: "Serviço", equipe: "Equipe", situacao: "Situação" } },
  };
  const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  const reais = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const mes = (linha) => linha.data.slice(0, 7);
  const nomeMes = (m) => `${MESES[Number(m.slice(5)) - 1]}/${m.slice(2, 4)}`;
  const raiz = document.getElementById("demo-app");
  let ramo = "comercio";
  let filtros = {}; // { dimensão ou "mes": valor }

  const el = (tag, props = {}, ...filhos) => {
    const e = Object.assign(document.createElement(tag), props);
    e.append(...filhos);
    return e;
  };
  // "exceto": o gráfico de uma dimensão ignora o próprio filtro, para continuar mostrando as outras opções
  const filtradas = (exceto) =>
    DADOS[ramo].filter((l) => Object.entries(filtros).every(([k, v]) => k === exceto || (k === "mes" ? mes(l) : l[k]) === v));
  const somar = (linhas, chave) => {
    const soma = new Map();
    for (const l of linhas) soma.set(chave(l), (soma.get(chave(l)) ?? 0) + l.valor);
    return soma;
  };
  const alternar = (k, v) => {
    if (filtros[k] === v || v === "") delete filtros[k];
    else filtros[k] = v;
    desenhar(`${k}|${v}`);
  };

  function grafico(titulo, k, itens, rotulo) {
    const maior = Math.max(1, ...itens.map(([, v]) => v));
    const caixa = el("div", { className: "card" }, el("h3", { textContent: titulo }));
    for (const [nome, valor] of itens) {
      const barra = el("span", { className: "trilho" }, el("i"));
      barra.firstChild.style.width = `${(valor / maior) * 100}%`;
      const botao = el("button", { type: "button", className: "linha", onclick: () => alternar(k, nome) },
        el("span", { textContent: rotulo(nome) }), barra, el("b", { textContent: reais.format(valor) }));
      botao.setAttribute("aria-pressed", String(filtros[k] === nome));
      botao.dataset.chave = `${k}|${nome}`;
      caixa.append(botao);
    }
    if (!itens.length) caixa.append(el("p", { textContent: "Sem dados para este recorte." }));
    return caixa;
  }

  function seletor(rotulo, k, opcoes, texto) {
    const s = el("select", { onchange: () => alternar(k, s.value) },
      el("option", { value: "", textContent: "Todos" }),
      ...opcoes.map((o) => el("option", { value: o, textContent: texto(o) })));
    s.value = filtros[k] ?? "";
    s.dataset.chave = `sel-${k}`;
    return el("label", {}, rotulo, s);
  }

  function desenhar(foco) {
    const cfg = RAMOS[ramo];
    const linhas = filtradas();
    const total = linhas.reduce((t, l) => t + l.valor, 0);
    const unicos = (f) => [...new Set(DADOS[ramo].map(f))].sort();

    const abas = el("div", { className: "abas" }, ...Object.entries(RAMOS).map(([id, r]) => {
      const b = el("button", { type: "button", className: "btn sec small", textContent: r.nome, onclick: () => { ramo = id; filtros = {}; desenhar(`aba|${id}`); } });
      b.setAttribute("aria-pressed", String(id === ramo));
      b.dataset.chave = `aba|${id}`;
      return b;
    }));

    const barra = el("div", { className: "filtros" },
      seletor("Mês", "mes", unicos(mes), nomeMes),
      ...Object.entries(cfg.dims).map(([k, r]) => seletor(r, k, unicos((l) => l[k]), (o) => o)),
      el("button", { type: "button", className: "btn sec small", textContent: "Limpar filtros", onclick: () => { filtros = {}; desenhar(); } }));

    const kpi = (nome, valor) => el("div", { className: "card kpi" }, el("p", { textContent: nome }), el("strong", { textContent: valor }));
    const kpis = el("div", { className: "kpis" },
      kpi("Valor total", reais.format(total)),
      kpi(cfg.registros, linhas.length.toLocaleString("pt-BR")),
      kpi("Valor médio", reais.format(linhas.length ? total / linhas.length : 0)));
    kpis.setAttribute("aria-live", "polite");

    const porMes = [...somar(filtradas("mes"), mes)].sort(([a], [b]) => a.localeCompare(b));
    const graficos = el("div", { className: "grid" },
      grafico("Valor por mês", "mes", porMes, nomeMes),
      ...Object.entries(cfg.dims).map(([k, r]) =>
        grafico(`Valor por ${r.toLowerCase()}`, k, [...somar(filtradas(k), (l) => l[k])].sort((a, b) => b[1] - a[1]), (n) => n)));

    raiz.replaceChildren(abas, barra, kpis, graficos);
    // redesenhar recria os botões: devolve o foco a quem usa teclado
    if (foco) [...raiz.querySelectorAll("[data-chave]")].find((e) => e.dataset.chave === foco)?.focus();
  }

  desenhar();
})();
