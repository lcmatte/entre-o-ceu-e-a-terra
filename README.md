# Entre o Céu e a Terra

Site da exposição sobre arquitetura sagrada (trabalho final de Simbologia Teológica).
Cada tema tem um endereço próprio, apontado pelo QR code do cartaz.

- Site: https://lcmatte.github.io/entre-o-ceu-e-a-terra/
- QR codes para os cartazes: https://lcmatte.github.io/entre-o-ceu-e-a-terra/qrcodes/

## Como funciona

| O quê | Onde |
|---|---|
| Texto, título, vídeos e legendas de cada tema | `conteudo/<tema>.md` |
| Imagens de cada tema | a pasta do tema no Google Drive (`G:\Meu Drive\Educação\Filosofia\Simbologia\Arquitetura`) |
| Visual (cores, fontes) | `estatico/estilo.css` |
| Gerador | `build.py` (gera tudo em `docs/`) |

O nome do arquivo `.md` é o endereço do tema (ex.: `conteudo/stonehenge.md` → `/stonehenge/`).
**Não renomeie esses arquivos depois de imprimir os cartazes**, senão o QR code deixa de funcionar.

## Editar um tema

Abra `conteudo/<tema>.md`. O início do arquivo tem os dados do tema; o texto vem depois do segundo `---`:

```
---
titulo: Stonehenge
parte: O templo
grupo: Megalitos
ordem: 20
pasta: 02 - Megalitos - Stonehenge
videos:
  - https://www.youtube.com/watch?v=XXXXXXXXXXX | Título do vídeo
legendas:
  Nome do arquivo sem extensão: Legenda que aparece no site
creditos: Imagens: Wikimedia Commons
---

Primeiro parágrafo do texto.

Segundo parágrafo. Use **negrito** e *itálico* se quiser.
```

Imagens: basta colocá-las na pasta do tema no Drive. Uma imagem com **CAPA** no nome vira a imagem de destaque; as demais formam a galeria, em ordem de nome (`IMAGEM 1`, `IMAGEM 2`…).

Imagens que só existem dentro de um documento podem ser guardadas no projeto:
- em `conteudo/imagens/<tema>/` entram na galeria;
- em `conteudo/imagens/<tema>/texto/` aparecem no meio do texto, onde houver `![legenda](arquivo.jpg)`.

Vídeos: além dos links do YouTube (campo `videos:`), arquivos de vídeo `.mp4` ou `.webm` colocados na pasta do tema no Drive aparecem na seção Vídeos, com o player do próprio navegador. O título vem do nome do arquivo ou do campo `legendas:`. Prefira arquivos de até cerca de 50 MB.

## Publicar as alterações

No PowerShell, dentro desta pasta:

```powershell
.\publicar.ps1
```

O script gera o site, envia ao GitHub e em 1–2 minutos o site está atualizado.

Para ver localmente antes: `python -m http.server 8765 --directory docs` e abra http://localhost:8765.

Requisitos (já instalados nesta máquina): Python 3 com `pip install markdown "qrcode[pil]" pillow`, Git e GitHub CLI.
