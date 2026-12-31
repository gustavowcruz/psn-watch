"""Parser resiliente para páginas de produto e ofertas da PlayStation Store."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

PSN_PRODUCT_ID_RE = re.compile(r"/product/([A-Za-z0-9_-]+)")
DISCOUNT_RE = re.compile(r"(\d{1,3})\s*%")
FREE_PRICE_TOKENS = {"gratuito", "gratis", "grátis", "free", "sem custo"}


class PSStoreParseError(Exception):
    """Erro lançado quando não é possível extrair os dados mínimos de um jogo."""


@dataclass(frozen=True)
class ScrapedGame:
    """Representação normalizada de um jogo coletado da PS Store."""

    psn_id: str
    titulo: str
    url: str
    imagem_url: str | None = None
    plataforma: str | None = None
    preco_atual: float | None = None
    preco_original: float | None = None
    desconto_percentual: int = 0


def extract_psn_id_from_url(url: str) -> str | None:
    """Extrai o identificador único do produto (psn_id) a partir de uma URL da PS Store."""
    match = PSN_PRODUCT_ID_RE.search(url)
    return match.group(1).strip() if match else None


def build_product_url(psn_id: str, locale: str = "pt-br") -> str:
    """Monta a URL canônica de um produto na PlayStation Store."""
    clean_locale = locale.strip("/") or "pt-br"
    return f"https://store.playstation.com/{clean_locale}/product/{psn_id.strip()}"


def parse_price(raw: str | int | float | None) -> float | None:
    """Normaliza strings ou números de preço (ex.: 'R$ 1.299,90', 'Gratuito') para float."""
    if raw is None:
        return None

    if isinstance(raw, bool):
        return None

    if isinstance(raw, (int, float)):
        return round(float(raw), 2) if raw >= 0 else None

    texto = str(raw).strip()
    if not texto:
        return None

    if texto.lower() in FREE_PRICE_TOKENS:
        return 0.0

    # Mantém apenas dígitos, pontos e vírgulas
    numerico = re.sub(r"[^\d.,]", "", texto)
    if not numerico:
        return None

    if "," in numerico and "." in numerico:
        # Decide o separador decimal pelo último símbolo presente
        if numerico.rfind(",") > numerico.rfind("."):
            # Formato PT-BR: 1.299,90
            numerico = numerico.replace(".", "").replace(",", ".")
        else:
            # Formato EN-US: 1,299.90
            numerico = numerico.replace(",", "")
    elif "," in numerico:
        partes = numerico.split(",")
        if len(partes[-1]) == 2:
            numerico = numerico.replace(",", ".")
        else:
            numerico = numerico.replace(",", "")

    try:
        valor = float(numerico)
    except ValueError:
        return None

    return round(valor, 2) if valor >= 0 else None


def parse_discount_percent(
    raw: str | int | float | None,
    *,
    preco_atual: float | None = None,
    preco_original: float | None = None,
) -> int:
    """Extrai ou calcula o percentual de desconto (0 a 100)."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
        return max(0, min(100, int(round(abs(raw)))))

    if isinstance(raw, str):
        match = DISCOUNT_RE.search(raw)
        if match:
            return max(0, min(100, int(match.group(1))))

    if (
        preco_atual is not None
        and preco_original is not None
        and preco_original > 0
        and preco_atual < preco_original
    ):
        calculado = round((1.0 - (preco_atual / preco_original)) * 100)
        return max(0, min(100, int(calculado)))

    return 0


def _extract_next_data(soup: BeautifulSoup) -> dict[str, Any] | None:
    script = soup.find("script", attrs={"id": "__NEXT_DATA__"})
    if script is None or not script.string:
        return None
    try:
        data = json.loads(script.string)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _get_apollo_state(next_data: dict[str, Any] | None) -> dict[str, Any]:
    if not next_data:
        return {}
    page_props = next_data.get("props", {}).get("pageProps", {})
    if not isinstance(page_props, dict):
        return {}

    for key in ("apolloState", "initialApolloState"):
        state = page_props.get(key)
        if isinstance(state, dict):
            return state
    return {}


def _resolve_ref(apollo_state: dict[str, Any], value: Any) -> Any:
    if isinstance(value, dict) and "__ref" in value:
        return apollo_state.get(value["__ref"], value)
    return value


