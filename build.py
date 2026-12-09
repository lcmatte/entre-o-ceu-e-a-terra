"""
Gerador do site da exposição "Entre o Céu e a Terra".

Lê os assuntos em conteudo/*.md, busca as imagens na pasta de cada assunto
no Google Drive, reduz as imagens para a web, gera as páginas em docs/
e os QR codes em docs/qrcodes/.

Uso:  python build.py
"""
from __future__ import annotations

import html
import os
import re
import shutil
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import markdown
import qrcode
import qrcode.image.svg
from PIL import Image, ImageOps

# ---------------------------------------------------------------- configuração
RAIZ = Path(__file__).resolve().parent
CONTEUDO = RAIZ / "conteudo"
SAIDA = RAIZ / "docs"
ESTATICO = RAIZ / "estatico"

# Endereço público do site (usado nos QR codes). Termina com "/".
URL_BASE = os.environ.get("URL_BASE", "https://lcmatte.github.io/entre-o-ceu-e-a-terra/")

# Pasta do Google Drive com uma subpasta por assunto.
PASTA_DRIVE = Path(os.environ.get(
    "PASTA_DRIVE", r"G:\Meu Drive\Educação\Filosofia\Simbologia\Arquitetura"))

TITULO_EXPO = "Entre o Céu e a Terra"
SUBTITULO_EXPO = "Uma viagem pela arquitetura sagrada tradicional"
RODAPE = "Exposição “Entre o Céu e a Terra” · Trabalho final da disciplina de Simbologia Teológica"

EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".jfif", ".png", ".webp"}
EXTENSOES_VIDEO = {".mp4", ".m4v", ".webm"}
LARGURAS = (800, 1600)

# Endereços antigos que devem continuar funcionando (antigo -> novo; "" = página inicial).
REDIRECIONAMENTOS = {
    "estrutura-do-templo": "construcao-do-templo",
    "chichen-itza": "piramide-de-chichen-itza",
    "templo-das-inscricoes": "templo-das-belas-inscricoes",
    "medida-aurea": "",
    "canone-de-policleto": "",
}

Image.MAX_IMAGE_PIXELS = None


# ---------------------------------------------------------------- modelo
@dataclass
class Imagem:
    arquivo: Path
    nome: str          # nome base no site (sem extensão)
    legenda: str
    capa: bool = False

    def src(self, largura: int) -> str:
        return f"img/{self.nome}-{largura}.jpg"


@dataclass
class Assunto:
    slug: str
    titulo: str
    parte: str
    grupo: str
    ordem: int
    pasta: str
    texto_html: str
    videos: list[tuple[str, str]] = field(default_factory=list)
    legendas: dict[str, str] = field(default_factory=dict)
    creditos: str = ""
    imagens: list[Imagem] = field(default_factory=list)
    imagens_texto: list[Imagem] = field(default_factory=list)
    # vídeos guardados na pasta do tema: (arquivo, nome no site, título)
    videos_locais: list[tuple[Path, str, str]] = field(default_factory=list)

    @property
    def secao(self) -> str:
        return " · ".join(x for x in (self.parte, self.grupo) if x)

    @property
    def url(self) -> str:
        return f"{URL_BASE}{self.slug}/"

    @property
    def capa(self) -> Imagem | None:
        return next((i for i in self.imagens if i.capa), self.imagens[0] if self.imagens else None)


# ---------------------------------------------------------------- leitura
def ler_front_matter(texto: str) -> tuple[dict, str]:
    """Front matter simples: chave: valor, listas com '- ' e dicionários indentados."""
    if not texto.startswith("---"):
        return {}, texto
    _, fm, corpo = texto.split("---", 2)
    meta: dict = {}
    bloco = None
    for linha in fm.splitlines():
        if not linha.strip() or linha.strip().startswith("#"):
            continue
        if linha[:1] in (" ", "\t") and bloco:
            item = linha.strip()
            if item.startswith("- "):
                if not isinstance(meta[bloco], list):
                    meta[bloco] = []
                meta[bloco].append(item[2:].strip())
            else:
                chave, _, valor = item.partition(":")
                if not isinstance(meta[bloco], dict):
                    meta[bloco] = {}
                meta[bloco][chave.strip()] = valor.strip()
            continue
        chave, _, valor = linha.partition(":")
        chave, valor = chave.strip(), valor.strip()
        if valor:
            meta[chave] = valor
            bloco = None
        else:
            meta[chave] = []
            bloco = chave
    return meta, corpo.strip()


