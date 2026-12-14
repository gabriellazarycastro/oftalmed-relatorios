"""Monta o SITE DE TESTE em site/: o mesmo painel e o mesmo código Python, rodando no
navegador com Pyodide. Não precisa de servidor: os dados (fictícios) ficam no navegador
de quem testa.

Uso: python3 ferramentas/montar_site.py
"""
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ESTATICOS = RAIZ / "app" / "static"
SAIDA = RAIZ / "site"
PYODIDE = "0.29.5"

DEMO_JS = r"""
"use strict";
window.OFTALMED_DEMO = true;
{
  const URL_PY = "https://cdn.jsdelivr.net/pyodide/v__PYODIDE__/full/";
  const SENHA_DEMO = "demo-oftalmed-2026";
  const texto = (t) => { const e = document.getElementById("carregando-texto"); if (e) e.textContent = t; };
  let nav = null, persistir = false, cookie = "";
  try { cookie = sessionStorage.getItem("oftalmed_sessao") || ""; } catch {}
  const guardarCookie = () => { try { sessionStorage.setItem("oftalmed_sessao", cookie); } catch {} };
  // Gravações no IndexedDB enfileiradas: nunca duas ao mesmo tempo; pedidos em sequência viram uma só.
  let fila = Promise.resolve(), pendente = null;
  const syncfs = (deIdb) => new Promise((ok) => window.__py.FS.syncfs(deIdb, (e) => { if (e) console.warn("syncfs", e); ok(); }));
  const sincronizar = (deIdb) => {
    if (!persistir) return Promise.resolve();
    if (deIdb) return (fila = fila.then(() => syncfs(true)));
    if (!pendente) pendente = fila = fila.then(() => { pendente = null; return syncfs(false); });
    return pendente;
  };

  window.OFTALMED_PRONTO = (async () => {
    texto("Carregando o motor Python (cerca de 12 MB na primeira visita)…");
    const py = await loadPyodide({ indexURL: URL_PY });
    window.__py = py;
    texto("Carregando SQLite e criptografia…");
    await py.loadPackage(["sqlite3", "hashlib"]);
    texto("Carregando o sistema…");
    const arquivos = await (await fetch("backend.json")).json();
    for (const [caminho, conteudo] of Object.entries(arquivos)) {
      py.FS.mkdirTree("/oftalmed/" + caminho.split("/").slice(0, -1).join("/"));
      py.FS.writeFile("/oftalmed/" + caminho, conteudo);
    }
    py.FS.mkdirTree("/dados");
    try {
      py.FS.mount(py.FS.filesystems.IDBFS, {}, "/dados");
      persistir = true;
      await sincronizar(true);
    } catch (e) { persistir = false; console.warn("Sem IndexedDB: os dados valem só até fechar a página", e); }
    texto("Preparando os dados de exemplo (só na primeira visita, alguns segundos)…");
    await new Promise((r) => setTimeout(r, 50));
    py.runPython('import os, sys\nos.environ["OFTALMED_SEM_WAL"] = "1"\nsys.path.insert(0, "/oftalmed")\nfrom app import navegador\nnavegador.iniciar()');
    nav = py.pyimport("app.navegador");
    await sincronizar(false);
    document.getElementById("carregando")?.remove();
  })().catch((e) => { texto("Não foi possível carregar o sistema: " + (e && e.message || e)); throw e; });

  window.OFTALMED_TRANSPORTE = async (metodo, caminho, corpo) => {
    await window.OFTALMED_PRONTO;
    const r = JSON.parse(nav.requisicao(metodo, caminho, corpo || "", cookie));
    if (r.set_cookie) { cookie = /Max-Age=0/.test(r.set_cookie) ? "" : r.set_cookie.split(";")[0]; guardarCookie(); }
    sincronizar(false);  // guarda lançamentos e o registro de acessos no navegador
    return { status: r.status, dados: JSON.parse(r.corpo || "{}") };
  };

  const p = (...filhos) => { const e = document.createElement("p"); e.append(...filhos); return e; };
  const code = (t) => { const e = document.createElement("code"); e.textContent = t; return e; };

  window.OFTALMED_INFO_LOGIN = async (div) => {
    await window.OFTALMED_PRONTO;
    const senha = nav.senha_inicial_admin();
    div.className = "info-teste";
    const recomecar = document.createElement("button");
    recomecar.type = "button"; recomecar.className = "link"; recomecar.textContent = "Apagar tudo e recomeçar com dados novos";
    recomecar.addEventListener("click", async () => {
      const ok = await confirmar("Apagar a base deste navegador (usuários criados, senhas trocadas e lançamentos) e gerar dados de exemplo novos?");
      if (!ok) return;
      for (const f of ["/dados/relatorios.db", "/dados/relatorios.db-journal"]) { try { window.__py.FS.unlink(f); } catch {} }
      cookie = ""; guardarCookie();
      await sincronizar(false);
      location.reload();
    });
    div.replaceChildren(
      p("Site de teste: o sistema roda inteiro neste navegador, com dados fictícios. Nada é enviado a servidor."),
      senha ? p("Administrador: login ", code("admin"), " e senha temporária ", code(senha), ". No primeiro acesso, será pedida uma senha nova.")
            : p("Administrador: login ", code("admin"), " com a senha que você criou."),
      p("Outros perfis (senha ", code(SENHA_DEMO), "): ", code("gabriel"), " diretoria, ", code("bruna"), " financeiro, ",
        code("faturista"), ", ", code("cirurgias"), ", ", code("lentes"), "."),
      p(persistir ? "As alterações ficam guardadas só neste navegador." : "Este navegador não guarda dados: tudo volta ao início ao recarregar."),
      recomecar);
  };
}
""".replace("__PYODIDE__", PYODIDE)