def _extract_image_from_apollo_product(
    product: dict[str, Any],
    apollo_state: dict[str, Any],
) -> str | None:
    media = product.get("media")
    if not isinstance(media, list):
        return None

    preferidas = ("MASTER", "GAMEHUB_COVER_ART", "KEYART")
    candidatos: list[tuple[int, str]] = []
    for item in media:
        resolved = _resolve_ref(apollo_state, item)
        if not isinstance(resolved, dict):
            continue
        url = resolved.get("url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            continue
        tipo = str(resolved.get("type", "")).upper()
        if tipo and tipo != "IMAGE":
            continue
        role = str(resolved.get("role", "")).upper()
        prioridade = preferidas.index(role) if role in preferidas else len(preferidas)
        candidatos.append((prioridade, url))

    if not candidatos:
        return None
    candidatos.sort(key=lambda pair: pair[0])
    return candidatos[0][1]


def _extract_price_from_apollo_product(
    product: dict[str, Any],
    apollo_state: dict[str, Any],
) -> tuple[float | None, float | None, int]:
    price_obj = _resolve_ref(apollo_state, product.get("price"))
    if not isinstance(price_obj, dict):
        return None, None, 0

    if price_obj.get("isFree") is True:
        return 0.0, 0.0, 0

    preco_atual = parse_price(price_obj.get("discountedPrice"))
    preco_original = parse_price(price_obj.get("basePrice"))

    # Alguns payloads trazem valores inteiros em centavos (ex.: 9950 -> 99.50)
    if preco_atual is None and isinstance(price_obj.get("discountedPriceValue"), (int, float)):
        preco_atual = round(float(price_obj["discountedPriceValue"]) / 100.0, 2)
    if preco_original is None and isinstance(price_obj.get("basePriceValue"), (int, float)):
        preco_original = round(float(price_obj["basePriceValue"]) / 100.0, 2)

    if preco_atual is None and preco_original is not None:
        preco_atual = preco_original

    desconto = parse_discount_percent(
        price_obj.get("discountText") or price_obj.get("discountPercentage"),
        preco_atual=preco_atual,
        preco_original=preco_original,
    )
    return preco_atual, preco_original, desconto


def _extract_platforms(raw_platforms: Any) -> str | None:
    if isinstance(raw_platforms, list):
        limpos = [str(p).strip() for p in raw_platforms if str(p).strip()]
        if limpos:
            # Preserva ordem removendo duplicatas
            unicos = list(dict.fromkeys(limpos))
            return "/".join(unicos)
    elif isinstance(raw_platforms, str) and raw_platforms.strip():
        return raw_platforms.strip()
    return None


def _extract_from_apollo_product(
    product: dict[str, Any],
    apollo_state: dict[str, Any],
    *,
    locale: str,
    fallback_url: str | None = None,
) -> dict[str, Any]:
    psn_id = str(product.get("id") or "").strip() or None
    titulo = str(product.get("name") or "").strip() or None
    preco_atual, preco_original, desconto = _extract_price_from_apollo_product(
        product,
        apollo_state,
    )
    imagem_url = _extract_image_from_apollo_product(product, apollo_state)
    plataforma = _extract_platforms(product.get("platforms"))

    url = fallback_url
    if not url and psn_id:
        url = build_product_url(psn_id, locale=locale)

    return {
        "psn_id": psn_id,
        "titulo": titulo,
        "url": url,
        "imagem_url": imagem_url,
        "plataforma": plataforma,
        "preco_atual": preco_atual,
        "preco_original": preco_original,
        "desconto_percentual": desconto,
    }


def _extract_from_json_ld(soup: BeautifulSoup) -> dict[str, Any]:
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        if not script.string:
            continue
        try:
            payload = json.loads(script.string)
        except json.JSONDecodeError:
            continue

        itens = payload if isinstance(payload, list) else [payload]
        for item in itens:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("@type", "")).lower()
            if item_type not in {"product", "videogame", "softwareapplication"}:
                continue

            offers = item.get("offers")
            if isinstance(offers, list) and offers:
                offers = offers[0]
            preco_atual = None
            if isinstance(offers, dict):
                preco_atual = parse_price(offers.get("price"))

            imagem = item.get("image")
            if isinstance(imagem, list) and imagem:
                imagem = imagem[0]
            if isinstance(imagem, dict):
                imagem = imagem.get("url")

            return {
                "psn_id": str(item.get("sku") or "").strip() or None,
                "titulo": str(item.get("name") or "").strip() or None,
                "imagem_url": str(imagem).strip() if isinstance(imagem, str) else None,
                "plataforma": _extract_platforms(item.get("gamePlatform")),
                "preco_atual": preco_atual,
                "preco_original": None,
                "desconto_percentual": 0,
            }
    return {}