def slugificar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def limpar_legenda(stem: str) -> str:
    s = re.sub(r"^(CAPA|IMAGEM\s*\d+)\s*-\s*", "", stem, flags=re.I)
    s = re.sub(r"^\d+\s*[-–—.]?\s+", "", s)  # numeração no início ("02 Mihrab")
    s = s.replace("_", " ")
    s = re.sub(r"\bcapa\b", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip(" .,-")


def chave_natural(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def achar_pasta(nome: str) -> Path | None:
    """Acha a pasta do assunto no Drive, tolerando diferenças de maiúsculas/acentos."""
    if not nome or not PASTA_DRIVE.exists():
        return None
    direta = PASTA_DRIVE / nome
    if direta.is_dir():
        return direta
    alvo = slugificar(nome)
    for p in PASTA_DRIVE.iterdir():
        if p.is_dir() and slugificar(p.name) == alvo:
            return p
    return None


def listar_imagens(assunto: Assunto) -> list[Imagem]:
    # Imagens da pasta do Drive + imagens extras guardadas no projeto
    # (conteudo/imagens/<slug>/), por exemplo as que só existem dentro de um Google Doc.
    fontes = [p for p in (achar_pasta(assunto.pasta), CONTEUDO / "imagens" / assunto.slug)
              if p and p.is_dir()]
    arquivos = sorted((p for pasta in fontes for p in pasta.iterdir()
                       if p.suffix.lower() in EXTENSOES_IMAGEM), key=chave_natural)
    imagens = []
    nomes_usados: set[str] = set()
    for arq in arquivos:
        e_capa = bool(re.match(r"^capa\b", arq.stem, re.I) or re.search(r"\bcapa\b", arq.stem, re.I))
        nfc = lambda t: unicodedata.normalize("NFC", t.strip()).casefold()
        legendas = {nfc(k): v for k, v in assunto.legendas.items()}
        legenda = legendas.get(nfc(arq.stem)) or limpar_legenda(arq.stem)
        nome = base = f"{assunto.slug}-{slugificar(arq.stem)[:40]}"
        n = 2
        while nome in nomes_usados:  # ex.: "keops2" e "keops2]" dariam o mesmo nome
            nome, n = f"{base}-{n}", n + 1
        nomes_usados.add(nome)
        imagens.append(Imagem(arq, nome, legenda, e_capa))
    # capa primeiro
    imagens.sort(key=lambda im: not im.capa)
    return imagens


def listar_videos_locais(assunto: Assunto) -> list[tuple[Path, str, str]]:
    """Arquivos de vídeo (.mp4, .webm) da pasta do tema, exibidos com o player do navegador."""
    fontes = [p for p in (achar_pasta(assunto.pasta), CONTEUDO / "imagens" / assunto.slug)
              if p and p.is_dir()]
    nfc = lambda t: unicodedata.normalize("NFC", t.strip()).casefold()
    legendas = {nfc(k): v for k, v in assunto.legendas.items()}
    videos = []
    for arq in sorted((p for pasta in fontes for p in pasta.iterdir()
                       if p.suffix.lower() in EXTENSOES_VIDEO), key=chave_natural):
        nome = f"{assunto.slug}-{slugificar(arq.stem)[:40]}{arq.suffix.lower()}"
        titulo = legendas.get(nfc(arq.stem)) or limpar_legenda(arq.stem)
        videos.append((arq, nome, titulo))
    return videos


def ler_videos(lista) -> list[tuple[str, str]]:
    videos = []
    for item in lista or []:
        url, _, titulo = item.partition("|")
        videos.append((url.strip(), titulo.strip()))
    return videos


def inserir_imagens_no_texto(a: Assunto) -> None:
    """Troca ![legenda](arquivo.jpg) do texto por uma figura.

    O arquivo fica em conteudo/imagens/<slug>/texto/ (fora da galeria)."""
    pasta = CONTEUDO / "imagens" / a.slug / "texto"

    def trocar(m: re.Match) -> str:
        legenda, arquivo = html.unescape(m.group(1)), html.unescape(m.group(2))
        caminho = pasta / arquivo
        if not caminho.is_file():
            print(f"AVISO: {a.slug}: imagem do texto não encontrada ({caminho})")
            return ""
        im = Imagem(caminho, f"{a.slug}-texto-{slugificar(caminho.stem)[:40]}", legenda)
        a.imagens_texto.append(im)
        cap = f"<figcaption>{e(legenda)}</figcaption>" if legenda else ""
        return (f'<figure class="no-texto">'
                f'{figura(im, "../", sizes="(min-width: 720px) 38rem, 100vw")}{cap}</figure>')

    a.texto_html = re.sub(r'<p>\s*<img alt="([^"]*)" src="([^"]+)"\s*/?>\s*</p>', trocar, a.texto_html)


def carregar_assuntos() -> list[Assunto]:
    assuntos = []
    for md in sorted(CONTEUDO.glob("*.md")):
        meta, corpo = ler_front_matter(md.read_text(encoding="utf-8"))
        a = Assunto(
            slug=md.stem,
            titulo=meta.get("titulo", md.stem),
            parte=meta.get("parte") or "",
            grupo=meta.get("grupo") or "",
            ordem=int(meta.get("ordem", 999)),
            pasta=meta.get("pasta", ""),
            texto_html=markdown.markdown(corpo) if corpo else "",
            videos=ler_videos(meta.get("videos")),
            legendas=meta.get("legendas") if isinstance(meta.get("legendas"), dict) else {},
            creditos=meta.get("creditos") or "",
        )
        a.imagens = listar_imagens(a)
        a.videos_locais = listar_videos_locais(a)
        inserir_imagens_no_texto(a)
        assuntos.append(a)
    assuntos.sort(key=lambda a: (a.ordem, a.slug))
    return assuntos


# ---------------------------------------------------------------- imagens
def processar_imagem(im: Imagem) -> None:
    destinos = [SAIDA / im.src(w) for w in LARGURAS]
    # As imagens geradas recebem a mesma data do original; se o original for
    # trocado (mesmo por um arquivo com data mais antiga), as datas deixam de bater.
    mtime = im.arquivo.stat().st_mtime
    if all(d.exists() and abs(d.stat().st_mtime - mtime) < 1 for d in destinos):
        return
    print(f"  imagem: {im.arquivo.name}")
    with Image.open(im.arquivo) as original:
        original = ImageOps.exif_transpose(original)
        if original.mode != "RGB":
            fundo = Image.new("RGB", original.size, (244, 236, 223))
            if original.mode in ("RGBA", "LA", "P"):
                original = original.convert("RGBA")
                fundo.paste(original, mask=original.split()[-1])
            else:
                fundo.paste(original.convert("RGB"))
            original = fundo
        for largura, destino in zip(LARGURAS, destinos):
            destino.parent.mkdir(parents=True, exist_ok=True)
            copia = original.copy()
            copia.thumbnail((largura, largura * 2), Image.LANCZOS)
            copia.save(destino, "JPEG", quality=80, optimize=True, progressive=True)
            os.utime(destino, (mtime, mtime))


# ---------------------------------------------------------------- QR codes
def gerar_qr(assunto: Assunto) -> None:
    pasta = SAIDA / "qrcodes"
    pasta.mkdir(parents=True, exist_ok=True)
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=30, border=4)
    qr.add_data(assunto.url)
    qr.make(fit=True)
    qr.make_image(fill_color="#1f1b16", back_color="white").save(pasta / f"{assunto.slug}.png")
    svg = qrcode.make(assunto.url, image_factory=qrcode.image.svg.SvgPathImage,
                      error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
    svg.save(pasta / f"{assunto.slug}.svg")


# ---------------------------------------------------------------- HTML
e = html.escape


def pagina(titulo: str, corpo: str, prefixo: str, descricao: str = "", imagem_og: str = "",
           classe: str = "") -> str:
    og_img = f'<meta property="og:image" content="{e(imagem_og)}">' if imagem_og else ""
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title>
<meta name="description" content="{e(descricao)}">
<meta property="og:title" content="{e(titulo)}">
<meta property="og:description" content="{e(descricao)}">
{og_img}
<link rel="icon" href="{prefixo}estatico/icone.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,500;1,400&family=Lato:wght@300;400;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{prefixo}estatico/estilo.css">
</head>
<body class="{classe}">
{corpo}
<footer class="rodape">
  <div class="filete"></div>
  <p>{e(RODAPE)}</p>
</footer>
<script src="{prefixo}estatico/galeria.js" defer></script>
</body>
</html>
"""


def figura(im: Imagem, prefixo: str, classe: str = "", sizes: str = "100vw", lazy=True) -> str:
    a, b = LARGURAS
    load = 'loading="lazy"' if lazy else 'fetchpriority="high"'
    return (f'<img class="{classe}" src="{prefixo}{im.src(b)}" '
            f'srcset="{prefixo}{im.src(a)} {a}w, {prefixo}{im.src(b)} {b}w" sizes="{sizes}" '
            f'alt="{e(im.legenda)}" {load} decoding="async">')


def id_youtube(url: str) -> str | None:
    m = re.search(r"(?:youtu\.be/|v=|/embed/|/shorts/|/live/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def id_vimeo(url: str) -> str | None:
    m = re.search(r"vimeo\.com/(?:video/)?(\d+)", url)
    return m.group(1) if m else None


def html_videos(videos: list[tuple[str, str]], locais=(), prefixo: str = "../") -> str:
    blocos = []
    for _arq, nome, titulo in locais:
        legenda = f"<figcaption>{e(titulo)}</figcaption>" if titulo else ""
        blocos.append(
            f'<figure class="video"><video controls preload="metadata" playsinline '
            f'src="{prefixo}video/{e(nome)}"></video>{legenda}</figure>')
    for url, titulo in videos:
        if yt := id_youtube(url):
            embed = f"https://www.youtube-nocookie.com/embed/{yt}"
        elif vm := id_vimeo(url):
            embed = f"https://player.vimeo.com/video/{vm}"
        else:
            blocos.append(f'<p class="video-link"><a href="{e(url)}" target="_blank" rel="noopener">'
                          f'▶ {e(titulo or url)}</a></p>')
            continue
        legenda = f"<figcaption>{e(titulo)}</figcaption>" if titulo else ""
        blocos.append(
            f'<figure class="video"><div class="video-quadro"><iframe src="{embed}" '
            f'title="{e(titulo or "Vídeo")}" loading="lazy" allowfullscreen '
            f'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture"></iframe></div>'
            f'{legenda}</figure>')
    return "\n".join(blocos)


def cabecalho(prefixo: str) -> str:
    return (f'<header class="topo"><a href="{prefixo}">{e(TITULO_EXPO)}</a></header>')


def pagina_assunto(a: Assunto, anterior: Assunto | None, proximo: Assunto | None) -> str:
    p = "../"
    capa = a.capa
    partes = [cabecalho(p), '<main class="assunto">']
    if capa:
        partes.append(f'<figure class="capa" data-galeria-item="0">{figura(capa, p, lazy=False, sizes="(min-width: 960px) 960px, 100vw")}'
                      f'<figcaption>{e(capa.legenda)}</figcaption></figure>')
    partes.append('<div class="texto">')
    if a.secao:
        partes.append(f'<p class="secao">{e(a.secao)}</p>')
    partes.append(f'<h1>{e(a.titulo)}</h1><div class="filete"></div>')
    partes.append(a.texto_html or '<p class="em-preparo">Conteúdo em preparação.</p>')
    partes.append("</div>")

    outras = [im for im in a.imagens if im is not capa]
    if outras:
        itens = "".join(
            f'<figure class="miniatura" data-galeria-item="{n}">'
            f'{figura(im, p, sizes="(min-width: 960px) 300px, 50vw")}'
            f'<figcaption>{e(im.legenda)}</figcaption></figure>'
            for n, im in enumerate(outras, 1))
        partes.append(f'<section class="bloco"><h2>Imagens</h2><div class="filete"></div>'
                      f'<div class="galeria">{itens}</div></section>')
    if a.videos or a.videos_locais:
        partes.append(f'<section class="bloco"><h2>Vídeos</h2><div class="filete"></div>'
                      f'{html_videos(a.videos, a.videos_locais, p)}</section>')
    if a.creditos:
        partes.append(f'<p class="creditos">{e(a.creditos)}</p>')

    nav = ['<nav class="navegacao">']
    nav.append(f'<a class="ant" href="../{anterior.slug}/">← {e(anterior.titulo)}</a>' if anterior else "<span></span>")
    nav.append(f'<a class="todos" href="../#assuntos">Todos os temas</a>')
    nav.append(f'<a class="prox" href="../{proximo.slug}/">{e(proximo.titulo)} →</a>' if proximo else "<span></span>")
    nav.append("</nav>")
    partes.append("".join(nav))
    partes.append("</main>")

    # dados para o visualizador de imagens
    dados = [im for im in ([capa] if capa else []) + outras]
    lista = ",".join(f'{{"src":"{p}{im.src(1600)}","legenda":{_json(im.legenda)}}}' for im in dados)
    partes.append(f'<script>window.GALERIA=[{lista}];</script>')

    descricao = re.sub(r"<[^>]+>", "", a.texto_html)[:200] or SUBTITULO_EXPO
    og = f"{URL_BASE}{capa.src(1600)}" if capa else ""
    return pagina(f"{a.titulo} · {TITULO_EXPO}", "\n".join(partes), p, descricao, og)


def _json(s: str) -> str:
    import json
    return json.dumps(s, ensure_ascii=False)


INTRODUCAO = """
<p>Desde tempos remotos, o ser humano buscou expressar, por meio da arquitetura, sua relação com o sagrado, com a natureza e com o universo.</p>
<p>Templos e santuários foram erguidos não apenas como espaços de culto, mas também como expressões de conhecimentos, valores e princípios que transcendem a matéria.</p>
<p>Esta exposição propõe uma viagem por diversas tradições culturais, revelando, através de imagens e símbolos, diferentes maneiras de compreender e expressar o sagrado.</p>
<p>Cada imagem suspensa neste varal é um convite a olhar além das formas arquitetônicas e descobrir os significados que elas guardam.</p>
"""

CHAMADA = ("Mais do que contemplar as construções do passado, convidamos à reflexão sobre a "
           "possibilidade de edificarmos, também em nós mesmos, um templo interior.")


def pagina_inicial(assuntos: list[Assunto]) -> str:
    p = ""
    # parte -> lista de (grupo, [assuntos]) mantendo a ordem
    partes: dict[str, list[tuple[str, list[Assunto]]]] = {}
    for a in assuntos:
        grupos = partes.setdefault(a.parte or "Outros", [])
        if grupos and grupos[-1][0] == a.grupo:
            grupos[-1][1].append(a)
        else:
            grupos.append((a.grupo, [a]))

    def cartao(a: Assunto) -> str:
        img = (figura(a.capa, p, sizes="(min-width: 960px) 300px, 50vw") if a.capa
               else '<div class="sem-imagem"><img src="estatico/icone.svg" alt=""></div>')
        return f'<a class="cartao" href="{a.slug}/">{img}<span>{e(a.titulo)}</span></a>'

    cartoes = []
    for parte, grupos in partes.items():
        blocos = []
        for grupo, lista in grupos:
            titulo = f"<h3>{e(grupo)}</h3>" if grupo else ""
            blocos.append(f'<div class="grupo">{titulo}<div class="cartoes">{"".join(map(cartao, lista))}</div></div>')
        cartoes.append(f'<section class="parte"><h2>{e(parte)}</h2>{"".join(blocos)}</section>')

    corpo = f"""
<header class="abertura">
  <h1>{e(TITULO_EXPO)}</h1>
  <p class="subtitulo">{e(SUBTITULO_EXPO)}</p>
  <div class="filete"></div>
</header>
<main class="inicio">
  <div class="texto intro">{INTRODUCAO}</div>
  <div class="filete"></div>
  <p class="chamada">{e(CHAMADA)}</p>
  <figure class="ruinas"><img src="estatico/ruinas.jpg" alt="Colunas dóricas de um templo grego antigo"><figcaption class="credito-foto">Foto: Ciro Magliano / Unsplash</figcaption></figure>
  <section id="assuntos" class="indice">
    <h2 class="titulo-indice">Os temas da exposição</h2>
    <div class="filete"></div>
    {''.join(cartoes)}
  </section>
</main>
"""
    return pagina(TITULO_EXPO, corpo, p, SUBTITULO_EXPO, f"{URL_BASE}estatico/ruinas.jpg", "pagina-inicial")


def pagina_qrcodes(assuntos: list[Assunto]) -> str:
    itens = "".join(
        f'<div class="qr"><img src="{a.slug}.svg" alt="QR code de {e(a.titulo)}">'
        f'<strong>{e(a.titulo)}</strong><small>{e(a.url)}</small>'
        f'<span class="baixar"><a href="{a.slug}.png" download>PNG</a> · <a href="{a.slug}.svg" download>SVG</a></span></div>'
        for a in assuntos)
    corpo = f"""
{cabecalho("../")}
<main class="qrcodes">
  <h1>QR codes dos cartazes</h1>
  <div class="filete"></div>
  <p class="nao-imprimir">Cada código leva à página do tema. Baixe o PNG (alta resolução) ou o SVG (vetorial, ideal para gráfica) e coloque no cartaz. Esta página também pode ser impressa.</p>
  <div class="grade-qr">{itens}</div>
</main>
"""
    return pagina(f"QR codes · {TITULO_EXPO}", corpo, "../", "QR codes da exposição")


# ---------------------------------------------------------------- principal
def main() -> None:
    if not PASTA_DRIVE.exists():
        print(f"AVISO: pasta do Drive não encontrada ({PASTA_DRIVE}); imagens já geradas serão mantidas.")
    assuntos = carregar_assuntos()
    print(f"{len(assuntos)} assuntos")

    SAIDA.mkdir(exist_ok=True)
    destino_estatico = SAIDA / "estatico"
    shutil.copytree(ESTATICO, destino_estatico, dirs_exist_ok=True)
    (SAIDA / ".nojekyll").write_text("")

    usadas = set()
    for a in assuntos:
        for im in a.imagens + a.imagens_texto:
            processar_imagem(im)
            usadas.update(SAIDA / im.src(w) for w in LARGURAS)
        if not a.imagens:  # mantém imagens antigas se o Drive estiver indisponível
            usadas.update((SAIDA / "img").glob(f"{a.slug}-*"))
        gerar_qr(a)

    # remove imagens que não pertencem mais a nenhum assunto
    for arq in (SAIDA / "img").glob("*.jpg"):
        if arq not in usadas:
            arq.unlink()

    # vídeos da pasta do tema: copiados como estão (só quando mudam)
    pasta_video = SAIDA / "video"
    pasta_video.mkdir(exist_ok=True)
    videos_usados = set()
    for a in assuntos:
        for arq, nome, _ in a.videos_locais:
            destino = pasta_video / nome
            videos_usados.add(destino)
            st = arq.stat()
            if not (destino.exists() and destino.stat().st_size == st.st_size
                    and abs(destino.stat().st_mtime - st.st_mtime) < 1):
                print(f"  vídeo: {arq.name} ({st.st_size / 1e6:.1f} MB)")
                shutil.copy2(arq, destino)
        if not achar_pasta(a.pasta):  # Drive indisponível: mantém os vídeos já copiados
            videos_usados.update(pasta_video.glob(f"{a.slug}-*"))
    for arq in pasta_video.iterdir():
        if arq not in videos_usados:
            arq.unlink()

    slugs = {a.slug for a in assuntos}
    for pasta in SAIDA.iterdir():
        if pasta.is_dir() and pasta.name not in slugs | set(REDIRECIONAMENTOS) | {"img", "video", "estatico", "qrcodes"}:
            shutil.rmtree(pasta)
    for arq in (SAIDA / "qrcodes").glob("*.*"):
        if arq.stem not in slugs and arq.name != "index.html":
            arq.unlink()

    for antigo, novo in REDIRECIONAMENTOS.items():
        destino = SAIDA / antigo / "index.html"
        destino.parent.mkdir(exist_ok=True)
        alvo = f"../{novo}/" if novo else "../"
        destino.write_text(
            f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0; url={alvo}"><link rel="canonical" href="{URL_BASE}{novo + "/" if novo else ""}">'
            f'<title>{e(TITULO_EXPO)}</title></head><body><a href="{alvo}">Continuar</a></body></html>',
            encoding="utf-8")

    for i, a in enumerate(assuntos):
        anterior = assuntos[i - 1] if i > 0 else None
        proximo = assuntos[i + 1] if i + 1 < len(assuntos) else None
        destino = SAIDA / a.slug / "index.html"
        destino.parent.mkdir(exist_ok=True)
        destino.write_text(pagina_assunto(a, anterior, proximo), encoding="utf-8")
        estado = f"{len(a.imagens)} img, {len(a.videos) + len(a.videos_locais)} vídeo(s), {'com' if a.texto_html else 'SEM'} texto"
        print(f"  {a.slug:32} {estado}")

    (SAIDA / "index.html").write_text(pagina_inicial(assuntos), encoding="utf-8")
    (SAIDA / "qrcodes" / "index.html").write_text(pagina_qrcodes(assuntos), encoding="utf-8")
    (SAIDA / "404.html").write_text(pagina(
        f"Página não encontrada · {TITULO_EXPO}",
        f'<header class="topo"><a href="{URL_BASE}">{e(TITULO_EXPO)}</a></header>'
        f'<main class="texto"><h1>Página não encontrada</h1><div class="filete"></div>'
        f'<p><a href="{URL_BASE}">Voltar ao início da exposição</a></p></main>', URL_BASE), encoding="utf-8")
    print(f"Site gerado em {SAIDA}")


if __name__ == "__main__":
    main()