CARREGANDO_CSS = """
.carregando { position: fixed; inset: 0; z-index: 30; display: grid; place-items: center; background: var(--fundo); padding: 16px; }
.carregando div { text-align: center; max-width: 440px; }
.carregando strong { display: block; font-size: 22px; color: var(--marca); margin-bottom: 8px; }
.carregando .barra { height: 4px; border-radius: 2px; background: var(--grade); overflow: hidden; margin-top: 14px; }
.carregando .barra i { display: block; height: 100%; width: 40%; background: var(--marca); animation: vai 1.2s ease-in-out infinite; }
@keyframes vai { from { transform: translateX(-100%); } to { transform: translateX(250%); } }
@media (prefers-reduced-motion: reduce) { .carregando .barra i { animation: none; width: 100%; opacity: .5; } }
"""


def montar():
    if SAIDA.exists():
        shutil.rmtree(SAIDA)
    SAIDA.mkdir()

    html = (ESTATICOS / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/estilo.css"', 'href="estilo.css"')
    html = html.replace('<link rel="manifest" href="/manifest.webmanifest">\n', "")
    html = html.replace("<title>Oftalmed · Relatórios</title>",
                        "<title>Oftalmed · Relatórios (teste)</title>\n"
                        '<meta name="claude:search" content="Site de teste de um painel de relatórios administrativos '
                        "de clínica oftalmológica, com dados fictícios. Tem login por perfil e mostra faturamento por "
                        "convênio, repasse médico, consultas e faltas, exames, cirurgias, recebimentos, estoque de "
                        'lentes e gestão de usuários. Parece um sistema de BI ou dashboard financeiro.">')
    html = html.replace("<body>\n", '<body>\n<div id="carregando" class="carregando"><div><strong>Oftalmed · Relatórios</strong>'
                        '<span id="carregando-texto">Carregando…</span><div class="barra"><i></i></div>'
                        '<p class="nota">Site de teste com dados fictícios. O sistema roda inteiro no seu navegador.</p>'
                        "</div></div>\n", 1)
    html = html.replace('<script src="/app.js"></script>',
                        f'<script src="https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/pyodide.js"></script>\n'
                        '<script src="demo.js"></script>\n<script src="app.js"></script>')
    (SAIDA / "index.html").write_text(html, encoding="utf-8")

    css = (ESTATICOS / "estilo.css").read_text(encoding="utf-8") + CARREGANDO_CSS
    (SAIDA / "estilo.css").write_text(css, encoding="utf-8")
    shutil.copy(ESTATICOS / "app.js", SAIDA / "app.js")
    (SAIDA / "demo.js").write_text(DEMO_JS, encoding="utf-8")

    arquivos = {}
    for f in sorted((RAIZ / "app").rglob("*.py")):
        arquivos[str(f.relative_to(RAIZ))] = f.read_text(encoding="utf-8")
    arquivos["config/regras.json"] = (RAIZ / "config" / "regras.json").read_text(encoding="utf-8")
    (SAIDA / "backend.json").write_text(json.dumps(arquivos, ensure_ascii=False), encoding="utf-8")
    print(f"Site montado em {SAIDA}: " + ", ".join(sorted(p.name for p in SAIDA.iterdir())))


if __name__ == "__main__":
    montar()