def _extract_from_dom(soup: BeautifulSoup) -> dict[str, Any]:
    def _text(selector: str) -> str | None:
        el = soup.select_one(selector)
        if el is None:
            return None
        txt = el.get_text(" ", strip=True)
        return txt or None

    def _meta(prop: str) -> str | None:
        el = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        if el is None:
            return None
        content = el.get("content")
        return str(content).strip() if content else None

    titulo = _text('h1[data-qa="mfe-game-title#name"]') or _meta("og:title")
    if titulo:
        # Remove sufixos comuns do og:title da PS Store
        titulo = re.sub(r"\s*[|\-–]\s*PlayStation.*$", "", titulo, flags=re.IGNORECASE).strip()

    imagem_url = _meta("og:image")
    preco_atual = parse_price(_text('[data-qa="mfeCtaMain#offer0#finalPrice"]'))
    preco_original = parse_price(_text('[data-qa="mfeCtaMain#offer0#originalPrice"]'))
    desconto_texto = _text('[data-qa="mfeCtaMain#offer0#discountInfo"]')

    if preco_atual is None and preco_original is not None:
        preco_atual = preco_original

    desconto = parse_discount_percent(
        desconto_texto,
        preco_atual=preco_atual,
        preco_original=preco_original,
    )

    plataforma = _text('[data-qa="gameInfo#releaseInformation#platform-value"]')
    if not plataforma:
        tags = [
            el.get_text(strip=True)
            for el in soup.select('[data-qa^="mfe-game-title#product-tag"]')
            if el.get_text(strip=True) in {"PS4", "PS5", "PS VR", "PS VR2"}
        ]
        plataforma = _extract_platforms(tags)

    return {
        "titulo": titulo,
        "imagem_url": imagem_url,
        "plataforma": plataforma,
        "preco_atual": preco_atual,
        "preco_original": preco_original,
        "desconto_percentual": desconto,
    }


def parse_product_page(
    html: str,
    url: str,
    *,
    fallback_psn_id: str | None = None,
    locale: str = "pt-br",
) -> ScrapedGame:
    """Extrai os dados normalizados de um jogo a partir do HTML da página de produto da PS Store."""
    soup = BeautifulSoup(html, "html.parser")
    psn_id_url = extract_psn_id_from_url(url) or (fallback_psn_id.strip() if fallback_psn_id else None)

    apollo_state = _get_apollo_state(_extract_next_data(soup))
    apollo_data: dict[str, Any] = {}
    if apollo_state:
        product_obj: dict[str, Any] | None = None
        if psn_id_url and isinstance(apollo_state.get(f"Product:{psn_id_url}"), dict):
            product_obj = apollo_state[f"Product:{psn_id_url}"]
        else:
            for key, value in apollo_state.items():
                if key.startswith("Product:") and isinstance(value, dict) and value.get("name"):
                    product_obj = value
                    break
        if product_obj is not None:
            apollo_data = _extract_from_apollo_product(
                product_obj,
                apollo_state,
                locale=locale,
                fallback_url=url,
            )

    json_ld_data = _extract_from_json_ld(soup)
    dom_data = _extract_from_dom(soup)

    def _pick(field: str) -> Any:
        for source in (apollo_data, json_ld_data, dom_data):
            val = source.get(field)
            if val is not None and val != "":
                return val
        return None

    psn_id = psn_id_url or _pick("psn_id")
    titulo = _pick("titulo")
    if not psn_id:
        raise PSStoreParseError(f"Não foi possível identificar o psn_id na página '{url}'.")
    if not titulo:
        raise PSStoreParseError(f"Não foi possível identificar o título do jogo '{psn_id}' em '{url}'.")

    # Seleciona o conjunto de preços de forma coerente de uma única fonte,
    # priorizando Apollo -> DOM renderizado (CTA real) -> JSON-LD (fallback).
    preco_source: dict[str, Any] = {}
    for candidate in (apollo_data, dom_data, json_ld_data):
        if candidate.get("preco_atual") is not None:
            preco_source = candidate
            break

    preco_atual = preco_source.get("preco_atual")
    preco_original = preco_source.get("preco_original")
    if preco_original is None and preco_atual is not None:
        preco_original = preco_atual

    desconto_raw = preco_source.get("desconto_percentual")
    desconto = parse_discount_percent(
        desconto_raw,
        preco_atual=preco_atual,
        preco_original=preco_original,
    )

    return ScrapedGame(
        psn_id=str(psn_id).strip(),
        titulo=str(titulo).strip(),
        url=url.strip() or build_product_url(str(psn_id), locale=locale),
        imagem_url=_pick("imagem_url"),
        plataforma=_pick("plataforma"),
        preco_atual=preco_atual,
        preco_original=preco_original,
        desconto_percentual=desconto,
    )


