import io
import math
import os
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pygame


class MapaTiled:
    def __init__(self, arquivo_mapa="mapa_vila.tmx"):
        self.base = Path(__file__).resolve().parent
        self.arquivo = self._localizar_arquivo(arquivo_mapa)
        self.raiz = ET.parse(self.arquivo).getroot()
        self.tile_largura = int(self.raiz.get("tilewidth", 16))
        self.tile_altura = int(self.raiz.get("tileheight", 16))
        self.imagens_tiles = {}
        self.objetos = []
        self.colisoes = []
        self._carregar_tilesets()
        self._carregar_camadas()
        self._carregar_objetos()
        self._carregar_colisoes()
        self.posicao_inicial = (480, 1640)

    def _localizar_arquivo(self, nome):
        candidatos = [
            self.base / nome,
            self.base / "sem título(1).tmx",
            self.base / "sem título.tmx",
            self.base / "sem_título.tmx",
            self.base / "sem_título(1).tmx",
        ]
        for caminho in candidatos:
            if caminho.is_file():
                return caminho
        raise FileNotFoundError(
            "Não encontrei o mapa Tiled. Coloque o arquivo mapa_vila.tmx na pasta principal do jogo."
        )

    def _localizar_tsx(self, nomes):
        for nome in nomes:
            caminho = self.base / nome
            if caminho.is_file():
                return caminho
        for raiz in (self.base, self.base.parent):
            if raiz.is_dir():
                for nome in nomes:
                    encontrado = next(raiz.rglob(nome), None)
                    if encontrado is not None and encontrado.is_file():
                        return encontrado
        raise FileNotFoundError(
            f"Não encontrei o tileset {nomes[0]}. Coloque esse arquivo na pasta principal do jogo."
        )

    def _listar_arquivos_zip(self):
        encontrados = []
        vistos = set()
        for raiz in (self.base, self.base.parent):
            if not raiz.is_dir():
                continue
            for caminho in raiz.rglob("*.zip"):
                chave = str(caminho.resolve()).casefold()
                if chave not in vistos and caminho.is_file():
                    vistos.add(chave)
                    encontrados.append(caminho)
        return encontrados

    def _localizar_em_zips(self, nome_arquivo, relativo=None, pasta=None):
        relativo_normalizado = (relativo or "").replace("\\", "/").strip("/").casefold()
        nome_normalizado = nome_arquivo.casefold()
        pasta_normalizada = (pasta or "").replace("\\", "/").strip("/").casefold()
        for arquivo_zip in self._listar_arquivos_zip():
            try:
                with zipfile.ZipFile(arquivo_zip) as arquivo:
                    nomes = arquivo.namelist()
                    candidatos = []
                    if relativo_normalizado:
                        candidatos = [
                            nome for nome in nomes
                            if nome.replace("\\", "/").casefold().endswith(relativo_normalizado)
                        ]
                    if not candidatos and pasta_normalizada:
                        candidatos = [
                            nome for nome in nomes
                            if nome.replace("\\", "/").casefold().endswith(
                                f"{pasta_normalizada}/{nome_normalizado}"
                            )
                        ]
                    if not candidatos:
                        candidatos = [
                            nome for nome in nomes
                            if Path(nome).name.casefold() == nome_normalizado
                        ]
                    if candidatos:
                        return arquivo_zip, candidatos[0]
            except (OSError, zipfile.BadZipFile):
                continue
        return None

    def _localizar_arquivo_chao(self, nome_arquivo):
        raizes = (self.base, self.base.parent, self.base / "Projeto-main", self.base.parent / "Projeto-main")
        for raiz in raizes:
            caminho = raiz / "chão" / nome_arquivo
            if caminho.is_file():
                return caminho
        for raiz in (self.base, self.base.parent):
            if raiz.is_dir():
                encontrado = next(raiz.rglob(nome_arquivo), None)
                if encontrado is not None and encontrado.is_file():
                    return encontrado
        return self._localizar_em_zips(nome_arquivo, pasta="chão")

    def _localizar_imagem(self, candidatos, nome_arquivo, relativo=None, pasta=None):
        for caminho in candidatos:
            if caminho.is_file():
                return caminho
        for pasta_busca in (self.base / "assets" / "sprites_vila", self.base / "sprites_vila", self.base):
            if pasta_busca.is_dir():
                encontrado = next(pasta_busca.rglob(nome_arquivo), None)
                if encontrado is not None and encontrado.is_file():
                    return encontrado
        return self._localizar_em_zips(nome_arquivo, relativo=relativo, pasta=pasta)

    @staticmethod
    def _normalizar(texto):
        """Minúsculas, sem acentos, '_' tratado como espaço."""
        texto = unicodedata.normalize("NFKD", str(texto))
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        return texto.replace("\\", "/").replace("_", " ").casefold()

    def _indexar_imagens_casas(self):
        """Cria (uma vez) um índice nome_do_arquivo -> caminhos de todos os PNG do jogo."""
        if hasattr(self, "_indice_imagens"):
            return self._indice_imagens
        indice = {}
        pastas_raiz = [self.base]
        # Pasta "verdadeiras casas do mapa" ao lado da pasta do jogo (ex.: na Área de Trabalho).
        if self.base.parent.is_dir():
            try:
                for sub in self.base.parent.iterdir():
                    if sub.is_dir() and self._normalizar(sub.name).startswith("verdadeiras casas"):
                        pastas_raiz.append(sub)
            except OSError:
                pass
        vistos = set()
        for raiz in pastas_raiz:
            for pasta, subpastas, arquivos in os.walk(raiz):
                subpastas[:] = [p for p in subpastas if p not in ("__pycache__", ".git")]
                for arquivo in arquivos:
                    if not arquivo.lower().endswith(".png"):
                        continue
                    caminho = Path(pasta) / arquivo
                    chave_unica = str(caminho.resolve()).casefold()
                    if chave_unica in vistos:
                        continue
                    vistos.add(chave_unica)
                    indice.setdefault(self._normalizar(arquivo), []).append(caminho)
        # PNGs dentro de arquivos .zip (ex.: sprites_vila_estilo_pokemon_nitidos.zip).
        zips = list(self.base.rglob("*.zip"))
        if self.base.parent.is_dir():
            zips += list(self.base.parent.glob("*.zip"))
        zips_vistos = set()
        for arquivo_zip in zips:
            try:
                chave_zip = str(arquivo_zip.resolve()).casefold()
                if chave_zip in zips_vistos or not arquivo_zip.is_file():
                    continue
                zips_vistos.add(chave_zip)
                with zipfile.ZipFile(arquivo_zip) as arquivo:
                    for interno in arquivo.namelist():
                        if interno.lower().endswith(".png"):
                            indice.setdefault(
                                self._normalizar(Path(interno).name), []
                            ).append((arquivo_zip, interno))
            except (OSError, zipfile.BadZipFile):
                continue
        self._indice_imagens = indice
        return indice

    def _localizar_imagem_casa(self, nome_arquivo, relativo=None):
        """Procura a imagem da casa/decoração, preferindo a pasta 'verdadeiras casas do mapa'."""
        candidatos = self._indexar_imagens_casas().get(self._normalizar(nome_arquivo), [])
        if candidatos:
            relativo_norm = self._normalizar(relativo or "")

            def pontuacao(caminho):
                if isinstance(caminho, tuple):
                    texto = self._normalizar(f"{caminho[0]}/{caminho[1]}")
                else:
                    texto = self._normalizar(caminho)
                pontos = 0
                if "sprites vila" in texto:
                    pontos += 3
                if "verdadeiras casas" in texto:
                    pontos += 2
                if relativo_norm and texto.endswith(relativo_norm):
                    pontos += 1
                return -pontos

            return sorted(candidatos, key=pontuacao)[0]
        return self._localizar_em_zips(nome_arquivo, relativo=relativo)

    def _criar_sprite_provisorio(self, nome_arquivo, relativo, largura, altura):
        """Desenha um sprite simples (casa, árvore, cerca...) no tamanho original,
        usado quando o PNG verdadeiro não existe no computador."""
        w = max(8, int(largura))
        h = max(8, int(altura))
        nome = self._normalizar(Path(nome_arquivo).stem)
        pasta = self._normalizar(relativo or "")
        img = pygame.Surface((w, h), pygame.SRCALPHA)

        if "azul" in nome:
            cor = (70, 110, 200)
        elif "amarel" in nome:
            cor = (225, 190, 60)
        elif "verde" in nome:
            cor = (70, 150, 80)
        elif "vermelh" in nome:
            cor = (190, 70, 60)
        elif "metal" in nome or "pedra" in nome:
            cor = (140, 145, 155)
        else:
            cor = (150, 100, 60)
        madeira = (140, 95, 55)
        escuro = (50, 40, 30)

        try:
            if "casas" in pasta or nome.startswith(("casa", "loja")):
                topo = int(h * 0.42)
                pygame.draw.rect(img, (205, 185, 150), (2, topo, w - 4, h - topo))
                pygame.draw.polygon(img, cor, [(0, topo + 2), (w // 2, 0), (w, topo + 2)])
                pygame.draw.rect(img, escuro, (w // 2 - 6, h - max(10, h // 4), 12, max(10, h // 4)))
                pygame.draw.rect(img, escuro, (2, topo, w - 4, h - topo), 1)
            elif nome.startswith("pinheiro"):
                pygame.draw.polygon(img, (40, 110, 60), [(w // 2, 0), (w, int(h * 0.8)), (0, int(h * 0.8))])
                pygame.draw.rect(img, madeira, (w // 2 - 3, int(h * 0.8), 6, h - int(h * 0.8)))
            elif nome.startswith("arvore"):
                pygame.draw.ellipse(img, (60, 140, 60), (0, 0, w, int(h * 0.75)))
                pygame.draw.rect(img, madeira, (w // 2 - 4, int(h * 0.7), 8, h - int(h * 0.7)))
            elif nome.startswith(("barraca", "banca", "cabana")):
                faixa = max(4, int(h * 0.4))
                for i in range(0, w, 8):
                    pygame.draw.rect(img, cor if (i // 8) % 2 == 0 else (240, 240, 235), (i, 0, min(8, w - i), faixa))
                pygame.draw.rect(img, madeira, (2, faixa, w - 4, h - faixa))
            elif nome.startswith("cerca"):
                meio = h // 2
                pygame.draw.rect(img, madeira, (0, max(1, meio - 3), w, 3))
                pygame.draw.rect(img, madeira, (0, meio + 2, w, 3))
                for i in range(1, w, 12):
                    pygame.draw.rect(img, madeira, (i, 0, 3, h))
            elif nome.startswith("arbusto") or nome.startswith("canteiro"):
                pygame.draw.ellipse(img, (60, 130, 60), (0, 0, w, h))
                if "flor" in nome or nome.startswith("canteiro"):
                    for i in range(3, w - 3, 7):
                        pygame.draw.circle(img, (240, 120, 160), (i, h // 2), 2)
            elif nome.startswith("flores"):
                if "amarel" in nome:
                    cor_flor = (240, 220, 70)
                elif "azul" in nome:
                    cor_flor = (80, 120, 230)
                elif "branca" in nome:
                    cor_flor = (245, 245, 245)
                else:
                    cor_flor = (240, 120, 170)
                for i in range(3, w - 2, 6):
                    pygame.draw.circle(img, cor_flor, (i, h // 2), 3)
            elif nome.startswith("pedra"):
                pygame.draw.ellipse(img, (130, 130, 135), (0, 0, w, h))
            elif nome.startswith(("fonte", "poco")):
                pygame.draw.rect(img, (130, 130, 135), (0, h // 3, w, h - h // 3))
                pygame.draw.rect(img, (80, 140, 210), (3, h // 3 + 3, w - 6, max(2, h // 4)))
            elif nome.startswith(("poste", "placa", "portal", "quadro")):
                pygame.draw.rect(img, madeira, (w // 2 - 2, 0, 4, h))
                pygame.draw.rect(img, (235, 210, 120), (1, 0, w - 2, max(4, h // 3)))
            else:
                pygame.draw.rect(img, madeira, (0, 0, w, h))
                pygame.draw.rect(img, escuro, (0, 0, w, h), 1)
        except Exception:
            img.fill((255, 0, 255, 150))
        return img

    def _tile_chao_provisorio(self, gid):
        """Quadradinho de grama usado quando o PNG GRASS+ do chão não existe."""
        if not hasattr(self, "_cache_chao_provisorio"):
            self._cache_chao_provisorio = {}
        if gid not in self._cache_chao_provisorio:
            tile = pygame.Surface((self.tile_largura, self.tile_altura), pygame.SRCALPHA)
            tile.fill((96, 168, 84) if gid % 2 else (88, 160, 78))
            self._cache_chao_provisorio[gid] = tile
        return self._cache_chao_provisorio[gid]

    def _carregar_imagem(self, caminho):
        if isinstance(caminho, tuple):
            arquivo_zip, nome_interno = caminho
            with zipfile.ZipFile(arquivo_zip) as arquivo:
                dados = arquivo.read(nome_interno)
            imagem = pygame.image.load(io.BytesIO(dados))
        else:
            imagem = pygame.image.load(str(caminho))
        return imagem.convert_alpha()

    def _carregar_tilesets(self):
        for tileset in self.raiz.findall("tileset"):
            primeiro_gid = int(tileset.get("firstgid", 1))
            fonte = tileset.get("source", "").replace("\\", "/")

            if primeiro_gid == 1:
                for gid in range(1, 50):
                    nome = "GRASS+.png" if gid == 1 else f"GRASS+{gid}.png"
                    caminho = self._localizar_arquivo_chao(nome)
                    if caminho is not None:
                        self.imagens_tiles[gid] = self._carregar_imagem(caminho)
                continue

            if primeiro_gid == 50:
                arquivo_tsx = self._localizar_tsx((
                    "verdadeiras casas do mapa.tsx",
                    "verdadeiras casas do mapa(2).tsx",
                    "verdadeiras_casas_do_mapa.tsx",
                ))
                raiz_tsx = ET.parse(arquivo_tsx).getroot()
                nao_encontradas = []
                for tile in raiz_tsx.findall("tile"):
                    imagem_xml = tile.find("image")
                    if imagem_xml is None:
                        continue
                    tile_id = int(tile.get("id", 0))
                    fonte_imagem = imagem_xml.get("source", "").replace("\\", "/")
                    # Mantém só a parte final (subpasta/arquivo.png), qualquer que seja a pasta de origem.
                    relativo = "/".join(fonte_imagem.split("/")[-2:])
                    nome_imagem = Path(fonte_imagem).name
                    caminho = self._localizar_imagem_casa(nome_imagem, relativo)
                    if caminho is not None:
                        self.imagens_tiles[primeiro_gid + tile_id] = self._carregar_imagem(caminho)
                    else:
                        nao_encontradas.append(nome_imagem)
                        self.imagens_tiles[primeiro_gid + tile_id] = self._criar_sprite_provisorio(
                            nome_imagem,
                            relativo,
                            imagem_xml.get("width", 32),
                            imagem_xml.get("height", 32),
                        )
                if nao_encontradas:
                    print(
                        f"AVISO: {len(nao_encontradas)} PNGs de 'verdadeiras casas do mapa' não foram "
                        "encontrados; usando desenhos provisórios no lugar."
                    )
                continue

            if primeiro_gid == 318:
                arquivo_tsx = self._localizar_tsx((
                    "coisas do mapa.tsx",
                    "coisas do mapa(2).tsx",
                    "coisas_do_mapa.tsx",
                ))
                raiz_tsx = ET.parse(arquivo_tsx).getroot()
                for tile in raiz_tsx.findall("tile"):
                    imagem_xml = tile.find("image")
                    if imagem_xml is None:
                        continue
                    tile_id = int(tile.get("id", 0))
                    fonte_imagem = imagem_xml.get("source", "").replace("\\", "/")
                    nome_imagem = Path(fonte_imagem).name
                    caminho = self._localizar_imagem((
                        self.base / "FOLESTA" / nome_imagem,
                        self.base / "assets" / "FOLESTA" / nome_imagem,
                    ), nome_imagem, relativo=f"FOLESTA/{nome_imagem}", pasta="FOLESTA")
                    if caminho is not None:
                        self.imagens_tiles[primeiro_gid + tile_id] = self._carregar_imagem(caminho)

    def _ler_dados_csv(self, elemento):
        valores = []
        for trecho in elemento.findall("chunk"):
            dados = [
                int(valor.strip())
                for valor in (trecho.text or "").replace("\n", "").split(",")
                if valor.strip()
            ]
            valores.append((
                int(trecho.get("x", 0)),
                int(trecho.get("y", 0)),
                int(trecho.get("width", 0)),
                int(trecho.get("height", 0)),
                dados,
            ))
        if not valores:
            largura = int(elemento.getparent().get("width", 0)) if hasattr(elemento, "getparent") else 0
            altura = int(elemento.getparent().get("height", 0)) if hasattr(elemento, "getparent") else 0
            dados = [
                int(valor.strip())
                for valor in (elemento.text or "").replace("\n", "").split(",")
                if valor.strip()
            ]
            if largura and altura:
                valores.append((0, 0, largura, altura, dados))
        return valores

    def _carregar_camadas(self):
        chunks = []
        for camada in self.raiz.findall("layer"):
            dados = camada.find("data")
            if dados is None:
                continue
            chunks.extend(self._ler_dados_csv(dados))

        if not chunks:
            raise ValueError("O mapa Tiled não contém dados de tiles para desenhar.")

        minimo_x = min(x for x, y, largura, altura, dados in chunks)
        minimo_y = min(y for x, y, largura, altura, dados in chunks)
        maximo_x = max(x + largura for x, y, largura, altura, dados in chunks)
        maximo_y = max(y + altura for x, y, largura, altura, dados in chunks)

        self.deslocamento_x = -minimo_x * self.tile_largura
        self.deslocamento_y = -minimo_y * self.tile_altura
        self.largura = (maximo_x - minimo_x) * self.tile_largura
        self.altura = (maximo_y - minimo_y) * self.tile_altura
        self.superficie_chao = pygame.Surface(
            (self.largura, self.altura),
            pygame.SRCALPHA,
        )

        gids_ausentes = set()
        for x, y, largura, altura, dados in chunks:
            for indice, gid in enumerate(dados):
                if gid == 0:
                    continue
                imagem = self.imagens_tiles.get(gid & 0x1FFFFFFF)
                if imagem is None:
                    gids_ausentes.add(gid & 0x1FFFFFFF)
                    if (gid & 0x1FFFFFFF) < 50:
                        imagem = self._tile_chao_provisorio(gid & 0x1FFFFFFF)
                    else:
                        continue
                imagem = self._aplicar_inversoes(imagem, gid)
                pos_x = (x + indice % largura) * self.tile_largura + self.deslocamento_x
                pos_y = (y + indice // largura) * self.tile_altura + self.deslocamento_y
                self.superficie_chao.blit(imagem, (pos_x, pos_y))
        if gids_ausentes:
            print(
                "AVISO: faltam os PNGs GRASS+ da pasta 'chão' (GIDs "
                + ", ".join(str(gid) for gid in sorted(gids_ausentes))
                + "); usando grama lisa provisória."
            )

    def _aplicar_inversoes(self, imagem, gid):
        if gid & 0x80000000:
            return pygame.transform.flip(imagem, True, False)
        return imagem

    def _criar_imagem_substituta(self, largura, altura):
        """Quadrado rosa usado quando a imagem original não foi encontrada."""
        largura = max(8, int(round(largura)))
        altura = max(8, int(round(altura)))
        imagem = pygame.Surface((largura, altura), pygame.SRCALPHA)
        imagem.fill((255, 0, 255, 150))
        pygame.draw.rect(imagem, (255, 255, 255), imagem.get_rect(), 1)
        return imagem

    def _carregar_objetos(self):
        gids_ausentes = set()
        for grupo in self.raiz.findall("objectgroup"):
            if grupo.get("name", "").casefold() == "colisões":
                continue
            for objeto in grupo.findall("object"):
                if objeto.get("gid") is None:
                    continue
                gid_bruto = int(objeto.get("gid"))
                gid = gid_bruto & 0x1FFFFFFF
                imagem = self.imagens_tiles.get(gid)
                if imagem is None and gid < 50:
                    imagem = self._tile_chao_provisorio(gid)
                if imagem is None:
                    gids_ausentes.add(gid)
                    imagem = self._criar_imagem_substituta(
                        float(objeto.get("width", 32)),
                        float(objeto.get("height", 32)),
                    )
                largura = float(objeto.get("width", imagem.get_width()))
                altura = float(objeto.get("height", imagem.get_height()))
                if largura <= 0 or altura <= 0:
                    continue
                tamanho = (max(1, round(largura)), max(1, round(altura)))
                if imagem.get_size() != tamanho:
                    imagem = pygame.transform.scale(imagem, tamanho)
                imagem = self._aplicar_inversoes(imagem, gid_bruto)
                x = float(objeto.get("x", 0)) + self.deslocamento_x
                y = float(objeto.get("y", 0)) + self.deslocamento_y
                self.objetos.append({
                    "imagem": imagem,
                    "x": x,
                    "y": y,
                    "largura": tamanho[0],
                    "altura": tamanho[1],
                })
        self.objetos.sort(key=lambda item: item["y"])
        if gids_ausentes:
            print(
                "AVISO: objetos sem imagem (GIDs): "
                + ", ".join(str(gid) for gid in sorted(gids_ausentes))
                + " -> desenhados como quadrados rosa."
            )

    def _carregar_colisoes(self):
        for grupo in self.raiz.findall("objectgroup"):
            if grupo.get("name", "").casefold() != "colisões":
                continue
            for objeto in grupo.findall("object"):
                largura = float(objeto.get("width", 0))
                altura = float(objeto.get("height", 0))
                if largura <= 0 or altura <= 0:
                    continue
                x = float(objeto.get("x", 0)) + self.deslocamento_x
                y = float(objeto.get("y", 0)) + self.deslocamento_y
                self.colisoes.append(pygame.Rect(
                    round(x),
                    round(y),
                    max(1, math.ceil(largura)),
                    max(1, math.ceil(altura)),
                ))

    def posicao_valida(self, retangulo):
        return (
            retangulo.left >= 0
            and retangulo.top >= 0
            and retangulo.right <= self.largura
            and retangulo.bottom <= self.altura
            and retangulo.collidelist(self.colisoes) == -1
        )

    def desenhar_chao(self, superficie, camera_x=0, camera_y=0):
        superficie.blit(
            self.superficie_chao,
            (-round(camera_x), -round(camera_y)),
        )

    def desenhar_objeto(self, superficie, objeto, camera_x=0, camera_y=0):
        destino = (
            round(objeto["x"] - camera_x),
            round(objeto["y"] - camera_y - objeto["altura"]),
        )
        superficie.blit(objeto["imagem"], destino)

    def desenhar_objetos(self, superficie, camera_x=0, camera_y=0):
        limite = pygame.Rect(
            round(camera_x),
            round(camera_y),
            superficie.get_width(),
            superficie.get_height(),
        )
        for objeto in self.objetos:
            area = pygame.Rect(
                round(objeto["x"]),
                round(objeto["y"] - objeto["altura"]),
                objeto["largura"],
                objeto["altura"],
            )
            if area.colliderect(limite):
                self.desenhar_objeto(superficie, objeto, camera_x, camera_y)

    def desenhar(self, superficie, camera_x=0, camera_y=0):
        self.desenhar_chao(superficie, camera_x, camera_y)
        self.desenhar_objetos(superficie, camera_x, camera_y)