def parse_deals_page(html: str, *, locale: str = "pt-br") -> list[ScrapedGame]:
    """Extrai múltiplos jogos de uma página de ofertas/categoria da PS Store."""
    soup = BeautifulSoup(html, "html.parser")
    encontrados: dict[str, ScrapedGame] = {}

    apollo_state = _get_apollo_state(_extract_next_data(soup))
    for key, value in apollo_state.items():
        if not key.startswith("Product:") or not isinstance(value, dict):
            continue
        dados = _extract_from_apollo_product(value, apollo_state, locale=locale)
        psn_id = dados.get("psn_id")
        titulo = dados.get("titulo")
        if not psn_id or not titulo:
            continue

        preco_atual = dados.get("preco_atual")
        preco_original = dados.get("preco_original")
        if preco_original is None and preco_atual is not None:
            preco_original = preco_atual
        desconto = parse_discount_percent(
            dados.get("desconto_percentual"),
            preco_atual=preco_atual,
            preco_original=preco_original,
        )
        encontrados[psn_id] = ScrapedGame(
            psn_id=psn_id,
            titulo=titulo,
            url=dados["url"] or build_product_url(psn_id, locale=locale),
            imagem_url=dados.get("imagem_url"),
            plataforma=dados.get("plataforma"),
            preco_atual=preco_atual,
            preco_original=preco_original,
            desconto_percentual=desconto,
        )

    if encontrados:
        return list(encontrados.values())

    # Fallback DOM para cards de produto com link /product/<psn_id>
    base_url = "https://store.playstation.com"
    for anchor in soup.select('a[href*="/product/"]'):
        href = str(anchor.get("href") or "").strip()
        psn_id = extract_psn_id_from_url(href)
        if not psn_id or psn_id in encontrados:
            continue

        titulo_el = anchor.select_one('[data-qa*="product-name"]')
        titulo = titulo_el.get_text(" ", strip=True) if titulo_el else anchor.get_text(" ", strip=True)
        if not titulo:
            continue

        preco_el = anchor.select_one('[data-qa*="price#display-price"]')
        orig_el = anchor.select_one('[data-qa*="price#price-strikethrough"]')
        desc_el = anchor.select_one('[data-qa*="discount-badge"]')
        img_el = anchor.select_one("img")

        preco_atual = parse_price(preco_el.get_text(" ", strip=True) if preco_el else None)
        preco_original = parse_price(orig_el.get_text(" ", strip=True) if orig_el else None)
        if preco_original is None and preco_atual is not None:
            preco_original = preco_atual
        desconto = parse_discount_percent(
            desc_el.get_text(" ", strip=True) if desc_el else None,
            preco_atual=preco_atual,
            preco_original=preco_original,
        )

        img_src = str(img_el.get("src")).strip() if img_el and img_el.get("src") else None
        encontrados[psn_id] = ScrapedGame(
            psn_id=psn_id,
            titulo=titulo,
            url=urljoin(base_url, href),
            imagem_url=img_src,
            plataforma=None,
            preco_atual=preco_atual,
            preco_original=preco_original,
            desconto_percentual=desconto,
        )

    return list(encontrados.values())
